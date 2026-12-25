#!/usr/bin/env python3
"""
Outpatient Bleeding Risk Index (OBRI) Calculator
Estimates risk of major bleeding in atrial fibrillation patients on oral anticoagulation.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics, diagnoses, and labs
    sql_query = f"""
    SELECT jsonb_build_object(
        'patient', jsonb_build_object(
            'patient_id', p.patient_id,
            'gender', p.gender,
            'birth_date', p.birth_date
        ),
        'exams', (
            SELECT jsonb_agg(jsonb_build_object(
                'patient_age', e.patient_age,
                'medical_history', e.medical_history,
                'exam_findings', e.exam_findings,
                'exam_conclusion', e.exam_conclusion
            ) ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'diagnoses', (
            SELECT jsonb_agg(jsonb_build_object(
                'diagnosis_code', d.diagnosis_code,
                'diagnosis_name', d.diagnosis_name,
                'main_flag', d.main_flag
            ) ORDER BY d.diagnosis_time DESC)
            FROM diagnostic_record d
            WHERE d.patient_id = p.patient_id
        ),
        'labs', (
            SELECT jsonb_agg(jsonb_build_object(
                'test_item_name', l.test_item_name,
                'test_result', l.test_result,
                'abnormal_flag', l.abnormal_flag
            ) ORDER BY l.report_time DESC)
            FROM laboratory_result l
            WHERE l.patient_id = p.patient_id
        )
    )
    FROM patient_information p
    WHERE p.patient_id = '{patient_id}';
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    await manager.cleanup()

    # Parse the result - MCP returns a JSON string
    # Format: [{"sql_id": 0, "result": [{"jsonb_build_object": "<JSON string>"}]}]
    data = None

    if result is None:
        return {}

    try:
        # Step 1: Parse the outer JSON string
        if isinstance(result, str):
            outer = json.loads(result)
        else:
            outer = result

        # Step 2: Navigate to the jsonb_build_object value
        # outer is a list of {sql_id, result} objects
        if isinstance(outer, list) and len(outer) > 0:
            first_row = outer[0]
            if isinstance(first_row, dict) and 'result' in first_row:
                inner_result = first_row['result']
                # inner_result is a list of {jsonb_build_object: "..."} dicts
                if isinstance(inner_result, list) and len(inner_result) > 0:
                    inner_first = inner_result[0]
                    if isinstance(inner_first, dict) and 'jsonb_build_object' in inner_first:
                        jsonb_val = inner_first['jsonb_build_object']
                        # jsonb_val may be a string or already a dict
                        if isinstance(jsonb_val, str):
                            data = json.loads(jsonb_val)
                        else:
                            data = jsonb_val
                    else:
                        data = inner_first
                elif isinstance(inner_result, dict):
                    if 'jsonb_build_object' in inner_result:
                        jsonb_val = inner_result['jsonb_build_object']
                        if isinstance(jsonb_val, str):
                            data = json.loads(jsonb_val)
                        else:
                            data = jsonb_val
                    else:
                        data = inner_result
                else:
                    data = inner_result
            else:
                data = first_row
        elif isinstance(outer, dict):
            if 'result' in outer:
                inner_result = outer['result']
                if isinstance(inner_result, list) and len(inner_result) > 0:
                    inner_first = inner_result[0]
                    if isinstance(inner_first, dict) and 'jsonb_build_object' in inner_first:
                        jsonb_val = inner_first['jsonb_build_object']
                        if isinstance(jsonb_val, str):
                            data = json.loads(jsonb_val)
                        else:
                            data = jsonb_val
                    else:
                        data = inner_first
                else:
                    data = inner_result
            else:
                data = outer
    except (json.JSONDecodeError, TypeError, KeyError, IndexError) as e:
        print(f"Error parsing result: {e}")
        return {}

    if data is None:
        return {}

    # If data is still a string, try to parse it
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return {}

    return data


def calculate_obri(data: dict) -> dict:
    """
    Calculate OBRI score from patient data.

    OBRI Variables:
    1. Age >= 65: 1 point
    2. History of stroke/TIA: 1 point
    3. History of GI bleeding: 1 point
    4. Serious comorbidity: 1 point
       (CKD with Cr >1.5, diabetes, recent MI, hematocrit <30%)
    """
    score = 0
    components = {}

    # 1. Age assessment
    age = None
    exams = data.get('exams', []) or []
    if exams:
        for exam in exams:
            if exam.get('patient_age'):
                age = int(exam['patient_age'])
                break

    # Fallback: compute from birth_date if available
    if age is None:
        birth_date = data.get('patient', {}).get('birth_date')
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, '%Y-%m-%d').date()
            age = (datetime.now().date() - birth_date).days // 365

    age_point = 1 if (age is not None and age >= 65) else 0
    score += age_point
    components['age_gte_65'] = {
        'value': age,
        'point': age_point,
        'reason': f'Age {age} >= 65' if age_point else f'Age {age} < 65' if age is not None else 'Age unknown'
    }

    # 2. History of stroke/TIA
    has_stroke = False
    diagnoses = data.get('diagnoses', []) or []
    stroke_keywords = ['stroke', 'cerebrovascular', 'cerebral infarct', 'ischemic stroke',
                       'hemorrhagic stroke', 'tia', 'transient ischemic']
    for dx in diagnoses:
        dx_name = (dx.get('diagnosis_name', '') or '').lower()
        dx_code = (dx.get('diagnosis_code', '') or '').upper()
        if any(kw in dx_name for kw in stroke_keywords) or dx_code.startswith('I63') or dx_code.startswith('G45'):
            has_stroke = True
            break

    # Also check exam medical history
    if not has_stroke and exams:
        for exam in exams:
            med_hist = (exam.get('medical_history', '') or '').lower()
            if any(kw in med_hist for kw in stroke_keywords):
                has_stroke = True
                break

    stroke_point = 1 if has_stroke else 0
    score += stroke_point
    components['history_of_stroke'] = {
        'value': has_stroke,
        'point': stroke_point,
        'reason': 'Prior stroke/TIA documented' if has_stroke else 'No prior stroke/TIA'
    }

    # 3. History of GI bleeding
    has_gi_bleed = False
    gi_bleed_keywords = ['gi bleed', 'gastrointestinal bleed', 'gastrointestinal hemorrhage',
                         'gi hemorrhage', 'melena', 'hematemesis', 'peptic ulcer bleeding']
    for dx in diagnoses:
        dx_name = (dx.get('diagnosis_name', '') or '').lower()
        dx_code = (dx.get('diagnosis_code', '') or '').upper()
        if any(kw in dx_name for kw in gi_bleed_keywords) or dx_code.startswith('K92'):
            has_gi_bleed = True
            break

    gi_bleed_point = 1 if has_gi_bleed else 0
    score += gi_bleed_point
    components['history_of_gi_bleeding'] = {
        'value': has_gi_bleed,
        'point': gi_bleed_point,
        'reason': 'Prior GI bleeding documented' if has_gi_bleed else 'No prior GI bleeding'
    }

    # 4. Serious comorbidity
    # CKD with creatinine >1.5 mg/dL, diabetes mellitus, recent MI, hematocrit <30%
    has_serious_comorbidity = False
    comorbidity_reasons = []

    # Check for CKD / elevated creatinine
    labs = data.get('labs', []) or []
    creatinine_val = None
    hematocrit_val = None
    for lab in labs:
        test_name = (lab.get('test_item_name', '') or '').lower()
        test_result = lab.get('test_result', '')
        try:
            numeric_result = float(test_result)
        except (ValueError, TypeError):
            numeric_result = None

        # Match 'creatinine' but NOT 'albumin/creatinine ratio' or 'creatinine clearance' or 'urine creatinine'
        if 'creatinine' in test_name and numeric_result is not None:
            if not any(exclude in test_name for exclude in ['albumin', 'ratio', 'clearance', 'urine', 'random', 'microalbumin']):
                creatinine_val = numeric_result
        if 'hematocrit' in test_name and numeric_result is not None:
            hematocrit_val = numeric_result

    if creatinine_val is not None and creatinine_val > 1.5:
        has_serious_comorbidity = True
        comorbidity_reasons.append(f'Creatinine {creatinine_val} > 1.5 mg/dL')

    if hematocrit_val is not None and hematocrit_val < 30:
        has_serious_comorbidity = True
        comorbidity_reasons.append(f'Hematocrit {hematocrit_val}% < 30%')

    # Check for diabetes
    diabetes_keywords = ['diabetes', 'diabetic', 'type 2 diabetes', 'type 1 diabetes', 't2dm', 't1dm']
    for dx in diagnoses:
        dx_name = (dx.get('diagnosis_name', '') or '').lower()
        dx_code = (dx.get('diagnosis_code', '') or '').upper()
        if any(kw in dx_name for kw in diabetes_keywords) or dx_code.startswith('E1'):
            has_serious_comorbidity = True
            comorbidity_reasons.append(f'Diabetes: {dx.get("diagnosis_name", "")}')
            break

    # Check for CKD
    ckd_keywords = ['chronic kidney', 'ckd', 'renal failure', 'renal insufficiency']
    for dx in diagnoses:
        dx_name = (dx.get('diagnosis_name', '') or '').lower()
        dx_code = (dx.get('diagnosis_code', '') or '').upper()
        if any(kw in dx_name for kw in ckd_keywords) or dx_code.startswith('N18'):
            has_serious_comorbidity = True
            comorbidity_reasons.append(f'CKD: {dx.get("diagnosis_name", "")}')
            break

    # Check for recent MI
    mi_keywords = ['myocardial infarction', 'acute mi', 'stemi', 'nstemi']
    for dx in diagnoses:
        dx_name = (dx.get('diagnosis_name', '') or '').lower()
        dx_code = (dx.get('diagnosis_code', '') or '').upper()
        if any(kw in dx_name for kw in mi_keywords) or dx_code.startswith('I21'):
            has_serious_comorbidity = True
            comorbidity_reasons.append(f'Recent MI: {dx.get("diagnosis_name", "")}')
            break

    comorbidity_point = 1 if has_serious_comorbidity else 0
    score += comorbidity_point
    components['serious_comorbidity'] = {
        'value': has_serious_comorbidity,
        'point': comorbidity_point,
        'reason': '; '.join(comorbidity_reasons) if comorbidity_reasons else 'No serious comorbidity identified'
    }

    # Risk classification
    if score == 0:
        risk_category = 'Low'
    elif score <= 2:
        risk_category = 'Intermediate'
    else:
        risk_category = 'High'

    return {
        'obri_score': score,
        'risk_category': risk_category,
        'components': components
    }


def format_output(result: dict) -> str:
    """Format the OBRI calculation result for display."""
    lines = []
    lines.append('=' * 55)
    lines.append('OUTPATIENT BLEEDING RISK INDEX (OBRI)')
    lines.append('=' * 55)
    lines.append('')

    components = result['components']
    lines.append('Component Breakdown:')
    lines.append('-' * 55)
    for comp_name, comp_data in components.items():
        label = comp_name.replace('_', ' ').title()
        lines.append(f'  {label}:')
        lines.append(f'    Value: {comp_data["value"]}')
        lines.append(f'    Points: {comp_data["point"]}')
        lines.append(f'    Reason: {comp_data["reason"]}')
    lines.append('-' * 55)
    lines.append('')
    lines.append(f'Total OBRI Score: {result["obri_score"]}')
    lines.append(f'Risk Category: {result["risk_category"]}')
    lines.append('')

    # Interpretation guidance
    lines.append('Interpretation:')
    if result['risk_category'] == 'Low':
        lines.append('  Low bleeding risk. Anticoagulation generally favorable.')
    elif result['risk_category'] == 'Intermediate':
        lines.append('  Intermediate bleeding risk. Monitor closely; address modifiable risk factors.')
    else:
        lines.append('  High bleeding risk. Intensify monitoring, correct modifiable factors,')
        lines.append('  and engage in shared decision-making regarding anticoagulation.')
    lines.append('')
    lines.append('Note: A high bleeding risk does NOT automatically contraindicate')
    lines.append('anticoagulation. Stroke risk often exceeds bleeding risk in AF patients.')
    lines.append('Address modifiable bleeding risk factors and consider DOAC over warfarin.')
    lines.append('=' * 55)

    return '\n'.join(lines)


async def main_async(patient_id: str):
    """Main async function."""
    data = await get_patient_data(patient_id)
    if not data:
        print(f'No data found for patient_id: {patient_id}')
        return

    result = calculate_obri(data)
    output = format_output(result)
    print(output)


def main():
    parser = argparse.ArgumentParser(
        description='Calculate OBRI (Outpatient Bleeding Risk Index) for AF patients'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()