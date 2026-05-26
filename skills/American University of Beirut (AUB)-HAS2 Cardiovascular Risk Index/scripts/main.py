#!/usr/bin/env python3
"""
American University of Beirut (AUB)-HAS2 Cardiovascular Risk Index Calculator

Stratifies cardiovascular risk of patients undergoing noncardiac surgery.
Uses 6 clinical variables to predict 30-day postoperative cardiovascular events.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def safe_parse_result(result):
    """Safely parse MCP manager result into a list of row dictionaries."""
    if result is None:
        return []
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and 'result' in first:
            inner = first['result']
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        return inner_parsed
                except (json.JSONDecodeError, TypeError):
                    pass
        return parsed
    if isinstance(parsed, dict) and 'result' in parsed:
        inner = parsed['result']
        if isinstance(inner, list):
            return inner
        if isinstance(inner, str):
            try:
                inner_parsed = json.loads(inner)
                if isinstance(inner_parsed, list):
                    return inner_parsed
            except (json.JSONDecodeError, TypeError):
                pass
    return []


def is_keyword_negated_or_family(text, keyword, window=120):
    """Check if ALL occurrences of a keyword are negated or in family history context.
    
    Returns True only if every occurrence of the keyword is either:
    - Preceded by negation words (no, without, denies, denied, negative for, etc.)
    - In a family history context (family history, father had, etc.)
    Returns False if any non-negated, non-family occurrence is found.
    """
    text_lower = text.lower()
    kw_lower = keyword.lower()
    
    negation_patterns = [
        r'no\s+', r'no\s+known\s+', r'without\s+', r'denies\s+', r'denied\s+',
        r'negative\s+for\s+', r'no\s+history\s+of\s+', r'no\s+prior\s+',
        r'no\s+evidence\s+of\s+', r'absent\s+', r'never\s+had\s+',
        r'free\s+of\s+', r'absence\s+of\s+'
    ]
    
    family_history_patterns = [
        r'family\s+history\s+of\s+', r'family\s+history\s*:\s*',
        r'fh\s*:\s*', r'father\s+had\s+', r'mother\s+had\s+',
        r'parent\s+had\s+', r'sibling\s+had\s+',
        r'maternal\s+', r'paternal\s+',
        r'first-degree\s+relative\s+', r'relative\s+with\s+'
    ]
    
    start_idx = 0
    while True:
        idx = text_lower.find(kw_lower, start_idx)
        if idx == -1:
            return True  # All occurrences are negated/family
        
        preceding_start = max(0, idx - window)
        preceding_text = text_lower[preceding_start:idx]
        
        is_negated = False
        for pattern in negation_patterns:
            if re.search(pattern, preceding_text):
                is_negated = True
                break
        
        if not is_negated:
            for pattern in family_history_patterns:
                if re.search(pattern, preceding_text):
                    is_negated = True
                    break
        
        if not is_negated:
            return False  # Found a non-negated occurrence
        
        start_idx = idx + len(kw_lower)
    
    return True


def is_diagnosis_family_history(diag_name, diag_code):
    """Check if a diagnosis is a family history diagnosis."""
    diag_name_lower = str(diag_name).lower()
    diag_code_str = str(diag_code).upper()
    if diag_code_str.startswith(('Z80', 'Z81', 'Z82', 'Z83', 'Z84')):
        return True
    if diag_name_lower.startswith('family history'):
        return True
    return False


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT e.patient_age, e.patient_age_unit, e.medical_history, e.clinic_diag_name
                FROM examination_report e
                WHERE e.patient_id = '{patient_id}'
                AND e.patient_age_unit = 'years'
                ORDER BY e.report_time DESC
                LIMIT 1
                """
            }
        )
        age_data = safe_parse_result(age_result)

        hgb_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT l.test_result, l.unit, l.test_item_name
                FROM laboratory_result l
                WHERE l.patient_id = '{patient_id}'
                AND l.test_item_name ILIKE '%hemoglobin%'
                ORDER BY l.report_time DESC
                LIMIT 1
                """
            }
        )
        hgb_data = safe_parse_result(hgb_result)

        dx_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT d.diagnosis_name, d.diagnosis_code, d.diagnosis_class_name
                FROM diagnostic_record d
                WHERE d.patient_id = '{patient_id}'
                ORDER BY d.diagnosis_time DESC
                """
            }
        )
        dx_data = safe_parse_result(dx_result)

        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT a.chief_complaints, a.past_medical_history, a.present_illness,
                       a.admission_diagnosis, a.document_content
                FROM admission_record a
                WHERE a.patient_id = '{patient_id}'
                ORDER BY a.record_time DESC
                LIMIT 1
                """
            }
        )
        admit_data = safe_parse_result(admit_result)

        return {
            "age_data": age_data,
            "hgb_data": hgb_data,
            "dx_data": dx_data,
            "admit_data": admit_data
        }

    finally:
        await manager.cleanup()


def extract_variables(data: dict) -> dict:
    """Extract AUB-HAS2 variables from fetched EHR data."""
    variables = {
        "age": None,
        "hemoglobin": None,
        "history_of_heart_disease": False,
        "angina_or_dyspnea": False,
        "vascular_surgery": False,
        "surgical_urgency": "Elective"
    }

    # Extract age
    age_rows = data.get("age_data", [])
    if age_rows and len(age_rows) > 0:
        try:
            variables["age"] = int(age_rows[0].get("patient_age", 0))
        except (ValueError, TypeError, IndexError):
            pass

    # Extract hemoglobin
    hgb_rows = data.get("hgb_data", [])
    if hgb_rows and len(hgb_rows) > 0:
        try:
            hgb_val = float(hgb_rows[0].get("test_result", 12.0))
            variables["hemoglobin"] = hgb_val
        except (ValueError, TypeError, IndexError):
            pass

    # --- KEYWORD DEFINITIONS ---
    heart_disease_keywords = [
        "myocardial infarction", "coronary artery disease", "heart failure",
        "atrial fibrillation", "valvular disease", "cardiomyopathy",
        "ischemic heart disease", "coronary angioplasty", "cardiac surgery",
        "coronary artery bypass"
    ]
    heart_disease_short_keywords = ["cad", "chf", "ami"]
    symptom_keywords = ["angina", "dyspnea", "shortness of breath"]
    vascular_surgery_keywords = [
        "vascular surgery", "vascular procedure", "vascular operation",
        "aortic aneurysm repair", "aorto-femoral bypass", "aortofemoral bypass",
        "femoropopliteal bypass", "carotid endarterectomy", "peripheral bypass",
        "vascular bypass", "embolectomy", "thrombectomy",
        "aortic surgery", "aortic repair", "endarterectomy"
    ]

    # --- BUILD TEXT CORPORA ---
    dx_rows = data.get("dx_data", [])
    
    # Build personal diagnosis text EXCLUDING family history diagnoses
    personal_dx_parts = []
    for d in dx_rows:
        diag_name = str(d.get("diagnosis_name", ""))
        diag_code = str(d.get("diagnosis_code", ""))
        if not is_diagnosis_family_history(diag_name, diag_code):
            personal_dx_parts.append(diag_name + " " + diag_code)
    personal_dx_text = " ".join(personal_dx_parts).lower()
    
    # Build admission text - include ALL relevant fields including past_medical_history
    admit_rows = data.get("admit_data", [])
    admit_text = ""
    if admit_rows and len(admit_rows) > 0:
        for key in ["chief_complaints", "past_medical_history", "present_illness", 
                     "admission_diagnosis", "document_content"]:
            val = admit_rows[0].get(key, "")
            if val:
                admit_text += " " + str(val)
    admit_text_lower = admit_text.lower()
    
    # Get medical history from examination report
    med_hist = ""
    if age_rows and len(age_rows) > 0:
        med_hist = str(age_rows[0].get("medical_history", "")).lower()
    
    # Combined text for searching
    combined_text = f"{admit_text_lower} {med_hist}"

    # --- CHECK HEART DISEASE ---
    # Step 1: Check personal diagnoses (confirmed diagnoses, no negation check needed)
    for kw in heart_disease_keywords:
        if kw.lower() in personal_dx_text:
            variables["history_of_heart_disease"] = True
            break
    
    if not variables["history_of_heart_disease"]:
        for kw in heart_disease_short_keywords:
            pattern = r'\b' + re.escape(kw.lower()) + r'\b'
            if re.search(pattern, personal_dx_text):
                variables["history_of_heart_disease"] = True
                break

    # Step 2: Check combined text with negation/family history awareness
    if not variables["history_of_heart_disease"]:
        for kw in heart_disease_keywords:
            if kw.lower() in combined_text:
                if not is_keyword_negated_or_family(combined_text, kw.lower()):
                    variables["history_of_heart_disease"] = True
                    break

        if not variables["history_of_heart_disease"]:
            for kw in heart_disease_short_keywords:
                pattern = r'\b' + re.escape(kw.lower()) + r'\b'
                if re.search(pattern, combined_text):
                    if not is_keyword_negated_or_family(combined_text, kw.lower()):
                        variables["history_of_heart_disease"] = True
                        break

    # --- CHECK ANGINA OR DYSPNEA ---
    for kw in symptom_keywords:
        if kw.lower() in personal_dx_text:
            if not is_keyword_negated_or_family(personal_dx_text, kw.lower()):
                variables["angina_or_dyspnea"] = True
                break

    if not variables["angina_or_dyspnea"]:
        for kw in symptom_keywords:
            if kw.lower() in combined_text:
                if not is_keyword_negated_or_family(combined_text, kw.lower()):
                    variables["angina_or_dyspnea"] = True
                    break

    # --- CHECK VASCULAR SURGERY ---
    for kw in vascular_surgery_keywords:
        if kw.lower() in admit_text_lower:
            if not is_keyword_negated_or_family(admit_text_lower, kw.lower()):
                variables["vascular_surgery"] = True
                break
    
    # Also check the chief complaint / procedure description specifically
    if not variables["vascular_surgery"] and admit_rows:
        chief_complaint = str(admit_rows[0].get("chief_complaints", "")).lower()
        admission_diagnosis = str(admit_rows[0].get("admission_diagnosis", "")).lower()
        procedure_text = f"{chief_complaint} {admission_diagnosis}"
        for kw in vascular_surgery_keywords:
            if kw.lower() in procedure_text:
                variables["vascular_surgery"] = True
                break

    # --- CHECK EMERGENCY SURGERY ---
    emergency_keywords = ["emergency", "urgent", "emergent"]
    if admit_rows:
        chief_complaint = str(admit_rows[0].get("chief_complaints", "")).lower()
        admission_diag = str(admit_rows[0].get("admission_diagnosis", "")).lower()
        check_text = f"{chief_complaint} {admission_diag}"
        for kw in emergency_keywords:
            if kw in check_text:
                variables["surgical_urgency"] = "Emergency"
                break

    return variables


def calculate_aub_has2(variables: dict) -> dict:
    """Calculate the AUB-HAS2 score and risk category."""
    score = 0

    # Age >= 75 years
    age = variables.get("age")
    if age is not None and age >= 75:
        score += 1

    # Hemoglobin <12 g/dL
    hemoglobin = variables.get("hemoglobin")
    if hemoglobin is not None and hemoglobin < 12:
        score += 1

    # History of heart disease
    if variables.get("history_of_heart_disease", False):
        score += 1

    # Angina or dyspnea
    if variables.get("angina_or_dyspnea", False):
        score += 1

    # Vascular surgery
    if variables.get("vascular_surgery", False):
        score += 1

    # Emergency surgery
    if variables.get("surgical_urgency") == "Emergency":
        score += 1

    # Risk stratification
    if score == 0:
        risk_category = "Low risk"
        estimated_risk = "~0.3%"
    elif 1 <= score <= 2:
        risk_category = "Intermediate risk"
        estimated_risk = "3-10%"
    else:
        risk_category = "High risk"
        estimated_risk = ">10%"

    return {
        "aub_has2_score": score,
        "risk_category": risk_category,
        "estimated_30day_cv_event_risk": estimated_risk,
        "variables_used": variables
    }


async def main_async(patient_id: str):
    """Main async function."""
    data = await fetch_patient_data(patient_id)
    variables = extract_variables(data)
    result = calculate_aub_has2(variables)

    print("=" * 60)
    print("AUB-HAS2 Cardiovascular Risk Index")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Variables:")
    age = variables.get('age')
    hgb = variables.get('hemoglobin')
    print(f"  Age: {age if age else 'N/A'} years (>=75: {'Yes' if age and age >= 75 else 'No'})")
    print(f"  Hemoglobin: {hgb if hgb else 'N/A'} g/dL (<12: {'Yes' if hgb and hgb < 12 else 'No'})")
    print(f"  History of heart disease: {'Yes' if variables.get('history_of_heart_disease') else 'No'}")
    print(f"  Angina or dyspnea: {'Yes' if variables.get('angina_or_dyspnea') else 'No'}")
    print(f"  Vascular surgery: {'Yes' if variables.get('vascular_surgery') else 'No'}")
    print(f"  Surgical urgency: {variables.get('surgical_urgency', 'N/A')}")
    print()
    print(f"AUB-HAS2 Score: {result['aub_has2_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Estimated 30-Day CV Event Risk: {result['estimated_30day_cv_event_risk']}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="AUB-HAS2 Cardiovascular Risk Index Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for calculation"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
