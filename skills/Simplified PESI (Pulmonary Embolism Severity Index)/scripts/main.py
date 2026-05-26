#!/usr/bin/env python3
"""
Simplified PESI (Pulmonary Embolism Severity Index) Calculator

Stratifies short-term outcome risk in patients with confirmed pulmonary embolism
to guide disposition (outpatient vs. inpatient management).

sPESI Criteria (1 point each):
1. Age > 80 years
2. History of cancer (active or treated within 6 months)
3. Chronic cardiopulmonary disease (heart failure or active lung disease)
4. Heart rate >= 110 bpm
5. Systolic blood pressure < 100 mmHg
6. Oxygen saturation < 90% (with or without supplemental oxygen)

Score = 0 → Low Risk (30-day mortality ~1.1%) → consider outpatient
Score >= 1 → High Risk (30-day mortality ~8.9%) → hospital admission
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_query_result(raw_result) -> list:
    """Parse the raw query result into a list of row dicts.

    The MCP manager returns a JSON string like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    We need to extract the actual rows from parsed[0]["result"].
    """
    parsed = None
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, list):
        parsed = raw_result
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_val = first_item["result"]
            if isinstance(result_val, list):
                return result_val
            return []
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient data relevant to Simplified PESI."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: Get patient demographics and age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_age, patient_age_unit 
                       FROM visit_inpatient 
                       WHERE patient_id = '{patient_id}' 
                       AND is_valid = true 
                       LIMIT 1;"""
        }
    )
    age_rows = parse_query_result(age_result)

    # Query 2: Get vital signs (heart rate, systolic BP)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT heart_rate, systolic_pressure, diastolic_pressure,
                       temperature, pulse, breathe
                       FROM vital_signs 
                       WHERE patient_id = '{patient_id}' 
                       AND is_valid = true 
                       ORDER BY measure_time DESC 
                       LIMIT 1;"""
        }
    )
    vital_signs = parse_query_result(vitals_result)

    # Query 3: Get past medical history and physical examination from admission_record
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT past_medical_history, present_illness, physical_examination
                       FROM admission_record 
                       WHERE patient_id = '{patient_id}' 
                       AND is_valid = true 
                       LIMIT 1;"""
        }
    )
    admission = parse_query_result(admit_result)

    # Query 4: Get diagnostic records for cancer and cardiopulmonary disease
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_class_name
                       FROM diagnostic_record 
                       WHERE patient_id = '{patient_id}' 
                       AND is_valid = true;"""
        }
    )
    diagnostics = parse_query_result(diag_result)

    await manager.cleanup()

    return {
        "age_rows": age_rows,
        "vital_signs": vital_signs,
        "admission": admission,
        "diagnostics": diagnostics,
    }


def evaluate_spesi(data: dict) -> dict:
    """
    Evaluate each Simplified PESI criterion based on the patient data.

    Returns a dictionary with each criterion, whether it's met, and the overall result.
    """
    score = 0
    criteria = {}

    # ---- Parse age ----
    age = None
    age_rows = data.get("age_rows", [])
    if age_rows and len(age_rows) > 0:
        age_val = age_rows[0].get("patient_age")
        age_unit = age_rows[0].get("patient_age_unit", "")
        if age_val is not None:
            try:
                age_num = int(float(age_val))
                if age_unit and "year" in age_unit.lower():
                    age = age_num
                elif age_num < 200:  # likely years
                    age = age_num
            except (ValueError, TypeError):
                pass

    # ---- Parse vital signs ----
    heart_rate = None
    systolic_bp = None
    vs_rows = data.get("vital_signs", [])
    if vs_rows and len(vs_rows) > 0:
        hr_val = vs_rows[0].get("heart_rate")
        if hr_val is not None:
            try:
                heart_rate = float(hr_val)
            except (ValueError, TypeError):
                heart_rate = None
        sbp_val = vs_rows[0].get("systolic_pressure")
        if sbp_val is not None:
            try:
                systolic_bp = float(sbp_val)
            except (ValueError, TypeError):
                systolic_bp = None

    # ---- Parse admission record ----
    past_medical_history = ""
    physical_examination = ""
    present_illness = ""
    admit_rows = data.get("admission", [])
    if admit_rows and len(admit_rows) > 0:
        past_medical_history = admit_rows[0].get("past_medical_history", "") or ""
        physical_examination = admit_rows[0].get("physical_examination", "") or ""
        present_illness = admit_rows[0].get("present_illness", "") or ""

    # ---- Parse diagnostic records ----
    diag_rows = data.get("diagnostics", [])
    diag_text = ""
    for row in diag_rows:
        name = row.get("diagnosis_name", "") or ""
        diag_text += " " + name

    # Combine all text for keyword searching
    all_text = f"{past_medical_history} {physical_examination} {present_illness} {diag_text}".lower()

    # ===== SIMPLIFIED PESI CRITERIA EVALUATION =====

    # ---- Criterion 1: Age > 80 years ----
    age_met = age is not None and age > 80
    if age_met:
        score += 1
    criteria["age_gt_80"] = {
        "description": "Age > 80 years",
        "value": age,
        "met": age_met,
    }

    # ---- Criterion 2: History of cancer ----
    cancer_keywords = [
        "cancer", "malignancy", "malignant", "carcinoma", "tumor", "tumour",
        "neoplasm", "lymphoma", "leukemia", "leukaemia", "melanoma", "sarcoma",
        "metastas", "chemotherapy", "oncology", "radiotherapy"
    ]
    cancer_found = False
    for kw in cancer_keywords:
        if kw in all_text:
            cancer_found = True
            break

    # Check for negation in past medical history
    if cancer_found:
        negation_patterns = [
            r"no\s+(active\s+)?cancer",
            r"no\s+(active\s+)?malignancy",
            r"no\s+history\s+of\s+cancer",
            r"no\s+known\s+cancer",
            r"(denies|deny)\s+.{0,10}cancer",
            r"no\s+(history\s+of\s+)?.{0,80}(active\s+)?malignancy",
            r"no\s+(history\s+of\s+)?.{0,80}(active\s+)?cancer",
            r"no\s+(history\s+of\s+)?.{0,80}(active\s+)?neoplasm",
        ]
        for neg in negation_patterns:
            if re.search(neg, all_text):
                cancer_found = False
                break

    if cancer_found:
        score += 1
    criteria["history_of_cancer"] = {
        "description": "History of cancer",
        "value": cancer_found,
        "met": cancer_found,
    }

    # ---- Criterion 3: Chronic cardiopulmonary disease ----
    cpd_keywords = [
        "heart failure", "chronic heart failure", "cardiomyopathy",
        "copd", "chronic obstructive pulmonary disease", "chronic lung disease",
        "interstitial lung disease", "pulmonary fibrosis", "cystic fibrosis",
        "bronchiectasis", "chronic bronchitis", "emphysema",
        "chronic cardiopulmonary disease", "chronic pulmonary disease",
    ]
    cpd_found = False
    for kw in cpd_keywords:
        if kw in all_text:
            cpd_found = True
            break

    # Check for negation
    if cpd_found:
        negation_patterns_cpd = [
            r"no\s+chronic\s+cardiopulmonary",
            r"no\s+chronic\s+lung",
            r"no\s+heart\s+failure",
            r"no\s+copd",
            r"no\s+chronic\s+obstructive",
            r"no\s+chronic\s+pulmonary",
            r"(denies|deny)\s+.{0,15}(heart failure|copd|chronic lung)",
            r"without\s+(acute\s+)?(cor pulmonale|heart failure|cardiopulmonary)",
            r"no\s+(history\s+of\s+)?.{0,80}chronic\s+cardiopulmonary",
            r"no\s+(history\s+of\s+)?.{0,80}chronic\s+lung\s+disease",
            r"no\s+(history\s+of\s+)?.{0,80}heart\s+failure",
            r"no\s+(history\s+of\s+)?.{0,80}copd",
        ]
        for neg in negation_patterns_cpd:
            if re.search(neg, all_text):
                cpd_found = False
                break

    if cpd_found:
        score += 1
    criteria["chronic_cardiopulmonary_disease"] = {
        "description": "Chronic cardiopulmonary disease",
        "value": cpd_found,
        "met": cpd_found,
    }

    # ---- Criterion 4: Heart rate >= 110 bpm ----
    hr_met = heart_rate is not None and heart_rate >= 110
    if hr_met:
        score += 1
    criteria["heart_rate_ge_110"] = {
        "description": "Heart rate >= 110 bpm",
        "value": heart_rate,
        "met": hr_met,
    }

    # ---- Criterion 5: Systolic blood pressure < 100 mmHg ----
    sbp_met = systolic_bp is not None and systolic_bp < 100
    if sbp_met:
        score += 1
    criteria["systolic_bp_lt_100"] = {
        "description": "Systolic blood pressure < 100 mmHg",
        "value": systolic_bp,
        "met": sbp_met,
    }

    # ---- Criterion 6: Oxygen saturation < 90% ----
    spo2 = None
    spo2_patterns = [
        r'spo[₂2]\s*(?:=|:)?\s*(\d+)',
        r'o2\s*sat(?:uration)?\s*(?:=|:)?\s*(\d+)',
        r'oxygen\s+saturation\s*(?:=|:)?\s*(\d+)',
        r'sao[₂2]\s*(?:=|:)?\s*(\d+)',
    ]
    for pattern in spo2_patterns:
        match = re.search(pattern, all_text)
        if match:
            spo2 = int(match.group(1))
            break

    spo2_met = spo2 is not None and spo2 < 90
    if spo2_met:
        score += 1
    criteria["oxygen_sat_lt_90"] = {
        "description": "Oxygen saturation < 90%",
        "value": spo2,
        "met": spo2_met,
    }

    # Determine risk class
    if score == 0:
        risk_class = "Low Risk (Class I)"
        mortality = "~1.1% 30-day mortality"
        recommendation = (
            "Patient may be considered for outpatient management "
            "if adequate support and follow-up are available."
        )
    else:
        risk_class = "High Risk (Class II-V)"
        mortality = "~8.9% 30-day mortality"
        recommendation = (
            "Hospital admission recommended for further monitoring and treatment."
        )

    return {
        "score": score,
        "risk_class": risk_class,
        "mortality": mortality,
        "recommendation": recommendation,
        "criteria": criteria,
    }


async def calculate_spesi(patient_id: str) -> dict:
    """
    Main function to calculate Simplified PESI for a given patient.
    """
    data = await get_patient_data(patient_id)
    result = evaluate_spesi(data)
    result["patient_id"] = patient_id
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Simplified PESI (Pulmonary Embolism Severity Index) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system",
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_spesi(args.patient_id))

    print("=" * 60)
    print("Simplified PESI (Pulmonary Embolism Severity Index)")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print()
    print("Criteria Evaluation:")
    print("-" * 40)
    for key, c in result["criteria"].items():
        status = "YES (+1)" if c["met"] else "No (+0)"
        print(f"  {c['description']}: {status} (value: {c['value']})")
    print()
    print(f"sPESI Score: {result['score']}")
    print(f"Risk Class: {result['risk_class']}")
    print(f"Estimated {result['mortality']}")
    print()
    print(f"Recommendation: {result['recommendation']}")
    print("=" * 60)


if __name__ == "__main__":
    main()