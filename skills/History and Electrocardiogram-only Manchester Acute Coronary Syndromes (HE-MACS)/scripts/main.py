#!/usr/bin/env python3
"""
HE-MACS (History and Electrocardiogram-only Manchester Acute Coronary Syndromes) Calculator

Calculates the HE-MACS score for risk stratification of ACS using only history and ECG findings.
No cardiac biomarkers (troponin) are required.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import asyncio
import argparse
import json
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> dict:
    """Parse MCP result to extract the jsonb_build_object data."""

    def deep_parse(obj):
        """Recursively parse and navigate the MCP result structure."""
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except json.JSONDecodeError:
                return obj

        if isinstance(obj, dict):
            if "jsonb_build_object" in obj:
                val = obj["jsonb_build_object"]
                if isinstance(val, str):
                    return json.loads(val)
                return val
            if "result" in obj:
                return deep_parse(obj["result"])
            return obj

        if isinstance(obj, list) and len(obj) > 0:
            for item in obj:
                parsed = deep_parse(item)
                if isinstance(parsed, dict) and "patient" in parsed:
                    return parsed
            return deep_parse(obj[0])

        return obj

    try:
        data = deep_parse(result)
        if isinstance(data, list) and len(data) > 0:
            for item in data:
                if isinstance(item, dict) and "patient" in item:
                    data = item
                    break
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
        print(f"ERROR: Failed to parse result: {e}")
        return {}


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""

    query = f"""
    SELECT jsonb_build_object(
        'patient', jsonb_build_object(
            'patient_id', p.patient_id,
            'gender', p.gender,
            'birth_date', p.birth_date
        ),
        'vitals', (
            SELECT jsonb_agg(jsonb_build_object(
                'systolic_pressure', v.systolic_pressure,
                'diastolic_pressure', v.diastolic_pressure,
                'measure_time', v.measure_time
            ) ORDER BY v.measure_time DESC)
            FROM vital_signs v
            WHERE v.patient_id = p.patient_id
        ),
        'exams', (
            SELECT jsonb_agg(jsonb_build_object(
                'exam_type', e.exam_type,
                'exam_item_name', e.exam_item_name,
                'exam_findings', e.exam_findings,
                'exam_conclusion', e.exam_conclusion,
                'medical_history', e.medical_history,
                'patient_age', e.patient_age,
                'intact_exam_report', e.intact_exam_report,
                'report_time', e.report_time
            ) ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'diagnoses', (
            SELECT jsonb_agg(jsonb_build_object(
                'diagnosis_name', d.diagnosis_name,
                'diagnosis_class_name', d.diagnosis_class_name,
                'main_flag', d.main_flag
            ) ORDER BY d.diagnosis_time DESC)
            FROM diagnostic_record d
            WHERE d.patient_id = p.patient_id
        ),
        'admission', (
            SELECT jsonb_build_object(
                'chief_complaints', a.chief_complaints,
                'present_illness', a.present_illness,
                'past_medical_history', a.past_medical_history,
                'personal_history', a.personal_history,
                'physical_examination', a.physical_examination,
                'admission_diagnosis', a.admission_diagnosis
            )
            FROM admission_record a
            WHERE a.patient_id = p.patient_id
            ORDER BY a.admission_time DESC
            LIMIT 1
        )
    )
    FROM patient_information p
    WHERE p.patient_id = '{patient_id}';
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    data = parse_mcp_result(result)

    if not isinstance(data, dict) or "patient" not in data:
        print(f"ERROR: Parsed data does not contain patient info")
        return {}

    return data


def is_negated(text, keyword):
    """Check if a keyword is negated in the given text."""
    negation_patterns = [
        "no ", "not ", "denies ", "denied ", "without ",
        "negative for ", "absent", "no known ", "no evidence of "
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


def extract_he_macs_variables(data: dict) -> dict:
    """Extract HE-MACS variables from EHR data."""

    patient = data.get("patient", {})
    vitals = data.get("vitals", []) or []
    exams = data.get("exams", []) or []
    diagnoses = data.get("diagnoses", []) or []
    admission = data.get("admission", {}) or {}

    # Age: try exam report first, then calculate from birth_date
    age = None
    for exam in exams:
        if exam.get("patient_age") is not None:
            try:
                age = int(exam["patient_age"])
            except (ValueError, TypeError):
                pass
            break

    if age is None and patient.get("birth_date"):
        try:
            birth = datetime.strptime(str(patient["birth_date"]), "%Y-%m-%d")
            age = (datetime.now() - birth).days // 365
        except ValueError:
            pass

    # Sex
    sex = patient.get("gender", "").strip().lower()

    # Systolic BP: take the most recent
    systolic_bp = None
    for v in vitals:
        sp = v.get("systolic_pressure")
        if sp is not None:
            try:
                systolic_bp = int(sp)
                break
            except (ValueError, TypeError):
                continue

    # Acute ECG ischemia
    ekg_ischemia = False
    ischemia_keywords = [
        "ischemia", "st-segment depression", "st depression",
        "st-segment elevation", "st elevation", "t-wave inversion",
        "twave inversion", "acute ischemia", "myocardial ischemia"
    ]
    for exam in exams:
        exam_type = (exam.get("exam_type", "") or "").lower()
        exam_item = (exam.get("exam_item_name", "") or "").lower()
        if "ecg" in exam_type or "electrocardiogram" in exam_type or "ecg" in exam_item or "12-lead" in exam_item:
            findings = (exam.get("exam_findings", "") or "").lower()
            conclusion = (exam.get("exam_conclusion", "") or "").lower()
            combined_text = findings + " " + conclusion
            for kw in ischemia_keywords:
                if kw in combined_text:
                    ekg_ischemia = True
                    break
        if ekg_ischemia:
            break

    # Collect all text fields for symptom extraction
    all_text_fields = []
    for exam in exams:
        all_text_fields.append((exam.get("medical_history", "") or "").lower())
        all_text_fields.append((exam.get("exam_findings", "") or "").lower())
        all_text_fields.append((exam.get("intact_exam_report", "") or "").lower())

    # Add admission record text fields
    all_text_fields.append((admission.get("chief_complaints", "") or "").lower())
    all_text_fields.append((admission.get("present_illness", "") or "").lower())
    all_text_fields.append((admission.get("past_medical_history", "") or "").lower())
    all_text_fields.append((admission.get("personal_history", "") or "").lower())
    all_text_fields.append((admission.get("physical_examination", "") or "").lower())
    all_text_fields.append((admission.get("admission_diagnosis", "") or "").lower())

    # Sweating
    sweating = False
    sweating_keywords = ["diaphoresis", "diaphoretic", "sweating", "perspiration"]
    for text in all_text_fields:
        for kw in sweating_keywords:
            if kw in text and not is_negated(text, kw):
                sweating = True
                break
        if sweating:
            break

    # Vomiting
    vomiting = False
    vomiting_keywords = ["vomiting", "vomit", "emesis"]
    for text in all_text_fields:
        for kw in vomiting_keywords:
            if kw in text and not is_negated(text, kw):
                vomiting = True
                break
        if vomiting:
            break

    # Pain radiating to right arm or shoulder
    pain_radiation_right = False
    right_arm_keywords = [
        "right arm", "right shoulder", "radiating to the right",
        "radiation to right", "radiates to right", "radiation to the right"
    ]
    for text in all_text_fields:
        for kw in right_arm_keywords:
            if kw in text and not is_negated(text, kw):
                pain_radiation_right = True
                break
        if pain_radiation_right:
            break

    # Smoking status
    tobacco_smoker = False
    smoking_keywords = ["tobacco", "smoker", "smoking", "cigarette", "nicotine"]
    for text in all_text_fields:
        for kw in smoking_keywords:
            if kw in text and not is_negated(text, kw):
                tobacco_smoker = True
                break
        if tobacco_smoker:
            break

    if not tobacco_smoker:
        for diag in diagnoses:
            diag_name = (diag.get("diagnosis_name", "") or "").lower()
            for kw in smoking_keywords:
                if kw in diag_name:
                    tobacco_smoker = True
                    break
            if tobacco_smoker:
                break

    return {
        "age": age,
        "sex": sex,
        "systolic_bp": systolic_bp,
        "sweating": sweating,
        "ekg_ischemia": ekg_ischemia,
        "pain_radiation_right": pain_radiation_right,
        "vomiting": vomiting,
        "tobacco_smoker": tobacco_smoker
    }


def calculate_he_macs(variables: dict) -> dict:
    """Calculate the HE-MACS score based on extracted variables."""

    points = 0
    details = []

    # Age >= 65
    age = variables.get("age")
    if age is not None and age >= 65:
        points += 3
        details.append("Age >= 65: +3")
    else:
        details.append("Age < 65: +0")

    # Sex = Female
    sex = variables.get("sex", "")
    if sex == "female":
        points += 1
        details.append("Sex = Female: +1")
    else:
        details.append("Sex != Female: +0")

    # Sweating observed
    if variables.get("sweating", False):
        points += 1
        details.append("Sweating observed: +1")
    else:
        details.append("No sweating: +0")

    # Acute ECG ischemia
    if variables.get("ekg_ischemia", False):
        points += 3
        details.append("Acute ECG ischemia: +3")
    else:
        details.append("No acute ECG ischemia: +0")

    # Pain radiating to right arm or shoulder
    if variables.get("pain_radiation_right", False):
        points += 2
        details.append("Pain radiating to right arm/shoulder: +2")
    else:
        details.append("No pain radiation to right arm: +0")

    # Vomiting associated with pain
    if variables.get("vomiting", False):
        points += 2
        details.append("Vomiting with pain: +2")
    else:
        details.append("No vomiting: +0")

    # Systolic BP < 100 mmHg
    sbp = variables.get("systolic_bp")
    if sbp is not None and sbp < 100:
        points += 2
        details.append(f"Systolic BP < 100 mmHg ({sbp}): +2")
    else:
        details.append(f"Systolic BP >= 100 mmHg ({sbp}): +0")

    # Current tobacco smoker
    if variables.get("tobacco_smoker", False):
        points += 1
        details.append("Current tobacco smoker: +1")
    else:
        details.append("Not a current tobacco smoker: +0")

    # Risk category
    if points < 4:
        risk_category = "Very low risk"
        interpretation = "ACS is unlikely. Consider discharge without cardiac biomarkers, with caution, and consider further investigation in an ambulatory setting."
    else:
        risk_category = "Not very low risk"
        interpretation = "Further workup is recommended, including cardiac biomarkers and possible admission for observation."

    return {
        "he_macs_score": points,
        "risk_category": risk_category,
        "interpretation": interpretation,
        "details": details,
        "variables": variables
    }


async def main(patient_id: str):
    """Main function to calculate HE-MACS for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(manager, patient_id)

        if not data or not data.get("patient"):
            print(f"ERROR: No patient data found for patient_id: {patient_id}")
            return

        variables = extract_he_macs_variables(data)
        result = calculate_he_macs(variables)

        print("=" * 60)
        print("HE-MACS (History and ECG-only Manchester ACS) Score")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print("-" * 60)
        print("Variables:")
        print(f"  Age:                          {variables.get('age', 'N/A')}")
        print(f"  Sex:                          {variables.get('sex', 'N/A')}")
        print(f"  Systolic BP:                  {variables.get('systolic_bp', 'N/A')} mmHg")
        print(f"  Sweating observed:            {variables.get('sweating', 'N/A')}")
        print(f"  Acute ECG ischemia:           {variables.get('ekg_ischemia', 'N/A')}")
        print(f"  Pain radiation to right arm:  {variables.get('pain_radiation_right', 'N/A')}")
        print(f"  Vomiting with pain:           {variables.get('vomiting', 'N/A')}")
        print(f"  Current tobacco smoker:       {variables.get('tobacco_smoker', 'N/A')}")
        print("-" * 60)
        print("Scoring Breakdown:")
        for detail in result['details']:
            print(f"  {detail}")
        print("-" * 60)
        print(f"HE-MACS Score:   {result['he_macs_score']}")
        print(f"Risk Category:   {result['risk_category']}")
        print(f"Interpretation:  {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="HE-MACS (History and Electrocardiogram-only Manchester Acute Coronary Syndromes) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
