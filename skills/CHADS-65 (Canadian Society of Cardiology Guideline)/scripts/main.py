#!/usr/bin/env python3
"""
CHADS-65 (Canadian Society of Cardiology Guideline) Calculator

Determines oral anticoagulation eligibility for patients with nonvalvular
atrial fibrillation based on the CCS CHADS-65 algorithm.

OAC is recommended if:
  - Age >= 65 years, OR
  - CHADS2 score >= 1 (Heart failure, Hypertension, Diabetes, Prior Stroke/TIA)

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


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics, diagnoses, and examination data
    query = f"""
    SELECT jsonb_build_object(
        'patient', row_to_json(p.*),
        'diagnoses', (
            SELECT jsonb_agg(row_to_json(d.*) ORDER BY d.diagnosis_time DESC)
            FROM (
                SELECT patient_id, visit_id, report_id, report_item_id,
                       diagnosis_class_name, diagnosis_code, diagnosis_seq,
                       diagnosis_name, main_flag, diagnosis_source, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
            ) d
        ),
        'exams', (
            SELECT jsonb_agg(row_to_json(e.*))
            FROM (
                SELECT patient_id, visit_id, report_id, visit_type,
                       patient_name, gender, patient_age, patient_age_unit,
                       clinic_diag_name, medical_history, exam_type,
                       exam_item_name, exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}'
            ) e
        )
    )
    FROM (
        SELECT patient_id, patient_name, gender, birth_date
        FROM patient_information
        WHERE patient_id = '{patient_id}'
    ) p;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the MCP manager return format:
    # [{"sql_id": 0, "result": [{"jsonb_build_object": "{...json string...}"}]}]
    data = result

    # Step 1: Parse outer string if needed
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            print(f"Error parsing result as JSON: {result[:200]}")
            return None

    # Step 2: Navigate MCP wrapper -> data[0]['result']
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            data = first['result']

    # Step 3: Extract jsonb_build_object value
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'jsonb_build_object' in first:
            obj = first['jsonb_build_object']
            # The inner value is a JSON string that needs parsing
            if isinstance(obj, str):
                try:
                    obj = json.loads(obj)
                except json.JSONDecodeError:
                    print(f"Error parsing jsonb_build_object: {obj[:200]}")
                    return None
            return obj

    return None


def calculate_age(patient_info: dict, exams: list) -> int:
    """Calculate patient age from birth_date or exam records."""
    # Try birth_date first
    birth_date = patient_info.get('birth_date')
    if birth_date:
        if isinstance(birth_date, str):
            birth_date = datetime.strptime(birth_date, '%Y-%m-%d').date()
        today = datetime.now().date()
        age = today.year - birth_date.year - (
            (today.month, today.day) < (birth_date.month, birth_date.day)
        )
        return age

    # Fall back to patient_age in examination_report
    if exams:
        for exam in exams:
            age = exam.get('patient_age')
            age_unit = exam.get('patient_age_unit', '')
            if age is not None and 'year' in str(age_unit).lower():
                return int(age)
            if age is not None and isinstance(age, (int, float)) and age >= 18:
                return int(age)

    return None


def _is_condition_present(text_lower: str, condition_pattern: str) -> bool:
    """
    Check if a condition is present (not negated) in the text.
    Uses clause-level negation detection: splits text into clauses
    (by periods, semicolons) and checks if a negation word appears
    in the same clause before the condition or before a comma-separated
    list that includes the condition.
    """
    # Split into clauses (sentences separated by periods, semicolons)
    clauses = re.split(r'[.;]', text_lower)

    negation_words = r'(denies|denied|no|negative for|without|rules? out|ruled out|absent|negative)'

    for clause in clauses:
        if not re.search(condition_pattern, clause):
            continue
        # Condition found in this clause - check for negation
        # Look for negation word that precedes the condition,
        # possibly with intervening words (including comma-separated lists)
        negation_match = re.search(
            negation_words + r'\s+'
            r'(prior|previous|history of|h\/o|any|evidence of)?\s*'
            r'.{0,60}?'
            r'(?:' + condition_pattern + r')',
            clause
        )
        if negation_match:
            # This condition is negated in this clause; skip it
            continue
        # Condition found in a non-negated clause
        return True

    return False


