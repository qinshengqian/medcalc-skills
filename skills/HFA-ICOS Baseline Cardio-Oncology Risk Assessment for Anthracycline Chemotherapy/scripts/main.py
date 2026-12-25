#!/usr/bin/env python3
"""
HFA-ICOS Baseline Cardio-Oncology Risk Assessment for Anthracycline Chemotherapy

Stratifies cardiotoxicity risk in cancer patients scheduled to receive
anthracycline-based chemotherapy using the HFA-ICOS risk assessment tool.

Reference:
  Lyon AR, López-Fernández T, et al. 2022 ESC Guidelines on cardio-oncology.
  Eur Heart J. 2022;43(41):4229-4361.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import date

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of dicts.

    The MCP SQL executor returns data in the format:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    
    This function extracts the actual data rows from the nested structure.
    """
    if result is None:
        return []
    
    # If string, parse as JSON first
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    
    # If it's a list, process each element
    if isinstance(result, list):
        rows = []
        for item in result:
            if isinstance(item, dict):
                # Check for SQL executor wrapper format
                if "result" in item and isinstance(item["result"], list):
                    rows.extend(item["result"])
                else:
                    rows.append(item)
            elif isinstance(item, list):
                rows.extend(item)
            else:
                rows.append(item)
        return rows
    
    # If it's a dict, check for wrapper
    if isinstance(result, dict):
        if "result" in result and isinstance(result["result"], list):
            return result["result"]
        return [result]
    
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    patient_data = parse_mcp_result(patient_result)

    # Query admission records for medical history
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, personal_history, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    admission_data = parse_mcp_result(admission_result)

    # Query diagnostic records
    diagnosis_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_source, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    diagnosis_data = parse_mcp_result(diagnosis_result)

    # Query echocardiogram report
    echo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_item_name ILIKE '%echocardi%'
                   OR exam_type ILIKE '%cardiac%'
                   OR exam_method ILIKE '%ultrasound%')
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    echo_data = parse_mcp_result(echo_result)

    # Query cardiac biomarkers (troponin, BNP, NT-proBNP)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high,
                   reference_range, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%troponin%'
                   OR test_item_name ILIKE '%bnp%'
                   OR test_item_name ILIKE '%nt-probnp%'
                   OR test_item_name ILIKE '%ntprobnp%')
            ORDER BY report_time DESC NULLS LAST
            """
        },
    )
    lab_data = parse_mcp_result(lab_result)

    # Query BMI-related info
    bmi_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT personal_history, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    bmi_data = parse_mcp_result(bmi_result)

    # Query vital_signs for height and weight (to compute BMI)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, height, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    vs_data = parse_mcp_result(vs_result)

    # Query visit_inpatient for patient age
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    visit_data = parse_mcp_result(visit_result)

    await manager.cleanup()

    return {
        "patient": patient_data,
        "admission": admission_data,
        "diagnoses": diagnosis_data,
        "echo": echo_data,
        "labs": lab_data,
        "bmi_info": bmi_data,
        "visit": visit_data,
        "vital_signs": vs_data,
    }


def parse_lvef(echo_text: str) -> int:
    """Extract LVEF value from echocardiogram text."""
    if not echo_text:
        return None
    # Look for patterns like "LVEF 58%" or "ejection fraction of 58%" or "LVEF 58 %"
    patterns = [
        r'LVEF\s*(\d+)\s*%',
        r'ejection\s+fraction\s+(?:of\s+)?(\d+)\s*%',
        r'EF\s*(\d+)\s*%',
        r'LVEF.*?(\d+)\s*%',
    ]
    for pattern in patterns:
        match = re.search(pattern, echo_text, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def parse_bmi(text: str) -> float:
    """Extract BMI value from text."""
    if not text:
        return None
    match = re.search(r'BMI\s*(\d+\.?\d*)', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    return None


def parse_age(text: str) -> int:
    """Extract age from text."""
    if not text:
        return None
    match = re.search(r'(\d+)-year-old', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def is_biomarker_elevated(test_name: str, test_result: str, abnormal_flag: str) -> bool:
    """Determine if a cardiac biomarker is elevated."""
    if abnormal_flag and abnormal_flag.upper() in ['H', 'HH']:
        return True
    return False


def calculate_hfa_icos_score(patient_data: dict) -> dict:
    """
    Calculate the HFA-ICOS Baseline Cardio-Oncology Risk Score
    for Anthracycline Chemotherapy.
    """
    score = 0
    details = {}

    # ---- Extract data ----
    admission = patient_data.get("admission", [])
    diagnoses = patient_data.get("diagnoses", [])
    echo = patient_data.get("echo", [])
    labs = patient_data.get("labs", [])
    bmi_info = patient_data.get("bmi_info", [])
    patient = patient_data.get("patient", [])

    # Combine text sources for parsing
    combined_text = ""
    for rec in (admission + bmi_info):
        if isinstance(rec, dict):
            for key in ["past_medical_history", "personal_history", "document_content"]:
                val = rec.get(key, "")
                if val:
                    combined_text += " " + str(val)

    # ---- Age ----
    age = None
    # Try to extract from document content
    age = parse_age(combined_text)
    # Try visit_inpatient patient_age
    if age is None:
        visit = patient_data.get("visit", [])
        for rec in visit:
            if isinstance(rec, dict) and rec.get("patient_age") is not None:
                age_val = rec["patient_age"]
                age_unit = str(rec.get("patient_age_unit", "")).lower()
                if age_unit in ["years", "year", "yr", "y"] or (isinstance(age_val, (int, float)) and age_val > 10):
                    age = int(age_val)
                break
    # Try examination report age
    if age is None and echo:
        for rec in echo:
            if isinstance(rec, dict) and rec.get("patient_age"):
                age = int(rec["patient_age"])
                break
    # Try birth_date
    if age is None and patient:
        for rec in patient:
            if isinstance(rec, dict) and rec.get("birth_date"):
                birth = rec["birth_date"]
                if isinstance(birth, str):
                    age = (date.today() - date.fromisoformat(birth)).days // 365
                break

    if age is not None:
        if age >= 80:
            age_points = 2
        elif 65 <= age <= 79:
            age_points = 1
        else:
            age_points = 0
    else:
        age_points = 0
    score += age_points
    details["age"] = {"value": age, "points": age_points}

    # ---- Previous Cardiovascular Disease ----
    cvd_conditions = {
        "heart_failure_or_cardiomyopathy": False,
        "severe_valvular_disease": False,
        "mi_or_revascularization": False,
        "stable_angina": False,
    }

    text_lower = combined_text.lower()
    diagnosis_names = [str(d.get("diagnosis_name", "")).lower() for d in diagnoses if isinstance(d, dict)]
    all_clinical_text = text_lower + " " + " ".join(diagnosis_names)

    # Helper: extract negated spans from text
    # A negated span starts with "no " or "no known " and extends to the next
    # sentence boundary (. ; ! ?) or end of string.
    def get_negated_spans(text):
        """Return list of substrings that are negated by a preceding 'no'/'no known'."""
        import re as _re
        spans = []
        # Match patterns: "no [known] <list of conditions>" up to sentence end
        for m in _re.finditer(r'\bno(?:\s+known)?\s+([^.!?;]+)', text, _re.IGNORECASE):
            spans.append(m.group(0).lower())
        return spans

    negated_spans = get_negated_spans(all_clinical_text)

    def is_negated(keyword):
        """Check if a keyword appears within a negated span."""
        for span in negated_spans:
            if keyword in span:
                return True
        return False

    # Check for heart failure or cardiomyopathy
    hf_keywords = ["heart failure", "cardiomyopathy", "lv dysfunction"]
    if any(kw in all_clinical_text for kw in hf_keywords):
        if not any(is_negated(kw) for kw in hf_keywords if kw in all_clinical_text):
            cvd_conditions["heart_failure_or_cardiomyopathy"] = True
    # Check for severe valvular disease
    vd_keywords = ["severe valvular", "severe aortic", "severe mitral", "significant valvular"]
    if any(kw in all_clinical_text for kw in vd_keywords):
        if not any(is_negated(kw) for kw in vd_keywords if kw in all_clinical_text):
            cvd_conditions["severe_valvular_disease"] = True
    # Check for MI or revascularization
    mi_keywords = ["myocardial infarction", "pci", "cabg", "coronary revascularis"]
    if any(kw in all_clinical_text for kw in mi_keywords):
        if not any(is_negated(kw) for kw in mi_keywords if kw in all_clinical_text):
            cvd_conditions["mi_or_revascularization"] = True
    # Check for stable angina
    ang_keywords = ["stable angina", "angina pectoris"]
    if any(kw in all_clinical_text for kw in ang_keywords):
        if not any(is_negated(kw) for kw in ang_keywords if kw in all_clinical_text):
            cvd_conditions["stable_angina"] = True

    cvd_points = sum(1 for v in cvd_conditions.values() if v)
    score += cvd_points
    details["previous_cvd"] = {"conditions": cvd_conditions, "points": cvd_points}

    # ---- Baseline LVEF ----
    lvef = None
    for rec in echo:
        if isinstance(rec, dict):
            for key in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
                val = rec.get(key, "")
                if val:
                    lvef = parse_lvef(str(val))
                    if lvef is not None:
                        break
            if lvef is not None:
                break

    if lvef is not None:
        if lvef < 50:
            lvef_points = 2
        elif 50 <= lvef <= 54:
            lvef_points = 1
        else:
            lvef_points = 0
    else:
        lvef_points = 0
    score += lvef_points
    details["lvef"] = {"value": lvef, "points": lvef_points}

    # ---- Cardiac Biomarkers ----
    elevated_troponin = False
    elevated_bnp = False

    for rec in labs:
        if not isinstance(rec, dict):
            continue
        test_name = str(rec.get("test_item_name", "")).lower()
        test_result = str(rec.get("test_result", ""))
        abnormal_flag = str(rec.get("abnormal_flag", ""))

        if "troponin" in test_name:
            elevated_troponin = is_biomarker_elevated(test_name, test_result, abnormal_flag)
        if "bnp" in test_name or "nt-probnp" in test_name or "ntprobnp" in test_name:
            elevated_bnp = is_biomarker_elevated(test_name, test_result, abnormal_flag)

    biomarker_points = int(elevated_troponin) + int(elevated_bnp)
    score += biomarker_points
    details["cardiac_biomarkers"] = {
        "elevated_troponin": elevated_troponin,
        "elevated_bnp_or_ntprobnp": elevated_bnp,
        "points": biomarker_points,
    }

    # ---- Cardiovascular Risk Factors ----
    hypertension = False
    diabetes = False
    ckd = False

    for d in diagnoses:
        if isinstance(d, dict):
            dname = str(d.get("diagnosis_name", "")).lower()
            if "hypertension" in dname:
                hypertension = True
            if "diabetes" in dname:
                diabetes = True
            if "chronic kidney" in dname or "ckd" in dname:
                ckd = True

    # Also check text (using is_negated for proper list-based negation handling)
    if "hypertension" in all_clinical_text and not hypertension:
        if not is_negated("hypertension"):
            hypertension = True
    if "diabetes" in all_clinical_text and not diabetes:
        if not is_negated("diabetes"):
            diabetes = True
    if ("chronic kidney" in all_clinical_text or "ckd" in all_clinical_text) and not ckd:
        if not is_negated("chronic kidney") and not is_negated("ckd"):
            ckd = True

    cv_risk_points = int(hypertension) + int(diabetes) + int(ckd)
    score += cv_risk_points
    details["cv_risk_factors"] = {
        "hypertension": hypertension,
        "diabetes_mellitus": diabetes,
        "chronic_kidney_disease": ckd,
        "points": cv_risk_points,
    }

    # ---- Previous Cardiotoxic Cancer Treatment ----
    prev_anthracycline = any(kw in all_clinical_text for kw in ["previous anthracycline", "prior anthracycline", "prior doxorubicin"])
    prev_radiation = any(kw in all_clinical_text for kw in ["prior radiotherapy", "previous radiation", "left chest radiation", "mediastinal radiation", "chest radiation"])
    prev_chemo = any(kw in all_clinical_text for kw in ["previous chemotherapy", "prior chemotherapy", "previous non-anthracycline"])

    # Negation - check for explicit denials of prior chemo/radiation
    # Method 1: Check specific negation phrases
    negation_phrases = [
        "no prior chemotherapy", "no prior chemo", "no previous chemotherapy", "no previous chemo",
        "no prior radiotherapy", "no previous radiotherapy", "no prior radiation", "no previous radiation",
        "no prior anthracycline", "no previous anthracycline", "no anthracycline exposure",
        "no chest radiation", "no mediastinal radiation", "no chest/mediastinal radiation",
    ]
    # Method 2: Check for negation with intervening words
    negation_context_patterns = [
        r"no\s+(?:history\s+of\s+)?(?:heart[^.]*?,\s*)?prior\s+chemo",
        r"no\s+(?:history\s+of\s+)?(?:heart[^.]*?,\s*)?prior\s+chemotherapy",
        r"no\s+(?:history\s+of\s+)?(?:[^.]*?\s+)?prior\s+chemo(?:therapy)?",
        r"no\s+(?:history\s+of\s+)?(?:[^.]*?\s+)?prior\s+radiotherapy",
        r"no\s+(?:prior\s+)?anthracycline\s+exposure",
        r"no\s+(?:prior\s+)?(?:chest|mediastinal)\s+radiation",
        r"no\s+(?:prior\s+)?(?:chest/mediastinal)\s+radiation",
    ]
    negated = any(phrase in all_clinical_text for phrase in negation_phrases)
    if not negated:
        negated = any(re.search(pat, all_clinical_text) for pat in negation_context_patterns)

    # Method 3: Use the is_negated function (which handles broader negation spans like
    # "No prior anthracycline exposure or chest/mediastinal radiation.")
    if not negated:
        anthracycline_keywords = ["prior anthracycline", "previous anthracycline", "anthracycline exposure", "prior doxorubicin"]
        radiation_keywords = ["mediastinal radiation", "chest radiation", "left chest radiation", "prior radiotherapy", "previous radiation"]
        chemo_keywords = ["prior chemotherapy", "previous chemotherapy", "prior chemo", "previous chemo"]
        if any(is_negated(kw) for kw in anthracycline_keywords if kw in all_clinical_text):
            prev_anthracycline = False
            negated = True
        if any(is_negated(kw) for kw in radiation_keywords if kw in all_clinical_text):
            prev_radiation = False
            negated = True
        if any(is_negated(kw) for kw in chemo_keywords if kw in all_clinical_text):
            prev_chemo = False
            negated = True

    if negated and prev_anthracycline:
        prev_anthracycline = False
    if negated and prev_radiation:
        prev_radiation = False
    if negated and prev_chemo:
        prev_chemo = False

    prev_tx_points = int(prev_anthracycline) + int(prev_radiation) + int(prev_chemo)
    score += prev_tx_points
    details["prior_cardiotoxic_tx"] = {
        "previous_anthracycline_exposure": prev_anthracycline,
        "prior_left_chest_mediastinal_radiation": prev_radiation,
        "previous_non_anthracycline_chemotherapy": prev_chemo,
        "points": prev_tx_points,
    }

    # ---- Lifestyle Risk Factors ----
    smoking = False
    obesity = False

    # Check smoking - HFA-ICOS: "Current smoker or significant smoking history"
    # Significant smoking history includes former smokers with pack-year history
    smoking_keywords = [
        "current smoker", "significant smoking", "smoking history",
        "former smoker", "nicotine dependence", "ex-smoker",
        "history of smoking", "pack-year", "pack year",
    ]
    if any(kw in all_clinical_text for kw in smoking_keywords):
        smoking = True
    # Also check diagnostic records for smoking/nicotine
    if not smoking:
        for d in diagnoses:
            if isinstance(d, dict):
                dname = str(d.get("diagnosis_name", "")).lower()
                if any(kw in dname for kw in ["nicotine dependence", "smoker", "smoking", "tobacco"]):
                    smoking = True
                    break
    # Check for never smoker / non-smoker
    if "never smoker" in all_clinical_text or "non-smoker" in all_clinical_text or "no smoking" in all_clinical_text:
        smoking = False

    # Check BMI / obesity - multiple sources
    bmi = None

    # Source 1: Parse BMI from text (admission records + diagnostic names)
    all_text_with_dx = combined_text + " " + " ".join(diagnosis_names)
    bmi = parse_bmi(all_text_with_dx)

    # Source 2: Compute BMI from vital_signs height/weight
    vs_data = patient_data.get("vital_signs", [])
    if bmi is None:
        for rec in vs_data:
            if isinstance(rec, dict):
                try:
                    h = float(rec.get("height", 0))
                    w = float(rec.get("weight", 0))
                    if h > 0 and w > 0:
                        bmi = round(w / ((h / 100) ** 2), 1)
                        break
                except (ValueError, TypeError):
                    pass

    # Source 3: Check for obesity diagnosis
    obesity_dx = any("obesity" in dname for dname in diagnosis_names)

    if (bmi is not None and bmi > 30) or obesity_dx:
        obesity = True

    lifestyle_points = int(smoking) + int(obesity)
    score += lifestyle_points
    details["lifestyle_risk_factors"] = {
        "current_smoker_or_significant_smoking_history": smoking,
        "obesity_bmi_gt30": obesity,
        "bmi": bmi,
        "points": lifestyle_points,
    }

    # ---- Risk Category ----
    if score == 0:
        risk_category = "Low risk"
    elif score <= 2:
        risk_category = "Medium risk"
    elif score <= 4:
        risk_category = "High risk"
    else:
        risk_category = "Very high risk"

    # ---- Anthracycline Dose Consideration ----
    dose_note = None
    if "doxorubicin" in all_clinical_text or "r-chop" in all_clinical_text or "anthracycline" in all_clinical_text:
        dose_note = ("Planned anthracycline-based regimen detected. "
                     "Total cumulative doxorubicin dose ≥250 mg/m² independently increases cardiotoxicity risk.")

    result = {
        "calculator": "HFA-ICOS Baseline Cardio-Oncology Risk Assessment for Anthracycline Chemotherapy",
        "score": score,
        "risk_category": risk_category,
        "details": details,
    }
    if dose_note:
        result["dose_consideration"] = dose_note

    return result


async def main(patient_id: str):
    """Main function to calculate HFA-ICOS risk score."""
    # Fetch patient data
    patient_data = await fetch_patient_data(patient_id)

    # Calculate HFA-ICOS score
    result = calculate_hfa_icos_score(patient_data)

    # Output
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="HFA-ICOS Baseline Cardio-Oncology Risk Assessment for Anthracycline Chemotherapy"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database",
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
