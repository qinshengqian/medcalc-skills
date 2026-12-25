#!/usr/bin/env python3
"""
T-MACS (Troponin-only Manchester Acute Coronary Syndromes) Decision Aid Calculator

Calculates the T-MACS score for risk stratification of ACS using a single hs-cTnT
measurement combined with clinical findings (ECG, symptoms, vitals).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import asyncio
import argparse
import json
import re

from mymcp.manager import MCPManager


async def run_sql(manager: MCPManager, query: str) -> list:
    """Execute a SQL query and return the result rows as a list of dicts."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    
    # Result is a JSON string: [{"sql_id": 0, "result": [{...row...}]}]
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result
    
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict):
                return [inner]
    
    return []


async def fetch_admission_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch admission record data."""
    query = f"""
    SELECT chief_complaints, present_illness, past_medical_history,
           personal_history, physical_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC LIMIT 1
    """
    rows = await run_sql(manager, query)
    return rows[0] if rows else {}


async def fetch_ecg_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch ECG examination data."""
    query = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, summary_note
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND (exam_type ILIKE '%ECG%' OR exam_type ILIKE '%electrocardi%'
           OR exam_item_name ILIKE '%ECG%' OR exam_item_name ILIKE '%electrocardi%')
    ORDER BY report_time DESC LIMIT 1
    """
    rows = await run_sql(manager, query)
    return rows[0] if rows else {}


async def fetch_troponin_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch troponin lab data."""
    query = f"""
    SELECT test_item_name, test_result, unit, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND (test_item_name ILIKE '%troponin%' OR test_item_name ILIKE '%cTn%'
           OR test_item_name ILIKE '%hs-cTnT%' OR test_item_name ILIKE '%TnT%')
    ORDER BY report_time DESC LIMIT 1
    """
    rows = await run_sql(manager, query)
    return rows[0] if rows else {}


