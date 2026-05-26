#!/usr/bin/env python3
"""
ATRIA Stroke Risk Score Calculator

Estimates annual stroke risk in patients with nonvalvular atrial fibrillation.
Incorporates kidney function (eGFR/proteinuria) and traditional risk factors.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all required patient data from the EHR database."""

    # Query demographics, diagnoses, labs, and examination data
    sql = f"""
    SELECT jsonb_build_object(
        'patient', jsonb_build_object(
            'patient_id', p.patient_id,
            'patient_name', p.patient_name,
            'gender', p.gender,
            'birth_date', p.birth_date
        ),
        'labs', (
            SELECT jsonb_agg(jsonb_build_object(
                'test_item_name', l.test_item_name,
                'test_result', l.test_result,
                'unit', l.unit,
                'abnormal_flag', l.abnormal_flag,
                'report_time', l.report_time
            ) ORDER BY l.report_time DESC)
            FROM laboratory_result l
            WHERE l.patient_id = p.patient_id
        ),
        'exams', (
            SELECT jsonb_agg(jsonb_build_object(
                'patient_age', e.patient_age,
                'medical_history', e.medical_history,
                'exam_findings', e.exam_findings,
                'exam_conclusion', e.exam_conclusion,
                'report_time', e.report_time
            ) ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'diagnoses', (
            SELECT jsonb_agg(jsonb_build_object(
                'diagnosis_name', d.diagnosis_name,
                'main_flag', d.main_flag,
                'diagnosis_class_name', d.diagnosis_class_name,
                'diagnosis_time', d.diagnosis_time
            ) ORDER BY d.diagnosis_time DESC)
            FROM diagnostic_record d
            WHERE d.patient_id = p.patient_id
        )
    )
    FROM patient_information p
    WHERE p.patient_id = '{patient_id}';
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    # Parse the result - handle various MCP response formats
    data = result
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            print(f"ERROR: Could not parse result as JSON: {result[:200]}")
            return {}

    # Navigate through potential wrapper structures
    # Format 1: [{"sql_id": 0, "result": [{"jsonb_build_object": "..."}]}]
    # Format 2: [{"jsonb_build_object": {...}}]
    # Format 3: direct dict

    if isinstance(data, list) and len(data) > 0:
        row = data[0]
        if isinstance(row, dict):
            # Check for sql_id wrapper
            if 'result' in row:
                inner = row['result']
                if isinstance(inner, list) and len(inner) > 0:
                    inner_row = inner[0]
                    if isinstance(inner_row, dict) and 'jsonb_build_object' in inner_row:
                        obj = inner_row['jsonb_build_object']
                        if isinstance(obj, str):
                            return json.loads(obj)
                        return obj
            # Direct jsonb_build_object
            if 'jsonb_build_object' in row:
                obj = row['jsonb_build_object']
                if isinstance(obj, str):
                    return json.loads(obj)
                return obj
            return row
    elif isinstance(data, dict):
        if 'jsonb_build_object' in data:
            obj = data['jsonb_build_object']
            if isinstance(obj, str):
                return json.loads(obj)
            return obj
        return data

    print(f"WARNING: Unexpected data format: {type(data)}")
    return {}


def extract_clinical_variables(patient_data: dict) -> dict:
    """Extract clinical variables needed for ATRIA score from queried data."""

    variables = {
        'age': None,
        'sex': None,
        'stroke_history': False,
        'diabetes': False,
        'chf': False,
        'hypertension': False,
        'proteinuria': False,
        'egfr': None,
        'esrd': False
    }

    # Extract demographics
    patient = patient_data.get('patient', {})
    variables['sex'] = patient.get('gender', '')

    # Extract age from examination reports (most reliable source)
    exams = patient_data.get('exams', []) or []
    for exam in exams:
        if exam.get('patient_age') is not None:
            variables['age'] = exam['patient_age']
            break

    def is_negated(text, term):
        """Check if a term appears in text without being negated."""
        import re
        # Look for negation patterns before the term
        # Patterns: 'no <term>', 'no prior <term>', 'denies <term>', 'without <term>',
        #           'no history of <term>', 'negative for <term>'
        # Also handles slash-separated forms like 'stroke/TIA' or 'stroke or TIA'
        negation_patterns = [
            rf'no\s+(prior\s+)?{re.escape(term)}',
            rf'denies\s+(?:history\s+of\s+)?{re.escape(term)}',
            rf'without\s+(?:history\s+of\s+)?{re.escape(term)}',
            rf'no\s+history\s+of\s+{re.escape(term)}',
            rf'negative\s+for\s+{re.escape(term)}',
            # Handle slash-separated patterns like 'stroke/TIA' or 'stroke/tia'
            rf'no\s+(?:prior\s+)?(?:history\s+of\s+)?\w+[/\s]*(?:or\s+)?{re.escape(term)}',
            rf'no\s+history\s+of\s+\w+[/\s]*(?:or\s+)?{re.escape(term)}',
        ]
        for pattern in negation_patterns:
            if re.search(pattern, text):
                return True  # The term is negated
        return False  # The term is not negated

    def is_negated_phrase(text, phrase):
        """Check if a multi-word phrase is negated in text."""
        import re
        negation_prefixes = [
            r'no\s+(?:prior\s+)?(?:history\s+of\s+)?',
            r'denies\s+(?:history\s+of\s+)?',
            r'without\s+(?:history\s+of\s+)?',
            r'negative\s+for\s+',
        ]
        for prefix in negation_prefixes:
            pattern = prefix + re.escape(phrase)
            if re.search(pattern, text):
                return True
        return False

    # Helper: check if any term appears as a whole word in text
    import re as _re
    def has_term(text, terms):
        """Check if any term appears as a whole word (not substring) in text."""
        for term in terms:
            if _re.search(r'\b' + _re.escape(term) + r'\b', text):
                return True
        return False

    # Extract diagnoses
    diagnoses = patient_data.get('diagnoses', []) or []
    for diag in diagnoses:
        diag_name = (diag.get('diagnosis_name', '') or '').lower()
        # For diagnosis records, negation is rare but check anyway
        if has_term(diag_name, ['stroke', 'tia', 'transient ischemic']):
            if not is_negated(diag_name, 'stroke') and not is_negated(diag_name, 'tia'):
                variables['stroke_history'] = True
        if has_term(diag_name, ['diabetes', 'diabetic', 'dm', 'type 2 diabetes', 'type 1 diabetes']):
            variables['diabetes'] = True
        if any(term in diag_name for term in ['heart failure', 'hfref', 'hfpef', 'chf', 'cardiac failure', 'systolic', 'diastolic heart']):
            variables['chf'] = True
        if any(term in diag_name for term in ['hypertension', 'htn', 'high blood pressure']):
            variables['hypertension'] = True
        if any(term in diag_name for term in ['proteinuria', 'albuminuria', 'uacr']):
            variables['proteinuria'] = True
        if any(term in diag_name for term in ['end-stage renal', 'esrd', 'dialysis', 'renal failure on dialysis']):
            variables['esrd'] = True

    # Also check medical_history and exam_findings for conditions
    for exam in exams:
        med_hist = (exam.get('medical_history', '') or '').lower()
        exam_findings = (exam.get('exam_findings', '') or '').lower()
        exam_conclusion = (exam.get('exam_conclusion', '') or '').lower()
        combined_text = med_hist + ' ' + exam_findings + ' ' + exam_conclusion

        # Stroke/TIA - carefully handle negation (e.g., 'no prior stroke/TIA')
        # Use word boundary matching to avoid false positives (e.g., 'essen*tia*l')
        if has_term(combined_text, ['stroke', 'tia', 'transient ischemic']):
            if not is_negated(combined_text, 'stroke') and not is_negated(combined_text, 'tia'):
                variables['stroke_history'] = True
        if any(term in combined_text for term in ['diabetes', 'diabetic']):
            variables['diabetes'] = True
        if any(term in combined_text for term in ['heart failure', 'hfpef', 'hfref', 'chf']):
            variables['chf'] = True
        if any(term in combined_text for term in ['hypertension', 'htn']):
            variables['hypertension'] = True
        if any(term in combined_text for term in ['proteinuria', 'albuminuria']):
            variables['proteinuria'] = True

    # Extract lab values
    labs = patient_data.get('labs', []) or []
    for lab in labs:
        test_name = (lab.get('test_item_name', '') or '').lower()
        test_result = lab.get('test_result', '')

        # Extract eGFR
        if 'egfr' in test_name or 'gfr' in test_name:
            try:
                variables['egfr'] = float(test_result)
            except (ValueError, TypeError):
                pass

        # Check for proteinuria via urine albumin-to-creatinine ratio
        if 'albumin-to-creatinine' in test_name or 'uacr' in test_name or 'microalbumin' in test_name:
            try:
                uacr_value = float(test_result)
                if uacr_value >= 30:  # >=30 mg/g indicates proteinuria/albuminuria
                    variables['proteinuria'] = True
            except (ValueError, TypeError):
                pass

    return variables


def calculate_atria_score(variables: dict) -> dict:
    """
    Calculate the ATRIA Stroke Risk Score.

    Point assignments differ based on prior stroke history:

    No prior stroke:
        Age <65: 0, Age 65-74: 1, Age 75-84: 2, Age >=85: 3
        Plus: Female +1, Diabetes +1, CHF +1, Hypertension +1,
              Proteinuria +1, eGFR <45 or ESRD +1

    Prior stroke:
        Age <65: 5, Age 65-74: 6, Age 75-84: 7, Age >=85: 8
        Plus: Female +1, Diabetes +1, CHF +1, Hypertension +1,
              Proteinuria +1, eGFR <45 or ESRD +1

    Risk categories:
        0-5: Low risk
        6: Intermediate risk
        >=7: High risk
    """

    age = variables.get('age')
    sex = variables.get('sex', '')
    stroke_history = variables.get('stroke_history', False)
    diabetes = variables.get('diabetes', False)
    chf = variables.get('chf', False)
    hypertension = variables.get('hypertension', False)
    proteinuria = variables.get('proteinuria', False)
    egfr = variables.get('egfr')
    esrd = variables.get('esrd', False)

    score = 0

    # Age points (depends on stroke history)
    if stroke_history:
        if age is not None:
            if age < 65:
                score += 5
            elif 65 <= age <= 74:
                score += 6
            elif 75 <= age <= 84:
                score += 7
            elif age >= 85:
                score += 8
    else:
        if age is not None:
            if 65 <= age <= 74:
                score += 1
            elif 75 <= age <= 84:
                score += 2
            elif age >= 85:
                score += 3

    # Female sex: +1
    if sex.lower() == 'female':
        score += 1

    # Comorbidities: +1 each
    if diabetes:
        score += 1
    if chf:
        score += 1
    if hypertension:
        score += 1
    if proteinuria:
        score += 1

    # eGFR <45 or ESRD: +1
    if esrd:
        score += 1
    elif egfr is not None and egfr < 45:
        score += 1

    # Risk stratification
    if score <= 5:
        risk_category = 'Low'
    elif score == 6:
        risk_category = 'Intermediate'
    else:
        risk_category = 'High'

    return {
        'atria_score': score,
        'risk_category': risk_category,
        'components': {
            'age': age,
            'sex': sex,
            'stroke_history': stroke_history,
            'diabetes': diabetes,
            'chf': chf,
            'hypertension': hypertension,
            'proteinuria': proteinuria,
            'egfr': egfr,
            'esrd': esrd
        }
    }


async def main():
    parser = argparse.ArgumentParser(description='ATRIA Stroke Risk Score Calculator')
    parser.add_argument('--patient_id', type=str, required=True,
                        help='Patient ID in the EHR database')
    args = parser.parse_args()

    # Initialize MCP manager for database access
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Query patient data
        patient_data = await query_patient_data(manager, args.patient_id)

        if not patient_data:
            print(f"ERROR: No data found for patient_id: {args.patient_id}")
            sys.exit(1)

        # Step 2: Extract clinical variables
        variables = extract_clinical_variables(patient_data)

        # Step 3: Calculate ATRIA score
        result = calculate_atria_score(variables)

        # Step 4: Output results
        print("=" * 50)
        print("ATRIA Stroke Risk Score")
        print("=" * 50)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("Clinical Variables:")
        for key, value in result['components'].items():
            print(f"  {key}: {value}")
        print()
        print(f"ATRIA Stroke Risk Score: {result['atria_score']}")
        print(f"Risk Category: {result['risk_category']}")
        print("=" * 50)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())