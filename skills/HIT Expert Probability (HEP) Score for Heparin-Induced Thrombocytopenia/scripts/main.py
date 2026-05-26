#!/usr/bin/env python3
"""
HIT Expert Probability (HEP) Score Calculator

Calculates the HEP Score for Heparin-Induced Thrombocytopenia based on
clinical and laboratory data retrieved from the EHR database.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP and parse the result."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    parsed = json.loads(result)
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                return json.loads(inner)
            if isinstance(inner, list):
                return inner
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            return json.loads(inner)
        if isinstance(inner, list):
            return inner
    return parsed if isinstance(parsed, list) else []


def parse_datetime(val):
    """Parse a datetime value from string or return as-is."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00").replace("+00:00", ""))
        except (ValueError, TypeError):
            return None
    return None


def extract_baseline_platelet_from_text(text: str) -> float:
    """Extract baseline platelet count from clinical text.
    
    Looks for patterns like:
    - 'platelets 95 x10^9/L (down from 245 x10^9/L on admission)'
    - 'platelets 95 (down from 245)'
    - 'PLT 95 (baseline 245)'
    """
    if not text:
        return None
    text_lower = text.lower()
    # Pattern: 'down from X' after platelet mention
    m = re.search(r'(?:platelets?|plt)[^)]*?\(down\s+from\s+(\d+(?:\.\d+)?)', text_lower)
    if m:
        return float(m.group(1))
    # Pattern: '(from X)' near platelet
    m = re.search(r'(?:platelets?|plt)[^)]*?\(from\s+(\d+(?:\.\d+)?)', text_lower)
    if m:
        return float(m.group(1))
    # Pattern: 'baseline X' near platelet
    m = re.search(r'(?:platelets?|plt)[^)]*?baseline\s+(\d+(?:\.\d+)?)', text_lower)
    if m:
        return float(m.group(1))
    return None


def extract_percent_fall_from_text(text: str) -> float:
    """Extract documented percentage platelet fall from clinical text.

    Looks for patterns like:
    - '>50% fall in platelet count'
    - 'platelet count fell by 74%'
    - '>50% fall'
    """
    if not text:
        return None
    text_lower = text.lower()
    # Pattern: '>X% fall' or '≥X% fall' near platelet
    m = re.search(r'([>≥])\s*(\d+(?:\.\d+)?)\s*%\s*fall', text_lower)
    if m:
        val = float(m.group(2))
        # If preceded by > or ≥, the actual fall is greater than the stated number
        if m.group(1) in ('>', '≥'):
            val += 0.1
        return val
    # Pattern: 'X% fall in platelet'
    m = re.search(r'(\d+(?:\.\d+)?)\s*%\s*fall\s+in\s+platelet', text_lower)
    if m:
        return float(m.group(1))
    # Pattern: 'fell by X%' near platelet
    m = re.search(r'platelet[^.]*fell[^.]*?(\d+(?:\.\d+)?)\s*%', text_lower)
    if m:
        return float(m.group(1))
    # Pattern: 'platelet count fell X%'
    m = re.search(r'platelet\s+count\s+fell\s+(\d+(?:\.\d+)?)\s*%', text_lower)
    if m:
        return float(m.group(1))
    return None


def has_negation(text: str, term: str, window: int = 30) -> bool:
    """Check if a term is preceded by a negation word within a window.

    Looks for negation words like 'no', 'not', 'without', 'denies', 'absent'
    within `window` characters before the term.
    """
    if not text or not term:
        return False
    text_lower = text.lower()
    term_lower = term.lower()
    idx = text_lower.find(term_lower)
    if idx == -1:
        return False
    # Check the text before the term for negation words
    prefix = text_lower[:idx].rstrip()
    negation_words = ['no', 'not', 'without', 'denies', 'denied', 'absent', 'negative for']
    for neg in negation_words:
        if prefix.endswith(neg) or re.search(r'\b' + re.escape(neg) + r'\s*$', prefix):
            return True
    # Also check if 'no' appears right before in the broader window
    snippet = text_lower[max(0, idx - window):idx]
    for neg in negation_words:
        if re.search(r'\b' + re.escape(neg) + r'\b', snippet):
            return True
    return False


