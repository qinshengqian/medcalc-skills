#!/usr/bin/env python3
"""
Gupta Postoperative Pneumonia Risk Calculator

Predicts risk of postoperative pneumonia using the Gupta NSQIP-based risk calculator.
Reference: Gupta H, et al. Mayo Clin Proc. 2013;88(11):1241-1249.
"""

import os
import sys
import json
import re
import argparse
import asyncio
from mymcp.manager import MCPManager


def calculate_age_points(age):
    """Calculate points for age."""
    if age is None:
        return 0
    if age < 40:
        return 0
    elif age < 60:
        return 1
    elif age < 70:
        return 2
    elif age < 80:
        return 3
    else:
        return 4


def calculate_copd_points(has_copd):
    """Calculate points for COPD."""
    return 2 if has_copd else 0


def calculate_functional_status_points(status):
    """Calculate points for functional status."""
    status_lower = status.lower() if status else "independent"
    if "totally" in status_lower and "dependent" in status_lower:
        return 3
    elif "partially" in status_lower and "dependent" in status_lower:
        return 2
    else:
        return 0  # Independent


def calculate_asa_points(asa_class):
    """Calculate points for ASA class."""
    if asa_class is None:
        return 0
    try:
        asa = int(str(asa_class).strip())
    except (ValueError, TypeError):
        return 0
    if asa == 1:
        return 0
    elif asa == 2:
        return 1
    elif asa == 3:
        return 3
    else:  # 4 or 5
        return 4


def calculate_sepsis_points(sepsis_status):
    """Calculate points for preoperative sepsis."""
    sepsis_lower = sepsis_status.lower() if sepsis_status else "none"
    if "septic shock" in sepsis_lower:
        return 6
    elif "sepsis" in sepsis_lower and "sirs" not in sepsis_lower:
        return 4
    elif "sirs" in sepsis_lower:
        return 2
    else:
        return 0


def calculate_smoking_points(is_smoker):
    """Calculate points for smoking within last year."""
    return 1 if is_smoker else 0


def classify_procedure(surgery_name):
    """Classify procedure type and return points."""
    if not surgery_name:
        return 0, "Other"
    surgery_lower = surgery_name.lower()
    # Aortic repair check first (most specific)
    aortic_keywords = ["aortic", "aneurysm repair", "aorta"]
    if any(kw in surgery_lower for kw in aortic_keywords):
        return 4, "Aortic repair"
    # Non-cardiac thoracic
    thoracic_keywords = ["thoracotomy", "lobectomy", "pneumonectomy", "lung resection",
                         "chest tube", "thoracic", "esophagectomy"]
    if any(kw in surgery_lower for kw in thoracic_keywords):
        return 4, "Non-cardiac thoracic"
    # Major abdominal
    abdominal_keywords = ["colectomy", "sigmoid", "colon", "hepatectomy", "pancreatectomy",
                         "gastrectomy", "bowel", "intestinal", "abdominal", "laparotomy",
                         "hemicolectomy", "appendectomy", "cholecystectomy",
                         "herniorrhaphy", "nephrectomy", "cystectomy", "hysterectomy", "ovarian",
                         "prostatectomy", "rectal", "rectum", "small bowel",
                         "whipple", "biliary", "spleen", "splenectomy",
                         "duodenal"]
    if any(kw in surgery_lower for kw in abdominal_keywords):
        return 3, "Major abdominal"
    return 0, "Other"


def calculate_risk(total_points):
    """Determine risk category and estimated risk percentage."""
    if total_points >= 10:
        return "High", 33.8
    risk_map = {
        0: ("Low", 0.5),
        1: ("Low", 0.8),
        2: ("Low", 1.0),
        3: ("Low", 1.7),
        4: ("Moderate", 2.6),
        5: ("Moderate", 4.3),
        6: ("Moderate", 6.9),
        7: ("High", 10.8),
        8: ("High", 16.5),
        9: ("High", 24.3),
    }
    return risk_map.get(total_points, ("Low", 0.5))


def parse_sql_result(raw_result):
    """Parse the MCP execute result for SQL queries.
    
    The result format is a JSON string:
    '[{"sql_id": 0, "result": [{"col1": val1, ...}]}]'
    Returns the list of row dicts from the first sql result.
    """
    if raw_result is None:
        return []
    try:
        if isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        else:
            parsed = raw_result
        # parsed is a list of sql result objects
        if isinstance(parsed, list) and len(parsed) > 0:
            first_result = parsed[0]
            if isinstance(first_result, dict) and "result" in first_result:
                rows = first_result["result"]
                if isinstance(rows, list):
                    return rows
                return []
            return parsed  # Already a list of rows
        return []
    except (json.JSONDecodeError, TypeError, IndexError) as e:
        print(f"DEBUG: Error parsing SQL result: {e}", file=sys.stderr)
        return []


