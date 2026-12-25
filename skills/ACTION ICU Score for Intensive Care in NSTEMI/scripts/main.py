#!/usr/bin/env python3
"""
ACTION ICU Score for Intensive Care in NSTEMI

Predicts risk of NSTEMI complications requiring ICU care in initially
stable patients with NSTEMI.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL result from MCP executor into a list of row dicts."""
    if isinstance(raw_result, list):
        rows = []
        for item in raw_result:
            if isinstance(item, dict):
                result_data = item.get("result", item)
                if isinstance(result_data, list):
                    rows.extend(result_data)
                else:
                    rows.append(result_data)
            else:
                rows.append(item)
        return rows
    elif isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            return parse_sql_result(parsed)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, dict):
        result_data = raw_result.get("result", raw_result)
        if isinstance(result_data, list):
            return result_data
        return [result_data]
    return []


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all required clinical data from the EHR database."""

    queries = {
        "age": f"""
            SELECT patient_id, gender, birth_date,
                   EXTRACT(YEAR FROM AGE(CURRENT_DATE, birth_date))::int AS calculated_age
            FROM patient_information
            WHERE patient_id = '{patient_id}';
        """,
        "vitals": f"""
            SELECT patient_id, visit_id, heart_rate, systolic_pressure, diastolic_pressure,
                   measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 5;
        """,
        "labs": f"""
            SELECT patient_id, visit_id, test_item_name, test_result, unit,
                   normal_low, normal_high, reference_range, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%troponin%'
                OR test_item_name ILIKE '%creatinine%')
            ORDER BY report_time DESC;
        """,
        "exams": f"""
            SELECT patient_id, visit_id, exam_type, exam_item_name, exam_findings,
                   exam_conclusion, medical_history, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_type ILIKE '%ECG%'
                OR exam_type ILIKE '%echo%'
                OR exam_item_name ILIKE '%ECG%'
                OR exam_item_name ILIKE '%echo%')
            ORDER BY report_time DESC;
        """,
        "diagnoses": f"""
            SELECT patient_id, visit_id, diagnosis_name, diagnosis_code,
                   diagnosis_class_name, diagnosis_source, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC;
        """,
        "admission": f"""
            SELECT patient_id, physical_examination, initial_diagnosis,
                   supplementary_diagnosis, past_medical_history, present_illness,
                   chief_complaints
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1;
        """,
    }

    results = {}
    for name, query in queries.items():
        raw_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query},
        )
        results[name] = parse_sql_result(raw_result)

    return results


def safe_float(val, default=None):
    """Safely convert a value to float."""
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def safe_int(val, default=None):
    """Safely convert a value to int."""
    f = safe_float(val, default=None)
    if f is not None:
        return int(f)
    return default


def contains_negated_keyword(text, keyword_parts):
    """Check if keyword parts appear in text but are negated (preceded by no/not/without/negative)."""
    text_lower = text.lower()
    # Check if the keyword combination exists
    all_present = all(part in text_lower for part in keyword_parts)
    if not all_present:
        return False  # Keyword not found at all
    
    # Now check if it's negated - look for negation words near the keyword
    negation_patterns = [
        r'no\s+(?:new\s+)?st[- ]?segment\s+depress',
        r'no\s+st[- ]?depress',
        r'not.*st[- ]?depress',
        r'without.*st[- ]?depress',
        r'negative.*st[- ]?depress',
        r'no\s+concordant\s+st\s+depress',
    ]
    for pattern in negation_patterns:
        if re.search(pattern, text_lower):
            return True  # Found but negated
    return False  # Found and not negated


def extract_clinical_variables(data: dict) -> dict:
    """Extract the 9 ACTION ICU Score variables from the raw EHR data."""

    variables = {
        "age": None,
        "serum_creatinine": None,
        "heart_rate": None,
        "systolic_bp": None,
        "troponin": None,
        "troponin_uln": None,
        "heart_failure_signs": False,
        "st_depression": False,
        "prior_revascularization": True,  # Default True (0 points if prior revasc)
        "chronic_lung_disease": False,
    }

    # --- Age from patient_information ---
    age_rows = data.get("age", [])
    for row in age_rows:
        if isinstance(row, dict):
            calc_age = row.get("calculated_age")
            if calc_age is not None:
                variables["age"] = safe_int(calc_age)
                break

    # --- Age from admission_record (fallback: extract from text fields) ---
    if variables["age"] is None:
        adm_rows = data.get("admission", [])
        for row in adm_rows:
            if isinstance(row, dict):
                for field in ["physical_examination", "initial_diagnosis", "present_illness", "chief_complaints"]:
                    text = row.get(field, "") or ""
                    # Look for age patterns like "62-year-old"
                    age_match = re.search(r'(\d{1,3})[- ]year[- ]old', text, re.IGNORECASE)
                    if age_match:
                        variables["age"] = int(age_match.group(1))
                        break
                if variables["age"] is not None:
                    break

    # --- Vitals: heart rate, systolic BP ---
    vitals_rows = data.get("vitals", [])
    for row in vitals_rows:
        if isinstance(row, dict):
            hr = row.get("heart_rate")
            sbp = row.get("systolic_pressure")
            if hr is not None and variables["heart_rate"] is None:
                variables["heart_rate"] = safe_float(hr)
            if sbp is not None and variables["systolic_bp"] is None:
                variables["systolic_bp"] = safe_float(sbp)
            if variables["heart_rate"] is not None and variables["systolic_bp"] is not None:
                break

    # --- Labs: troponin (with ULN) and creatinine ---
    labs_rows = data.get("labs", [])
    for row in labs_rows:
        if isinstance(row, dict):
            test_name = (row.get("test_item_name") or "").lower()
            test_result = row.get("test_result")
            normal_high = row.get("normal_high")

            if "troponin" in test_name and variables["troponin"] is None:
                variables["troponin"] = safe_float(test_result)
                variables["troponin_uln"] = safe_float(normal_high)

            if "creatinine" in test_name and "clearance" not in test_name and variables["serum_creatinine"] is None:
                variables["serum_creatinine"] = safe_float(test_result)

    # --- Exams: ECG for ST depression, heart failure signs ---
    exams_rows = data.get("exams", [])
    for row in exams_rows:
        if isinstance(row, dict):
            exam_type = (row.get("exam_type") or "").lower()
            exam_item = (row.get("exam_item_name") or "").lower()
            findings = (row.get("exam_findings") or "").lower()
            conclusion = (row.get("exam_conclusion") or "").lower()
            medical_history = (row.get("medical_history") or "").lower()

            # Check for ST depression in ECG (with negation handling)
            if "ecg" in exam_type or "ecg" in exam_item:
                for text in [findings, conclusion]:
                    if "st" in text and "depress" in text:
                        if not contains_negated_keyword(text, ["st", "depress"]):
                            variables["st_depression"] = True

            # Check for heart failure signs in echo or exam findings
            hf_keywords_findings = ["rales", "jvd", "jugular venous disten", "s3",
                                    "pulmonary congestion", "killip", "heart failure",
                                    "dyspnea", "orthopnea", "crackles", "bibasilar"]
            hf_keywords_conclusion = ["heart failure", "systolic dysfunction", "killip",
                                      "lvef"]

            for kw in hf_keywords_findings:
                if kw in findings:
                    variables["heart_failure_signs"] = True
                    break
            for kw in hf_keywords_conclusion:
                if kw in conclusion:
                    variables["heart_failure_signs"] = True
                    break

            # Check medical history for prior revascularization
            # Use regex to detect negated revascularization patterns
            neg_revasc_patterns = [
                r'no\s+(?:prior\s+)?(?:known\s+)?(?:obstructive\s+)?cad\s+or\s+revascularization',
                r'no\s+(?:prior\s+)?revascularization',
                r'no\s+(?:prior\s+)?pci',
                r'no\s+(?:prior\s+)?cabg',
                r'no\s+(?:known\s+)?cad',
            ]
            pos_revasc_patterns = ["revascularization", "pci", "cabg", "stent", "angioplasty"]
            negated = any(re.search(p, medical_history) for p in neg_revasc_patterns)
            if negated:
                variables["prior_revascularization"] = False
            elif any(kw in medical_history for kw in pos_revasc_patterns):
                variables["prior_revascularization"] = True

    # --- Admission record: heart failure signs, age, prior revascularization ---
    adm_rows = data.get("admission", [])
    for row in adm_rows:
        if isinstance(row, dict):
            phys_exam = (row.get("physical_examination") or "").lower()
            init_diag = (row.get("initial_diagnosis") or "").lower()
            supp_diag = (row.get("supplementary_diagnosis") or "").lower()
            pmh = (row.get("past_medical_history") or "").lower()
            pi = (row.get("present_illness") or "").lower()
            cc = (row.get("chief_complaints") or "").lower()

            # Heart failure signs from admission record
            hf_keywords_adm = ["jvd", "jugular venous disten", "rales", "crackles",
                               "bibasilar", "heart failure", "killip", "s3",
                               "pulmonary congestion", "dyspnea", "orthopnea",
                               "pulmonary edema"]
            for text in [phys_exam, init_diag, supp_diag]:
                for kw in hf_keywords_adm:
                    if kw in text:
                        variables["heart_failure_signs"] = True
                        break

            # Age from admission text (fallback)
            if variables["age"] is None:
                for text in [phys_exam, init_diag, pi, cc]:
                    age_match = re.search(r'(\d{1,3})[- ]year[- ]old', text, re.IGNORECASE)
                    if age_match:
                        variables["age"] = int(age_match.group(1))
                        break

            # Prior revascularization from admission record
            neg_revasc_patterns = [
                r'no\s+(?:prior\s+)?(?:known\s+)?(?:obstructive\s+)?cad\s+or\s+revascularization',
                r'no\s+(?:prior\s+)?revascularization',
                r'no\s+(?:prior\s+)?pci',
                r'no\s+(?:prior\s+)?cabg',
                r'no\s+(?:known\s+)?cad',
            ]
            pos_revasc_keywords = ["revascularization", "pci", "cabg", "stent", "angioplasty"]
            for text in [pmh, pi]:
                negated = any(re.search(p, text) for p in neg_revasc_patterns)
                if negated:
                    variables["prior_revascularization"] = False
                elif any(kw in text for kw in pos_revasc_keywords):
                    variables["prior_revascularization"] = True

            # Chronic lung disease from admission record
            for text in [pmh, pi]:
                if any(kw in text for kw in ["copd", "chronic obstructive pulmonary",
                                             "chronic lung", "emphysema", "chronic bronchitis"]):
                    variables["chronic_lung_disease"] = True
                if "no chronic lung" in text or "no copd" in text:
                    variables["chronic_lung_disease"] = False

    # --- Diagnoses: heart failure, prior revascularization, chronic lung disease ---
    diag_rows = data.get("diagnoses", [])
    for row in diag_rows:
        if isinstance(row, dict):
            diag_name = (row.get("diagnosis_name") or "").lower()
            diag_code = (row.get("diagnosis_code") or "").lower()

            # Heart failure
            if "heart failure" in diag_name or "killip" in diag_name:
                variables["heart_failure_signs"] = True
            if diag_code and diag_code.startswith("i50"):
                variables["heart_failure_signs"] = True

            # Prior revascularization (PCI/CABG)
            if any(kw in diag_name for kw in ["pci", "cabg", "revascularization"]):
                variables["prior_revascularization"] = True
            if diag_code and (diag_code.startswith("z95") or diag_code.startswith("z98.6")):
                variables["prior_revascularization"] = True

            # Chronic lung disease
            if any(kw in diag_name for kw in ["copd", "chronic obstructive pulmonary",
                                               "chronic lung", "emphysema", "chronic bronchitis"]):
                variables["chronic_lung_disease"] = True
            if diag_code and (diag_code.startswith("j44") or diag_code.startswith("j43")):
                variables["chronic_lung_disease"] = True

    return variables


def calculate_action_icu_score(variables: dict) -> dict:
    """Calculate the ACTION ICU Score based on extracted clinical variables."""

    score = 0
    score_breakdown = []

    # Age
    age = variables.get("age")
    if age is not None:
        if age >= 70:
            score += 1
            score_breakdown.append(f"Age {age} (>=70): +1")
        else:
            score_breakdown.append(f"Age {age} (<70): +0")

    # Serum creatinine
    creatinine = variables.get("serum_creatinine")
    if creatinine is not None:
        if creatinine >= 1.1:
            score += 1
            score_breakdown.append(f"Creatinine {creatinine} mg/dL (>=1.1): +1")
        else:
            score_breakdown.append(f"Creatinine {creatinine} mg/dL (<1.1): +0")

    # Heart rate
    hr = variables.get("heart_rate")
    if hr is not None:
        if hr >= 100:
            score += 3
            score_breakdown.append(f"Heart rate {hr} bpm (>=100): +3")
        elif hr >= 85:
            score += 1
            score_breakdown.append(f"Heart rate {hr} bpm (85-100): +1")
        else:
            score_breakdown.append(f"Heart rate {hr} bpm (<85): +0")

    # Systolic blood pressure
    sbp = variables.get("systolic_bp")
    if sbp is not None:
        if sbp < 125:
            score += 3
            score_breakdown.append(f"SBP {sbp} mmHg (<125): +3")
        elif sbp < 145:
            score += 1
            score_breakdown.append(f"SBP {sbp} mmHg (125-145): +1")
        else:
            score_breakdown.append(f"SBP {sbp} mmHg (>=145): +0")

    # Troponin ratio
    troponin = variables.get("troponin")
    troponin_uln = variables.get("troponin_uln")
    if troponin is not None and troponin_uln is not None and troponin_uln > 0:
        ratio = troponin / troponin_uln
        if ratio >= 12:
            score += 2
            score_breakdown.append(f"Troponin/ULN ratio {ratio:.1f} (>=12): +2")
        else:
            score_breakdown.append(f"Troponin/ULN ratio {ratio:.1f} (<12): +0")

    # Signs/symptoms of heart failure
    hf = variables.get("heart_failure_signs", False)
    if hf:
        score += 5
        score_breakdown.append("Heart failure signs/symptoms (Yes): +5")
    else:
        score_breakdown.append("Heart failure signs/symptoms (No): +0")

    # ST segment depression on ECG
    st_dep = variables.get("st_depression", False)
    if st_dep:
        score += 1
        score_breakdown.append("ST segment depression on ECG (Yes): +1")
    else:
        score_breakdown.append("ST segment depression on ECG (No): +0")

    # Prior revascularization
    prior_revasc = variables.get("prior_revascularization", True)
    if not prior_revasc:
        score += 1
        score_breakdown.append("Prior revascularization (No): +1")
    else:
        score_breakdown.append("Prior revascularization (Yes): +0")

    # Chronic lung disease
    cld = variables.get("chronic_lung_disease", False)
    if cld:
        score += 2
        score_breakdown.append("Chronic lung disease (Yes): +2")
    else:
        score_breakdown.append("Chronic lung disease (No): +0")

    # Risk categorization
    if score <= 4:
        risk_category = "Low"
        risk_description = "May be considered for admission outside of an ICU setting."
    elif score <= 8:
        risk_category = "Intermediate"
        risk_description = "ICU admission should be strongly considered; individualize based on institutional resources."
    else:
        risk_category = "High"
        risk_description = "Early admission to the ICU recommended; significant probability of complications requiring intensive care."

    return {
        "action_icu_score": score,
        "score_breakdown": score_breakdown,
        "risk_category": risk_category,
        "risk_description": risk_description,
        "clinical_variables": variables,
    }


async def main(patient_id: str):
    """Main entry point for the ACTION ICU Score calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Fetch patient data from EHR
        data = await fetch_patient_data(manager, patient_id)

        # Step 2: Extract clinical variables
        variables = extract_clinical_variables(data)

        # Step 3: Calculate ACTION ICU Score
        result = calculate_action_icu_score(variables)

        # Step 4: Output result
        print("=" * 60)
        print("ACTION ICU Score for Intensive Care in NSTEMI")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}\n")
        print("Score Breakdown:")
        for item in result["score_breakdown"]:
            print(f"  - {item}")
        print(f"\nTotal ACTION ICU Score: {result['action_icu_score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Interpretation: {result['risk_description']}")
        print("=" * 60)

        # Also output as JSON for programmatic use
        json_output = {
            "patient_id": patient_id,
            "calculator": "ACTION ICU Score for Intensive Care in NSTEMI",
            "action_icu_score": result["action_icu_score"],
            "risk_category": result["risk_category"],
            "risk_description": result["risk_description"],
            "score_breakdown": result["score_breakdown"],
            "clinical_variables_used": result["clinical_variables"],
        }
        print("\nJSON Output:")
        print(json.dumps(json_output, indent=2, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate ACTION ICU Score for Intensive Care in NSTEMI"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))