def extract_heparin_days_from_text(text: str) -> int:
    """Extract number of days of heparin exposure from clinical text.
    
    Looks for patterns like:
    - 'for 6 days prior to platelet fall'
    - 'on enoxaparin for 6 days'
    - 'hospital day 6'
    """
    if not text:
        return None
    text_lower = text.lower()
    # Pattern: 'for X days prior to platelet fall'
    m = re.search(r'(?:enoxaparin|heparin|lmwh)[^.]*(\d+)\s+days?\s+prior\s+to\s+platelet', text_lower)
    if m:
        return int(m.group(1))
    # Pattern: 'for X days' near heparin/enoxaparin
    m = re.search(r'(?:enoxaparin|heparin|lmwh)[^.]*(\d+)\s+days?', text_lower)
    if m:
        return int(m.group(1))
    # Pattern: 'hospital day X' with heparin context
    m = re.search(r'(?:receiving|on)\s+(?:enoxaparin|heparin|lmwh)[^.]*(\d+)\s+days?', text_lower)
    if m:
        return int(m.group(1))
    return None


def calculate_hep_score(
    onset_type: str,
    percent_fall: float,
    nadir_platelet: float,
    skin_necrosis: bool = False,
    acute_reaction: bool = False,
    bleeding_or_bruising: bool = False,
    chronic_thrombocytopenia: bool = False,
    new_thrombocytopenic_drug: bool = False,
    severe_infection: bool = False,
    severe_dic: bool = False,
    indwelling_device: bool = False,
    cardiopulmonary_bypass: bool = False,
    no_other_cause: bool = False
) -> dict:
    """
    Calculate the HEP Score based on clinical parameters.

    Returns a dictionary with the total score and individual component scores.
    """
    components = {}

    # 1. Type of HIT onset
    if onset_type == "Typical":
        components["onset_type"] = 2
    elif onset_type == "Rapid":
        components["onset_type"] = 3
    else:
        components["onset_type"] = 0

    # 2. Magnitude of platelet count fall
    if percent_fall > 50:
        components["magnitude_fall"] = 3
    elif 30 <= percent_fall <= 50:
        components["magnitude_fall"] = 1
    else:
        components["magnitude_fall"] = -1

    # 3. Nadir platelet count
    if nadir_platelet > 20:
        components["nadir_platelet"] = 2
    else:
        components["nadir_platelet"] = -2

    # 4. Skin necrosis
    components["skin_necrosis"] = 3 if skin_necrosis else 0

    # 5. Acute systemic reaction
    components["acute_reaction"] = 2 if acute_reaction else 0

    # 6. Bleeding, petechiae, or extensive bruising
    components["bleeding_bruising"] = -1 if bleeding_or_bruising else 0

    # 7. Chronic thrombocytopenic disorder
    components["chronic_thrombocytopenia"] = -1 if chronic_thrombocytopenia else 0

    # 8. New non-heparin medication causing thrombocytopenia
    components["new_thrombocytopenic_drug"] = -1 if new_thrombocytopenic_drug else 0

    # 9. Severe infection
    components["severe_infection"] = -2 if severe_infection else 0

    # 10. Severe DIC (fibrinogen <100 AND D-dimer >5)
    components["severe_dic"] = -2 if severe_dic else 0

    # 11. Indwelling intra-arterial device
    components["indwelling_device"] = -2 if indwelling_device else 0

    # 12. Cardiopulmonary bypass within 96 hours
    components["cardiopulmonary_bypass"] = -1 if cardiopulmonary_bypass else 0

    # 13. No other apparent cause
    components["no_other_cause"] = 3 if no_other_cause else 0

    total_score = sum(components.values())

    # Determine probability category
    if total_score >= 3:
        probability = "High"
    elif total_score >= 1:
        probability = "Intermediate"
    else:
        probability = "Low"

    return {
        "total_score": total_score,
        "probability": probability,
        "components": components
    }