def check_comorbidities(diagnoses: list, medical_history: str) -> dict:
    """
    Check for CHADS2 comorbidities from diagnostic records and medical history.
    Returns a dict with boolean flags for each condition.
    """
    # Compile all diagnosis names and medical history text
    diag_names = []
    if diagnoses:
        diag_names = [d.get('diagnosis_name', '') for d in diagnoses if d.get('diagnosis_name')]

    all_text = ' '.join(diag_names)
    if medical_history:
        all_text += ' ' + medical_history

    all_text_lower = all_text.lower()

    # Heart failure
    heart_failure = _is_condition_present(
        all_text_lower,
        r'heart failure|hfref|hfpef|hf with preserved|hf with reduced|'
        r'congestive heart failure|chf|left ventricular dysfunction'
    )

    # Hypertension
    hypertension = _is_condition_present(
        all_text_lower,
        r'hypertension|hypertensive|htn|high blood pressure|elevated blood pressure'
    )

    # Diabetes mellitus
    diabetes = _is_condition_present(
        all_text_lower,
        r'diabetes mellitus|type 2 diabetes|type 1 diabetes|type ii diabetes|'
        r'type i diabetes|t2dm|t1dm|dm2|dm1|diabetic'
    )

    # Prior stroke or TIA
    prior_stroke_tia = _is_condition_present(
        all_text_lower,
        r'stroke|transient ischemic attack|cerebrovascular accident|cva|'
        r'cerebral infarction|ischemic stroke|haemorrhagic stroke|hemorrhagic stroke'
    )
    # Special handling: TIA is a common abbreviation that could match other text,
    # so also check standalone TIA with word boundaries
    if not prior_stroke_tia:
        prior_stroke_tia = _is_condition_present(
            all_text_lower,
            r'\btia\b'
        )

    return {
        'heart_failure': heart_failure,
        'hypertension': hypertension,
        'diabetes': diabetes,
        'prior_stroke_tia': prior_stroke_tia
    }


def calculate_chads_65(age: int, comorbidities: dict) -> dict:
    """
    Calculate CHADS-65 eligibility.

    CHADS-65 positive if:
      - Age >= 65, OR
      - CHADS2 score >= 1 (HF, HTN, DM each = 1 point; prior stroke/TIA = 1 point
        for the purpose of meeting the >=1 threshold in CHADS-65)
    """
    # Calculate CHADS2 score
    chads2_score = 0
    if comorbidities['heart_failure']:
        chads2_score += 1
    if comorbidities['hypertension']:
        chads2_score += 1
    if comorbidities['diabetes']:
        chads2_score += 1
    if comorbidities['prior_stroke_tia']:
        chads2_score += 1

    age_ge_65 = age is not None and age >= 65
    chads2_ge_1 = chads2_score >= 1
    chads_65_positive = age_ge_65 or chads2_ge_1

    # Build recommendation
    if chads_65_positive:
        recommendation = (
            "Oral anticoagulation (OAC) is recommended. "
            "A DOAC is preferred over warfarin for nonvalvular atrial fibrillation. "
            "Consider evaluating bleeding risk (e.g., HAS-BLED score) before prescribing."
        )
    else:
        recommendation = (
            "CHADS-65 criteria not met. OAC is not indicated by this algorithm. "
            "Consider antiplatelet therapy if coronary or peripheral artery disease is present. "
            "Reassess periodically if clinical status changes."
        )

    return {
        'age': age,
        'age_ge_65': age_ge_65,
        'heart_failure': comorbidities['heart_failure'],
        'hypertension': comorbidities['hypertension'],
        'diabetes': comorbidities['diabetes'],
        'prior_stroke_tia': comorbidities['prior_stroke_tia'],
        'chads2_score': chads2_score,
        'chads2_ge_1': chads2_ge_1,
        'chads_65_positive': chads_65_positive,
        'recommendation': recommendation
    }


async def main(patient_id: str):
    """Main function to compute CHADS-65 for a given patient."""
    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    if not data:
        print(f"No data found for patient_id: {patient_id}")
        return

    # Extract components
    patient_info = data.get('patient', {})
    diagnoses = data.get('diagnoses', [])
    exams = data.get('exams', [])

    # Get medical history from exams
    medical_history = ''
    if exams:
        medical_history = exams[0].get('medical_history', '') or ''

    # Calculate age
    age = calculate_age(patient_info, exams)
    if age is None:
        print("Unable to determine patient age.")
        return

    # Check comorbidities
    comorbidities = check_comorbidities(diagnoses, medical_history)

    # Calculate CHADS-65
    result = calculate_chads_65(age, comorbidities)

    # Print results
    print('=' * 60)
    print('CHADS-65 (Canadian Society of Cardiology Guideline)')
    print('=' * 60)
    print(f"Patient ID:               {patient_id}")
    print(f"Age:                      {age} years")
    print(f"Age >= 65:                {result['age_ge_65']}")
    print('-' * 60)
    print('CHADS2 Risk Factors:')
    print(f"  Heart Failure:          {result['heart_failure']}")
    print(f"  Hypertension:           {result['hypertension']}")
    print(f"  Diabetes Mellitus:      {result['diabetes']}")
    print(f"  Prior Stroke/TIA:       {result['prior_stroke_tia']}")
    print('-' * 60)
    print(f"CHADS2 Score:             {result['chads2_score']}")
    print(f"CHADS2 >= 1:              {result['chads2_ge_1']}")
    print('=' * 60)
    print(f"CHADS-65 Positive:        {result['chads_65_positive']}")
    print(f"Recommendation:          {result['recommendation']}")
    print('=' * 60)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='CHADS-65 Calculator (Canadian Society of Cardiology Guideline)'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier in the EHR database'
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
