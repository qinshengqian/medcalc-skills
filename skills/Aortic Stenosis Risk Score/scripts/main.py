#!/usr/bin/env python3
"""
Aortic Stenosis Risk Score Calculator

Estimates the risk of cardiovascular events in patients with aortic stenosis
based on age, sex, peak aortic jet velocity, hs-cTnI, and ECG LVH with strain.

Reference: Chin CWL et al. Eur Heart J. 2015;36(28):1833-1840.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query all required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics, labs, exams, and diagnoses
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
SELECT jsonb_build_object(
    'patient', jsonb_build_object(
        'patient_id', p.patient_id,
        'gender', p.gender,
        'birth_date', p.birth_date
    ),
    'labs', (
        SELECT jsonb_agg(jsonb_build_object(
            'test_item_name', l.test_item_name,
            'test_result', l.test_result,
            'unit', l.unit
        ) ORDER BY l.report_time DESC)
        FROM laboratory_result l
        WHERE l.patient_id = p.patient_id
    ),
    'exams', (
        SELECT jsonb_agg(jsonb_build_object(
            'exam_type', e.exam_type,
            'exam_item_name', e.exam_item_name,
            'exam_findings', e.exam_findings,
            'exam_conclusion', e.exam_conclusion,
            'intact_exam_report', e.intact_exam_report,
            'patient_age', e.patient_age,
            'gender', e.gender
        ) ORDER BY e.report_time DESC)
        FROM examination_report e
        WHERE e.patient_id = p.patient_id
    )
)
FROM patient_information p
WHERE p.patient_id = '{patient_id}';
"""
        }
    )

    await manager.cleanup()

    # Parse the result - handle the MCP result format
    # Expected structure: [{"sql_id": 0, "result": [{"jsonb_build_object": "{...JSON string...}"}]}]
    data = None
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            print(f"ERROR: Failed to parse result as JSON", file=sys.stderr)
            return None
    elif isinstance(result, (dict, list)):
        data = result
    else:
        print(f"ERROR: Unexpected result type: {type(result)}", file=sys.stderr)
        return None

    # Navigate through the nested structure
    try:
        # Level 1: list of query results [{"sql_id": ..., "result": [...]}]
        if isinstance(data, list) and len(data) > 0:
            first_result = data[0]
            # Level 2: "result" key contains list of rows
            if isinstance(first_result, dict) and 'result' in first_result:
                rows = first_result['result']
                if isinstance(rows, list) and len(rows) > 0:
                    row = rows[0]
                    # Level 3: "jsonb_build_object" key contains the actual data (as string)
                    if isinstance(row, dict) and 'jsonb_build_object' in row:
                        val = row['jsonb_build_object']
                        if isinstance(val, str):
                            val = json.loads(val)
                        return val
                    # If row itself is the data
                    return row
            # If first_result is directly the data row
            if isinstance(first_result, dict) and 'jsonb_build_object' in first_result:
                val = first_result['jsonb_build_object']
                if isinstance(val, str):
                    val = json.loads(val)
                return val
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        print(f"ERROR: Failed to navigate result structure: {e}", file=sys.stderr)

    return data


def extract_age(data: dict) -> int:
    """Extract patient age from exam reports or demographics."""
    exams = data.get('exams', []) or []
    for exam in exams:
        if exam.get('patient_age') is not None:
            return int(exam['patient_age'])
    return None


def extract_sex(data: dict) -> str:
    """Extract patient sex from demographics or exam reports."""
    patient = data.get('patient', {})
    gender = patient.get('gender', '')
    if gender:
        return gender
    exams = data.get('exams', []) or []
    for exam in exams:
        g = exam.get('gender', '')
        if g:
            return g
    return ''