async def calculate_hep(patient_id: str) -> dict:
    """Calculate the HEP Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Query platelet counts
        plt_query = f"""
        SELECT test_item_name, test_result, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%PLT%')
        ORDER BY report_time ASC
        """
        plt_results = await execute_sql(manager, plt_query)

        if not plt_results:
            return {"error": "No platelet count data found"}

        platelet_values = []
        for r in plt_results:
            try:
                val = float(r["test_result"])
                t = parse_datetime(r["report_time"])
                platelet_values.append({"value": val, "time": t})
            except (ValueError, TypeError):
                continue

        if not platelet_values:
            return {"error": "Could not parse platelet values"}

        nadir_platelet = min(p["value"] for p in platelet_values)  # Lowest = nadir

        # Find the nadir platelet date
        nadir_entry = min(platelet_values, key=lambda x: x["value"])

        # 6. Query admission record early to extract baseline platelet if needed
        admit_query_early = f"""
        SELECT document_content, past_medical_history, physical_examination
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        LIMIT 1
        """
        admit_results_early = await execute_sql(manager, admit_query_early)
        admit_data_early = admit_results_early[0] if admit_results_early else {}
        admit_text_early = " ".join([
            str(admit_data_early.get("document_content", "")),
            str(admit_data_early.get("past_medical_history", "")),
            str(admit_data_early.get("physical_examination", ""))
        ]).lower()

        # Try to determine baseline platelet:
        # 1. From admission record text (e.g., 'down from 245')
        # 2. From earliest lab value (if multiple exist)
        baseline_from_text = extract_baseline_platelet_from_text(admit_text_early)
        if baseline_from_text is not None:
            baseline_platelet = baseline_from_text
        elif len(platelet_values) > 1:
            baseline_platelet = platelet_values[0]["value"]  # Earliest = baseline
        else:
            baseline_platelet = platelet_values[0]["value"]  # Only value available

        # Calculate percent fall
        if baseline_platelet > 0 and baseline_platelet != nadir_platelet:
            percent_fall = ((baseline_platelet - nadir_platelet) / baseline_platelet) * 100
        else:
            # If baseline equals nadir (only one lab value), try to extract from text
            percent_from_text = extract_percent_fall_from_text(admit_text_early)
            if percent_from_text is not None:
                percent_fall = percent_from_text
            else:
                percent_fall = 0

        # 2. Query heparin exposure
        heparin_query = f"""
        SELECT order_name, order_begin_time, order_end_time, order_state_name,
               frequency, once_dose, usage
        FROM order_inpatient
        WHERE patient_id = '{patient_id}'
          AND (order_name ILIKE '%heparin%' OR order_name ILIKE '%enoxaparin%'
               OR order_name ILIKE '%LMWH%')
        ORDER BY order_begin_time ASC
        """
        heparin_results = await execute_sql(manager, heparin_query)

        first_heparin_date = None
        heparin_orders = []
        if heparin_results:
            for h in heparin_results:
                begin = parse_datetime(h.get("order_begin_time"))
                heparin_orders.append({
                    "name": h.get("order_name", ""),
                    "begin": begin,
                    "end": parse_datetime(h.get("order_end_time")),
                    "frequency": h.get("frequency", ""),
                    "once_dose": h.get("once_dose"),
                    "usage": h.get("usage", "")
                })
            first_heparin_date = heparin_orders[0]["begin"]

        # 3. Determine onset type (timing of platelet fall relative to heparin start)
        onset_type = "Unknown"
        days_on_heparin = None
        if first_heparin_date and nadir_entry.get("time"):
            days_diff = (nadir_entry["time"].date() - first_heparin_date.date()).days
            days_on_heparin = days_diff
            if days_diff <= 1:
                onset_type = "Rapid"
            elif 5 <= days_diff <= 10:
                onset_type = "Typical"
            else:
                onset_type = "Other"
        elif first_heparin_date is None or nadir_entry.get("time") is None:
            # Try to extract heparin days from admission record text
            days_from_text = extract_heparin_days_from_text(admit_text_early)
            if days_from_text is not None:
                days_on_heparin = days_from_text
                if days_from_text <= 1:
                    onset_type = "Rapid"
                elif 5 <= days_from_text <= 10:
                    onset_type = "Typical"
                else:
                    onset_type = "Other"
            else:
                # Try to extract timing from patterns like '5 to 6 days', '5-6 days'
                m = re.search(r'(\d+)\s*(?:to|-)\s*(\d+)\s+days?\s+(?:into|on|of)\s+(?:his|her|the)?\s*heparin', admit_text_early)
                if m:
                    avg_days = (int(m.group(1)) + int(m.group(2))) / 2
                    days_on_heparin = avg_days
                    if avg_days <= 1:
                        onset_type = "Rapid"
                    elif 5 <= avg_days <= 10:
                        onset_type = "Typical"
                    else:
                        onset_type = "Other"
                else:
                    # Try pattern: 'currently on hospital day X'
                    m = re.search(r'currently\s+on\s+hospital\s+day\s+(\d+)', admit_text_early)
                    if not m:
                        # Try pattern: 'hospital day X' but NOT in context of heparin initiation
                        # Exclude 'on hospital day X, heparin was initiated/started'
                        m = re.search(r'hospital\s+day\s+(\d+)', admit_text_early)
                        if m:
                            # Check if this is in context of heparin initiation
                            match_start = m.start()
                            context_after = admit_text_early[match_start:match_start+100]
                            if any(init_word in context_after for init_word in ['initiated', 'started', 'begun', 'commenced']):
                                m = None  # This is the start day, not current day
                    if m:
                        hd = int(m.group(1))
                        days_on_heparin = hd
                        if hd <= 1:
                            onset_type = "Rapid"
                        elif 5 <= hd <= 10:
                            onset_type = "Typical"
                        else:
                            onset_type = "Other"

        # 4. Query fibrinogen and D-dimer for DIC assessment
        dic_lab_query = f"""
        SELECT test_item_name, test_result, unit
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (test_item_name ILIKE '%fibrinogen%' OR test_item_name ILIKE '%D-Dimer%'
               OR test_item_name ILIKE '%d-dimer%')
        ORDER BY report_time DESC
        """
        dic_lab_results = await execute_sql(manager, dic_lab_query)

        fibrinogen_raw = None
        fibrinogen_unit = None
        fibrinogen_mg_dL = None
        d_dimer_raw = None
        d_dimer_unit = None
        d_dimer_ug_mL = None
        for lr in dic_lab_results:
            name = lr.get("test_item_name", "").lower()
            try:
                val = float(lr["test_result"])
                if "fibrinogen" in name and fibrinogen_raw is None:
                    fibrinogen_raw = val
                    fibrinogen_unit = (lr.get("unit") or "").lower()
                elif ("d-dimer" in name or "dimer" in name) and d_dimer_raw is None:
                    d_dimer_raw = val
                    d_dimer_unit = (lr.get("unit") or "").lower()
            except (ValueError, TypeError):
                continue

        # Convert fibrinogen to mg/dL for DIC assessment
        if fibrinogen_raw is not None:
            if "g/l" in (fibrinogen_unit or ""):
                fibrinogen_mg_dL = fibrinogen_raw * 100  # g/L to mg/dL
            elif "mg/dl" in (fibrinogen_unit or ""):
                fibrinogen_mg_dL = fibrinogen_raw  # already in mg/dL
            else:
                # If unit is ambiguous, assume g/L for values < 10, mg/dL for >= 10
                fibrinogen_mg_dL = fibrinogen_raw * 100 if fibrinogen_raw < 10 else fibrinogen_raw

        # Convert D-dimer to µg/mL for DIC assessment
        # Severe DIC threshold: D-dimer >5 µg/mL
        if d_dimer_raw is not None:
            if "µg/l" in (d_dimer_unit or "") or "ug/l" in (d_dimer_unit or "") or "μg/l" in (d_dimer_unit or ""):
                d_dimer_ug_mL = d_dimer_raw / 1000  # µg/L to µg/mL
            elif "µg/ml" in (d_dimer_unit or "") or "ug/ml" in (d_dimer_unit or "") or "μg/ml" in (d_dimer_unit or ""):
                d_dimer_ug_mL = d_dimer_raw  # already in µg/mL
            elif "ng/ml" in (d_dimer_unit or "") or "ng/ml" in (d_dimer_unit or ""):
                d_dimer_ug_mL = d_dimer_raw / 1000  # ng/mL to µg/mL
            else:
                # If unit is ambiguous, assume µg/L (FEU) for values > 50, µg/mL otherwise
                d_dimer_ug_mL = d_dimer_raw / 1000 if d_dimer_raw > 50 else d_dimer_raw

        # Severe DIC: fibrinogen <100 mg/dL AND D-dimer >5 µg/mL FEU
        severe_dic = (fibrinogen_mg_dL is not None and fibrinogen_mg_dL < 100) and \
                     (d_dimer_ug_mL is not None and d_dimer_ug_mL > 5)

        # 5. Query diagnostic records
        diag_query = f"""
        SELECT diagnosis_name, diagnosis_code, diagnosis_time
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        ORDER BY diagnosis_time ASC
        """
        diag_results = await execute_sql(manager, diag_query)

        has_sepsis = False
        has_severe_infection = False
        has_dic_diagnosis = False
        has_dvt = False
        has_hit_suspected = False

        for d in diag_results:
            name = d.get("diagnosis_name", "")
            if name is None:
                name = ""
            name = name.lower()
            code = d.get("diagnosis_code", "")
            if code is None:
                code = ""
            if "sepsis" in name or code.startswith("A41"):
                has_sepsis = True
                has_severe_infection = True
            if "pneumonia" in name or code.startswith("J18") or code.startswith("J12") or code.startswith("J13") or code.startswith("J14") or code.startswith("J15") or code.startswith("J16") or code.startswith("J17"):
                has_severe_infection = True
            if "disseminated intravascular" in name or code == "D65":
                has_dic_diagnosis = True
            if "thrombosis" in name or "dvt" in name or "deep vein" in name or code.startswith("I82"):
                has_dvt = True
            if "heparin-induced" in name:
                has_hit_suspected = True

        # 6. Use already-queried admission record data
        admit_content = admit_text_early

        # 7. Assess clinical features from documentation
        skin_necrosis = ("skin necrosis" in admit_content or "necrosis at" in admit_content) and not has_negation(admit_content, "skin necrosis") and not has_negation(admit_content, "necrosis at")
        acute_reaction = False  # Not typically documented in structured data
        bleeding_terms = ["bleeding", "petechiae", "bruising", "ecchymosis", "ecchymoses", "oozing"]
        bleeding_or_bruising = False
        for term in bleeding_terms:
            if term in admit_content and not has_negation(admit_content, term):
                bleeding_or_bruising = True
                break
        chronic_thrombocytopenia = ("chronic thrombocytopenia" in admit_content or
                                   "thrombocytopenic disorder" in admit_content) and \
                                   not has_negation(admit_content, "chronic thrombocytopenia") and \
                                   not has_negation(admit_content, "thrombocytopenic disorder")
        # Check for medications known to cause thrombocytopenia
        thrombocytopenic_drugs = [
            "cisplatin", "pemetrexed", "carboplatin", "oxaliplatin", "gemcitabine",
            "valproic", "valproate", "linezolid", "vancomycin", "rifampin",
            "quinine", "quinidine", "abciximab", "eptifibatide", "tirofiban",
            "heparin",  # Not counted as alternative cause (that's what we're testing for)
        ]
        # Query medications
        med_query = f"""
        SELECT order_name, usage
        FROM order_inpatient
        WHERE patient_id = '{patient_id}'
        """
        med_results = await execute_sql(manager, med_query)
        med_text = " ".join([
            str(m.get("order_name", "")) + " " + str(m.get("usage", ""))
            for m in (med_results or [])
        ]).lower()
        # Also check admission text for medication mentions
        combined_med_text = med_text + " " + admit_content
        new_thrombocytopenic_drug = any(drug in combined_med_text for drug in thrombocytopenic_drugs if drug != "heparin")
        indwelling_device = any(term in admit_content for term in
                               ["iabp", "vad", "ecmo", "intra-aortic", "ventricular assist"])
        cardiopulmonary_bypass = "cardiopulmonary bypass" in admit_content or "cpb" in admit_content

        # Determine "no other apparent cause"
        # This criterion asks whether there are NO other plausible explanations for
        # the thrombocytopenia besides HIT. If competing causes exist (severe infection,
        # severe DIC, chronic thrombocytopenia, new thrombocytopenic drug, indwelling
        # device, cardiopulmonary bypass), then "no other apparent cause" is No.
        other_causes_present = (has_severe_infection or severe_dic or chronic_thrombocytopenia or
                                new_thrombocytopenic_drug or indwelling_device or
                                cardiopulmonary_bypass)
        no_other_cause = not other_causes_present

        # 8. Calculate HEP Score
        result = calculate_hep_score(
            onset_type=onset_type,
            percent_fall=percent_fall,
            nadir_platelet=nadir_platelet,
            skin_necrosis=skin_necrosis,
            acute_reaction=acute_reaction,
            bleeding_or_bruising=bleeding_or_bruising,
            chronic_thrombocytopenia=chronic_thrombocytopenia,
            new_thrombocytopenic_drug=new_thrombocytopenic_drug,
            severe_infection=has_severe_infection,
            severe_dic=severe_dic,
            indwelling_device=indwelling_device,
            cardiopulmonary_bypass=cardiopulmonary_bypass,
            no_other_cause=no_other_cause
        )

        return {
            "patient_id": patient_id,
            "platelet_data": {
                "baseline_platelet": baseline_platelet,
                "nadir_platelet": nadir_platelet,
                "percent_fall": round(percent_fall, 1)
            },
            "heparin_data": {
                "first_heparin_date": str(first_heparin_date) if first_heparin_date else None,
                "days_on_heparin": days_on_heparin,
                "onset_type": onset_type
            },
            "dic_assessment": {
                "fibrinogen_raw": fibrinogen_raw,
                "fibrinogen_unit": fibrinogen_unit,
                "fibrinogen_mg_dL": fibrinogen_mg_dL,
                "d_dimer_raw": d_dimer_raw,
                "d_dimer_unit": d_dimer_unit,
                "d_dimer_ug_mL": d_dimer_ug_mL,
                "severe_dic": severe_dic,
                "has_dic_diagnosis": has_dic_diagnosis
            },
            "clinical_features": {
                "severe_infection": has_severe_infection,
                "skin_necrosis": skin_necrosis,
                "acute_reaction": acute_reaction,
                "bleeding_or_bruising": bleeding_or_bruising,
                "chronic_thrombocytopenia": chronic_thrombocytopenia,
                "new_thrombocytopenic_drug": new_thrombocytopenic_drug,
                "indwelling_device": indwelling_device,
                "cardiopulmonary_bypass": cardiopulmonary_bypass,
                "no_other_cause": no_other_cause
            },
            "component_scores": result["components"],
            "total_score": result["total_score"],
            "probability": result["probability"]
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate the HIT Expert Probability (HEP) Score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate the HEP Score for"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_hep(args.patient_id))

    # Output results
    print("=" * 60)
    print("HIT Expert Probability (HEP) Score")
    print("=" * 60)
    print(f"Patient ID: {result.get('patient_id', 'N/A')}")
    print()

    platelet_data = result.get("platelet_data", {})
    heparin_data = result.get("heparin_data", {})
    components = result.get("component_scores", {})
    clinical = result.get("clinical_features", {})
    dic = result.get("dic_assessment", {})

    print("Thrombocytopenia Features:")
    print(f"  Onset type: {heparin_data.get('onset_type', 'Unknown')} "
          f"(score: {components.get('onset_type', 0)})")
    print(f"  Platelet fall: {platelet_data.get('percent_fall', 0)}% "
          f"(score: {components.get('magnitude_fall', 0)})")
    print(f"  Nadir platelet: {platelet_data.get('nadir_platelet', 'N/A')} x 10^9/L "
          f"(score: {components.get('nadir_platelet', 0)})")
    print(f"  Skin necrosis: {'Yes' if clinical.get('skin_necrosis') else 'No'} "
          f"(score: {components.get('skin_necrosis', 0)})")
    print(f"  Acute systemic reaction: {'Yes' if clinical.get('acute_reaction') else 'No'} "
          f"(score: {components.get('acute_reaction', 0)})")
    print(f"  Bleeding/bruising: {'Yes' if clinical.get('bleeding_or_bruising') else 'No'} "
          f"(score: {components.get('bleeding_bruising', 0)})")
    print()
    print("Other Causes of Thrombocytopenia:")
    print(f"  Chronic thrombocytopenia: {'Yes' if clinical.get('chronic_thrombocytopenia') else 'No'} "
          f"(score: {components.get('chronic_thrombocytopenia', 0)})")
    print(f"  New thrombocytopenic drug: {'Yes' if clinical.get('new_thrombocytopenic_drug') else 'No'} "
          f"(score: {components.get('new_thrombocytopenic_drug', 0)})")
    print(f"  Severe infection: {'Yes' if clinical.get('severe_infection') else 'No'} "
          f"(score: {components.get('severe_infection', 0)})")
    print(f"  Severe DIC: {'Yes' if dic.get('severe_dic') else 'No'} "
          f"(score: {components.get('severe_dic', 0)})")
    print(f"  Indwelling device: {'Yes' if clinical.get('indwelling_device') else 'No'} "
          f"(score: {components.get('indwelling_device', 0)})")
    print(f"  Cardiopulmonary bypass: {'Yes' if clinical.get('cardiopulmonary_bypass') else 'No'} "
          f"(score: {components.get('cardiopulmonary_bypass', 0)})")
    print(f"  No other apparent cause: {'Yes' if clinical.get('no_other_cause') else 'No'} "
          f"(score: {components.get('no_other_cause', 0)})")
    print()
    print("=" * 60)
    print(f"TOTAL HEP SCORE: {result.get('total_score', 'N/A')}")
    print(f"PRETEST PROBABILITY: {result.get('probability', 'N/A')}")
    print("=" * 60)
    print()

    prob = result.get("probability", "")
    if prob == "High":
        print("RECOMMENDATION: High probability of HIT. Discontinue all heparin products")
        print("immediately and initiate alternative non-heparin anticoagulation (e.g., argatroban,")
        print("bivalirudin, fondaparinux). Send HIT antibody testing (PF4/heparin ELISA)")
        print("and confirm with serotonin release assay if available.")
    elif prob == "Intermediate":
        print("RECOMMENDATION: Intermediate probability of HIT. Consider discontinuing heparin")
        print("and initiating alternative anticoagulation pending laboratory results.")
        print("Send HIT antibody testing for further evaluation.")
    else:
        print("RECOMMENDATION: Low probability of HIT. Continue heparin with monitoring.")
        print("Consider alternative explanations for thrombocytopenia.")


if __name__ == "__main__":
    main()