async def fetch_vitals_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch vital signs data."""
    query = f"""
    SELECT systolic_pressure, diastolic_pressure, heart_rate
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 1
    """
    rows = await run_sql(manager, query)
    return rows[0] if rows else {}


def is_negated(text, keyword):
    """Check if a keyword is negated in the given text."""
    negation_patterns = [
        "no ", "not ", "denies ", "denied ", "without ",
        "negative for ", "absent", "no known ", "no evidence of ",
        "non-", "non "
    ]
    idx = text.find(keyword)
    if idx == -1:
        return False
    window_start = max(0, idx - 40)
    prefix = text[window_start:idx]
    for neg in negation_patterns:
        if neg in prefix:
            return True
    return False


def extract_systolic_bp(vitals: dict) -> float:
    """Extract systolic blood pressure from vitals data."""
    sbp = vitals.get("systolic_pressure")
    if sbp is None:
        return None
    try:
        sbp_str = str(sbp).strip()
        match = re.match(r'[\d.]+', sbp_str)
        if match:
            return float(match.group())
    except (ValueError, TypeError):
        pass
    return None


def extract_troponin_ngL(lab: dict) -> float:
    """Extract troponin T value and normalize to ng/L."""
    result_val = lab.get("test_result")
    if result_val is None:
        return None
    try:
        val = float(str(result_val).strip())
    except (ValueError, TypeError):
        return None

    unit = str(lab.get("unit", "")).lower().strip()

    if "ng/l" in unit:
        return val
    elif "ng/ml" in unit:
        return val * 1000
    elif "pg/ml" in unit:
        return val / 1000
    elif "µg/l" in unit or "ug/l" in unit or "μg/l" in unit:
        # 1 µg/L = 1000 ng/L
        return val * 1000
    else:
        # Default assume ng/L for hs-cTnT
        return val


def check_ecg_ischemia(ecg: dict) -> bool:
    """Check ECG for signs of ischemia."""
    ischemia_keywords = [
        "ischemia", "st depression", "st-segment depression",
        "st elevation", "st-segment elevation", "t-wave inversion",
        "twave inversion", "acute ischemia", "myocardial ischemia",
        "lbbb", "left bundle branch block", "subendocardial ischemia"
    ]

    findings = str(ecg.get("exam_findings", "")).lower()
    conclusion = str(ecg.get("exam_conclusion", "")).lower()
    summary = str(ecg.get("summary_note", "")).lower()
    combined = findings + " " + conclusion + " " + summary

    for kw in ischemia_keywords:
        if kw in combined and not is_negated(combined, kw):
            return True
    return False


def check_crescendo_angina(*texts) -> bool:
    """Check for worsening or crescendo angina."""
    angina_keywords = [
        "crescendo", "worsening angina", "increasing angina",
        "escalating", "progressive chest pain", "progressive angina",
        "two episodes", "2 episodes", "multiple episodes",
        "recurrent chest pain", "recurrent episodes",
        "repeated episodes", "worsening chest pain",
        "acutely worsened", "worsened chest", "worsened angina",
        "worsening pressure", "worsening pain",
        "acutely worsening"
    ]
    combined = " ".join(str(t) for t in texts).lower()
    for kw in angina_keywords:
        if kw in combined and not is_negated(combined, kw):
            return True
    return False


def check_pain_radiation_right(*texts) -> bool:
    """Check for pain radiating to right arm or shoulder."""
    right_arm_keywords = [
        "right arm", "right shoulder", "radiating to the right",
        "radiation to right", "radiates to right", "radiation to the right",
        "radiating to right arm", "radiating to right shoulder"
    ]
    combined = " ".join(str(t) for t in texts).lower()
    for kw in right_arm_keywords:
        if kw in combined and not is_negated(combined, kw):
            return True
    return False


def check_vomiting(*texts) -> bool:
    """Check for vomiting associated with pain."""
    vomiting_keywords = ["vomiting", "vomit", "emesis"]
    combined = " ".join(str(t) for t in texts).lower()
    for kw in vomiting_keywords:
        if kw in combined and not is_negated(combined, kw):
            return True
    return False


def check_sweating(*texts) -> bool:
    """Check for sweating/diaphoresis observed."""
    sweating_keywords = ["diaphoresis", "diaphoretic", "sweating", "perspiration"]
    combined = " ".join(str(t) for t in texts).lower()
    for kw in sweating_keywords:
        if kw in combined and not is_negated(combined, kw):
            return True
    return False


def calculate_tmacs(variables: dict) -> dict:
    """Calculate the T-MACS score based on extracted variables."""

    points = 0
    details = []

    # ECG ischemia
    if variables.get("ekg_ischemia", False):
        points += 1
        details.append("ECG ischemia: +1")
    else:
        details.append("No ECG ischemia: +0")

    # Worsening or crescendo angina
    if variables.get("worsening_angina", False):
        points += 1
        details.append("Worsening/crescendo angina: +1")
    else:
        details.append("No worsening/crescendo angina: +0")

    # Pain radiating to right arm or shoulder
    if variables.get("pain_radiation_right", False):
        points += 1
        details.append("Pain radiating to right arm/shoulder: +1")
    else:
        details.append("No pain radiation to right arm/shoulder: +0")

    # Pain associated with vomiting
    if variables.get("vomiting", False):
        points += 1
        details.append("Pain associated with vomiting: +1")
    else:
        details.append("No vomiting with pain: +0")

    # Sweating observed
    if variables.get("sweating", False):
        points += 1
        details.append("Sweating observed: +1")
    else:
        details.append("No sweating observed: +0")

    # Hypotension (SBP < 100 mmHg)
    sbp = variables.get("systolic_bp")
    if variables.get("hypotension", False):
        points += 1
        details.append(f"Hypotension SBP <100 mmHg ({sbp}): +1")
    else:
        details.append(f"SBP >=100 mmHg ({sbp}): +0")

    # hs-cTnT >= 50 ng/L
    hs_ctnt = variables.get("hs_ctnt_ngL")
    if hs_ctnt is not None and hs_ctnt >= 50:
        points += 1
        details.append(f"hs-cTnT >=50 ng/L ({hs_ctnt} ng/L): +1")
    elif hs_ctnt is not None:
        details.append(f"hs-cTnT <50 ng/L ({hs_ctnt} ng/L): +0")
    else:
        details.append("hs-cTnT: Not available (assumed negative: +0)")

    # Risk stratification
    if points <= 0:
        risk_category = "Very low risk"
        interpretation = ("ACS can essentially be ruled out. In validation cohorts, this threshold "
                         "identified ~40% of patients who could be safely discharged without "
                         "further testing, with high sensitivity for ACS/MACE.")
        rule_out_acs = True
    else:
        risk_category = "Not ruled out"
        interpretation = ("ACS cannot be ruled out. Further workup is recommended, including "
                         "serial troponins, cardiac imaging, and possible admission for observation. "
                         "Higher scores indicate greater probability of ACS.")
        rule_out_acs = False

    return {
        "tmacs_score": points,
        "risk_category": risk_category,
        "rule_out_acs": rule_out_acs,
        "interpretation": interpretation,
        "details": details,
        "variables": variables
    }


async def main(patient_id: str, troponin_override: float = None):
    """Main function to calculate T-MACS for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch data using targeted queries
        admission = await fetch_admission_data(manager, patient_id)
        ecg = await fetch_ecg_data(manager, patient_id)
        troponin = await fetch_troponin_data(manager, patient_id)
        vitals = await fetch_vitals_data(manager, patient_id)

        # Collect all clinical text for symptom extraction
        clinical_texts = [
            admission.get("chief_complaints", ""),
            admission.get("present_illness", ""),
            admission.get("past_medical_history", ""),
            admission.get("personal_history", ""),
            admission.get("physical_examination", ""),
            admission.get("admission_diagnosis", "")
        ]

        # Extract variables
        ekg_ischemia = check_ecg_ischemia(ecg)

        worsening_angina = check_crescendo_angina(*clinical_texts)

        pain_radiation_right = check_pain_radiation_right(*clinical_texts)

        vomiting = check_vomiting(*clinical_texts)

        sweating = check_sweating(*clinical_texts)

        sbp = extract_systolic_bp(vitals)
        hypotension = sbp is not None and sbp < 100

        hs_ctnt_ngL = extract_troponin_ngL(troponin)
        if hs_ctnt_ngL is None and troponin_override is not None:
            hs_ctnt_ngL = troponin_override

        variables = {
            "ekg_ischemia": ekg_ischemia,
            "worsening_angina": worsening_angina,
            "pain_radiation_right": pain_radiation_right,
            "vomiting": vomiting,
            "sweating": sweating,
            "hypotension": hypotension,
            "systolic_bp": sbp,
            "hs_ctnt_ngL": hs_ctnt_ngL
        }

        result = calculate_tmacs(variables)

        print("=" * 60)
        print("T-MACS (Troponin-only Manchester ACS) Decision Aid")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print("-" * 60)
        print("Variables:")
        print(f"  ECG ischemia:                    {variables.get('ekg_ischemia', 'N/A')}")
        print(f"  Worsening/crescendo angina:      {variables.get('worsening_angina', 'N/A')}")
        print(f"  Pain radiation to right arm:     {variables.get('pain_radiation_right', 'N/A')}")
        print(f"  Pain associated with vomiting:   {variables.get('vomiting', 'N/A')}")
        print(f"  Sweating observed:               {variables.get('sweating', 'N/A')}")
        print(f"  Hypotension (SBP <100 mmHg):     {variables.get('hypotension', 'N/A')}")
        print(f"  Systolic BP:                     {variables.get('systolic_bp', 'N/A')} mmHg")
        print(f"  hs-cTnT on arrival:              {variables.get('hs_ctnt_ngL', 'N/A')} ng/L")
        print("-" * 60)
        print("Scoring Breakdown:")
        for detail in result['details']:
            print(f"  {detail}")
        print("-" * 60)
        print(f"T-MACS Score:    {result['tmacs_score']}")
        print(f"Risk Category:   {result['risk_category']}")
        print(f"Rule Out ACS:    {result['rule_out_acs']}")
        print(f"Interpretation:  {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="T-MACS (Troponin-only Manchester Acute Coronary Syndromes) Decision Aid Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    parser.add_argument(
        "--troponin",
        type=float,
        default=None,
        help="Override hs-cTnT value in ng/L (use when lab result not yet in EHR)"
    )
    args = parser.parse_args()

    asyncio.run(main(patient_id=args.patient_id, troponin_override=args.troponin))