async def main():
    parser = argparse.ArgumentParser(description="Gupta Postoperative Pneumonia Risk Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Get patient age from visit_inpatient
    age_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true LIMIT 1;"}
    )
    age = None
    age_rows = parse_sql_result(age_raw)
    if age_rows and len(age_rows) > 0:
        age = age_rows[0].get("patient_age")
        age_unit = age_rows[0].get("patient_age_unit", "")
        if age_unit and "year" not in str(age_unit).lower():
            age = None

    # 2. Get anesthesia data: ASA class and surgery name
    anes_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT asa_class_code, propose_surgery_name, intraoperative_surgical_name FROM anethesia_record WHERE patient_id = '{patient_id}' AND is_valid = true LIMIT 1;"}
    )
    asa_class = None
    surgery_name = None
    anes_rows = parse_sql_result(anes_raw)
    if anes_rows and len(anes_rows) > 0:
        asa_class = anes_rows[0].get("asa_class_code")
        surgery_name = anes_rows[0].get("intraoperative_surgical_name") or anes_rows[0].get("propose_surgery_name")

    # 3. Get admission data: past medical history, personal history, physical exam
    adm_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT past_medical_history, personal_history, physical_examination, admission_diagnosis, present_illness FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true LIMIT 1;"}
    )
    past_medical_history = ""
    personal_history = ""
    physical_examination = ""
    admission_diagnosis = ""
    present_illness = ""
    adm_rows = parse_sql_result(adm_raw)
    if adm_rows and len(adm_rows) > 0:
        past_medical_history = adm_rows[0].get("past_medical_history", "") or ""
        personal_history = adm_rows[0].get("personal_history", "") or ""
        physical_examination = adm_rows[0].get("physical_examination", "") or ""
        admission_diagnosis = adm_rows[0].get("admission_diagnosis", "") or ""
        present_illness = adm_rows[0].get("present_illness", "") or ""

    # 4. Get diagnostic records for COPD and smoking
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT diagnosis_name, diagnosis_class_name, main_flag FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true;"}
    )
    diagnoses = parse_sql_result(diag_raw)

    # --- Data Extraction and Scoring ---

    # Age scoring
    age_points = calculate_age_points(age)

    # COPD scoring
    copd_keywords = ["copd", "chronic obstructive pulmonary disease", "emphysema", "chronic bronchitis"]
    has_copd = False
    all_text = (past_medical_history + " " + admission_diagnosis + " " + present_illness).lower()
    for diag in diagnoses:
        all_text += " " + (diag.get("diagnosis_name", "") or "").lower()
    for kw in copd_keywords:
        if kw in all_text:
            has_copd = True
            break
    copd_points = calculate_copd_points(has_copd)

    # Functional status scoring
    func_text = (physical_examination + " " + past_medical_history + " " + personal_history).lower()
    functional_status = "independent"
    if "totally dependent" in func_text or "fully dependent" in func_text:
        functional_status = "totally dependent"
    elif "partially dependent" in func_text or "partial dependent" in func_text:
        functional_status = "partially dependent"
    functional_status_points = calculate_functional_status_points(functional_status)

    # ASA class scoring
    asa_points = calculate_asa_points(asa_class)

    # Sepsis scoring
    sepsis_text = (past_medical_history + " " + admission_diagnosis + " " + present_illness).lower()
    for diag in diagnoses:
        sepsis_text += " " + (diag.get("diagnosis_name", "") or "").lower()
    sepsis_status = "none"
    if "septic shock" in sepsis_text:
        sepsis_status = "septic shock"
    elif "sepsis" in sepsis_text:
        negation_patterns = [r"no\s+\w*\s*sepsis", r"no\s+documented\s+\w*\s*sepsis", r"without\s+\w*\s*sepsis", r"absent\s+\w*\s*sepsis"]
        has_negation = any(re.search(pat, sepsis_text) for pat in negation_patterns)
        if not has_negation:
            sepsis_status = "sepsis"
    elif "sirs" in sepsis_text:
        sepsis_status = "sirs"
    sepsis_points = calculate_sepsis_points(sepsis_status)

    # Smoking scoring
    smoking_keywords = ["smoker", "smoking", "tobacco", "cigarette", "pack year", "nicotine"]
    is_smoker = False
    smoke_text = (personal_history + " " + past_medical_history + " " + admission_diagnosis).lower()
    for diag in diagnoses:
        smoke_text += " " + (diag.get("diagnosis_name", "") or "").lower()
    for kw in smoking_keywords:
        if kw in smoke_text:
            is_smoker = True
            break
    smoking_points = calculate_smoking_points(is_smoker)

    # Procedure type scoring
    procedure_points, procedure_type = classify_procedure(surgery_name)

    # Calculate total
    total_points = age_points + copd_points + functional_status_points + asa_points + sepsis_points + smoking_points + procedure_points

    # Determine risk category
    risk_category, estimated_risk = calculate_risk(total_points)

    # Print results
    print("=" * 60)
    print("Gupta Postoperative Pneumonia Risk Assessment")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age} years -> {age_points} points")
    print(f"COPD: {'Yes' if has_copd else 'No'} -> {copd_points} points")
    print(f"Functional Status: {functional_status} -> {functional_status_points} points")
    print(f"ASA Class: {asa_class} -> {asa_points} points")
    print(f"Preoperative Sepsis: {sepsis_status} -> {sepsis_points} points")
    print(f"Smoking (within last year): {'Yes' if is_smoker else 'No'} -> {smoking_points} points")
    print(f"Procedure Type: {procedure_type} -> {procedure_points} points")
    print("-" * 60)
    print(f"Total Points: {total_points}")
    print(f"Risk Category: {risk_category}")
    print(f"Estimated Risk: ~{estimated_risk}%")
    print("=" * 60)

    if risk_category == "Low":
        print("Interpretation: Routine postoperative monitoring; standard pulmonary hygiene measures.")
    elif risk_category == "Moderate":
        print("Interpretation: Enhanced prophylactic measures; closer monitoring; consider incentive spirometry, early mobilization, and aggressive pulmonary toilet.")
    else:
        print("Interpretation: Consider briefer procedures where possible; enhanced prophylactic measures; close monitoring; possibly extend hospital stay or ICU monitoring; low threshold for respiratory concern.")

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
