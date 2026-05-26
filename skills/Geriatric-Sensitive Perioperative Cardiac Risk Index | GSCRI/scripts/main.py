#!/usr/bin/env python3
"""
Geriatric-Sensitive Perioperative Cardiac Risk Index (GSCRI) Calculator

Estimates the risk of perioperative myocardial infarction or cardiac arrest (MICA)
in patients aged >=65 undergoing noncardiac surgery.

Reference: Alrezk R, et al. J Am Heart Assoc. 2017;6(11):e006648.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_rows(result):
    """Extract rows from various MCP result formats."""
    if result is None:
        return []

    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    # Format: [{"sql_id": 0, "result": [{...}, ...]}]
    if isinstance(result, list):
        for item in result:
            if isinstance(item, dict) and "result" in item:
                return item["result"] if item["result"] else []
        # Maybe it's already a list of rows
        if result and isinstance(result[0], dict):
            return result
        return []

    # Format: {"result": [{...}, ...]}
    if isinstance(result, dict):
        if "result" in result:
            return extract_rows(result["result"])
        # Maybe it's a single row
        return [result]

    return []


def is_negated(text, keyword):
    """Check if a keyword is negated in the surrounding text."""
    # Find the keyword position
    idx = text.find(keyword)
    if idx == -1:
        return False
    # Look at the 200 characters before the keyword for negation
    prefix = text[max(0, idx - 200):idx]
    negation_patterns = ["not ", "no ", "cannot ", "can't ", "doesn't ", "does not ", "unable to ", "denies ", "without ", "avoids ", "unable ", "cannot "]
    for neg in negation_patterns:
        if neg in prefix:
            return True
    return False


def is_negated_all_occurrences(text, keyword):
    """Check if ALL occurrences of keyword in text are negated.
    Returns True only if the keyword exists and every instance is negated."""
    idx = 0
    has_any = False
    while True:
        pos = text.find(keyword, idx)
        if pos == -1:
            break
        has_any = True
        prefix = text[max(0, pos - 200):pos]
        negation_patterns = ["not ", "no ", "cannot ", "can't ", "doesn't ", "does not ", "unable to ", "denies ", "without ", "avoids ", "unable ", "cannot "]
        is_neg = any(neg in prefix for neg in negation_patterns)
        if not is_neg:
            return False  # Found a non-negated occurrence
        idx = pos + 1
    return has_any  # True if all occurrences are negated; False if keyword not found


def assess_functional_status(combined_text):
    """
    Assess functional status in METs from clinical text.

    Hierarchy:
    1. DASI score (validated measure) - <34 = <4 METs
    2. Explicit poor functional capacity statement = <4 METs
    3. Unable to climb stairs = <4 METs
    4. Can do vigorous activities without limitation = >4 METs
    5. Limited exercise tolerance or cannot do vigorous activities = <4 METs
    6. Can climb stairs without limitation = 4 METs
    7. Light activities only = <4 METs
    8. Default = <4 METs (conservative for geriatric patients)
    """
    text = combined_text.lower()

    # Check for DASI score first (validated measure takes precedence)
    dasi_match = re.search(r'dasi[^0-9]*(\d+(?:\.\d+)?)', text)
    if dasi_match:
        dasi_score = float(dasi_match.group(1))
        return 3 if dasi_score < 34 else 4

    # Check for explicit poor functional capacity statement
    if any(phrase in text for phrase in ["poor functional capacity", "poor functional status",
                                          "functional capacity is poor", "functional status is poor"]):
        return 3

    # Check for unable to climb stairs (regardless of other phrasing about stairs)
    if re.search(r'unable to climb.*stair', text):
        return 3
    if re.search(r'cannot climb.*stair', text):
        return 3
    if re.search(r"can't climb.*stair", text):
        return 3

    # Check for vigorous activities (run, jog, strenuous) - but only if NOT negated
    vigorous_keywords = ["run", "jog", "strenuous", "vigorous"]
    can_do_vigorous = False
    for kw in vigorous_keywords:
        if kw in text and not is_negated(text, kw):
            can_do_vigorous = True
            break

    if can_do_vigorous:
        return 7

    # Check for limited exercise tolerance
    if "limited" in text and "exercise" in text:
        return 3

    # Check if patient explicitly cannot do vigorous activities
    cannot_vigorous = False
    for kw in vigorous_keywords:
        if kw in text and is_negated(text, kw):
            cannot_vigorous = True
            break

    # For stair climbing: use is_negated_all_occurrences to ensure ALL
    # mentions of climbing stairs are negated before concluding patient can climb
    can_climb_stairs = "climb" in text and "stair" in text and not is_negated_all_occurrences(text, "climb")

    if cannot_vigorous and can_climb_stairs:
        return 3

    # Can climb stairs without any noted limitation -> 4 METs
    if can_climb_stairs and not cannot_vigorous:
        return 4

    # Light/moderate activities only -> <4 METs
    if any(kw in text for kw in ["light", "housework", "yardwork"]):
        return 3

    # Default to poor functional capacity (conservative for geriatric population)
    return 3


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch anesthesia record for ASA class and surgery info
        anesthesia_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT asa_class_code, propose_surgery_name, preoperative_diagnosis
                FROM anethesia_record
                WHERE patient_id = '{patient_id}'
                ORDER BY create_time DESC
                LIMIT 1;
                """
            }
        )

        # Fetch diagnostic records for comorbidities
        diagnosis_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_code
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}';
                """
            }
        )

        # Fetch laboratory results for creatinine
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND test_item_name ILIKE '%creatinine%'
                ORDER BY report_time DESC
                LIMIT 1;
                """
            }
        )

        # Fetch admission record for past medical history and functional status
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT past_medical_history, present_illness, document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                ORDER BY record_time DESC
                LIMIT 1;
                """
            }
        )

        return {
            "anesthesia": anesthesia_result,
            "diagnosis": diagnosis_result,
            "lab": lab_result,
            "admission": admission_result
        }
    finally:
        await manager.cleanup()


def parse_data(raw_data: dict) -> dict:
    """Parse raw database results into structured variables for GSCRI calculation."""
    parsed = {
        "has_stroke": False,
        "asa_class": None,
        "surgery_type": None,
        "diabetes": False,
        "creatinine_mg_dL": None,
        "heart_failure": False,
        "functional_status_mets": None
    }

    # Parse anesthesia data
    anesthesia_rows = extract_rows(raw_data.get("anesthesia"))
    if anesthesia_rows and len(anesthesia_rows) > 0:
        row = anesthesia_rows[0]
        asa_raw = (row.get("asa_class_code") or "").strip()
        # Normalize: strip 'ASA ' prefix and convert to roman numeral only
        asa_clean = re.sub(r'^ASA\s+', '', asa_raw, flags=re.IGNORECASE).strip()
        # Also handle numeric format (e.g., '3' -> 'III')
        asa_map = {'1': 'I', '2': 'II', '3': 'III', '4': 'IV', '5': 'V'}
        if asa_clean in asa_map:
            asa_clean = asa_map[asa_clean]
        parsed["asa_class"] = asa_clean
        surgery_name = (row.get("propose_surgery_name") or "").lower()
        if any(kw in surgery_name for kw in ["colectomy", "colon", "abdominal", "laparotomy",
                                               "hepatectomy", "gastrectomy", "esophagectomy",
                                               "pancreatectomy", "nephrectomy", "cystectomy",
                                               "hysterectomy", "bowel", "intestinal",
                                               "thoracotomy", "lobectomy", "pneumonectomy",
                                               "aortic", "vascular", "bypass"]):
            parsed["surgery_type"] = "major_intraabdominal"

    # Parse diagnosis data
    diagnosis_rows = extract_rows(raw_data.get("diagnosis"))
    for row in diagnosis_rows:
        diag_name = (row.get("diagnosis_name") or "").lower()
        diag_code = (row.get("diagnosis_code") or "")
        # Check for stroke/TIA
        if any(kw in diag_name for kw in ["stroke", "cerebrovascular", "tia", "transient ischemic"]):
            parsed["has_stroke"] = True
        # Check for diabetes
        if any(kw in diag_name for kw in ["diabetes", "diabetic"]) or (diag_code and diag_code.startswith("E1")):
            parsed["diabetes"] = True
        # Check for heart failure
        if any(kw in diag_name for kw in ["heart failure", "cardiac failure", "chf", "congestive"]):
            parsed["heart_failure"] = True

    # Parse lab data for creatinine
    lab_rows = extract_rows(raw_data.get("lab"))
    if lab_rows and len(lab_rows) > 0:
        try:
            creatinine_val = float(lab_rows[0].get("test_result", "0"))
            unit = (lab_rows[0].get("unit") or "").lower()
            if "umol" in unit or "\u00b5mol" in unit:
                # Convert umol/L to mg/dL
                creatinine_val = creatinine_val / 88.4
            parsed["creatinine_mg_dL"] = creatinine_val
        except (ValueError, TypeError):
            parsed["creatinine_mg_dL"] = None

    # Parse admission record for functional status and medical history
    admission_rows = extract_rows(raw_data.get("admission"))
    if admission_rows and len(admission_rows) > 0:
        row = admission_rows[0]
        doc_content = (row.get("document_content") or "").lower()
        past_history = (row.get("past_medical_history") or "").lower()
        present_illness = (row.get("present_illness") or "").lower()
        combined_text = doc_content + " " + past_history + " " + present_illness

        # Determine functional status using dedicated function
        parsed["functional_status_mets"] = assess_functional_status(combined_text)

        # Double-check stroke from medical history
        if any(kw in combined_text for kw in ["stroke", "tia", "cerebrovascular"]):
            if "no " in combined_text and "stroke" in combined_text:
                parsed["has_stroke"] = False
            elif "history of" in combined_text and "stroke" in combined_text:
                parsed["has_stroke"] = True

        # Double-check heart failure from medical history
        if any(kw in combined_text for kw in ["heart failure", "chf", "congestive"]):
            if "no " in combined_text and ("heart failure" in combined_text or "chf" in combined_text):
                parsed["heart_failure"] = False
            elif "history of" in combined_text and ("heart failure" in combined_text or "chf" in combined_text):
                parsed["heart_failure"] = True

    return parsed


def calculate_gscri(parsed: dict) -> dict:
    """
    Calculate the Geriatric-Sensitive Perioperative Cardiac Risk Index.

    Point assignments:
    - History of Stroke/TIA: 1 point
    - ASA Class III: 1 point; ASA IV-V: 2 points
    - Major intra-abdominal/intrathoracic/suprainguinal vascular surgery: 1 point
    - Functional status <4 METs: 1 point
    - Creatinine >1.3 mg/dL: 1 point
    - History of heart failure: 1 point
    - Diabetes: 1 point

    Risk estimates from validation study:
    0 pts = 0.5%, 1 pt = 1.0%, 2 pts = 2.0%, 3 pts = 4.0%,
    4 pts = 8.0%, 5 pts = 15.0%, 6 pts = 25.0%, 7 pts = 40.0%
    """
    points = 0
    details = []

    # History of Stroke
    if parsed["has_stroke"]:
        points += 1
        details.append("History of Stroke/TIA: +1")
    else:
        details.append("History of Stroke/TIA: 0 (absent)")

    # ASA Class
    asa = parsed.get("asa_class")
    if asa in ["IV", "V"]:
        points += 2
        details.append(f"ASA Class {asa}: +2")
    elif asa == "III":
        points += 1
        details.append("ASA Class III: +1")
    else:
        details.append(f"ASA Class {asa}: +0")

    # Surgery Type
    if parsed.get("surgery_type") == "major_intraabdominal":
        points += 1
        details.append("Major intra-abdominal surgery: +1")
    else:
        details.append(f"Surgery type ({parsed.get('surgery_type', 'unknown')}): +0")

    # Functional Status
    mets = parsed.get("functional_status_mets")
    if mets is not None and mets < 4:
        points += 1
        details.append(f"Functional status <4 METs ({mets} METs): +1")
    elif mets is not None and mets >= 4:
        details.append(f"Functional status >=4 METs ({mets} METs): +0")
    else:
        details.append("Functional status: unknown (assume <4 METs): +1")
        points += 1

    # Creatinine
    cr = parsed.get("creatinine_mg_dL")
    if cr is not None and cr > 1.3:
        points += 1
        details.append(f"Creatinine {cr:.1f} mg/dL (>1.3): +1")
    elif cr is not None:
        details.append(f"Creatinine {cr:.1f} mg/dL (<=1.3): +0")
    else:
        details.append("Creatinine: unknown: +0")

    # Heart Failure
    if parsed["heart_failure"]:
        points += 1
        details.append("History of Heart Failure: +1")
    else:
        details.append("History of Heart Failure: 0 (absent)")

    # Diabetes
    if parsed["diabetes"]:
        points += 1
        details.append("Diabetes: +1")
    else:
        details.append("Diabetes: 0 (absent)")

    # Risk lookup
    point_to_risk = {
        0: "0.5%",
        1: "1.0%",
        2: "2.0%",
        3: "4.0%",
        4: "8.0%",
        5: "15.0%",
        6: "25.0%",
        7: "40.0%"
    }
    risk = point_to_risk.get(points, "40.0%")

    return {
        "gscri_points": points,
        "gscri_risk_estimate": risk,
        "point_details": details
    }


async def main_async(patient_id: str):
    """Main async function to run the GSCRI calculation pipeline."""
    print("=" * 60)
    print("Geriatric-Sensitive Perioperative Cardiac Risk Index (GSCRI)")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Step 1: Fetch patient data from EHR
    print("\n[Step 1] Fetching patient data from EHR...")
    raw_data = await fetch_patient_data(patient_id)

    # Step 2: Parse data into structured variables
    print("[Step 2] Parsing clinical variables...")
    parsed = parse_data(raw_data)
    print(f"  - History of Stroke/TIA: {parsed['has_stroke']}")
    print(f"  - ASA Class: {parsed['asa_class']}")
    print(f"  - Surgery Type: {parsed['surgery_type']}")
    print(f"  - Diabetes: {parsed['diabetes']}")
    print(f"  - Creatinine: {parsed['creatinine_mg_dL']} mg/dL")
    print(f"  - Heart Failure: {parsed['heart_failure']}")
    print(f"  - Functional Status: {parsed['functional_status_mets']} METs")

    # Step 3: Calculate GSCRI
    print("\n[Step 3] Calculating GSCRI...")
    result = calculate_gscri(parsed)

    print("\nPoint Assignment Details:")
    for detail in result["point_details"]:
        print(f"  - {detail}")

    print(f"\n{'=' * 60}")
    print(f"GSCRI Total Points: {result['gscri_points']}")
    print(f"Estimated Risk of Perioperative MI or Cardiac Arrest: {result['gscri_risk_estimate']}")
    print(f"{'=' * 60}")

    # Interpretation
    pts = result['gscri_points']
    if pts <= 1:
        risk_category = "Low Risk (<=1%)"
        recommendation = "Standard perioperative management; routine monitoring sufficient."
    elif pts <= 3:
        risk_category = "Intermediate Risk (2-4%)"
        recommendation = "Consider enhanced surveillance; biomarker monitoring (e.g., postoperative troponin) may be warranted."
    else:
        risk_category = "High Risk (>=8%)"
        recommendation = "Heightened vigilance required; consider preoperative cardiology consultation, postoperative troponin surveillance, and higher level of postoperative monitoring."

    print(f"\nRisk Category: {risk_category}")
    print(f"Recommendation: {recommendation}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Geriatric-Sensitive Perioperative Cardiac Risk Index (GSCRI) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))