def extract_peak_jet_velocity(data: dict) -> float:
    """Extract peak aortic jet velocity from echocardiography reports."""
    exams = data.get('exams', []) or []
    for exam in exams:
        findings = (exam.get('exam_findings') or '') + ' ' + (exam.get('intact_exam_report') or '')
        # Look for peak jet velocity pattern like "peak jet velocity 3.6 m/s"
        match = re.search(r'peak\s+jet\s+velocity\s+([\d.]+)\s*m/s', findings, re.IGNORECASE)
        if match:
            return float(match.group(1))
        # Alternative pattern
        match = re.search(r'peak\s+velocity\s+([\d.]+)\s*m/s', findings, re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def extract_hs_ctni(data: dict) -> float:
    """Extract high-sensitivity cardiac troponin I from lab results."""
    labs = data.get('labs', []) or []
    for lab in labs:
        name = (lab.get('test_item_name') or '').lower()
        if 'troponin' in name and ('i' in name or 'hs' in name or 'high' in name):
            try:
                return float(lab.get('test_result', 0))
            except (ValueError, TypeError):
                continue
    return None


def extract_ecg_lvh_strain(data: dict) -> bool:
    """Extract ECG LVH with strain pattern from exam reports."""
    exams = data.get('exams', []) or []
    for exam in exams:
        exam_type = (exam.get('exam_type') or '').lower()
        exam_item = (exam.get('exam_item_name') or '').lower()
        if 'ecg' in exam_type or 'ecg' in exam_item or 'electrocardiogram' in exam_type:
            findings = (exam.get('exam_findings') or '') + ' ' + (exam.get('exam_conclusion') or '')
            findings_lower = findings.lower()
            if 'strain' in findings_lower and 'lvh' in findings_lower:
                return True
            if 'lvh with strain' in findings_lower:
                return True
            if 'strain pattern' in findings_lower and 'lvh' in findings_lower:
                return True
    return False


def calculate_as_risk_score(age: int, sex: str, peak_jet_velocity: float,
                             hs_ctni: float, ecg_lvh_strain: bool) -> dict:
    """
    Calculate the Aortic Stenosis Risk Score.

    Points assigned:
    - Age >65 years: 1 point
    - Male sex: 1 point
    - Peak aortic jet velocity >4.0 m/s: 1 point
    - hs-cTnI >16 ng/L: 1 point
    - ECG LVH with strain pattern: 1 point

    Returns dict with individual points and total score.
    """
    points = {
        'age_gt_65': 1 if age is not None and age > 65 else 0,
        'male_sex': 1 if sex and sex.lower() == 'male' else 0,
        'peak_velocity_gt_4': 1 if peak_jet_velocity is not None and peak_jet_velocity > 4.0 else 0,
        'hs_ctni_gt_16': 1 if hs_ctni is not None and hs_ctni > 16 else 0,
        'ecg_lvh_strain': 1 if ecg_lvh_strain else 0
    }

    total_score = sum(points.values())

    # Risk category interpretation
    if total_score <= 1:
        risk_category = 'Low risk'
        interpretation = 'Low likelihood of myocardial fibrosis; favorable prognosis.'
    elif total_score <= 3:
        risk_category = 'Intermediate risk'
        interpretation = 'Moderate likelihood of fibrosis; closer surveillance warranted.'
    else:
        risk_category = 'High risk'
        interpretation = 'High likelihood of myocardial fibrosis; significantly elevated risk of adverse cardiovascular events; expedited intervention should be considered.'

    return {
        'parameters': {
            'age': age,
            'sex': sex,
            'peak_aortic_jet_velocity_ms': peak_jet_velocity,
            'hs_cardiac_troponin_I_ng_L': hs_ctni,
            'ecg_lvh_with_strain': ecg_lvh_strain
        },
        'points': points,
        'total_score': total_score,
        'risk_category': risk_category,
        'interpretation': interpretation
    }


async def main(patient_id: str):
    """Main function to compute Aortic Stenosis Risk Score for a patient."""
    # Query patient data
    data = await query_patient_data(patient_id)

    if not data:
        print(f"No data found for patient_id: {patient_id}")
        return

    # Extract parameters
    age = extract_age(data)
    sex = extract_sex(data)
    peak_jet_velocity = extract_peak_jet_velocity(data)
    hs_ctni = extract_hs_ctni(data)
    ecg_lvh_strain = extract_ecg_lvh_strain(data)

    # Calculate risk score
    result = calculate_as_risk_score(age, sex, peak_jet_velocity, hs_ctni, ecg_lvh_strain)

    # Output results
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Aortic Stenosis Risk Score Calculator')
    parser.add_argument('--patient_id', type=str, required=True,
                        help='Patient ID in the EHR database')
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
