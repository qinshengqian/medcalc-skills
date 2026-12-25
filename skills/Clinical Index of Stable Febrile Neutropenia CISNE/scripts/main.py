#!/usr/bin/env python3
"""
Clinical Index of Stable Febrile Neutropenia (CISNE) Calculator

Calculates the CISNE score for febrile neutropenia patients with solid tumors
to identify those at low risk of serious complications who may be candidates
for outpatient management.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch laboratory results (glucose, monocytes)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%monocyte%')
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            """
        }
    )

    # Fetch examination report for clinical context (ECOG PS, mucositis, medical history)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT medical_history, exam_findings, exam_conclusion, clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            """
        }
    )

    # Fetch diagnostic records for comorbidities (COPD, cardiovascular disease)
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Fetch admission record for ECOG PS and detailed clinical documentation
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, present_illness, past_medical_history,
                   physical_examination, accessory_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
            ORDER BY admission_time DESC
            """
        }
    )

    await manager.cleanup()

    return {
        "labs": lab_result,
        "exams": exam_result,
        "diagnoses": diag_result,
        "admission": admit_result,
    }


def parse_lab_values(lab_data) -> dict:
    """Parse laboratory results to extract glucose and monocyte values."""
    glucose = None
    monocytes_abs = None

    rows = _unwrap_mcp(lab_data)

    # The unwrapped list may still contain wrapper dicts like {"sql_id":0, "result":[...]}
    # Flatten those into actual row dicts
    actual_rows = []
    for item in rows:
        if isinstance(item, dict) and "result" in item and isinstance(item["result"], list):
            actual_rows.extend(item["result"])
        else:
            actual_rows.append(item)

    for row in actual_rows:
        if isinstance(row, dict):
            test_name = row.get("test_item_name", "")
            test_result = row.get("test_result", "")
            unit = row.get("unit", "")
            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue

            test_name_lower = test_name.lower()
            if "glucose" in test_name_lower:
                glucose = value
            elif "monocyte" in test_name_lower and ("absolute" in test_name_lower or "abs" in test_name_lower or test_name_lower.strip() == "monocytes"):
                # Convert from x10^3/µL to cells/µL if needed
                if "x10" in unit.lower() or "10^3" in unit or "10³" in unit:
                    monocytes_abs = value * 1000
                else:
                    monocytes_abs = value

    return {"glucose_mg_dl": glucose, "monocytes_abs": monocytes_abs}


def _unwrap_mcp(data):
    """Unwrap MCP result format: {"sql_id": 0, "result": [...]} or {"result": "..."}."""
    if data is None:
        return []
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner
        else:
            return []
    return data if isinstance(data, list) else []


def parse_clinical_context(exam_data, diag_data, admit_data=None) -> dict:
    """Parse examination, diagnosis, and admission data to extract CISNE clinical variables."""
    ecog_ps = None
    copd = False
    cv_disease = False
    mucositis_grade = 0  # Default: no mucositis
    is_diabetic = False

    # Combine all text for keyword searching
    combined_text = ""

    exam_data = _unwrap_mcp(exam_data)
    diag_data = _unwrap_mcp(diag_data)

    # Flatten wrapper dicts like {"sql_id": 0, "result": [...]}
    def _flatten(rows):
        actual = []
        for item in rows:
            if isinstance(item, dict) and "result" in item and isinstance(item["result"], list):
                actual.extend(item["result"])
            else:
                actual.append(item)
        return actual

    exam_rows = _flatten(exam_data) if isinstance(exam_data, list) else []
    for row in exam_rows:
        if isinstance(row, dict):
            combined_text += " " + (row.get("medical_history", "") or "")
            combined_text += " " + (row.get("exam_findings", "") or "")
            combined_text += " " + (row.get("exam_conclusion", "") or "")

    diag_rows = _flatten(diag_data) if isinstance(diag_data, list) else []
    for row in diag_rows:
        if isinstance(row, dict):
            combined_text += " " + (row.get("diagnosis_name", "") or "")

    # Parse admission record data (rich source for ECOG PS, medical history, etc.)
    if admit_data is not None:
        admit_data_unwrapped = _unwrap_mcp(admit_data)
        admit_rows = _flatten(admit_data_unwrapped) if isinstance(admit_data_unwrapped, list) else []
        for row in admit_rows:
            if isinstance(row, dict):
                combined_text += " " + (row.get("document_content", "") or "")
                combined_text += " " + (row.get("present_illness", "") or "")
                combined_text += " " + (row.get("past_medical_history", "") or "")
                combined_text += " " + (row.get("physical_examination", "") or "")
                combined_text += " " + (row.get("accessory_examination", "") or "")
                combined_text += " " + (row.get("admission_diagnosis", "") or "")

    combined_text = combined_text.lower()

    # ECOG Performance Status inference
    if "ecog" in combined_text:
        # Try to extract ECOG PS number
        import re
        ecog_match = re.search(r'ecog\s*(?:ps|performance\s*status)?\s*(\d)', combined_text)
        if ecog_match:
            ecog_ps = int(ecog_match.group(1))
    if ecog_ps is None:
        # Infer from functional status
        if "functionally independent" in combined_text or "fully active" in combined_text:
            ecog_ps = 0
        elif "independent" in combined_text and "no work" not in combined_text:
            ecog_ps = 1
        elif "bedridden" in combined_text or "confined to bed" in combined_text:
            ecog_ps = 4
        else:
            ecog_ps = 1  # Default assumption for stable patients

    # COPD
    copd_keywords = ["copd", "chronic obstructive pulmonary disease", "emphysema", "chronic bronchitis"]
    copd = False
    for kw in copd_keywords:
        if kw in combined_text:
            # Check for negation within a window around the keyword
            idx = combined_text.index(kw)
            # Look back up to 60 characters for negation words
            prefix = combined_text[max(0, idx - 60):idx]
            negation_words = ["no ", "no history of", "without ", "denies", "denied", "negative for", "no evidence of"]
            if not any(neg in prefix for neg in negation_words):
                copd = True
                break

    # Steroids detection
    steroid_keywords = ["prednisone", "prednisolone", "dexamethasone", "methylprednisolone", "cortisone", "hydrocortisone", "steroid", "corticosteroid"]
    on_steroids = any(kw in combined_text for kw in steroid_keywords)

    # Cardiovascular disease
    cv_keywords = ["heart failure", "cardiomyopathy", "cor pulmonale", "valvular disease",
                   "hypertensive heart disease", "arrhythmia"]
    cv_disease = False
    for kw in cv_keywords:
        if kw in combined_text:
            idx = combined_text.index(kw)
            prefix = combined_text[max(0, idx - 60):idx]
            negation_words = ["no ", "no history of", "without ", "denies", "denied", "negative for", "no evidence of"]
            if not any(neg in prefix for neg in negation_words):
                cv_disease = True
                break

    # Diabetes detection
    dm_keywords = ["type 2 diabetes", "type 1 diabetes", "diabetes mellitus", "diabetic",
                   "t2dm", "t1dm", "dm2", "dm1", "e11.", "e10."]
    is_diabetic = any(kw in combined_text for kw in dm_keywords)
    # Negative statements
    if "no diabetes" in combined_text or "without diabetes" in combined_text:
        is_diabetic = False

    # NCI Mucositis Grade
    mucositis_grade = 0  # Default: no mucositis
    if "mucositis" in combined_text:
        # Check for negation near the keyword
        idx = combined_text.index("mucositis")
        prefix = combined_text[max(0, idx - 60):idx]
        negation_words = ["no ", "no history of", "without ", "denies", "denied", "negative for", "no evidence of"]
        is_negated = any(neg in prefix for neg in negation_words)
        if not is_negated:
            # Check for grade indicators
            if "grade 2" in combined_text or "grade 3" in combined_text or "grade 4" in combined_text:
                mucositis_grade = 2  # At least grade 2
            elif "painful" in combined_text and ("erythema" in combined_text or "edema" in combined_text or "ulcer" in combined_text):
                mucositis_grade = 2
            else:
                mucositis_grade = 1
    elif "oral ulcer" in combined_text:
        # Check for negation
        idx = combined_text.index("oral ulcer")
        prefix = combined_text[max(0, idx - 60):idx]
        negation_words = ["no ", "no history of", "without ", "denies", "denied", "negative for", "no evidence of"]
        is_negated = any(neg in prefix for neg in negation_words)
        if not is_negated:
            mucositis_grade = 2
    elif "oral soreness" in combined_text or "mild oral" in combined_text or "oropharyngeal erythema" in combined_text:
        if "ulcer" in combined_text:
            mucositis_grade = 2
        else:
            mucositis_grade = 1  # Mild symptoms, not grade 2

    return {
        "ecog_ps": ecog_ps,
        "copd": copd,
        "cv_disease": cv_disease,
        "mucositis_grade": mucositis_grade,
        "is_diabetic": is_diabetic,
        "on_steroids": on_steroids,
    }


def calculate_cisne(ecog_ps: int, glucose_mg_dl: float, copd: bool,
                    cv_disease: bool, mucositis_grade: int,
                    monocytes_abs: float, is_diabetic: bool = False,
                    on_steroids: bool = False) -> dict:
    """
    Calculate the CISNE score.

    Parameters:
        ecog_ps: ECOG Performance Status (0-5)
        glucose_mg_dl: Initial blood glucose in mg/dL
        copd: COPD on therapy (steroids, O2, bronchodilators)
        cv_disease: Chronic cardiovascular disease history
        mucositis_grade: NCI mucositis grade (0-4)
        monocytes_abs: Absolute monocyte count (cells/µL)
        is_diabetic: Whether patient is diabetic (affects glucose threshold)
        on_steroids: Whether patient is on steroids (affects glucose threshold)

    Returns:
        Dictionary with CISNE score, risk category, and point breakdown
    """
    score = 0
    breakdown = {}

    # ECOG Performance Status
    if ecog_ps is not None and ecog_ps >= 2:
        score += 2
        breakdown["ecog_ps"] = {"value": ecog_ps, "points": 2, "reason": "ECOG PS >= 2"}
    else:
        breakdown["ecog_ps"] = {"value": ecog_ps, "points": 0, "reason": "ECOG PS < 2"}

    # Stress-induced hyperglycemia
    glucose_threshold = 250 if (is_diabetic or on_steroids) else 121
    if glucose_mg_dl is not None and glucose_mg_dl >= glucose_threshold:
        score += 2
        breakdown["stress_hyperglycemia"] = {
            "value": glucose_mg_dl, "points": 2,
            "reason": f"Glucose >= {glucose_threshold} mg/dL"
        }
    else:
        breakdown["stress_hyperglycemia"] = {
            "value": glucose_mg_dl, "points": 0,
            "reason": f"Glucose < {glucose_threshold} mg/dL"
        }

    # COPD
    if copd:
        score += 1
        breakdown["copd"] = {"value": True, "points": 1, "reason": "COPD on therapy"}
    else:
        breakdown["copd"] = {"value": False, "points": 0, "reason": "No COPD"}

    # Cardiovascular disease
    if cv_disease:
        score += 1
        breakdown["cv_disease"] = {"value": True, "points": 1, "reason": "Cardiovascular disease history"}
    else:
        breakdown["cv_disease"] = {"value": False, "points": 0, "reason": "No cardiovascular disease"}

    # NCI Mucositis Grade
    if mucositis_grade is not None and mucositis_grade >= 2:
        score += 1
        breakdown["mucositis"] = {"value": mucositis_grade, "points": 1, "reason": "NCI mucositis grade >= 2"}
    else:
        breakdown["mucositis"] = {"value": mucositis_grade, "points": 0, "reason": "NCI mucositis grade < 2"}

    # Monocytes
    if monocytes_abs is not None and monocytes_abs < 200:
        score += 1
        breakdown["monocytes"] = {"value": monocytes_abs, "points": 1, "reason": "Monocytes < 200 cells/µL"}
    else:
        breakdown["monocytes"] = {"value": monocytes_abs, "points": 0, "reason": "Monocytes >= 200 cells/µL"}

    # Risk category (based on Carmona-Bayonas et al. validation study)
    if score == 0:
        risk_category = "Low risk (Category I)"
        complication_risk = "~1.1%"
        management = "Consider discharge with oral antibiotics after discussion with oncology."
    elif score <= 2:
        risk_category = "Intermediate risk (Category II)"
        complication_risk = "~9.4%"
        management = "Inpatient admission with IV antibiotics recommended. Not safe for outpatient management."
    else:
        risk_category = "High risk (Category III)"
        complication_risk = "~46.6%"
        management = "Inpatient admission with IV antibiotics and close monitoring required. High risk of serious complications."

    return {
        "cisne_score": score,
        "risk_category": risk_category,
        "complication_risk_7day": complication_risk,
        "management": management,
        "point_breakdown": breakdown,
    }


async def main_async(patient_id: str):
    """Main async function to compute CISNE score for a patient."""
    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Parse lab values
    lab_values = parse_lab_values(data.get("labs"))
    glucose_mg_dl = lab_values.get("glucose_mg_dl")
    monocytes_abs = lab_values.get("monocytes_abs")

    # Parse clinical context
    clinical_vars = parse_clinical_context(data.get("exams"), data.get("diagnoses"), data.get("admission"))
    ecog_ps = clinical_vars.get("ecog_ps")
    copd = clinical_vars.get("copd", False)
    cv_disease = clinical_vars.get("cv_disease", False)
    mucositis_grade = clinical_vars.get("mucositis_grade", 0)

    # Extract diabetes and steroids flags
    is_diabetic = clinical_vars.get("is_diabetic", False)
    on_steroids = clinical_vars.get("on_steroids", False)

    # Calculate CISNE
    result = calculate_cisne(
        ecog_ps=ecog_ps,
        glucose_mg_dl=glucose_mg_dl,
        copd=copd,
        cv_disease=cv_disease,
        mucositis_grade=mucositis_grade,
        monocytes_abs=monocytes_abs,
        is_diabetic=is_diabetic,
        on_steroids=on_steroids,
    )

    # Output
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Clinical Index of Stable Febrile Neutropenia (CISNE) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for CISNE calculation"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
