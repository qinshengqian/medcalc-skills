#!/usr/bin/env python3
"""
Canadian Transient Ischemic Attack (TIA) Score Calculator

Calculates the 7-day stroke risk for patients presenting with TIA symptoms.
Used after initial ABCD2 scoring to further refine risk stratification.

Reference:
- Perry JJ, et al. Prospective validation of Canadian TIA Score and comparison
  with ABCD2 and ABCD2i for subsequent stroke risk after transient ischaemic attack.
  Lancet Neurol. 2021;20(4):285-294.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def is_negated(text, keyword, window=5):
    """
    Check if a keyword is negated in the given text.
    Looks for negation words within a window of words before the keyword.

    Args:
        text: The text to search in (lowercase)
        keyword: The keyword to check for negation (lowercase)
        window: Number of words to look back for negation words

    Returns:
        True if the keyword is negated
        False if the keyword is present and NOT negated
        None if the keyword is not found at all
    """
    negation_words = ['no', 'not', 'without', 'absent', 'denies', 'denied', 'negative', 'never', 'nor', 'none']

    if keyword not in text:
        return None  # Keyword not found

    # Find all occurrences of the keyword
    idx = 0
    while idx < len(text):
        pos = text.find(keyword, idx)
        if pos == -1:
            break

        # Get the text before the keyword
        prefix = text[:pos]
        words_before = prefix.split()

        # Check if any negation word is within the window of words before the keyword
        negated = False
        for neg_word in negation_words:
            if neg_word in words_before[-window:]:
                negated = True
                break

        if not negated:
            return False  # Found at least one non-negated occurrence

        idx = pos + len(keyword)

    return True  # All occurrences are negated


def keyword_present_not_negated(text, keywords, window=5):
    """
    Check if any of the keywords are present in the text and NOT negated.

    Args:
        text: The text to search in (lowercase)
        keywords: List of keywords to check
        window: Number of words to look back for negation words

    Returns:
        True if at least one keyword is present and not negated
    """
    for kw in keywords:
        result = is_negated(text, kw, window)
        if result is False:  # Present and NOT negated
            return True
    return False


def parse_sql_result(raw_result):
    """Parse SQL query result from MCP into a list of dicts."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, list):
        parsed = raw_result
    else:
        return []

    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and 'result' in parsed[0]:
            inner = parsed[0].get('result')
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []
            elif isinstance(inner, list):
                return inner
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required data from the EHR database for the Canadian TIA Score."""

    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    try:
        # 1. Get vital signs (diastolic BP)
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diastolic_pressure, systolic_pressure
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC NULLS LAST
                LIMIT 1
                """
            }
        )
        vs_rows = parse_sql_result(vs_result)
        if vs_rows:
            try:
                data["diastolic_bp"] = int(float(vs_rows[0]["diastolic_pressure"]))
            except (ValueError, TypeError, KeyError):
                data["diastolic_bp"] = None

        # 2. Get lab results (platelet count, glucose)
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%glucose%'
                       OR test_item_name ILIKE '%PLT%' OR test_item_name ILIKE '%GLU%')
                ORDER BY report_time DESC NULLS LAST
                """
            }
        )
        lab_rows = parse_sql_result(lab_result)
        for row in lab_rows:
            item_name = row["test_item_name"].lower()
            try:
                value = float(row["test_result"])
            except (ValueError, TypeError):
                continue
            if "platelet" in item_name or "plt" in item_name:
                data["platelet_count"] = value
            elif "glucose" in item_name:
                unit = (row.get("unit") or "").lower()
                if "mmol" in unit:
                    data["glucose_mmol_L"] = value
                elif "mg" in unit or "dl" in unit:
                    data["glucose_mmol_L"] = value / 18.0
                else:
                    if value > 50:
                        data["glucose_mmol_L"] = value / 18.0
                    else:
                        data["glucose_mmol_L"] = value

        # 3. Get diagnostic records
        dx_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                """
            }
        )
        dx_rows = parse_sql_result(dx_result)
        data["diagnoses"] = [row["diagnosis_name"].lower() for row in dx_rows]

        # 4. Get admission record for clinical history
        adm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT past_medical_history, present_illness, chief_complaints
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                LIMIT 1
                """
            }
        )
        adm_rows = parse_sql_result(adm_result)
        if adm_rows:
            data["past_medical_history"] = (adm_rows[0].get("past_medical_history") or "").lower()
            data["present_illness"] = (adm_rows[0].get("present_illness") or "").lower()
            data["chief_complaints"] = (adm_rows[0].get("chief_complaints") or "").lower()

        # 5. Get examination reports (CT, ECG)
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, medical_history
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (exam_type ILIKE '%CT%' OR exam_type ILIKE '%ECG%'
                       OR exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%ECG%'
                       OR exam_item_name ILIKE '%head%' OR exam_item_name ILIKE '%electrocardio%')
                """
            }
        )
        exam_rows = parse_sql_result(exam_result)
        data["exams"] = []
        for row in exam_rows:
            data["exams"].append({
                "type": (row.get("exam_type") or "").lower(),
                "item": (row.get("exam_item_name") or "").lower(),
                "findings": (row.get("exam_findings") or "").lower(),
                "conclusion": (row.get("exam_conclusion") or "").lower(),
                "medical_history": (row.get("medical_history") or "").lower()
            })

        # 6. Check antiplatelet therapy orders
        med_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (order_name ILIKE '%aspirin%' OR order_name ILIKE '%clopidogrel%'
                       OR order_name ILIKE '%antiplatelet%' OR order_name ILIKE '%ticagrelor%'
                       OR order_name ILIKE '%prasugrel%' OR order_name ILIKE '%dipyridamole%')
                """
            }
        )
        med_rows = parse_sql_result(med_result)
        data["on_antiplatelet"] = len(med_rows) > 0

    finally:
        await manager.cleanup()

    return data


def determine_clinical_variables(data: dict) -> dict:
    """Extract Canadian TIA Score clinical variables from EHR data."""
    variables = {}

    pmh = data.get("past_medical_history", "")
    pi = data.get("present_illness", "")
    cc = data.get("chief_complaints", "")

    # Also combine all exam medical history text
    exam_history = ""
    for exam in data.get("exams", []):
        exam_history += " " + exam.get("medical_history", "")
    exam_history = exam_history.lower()

    # First TIA
    prior_tia_keywords = ["prior tia", "previous tia", "history of tia", "recurrent tia", "prior transient ischemic"]
    first_tia_keywords = ["first occurrence", "first episode", "first tia", "first event"]
    has_prior_tia = any(kw in pmh for kw in prior_tia_keywords)
    is_first = any(kw in pi or kw in exam_history for kw in first_tia_keywords) or not has_prior_tia
    variables["first_tia"] = is_first

    # Symptom duration
    duration_text = pi + " " + cc + " " + exam_history
    duration_match = re.search(r'(\d+)\s*-?\s*minute', duration_text)
    if duration_match:
        variables["symptom_duration_minutes"] = int(duration_match.group(1))
    else:
        hour_match = re.search(r'(\d+)\s*-?\s*hour', duration_text)
        if hour_match:
            variables["symptom_duration_minutes"] = int(hour_match.group(1)) * 60
        else:
            # Check for "~25 min" pattern
            tilde_match = re.search(r'~?(\d+)\s*min', duration_text)
            if tilde_match:
                variables["symptom_duration_minutes"] = int(tilde_match.group(1))
            else:
                variables["symptom_duration_minutes"] = 0

    # Carotid stenosis (negation-aware)
    combined_history = pmh + " " + pi + " " + cc
    variables["carotid_stenosis"] = keyword_present_not_negated(
        combined_history, ["carotid stenosis", "carotid artery stenosis"])

    # Antiplatelet therapy
    variables["antiplatelet_therapy"] = data.get("on_antiplatelet", False) or keyword_present_not_negated(
        combined_history, ["antiplatelet", "aspirin", "clopidogrel"])

    # Gait disturbance
    variables["gait_disturbance"] = keyword_present_not_negated(
        combined_history, ["gait disturbance", "gait difficulty", "unsteady gait", "ataxia"])

    # Unilateral weakness
    variables["unilateral_weakness"] = keyword_present_not_negated(
        combined_history + " " + exam_history,
        ["unilateral weakness", "left arm weakness", "right arm weakness",
         "left arm/face weakness", "right arm/face weakness",
         "hemiparesis", "hemiplegia", "left weakness", "right weakness"])

    # Vertigo
    variables["vertigo"] = keyword_present_not_negated(
        combined_history, ["vertigo"])

    # Diastolic BP
    variables["diastolic_bp"] = data.get("diastolic_bp")

    # Dysarthria or aphasia
    variables["dysarthria_aphasia"] = keyword_present_not_negated(
        combined_history + " " + exam_history,
        ["dysarthria", "aphasia", "slurred speech", "speech difficulty"])

    # Atrial fibrillation on ECG (negation-aware)
    variables["atrial_fibrillation_ecg"] = False
    for exam in data.get("exams", []):
        if "ecg" in exam.get("type", "") or "ecg" in exam.get("item", "") or "electrocardio" in exam.get("item", ""):
            combined = exam.get("findings", "") + " " + exam.get("conclusion", "")
            if keyword_present_not_negated(combined, ["atrial fibrillation", "afib"]):
                variables["atrial_fibrillation_ecg"] = True
            elif "normal sinus rhythm" in combined:
                variables["atrial_fibrillation_ecg"] = False

    # CT infarction (negation-aware, large window for clinical lists)
    variables["ct_infarction"] = False
    for exam in data.get("exams", []):
        if "ct" in exam.get("type", "") or "ct" in exam.get("item", "") or "head" in exam.get("item", ""):
            combined = exam.get("findings", "") + " " + exam.get("conclusion", "")
            if keyword_present_not_negated(combined, ["infarct", "infarction"], window=15):
                variables["ct_infarction"] = True

    # Platelet count
    variables["platelet_count"] = data.get("platelet_count")

    # Glucose in mmol/L
    variables["glucose_mmol_L"] = data.get("glucose_mmol_L")

    return variables


def calculate_canadian_tia_score(v: dict) -> dict:
    """Calculate the Canadian TIA Score based on clinical variables."""
    score = 0
    details = []

    # Clinical findings
    # First TIA: +2
    if v.get("first_tia", False):
        score += 2
        details.append("First TIA in lifetime: +2")
    else:
        details.append("First TIA in lifetime: No (0)")

    # Symptoms >=10 mins: +2
    duration = v.get("symptom_duration_minutes", 0)
    if duration >= 10:
        score += 2
        details.append(f"Symptoms >=10 minutes ({duration} min): +2")
    else:
        details.append(f"Symptoms <10 minutes ({duration} min): 0")

    # Carotid stenosis: +2
    if v.get("carotid_stenosis", False):
        score += 2
        details.append("History of carotid stenosis: +2")
    else:
        details.append("History of carotid stenosis: No (0)")

    # Already on antiplatelet therapy: +3
    if v.get("antiplatelet_therapy", False):
        score += 3
        details.append("Already on antiplatelet therapy: +3")
    else:
        details.append("Already on antiplatelet therapy: No (0)")

    # Gait disturbance: +1
    if v.get("gait_disturbance", False):
        score += 1
        details.append("History of gait disturbance: +1")
    else:
        details.append("History of gait disturbance: No (0)")

    # Unilateral weakness: +1
    if v.get("unilateral_weakness", False):
        score += 1
        details.append("Unilateral weakness: +1")
    else:
        details.append("Unilateral weakness: No (0)")

    # Vertigo: -3
    if v.get("vertigo", False):
        score -= 3
        details.append("Vertigo: -3")
    else:
        details.append("Vertigo: No (0)")

    # Diastolic BP >=110: +3
    dbp = v.get("diastolic_bp")
    if dbp is not None and dbp >= 110:
        score += 3
        details.append(f"Diastolic BP >=110 mmHg ({dbp}): +3")
    else:
        dbp_str = str(dbp) if dbp is not None else "N/A"
        details.append(f"Diastolic BP <110 mmHg ({dbp_str}): 0")

    # Dysarthria or aphasia: +1
    if v.get("dysarthria_aphasia", False):
        score += 1
        details.append("Dysarthria or aphasia: +1")
    else:
        details.append("Dysarthria or aphasia: No (0)")

    # Investigations
    # Atrial fibrillation on ECG: +2
    if v.get("atrial_fibrillation_ecg", False):
        score += 2
        details.append("Atrial fibrillation on ECG: +2")
    else:
        details.append("Atrial fibrillation on ECG: No (0)")

    # Infarction on CT: +1
    if v.get("ct_infarction", False):
        score += 1
        details.append("Infarction on CT: +1")
    else:
        details.append("Infarction on CT: No (0)")

    # Platelet count >=400: +2
    plt = v.get("platelet_count")
    if plt is not None and plt >= 400:
        score += 2
        details.append(f"Platelet count >=400x10^9/L ({int(plt)}): +2")
    else:
        plt_str = str(int(plt)) if plt is not None else "N/A"
        details.append(f"Platelet count <400x10^9/L ({plt_str}): 0")

    # Glucose >=15 mmol/L: +3
    glu = v.get("glucose_mmol_L")
    if glu is not None and glu >= 15:
        score += 3
        details.append(f"Glucose >=15 mmol/L ({glu:.1f}): +3")
    else:
        glu_str = f"{glu:.1f}" if glu is not None else "N/A"
        details.append(f"Glucose <15 mmol/L ({glu_str}): 0")

    # Risk stratification
    if score <= 3:
        risk_category = "Low"
        management = "Outpatient management with primary care physician"
    elif score <= 8:
        risk_category = "Intermediate"
        management = "Investigations with follow-up within 2 days, including full workup for TIA cause"
    else:
        risk_category = "High"
        management = "Same-visit consultation and investigations"

    return {
        "score": score,
        "risk_category": risk_category,
        "management": management,
        "details": details
    }


async def main_async(patient_id: str):
    """Main async function to calculate Canadian TIA Score for a given patient."""
    print("=" * 60)
    print("Canadian TIA Score Calculator")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Fetch data
    print("\nFetching patient data from EHR...")
    data = await fetch_patient_data(patient_id)

    # Extract clinical variables
    print("Determining clinical variables...")
    variables = determine_clinical_variables(data)

    print("\n--- Clinical Variables ---")
    for key, value in variables.items():
        print(f"  {key}: {value}")

    # Calculate score
    result = calculate_canadian_tia_score(variables)

    print("\n--- Scoring Breakdown ---")
    for detail in result["details"]:
        print(f"  {detail}")

    print(f"\n{'=' * 60}")
    print(f"Canadian TIA Score: {result['score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Recommended Management: {result['management']}")
    print(f"{'=' * 60}")

    return result


def main(patient_id: str):
    """Entry point that runs the async main function."""
    return asyncio.run(main_async(patient_id))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Canadian TIA Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    result = main(args.patient_id)
