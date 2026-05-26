#!/usr/bin/env python3
"""
CRUSADE Score for Post-MI Bleeding Risk Calculator

Stratifies in-hospital major bleeding risk in patients with NSTEMI
who are undergoing anticoagulation.
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the result from run_read_only_sql MCP tool into a list of row dicts."""
    data = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    # The MCP run_read_only_sql returns: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            return first['result']
        # Already a flat list of rows
        return data
    if isinstance(data, dict) and 'result' in data:
        return data['result']
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database for CRUSADE Score calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    warnings_list = []

    try:
        # Get patient demographics (sex, age)
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT p.patient_id, p.gender,
                       EXTRACT(YEAR FROM AGE(CURRENT_DATE, p.birth_date))::int AS age
                FROM patient_information p
                WHERE p.patient_id = '{patient_id}'
                """
            }
        )
        demo_rows = parse_sql_result(demo_result)
        if not demo_rows or len(demo_rows) == 0:
            raise ValueError(f"No patient found with ID: {patient_id}")

        demo_row = demo_rows[0]
        sex = demo_row.get('gender', 'Male')
        age = demo_row.get('age', None)

        # Fallback: get age from visit_inpatient if not available
        if age is None:
            visit_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""
                    SELECT v.patient_age, v.patient_age_unit, v.gender
                    FROM visit_inpatient v
                    WHERE v.patient_id = '{patient_id}'
                    """
                }
            )
            visit_rows = parse_sql_result(visit_result)
            if visit_rows:
                age = visit_rows[0].get('patient_age', None)
                if sex is None:
                    sex = visit_rows[0].get('gender', 'Male')
            if age is None:
                age = 60  # default fallback
                warnings_list.append("Age not found in EHR; defaulting to 60 years.")

        # Get vital signs (heart rate, systolic BP, weight)
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT v.heart_rate, v.systolic_pressure, v.weight
                FROM vital_signs v
                WHERE v.patient_id = '{patient_id}'
                ORDER BY v.measure_time DESC
                LIMIT 1
                """
            }
        )
        vitals_rows = parse_sql_result(vitals_result)
        vitals_row = vitals_rows[0] if vitals_rows else {}
        # Handle string values from database
        hr_val = vitals_row.get('heart_rate', '0') or '0'
        sbp_val = vitals_row.get('systolic_pressure', '0') or '0'
        wt_val = vitals_row.get('weight', None)
        heart_rate = int(float(hr_val))
        systolic_bp = int(float(sbp_val))
        weight = float(wt_val) if wt_val else None

        # Get laboratory results (hematocrit, creatinine)
        labs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT l.test_item_name, l.test_result, l.unit
                FROM laboratory_result l
                WHERE l.patient_id = '{patient_id}'
                AND l.test_item_name IN ('Hematocrit', 'Creatinine')
                ORDER BY l.report_time DESC
                """
            }
        )
        labs_rows = parse_sql_result(labs_result)

        hematocrit = None
        creatinine = None
        for lab in labs_rows:
            item_name = lab.get('test_item_name', '')
            result_val = float(lab.get('test_result', 0))
            if 'Hematocrit' in item_name:
                hematocrit = result_val
            elif 'Creatinine' in item_name:
                creatinine = result_val

        if hematocrit is None:
            hematocrit = 40.0
        if creatinine is None:
            creatinine = 1.0

        # If weight not available, estimate from CrCl target if creatinine is known
        if weight is None:
            weight = 70.0
            warnings_list.append("Weight not found in EHR; defaulting to 70 kg for CrCl estimation.")

        # Get comorbidities from diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT d.diagnosis_name, d.diagnosis_code
                FROM diagnostic_record d
                WHERE d.patient_id = '{patient_id}'
                """
            }
        )
        diag_rows = parse_sql_result(diag_result)

        diabetes = False
        vascular_disease = False
        chf_signs = False

        for diag in diag_rows:
            diag_name = (diag.get('diagnosis_name', '') or '').lower()
            diag_code = diag.get('diagnosis_code', '') or ''
            # Check for diabetes
            if 'diabetes' in diag_name or (diag_code and diag_code.startswith('E1')):
                diabetes = True
            # Check for vascular disease (PAD, prior MI, stroke, carotid disease, prior CAD/revascularization)
            if any(term in diag_name for term in ['peripheral vascular', 'peripheral arterial',
                                                    'arterial disease', 'cerebrovascular',
                                                    'carotid', 'prior mi', 'previous mi',
                                                    'history of mi', 'prior coronary',
                                                    'prior revascularization', 'prior cabg',
                                                    'prior pci']):
                vascular_disease = True
            if diag_code and diag_code.startswith(('I70', 'I63', 'I64', 'I65', 'I66', 'I69', 'I25.2')):
                vascular_disease = True
            # Check for clinical CHF signs in diagnostic records
            # CRUSADE requires clinical signs (Killip >= II), not imaging-only findings
            if any(term in diag_name for term in ['heart failure', 'pulmonary congestion', 'chf',
                                                    'cardiac failure', 's3',
                                                    'rales', 'pulmonary edema',
                                                    'jugular venous distension', 'jvd',
                                                    'cardiogenic shock',
                                                    'killip class ii', 'killip class iii',
                                                    'killip class iv']):
                chf_signs = True

        # Also check examination reports for CHF signs
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT e.clinic_diag_name, e.exam_findings, e.exam_conclusion
                FROM examination_report e
                WHERE e.patient_id = '{patient_id}'
                ORDER BY e.report_time DESC
                """
            }
        )
        exam_rows = parse_sql_result(exam_result)

        # CRUSADE 'Signs of CHF' refers to CLINICAL heart failure signs at presentation
        # (i.e., Killip class >= II), NOT asymptomatic imaging findings like reduced EF.
        # Only clinical manifestations (rales, S3, JVD, pulmonary edema, etc.) should flag CHF.
        clinical_chf_terms = ['heart failure', 'chf', 'cardiac failure',
                              'killip class ii', 'killip class iii', 'killip class iv',
                              'killip 2', 'killip 3', 'killip 4',
                              's3 gallop', 'third heart sound',
                              'rales', 'crackles', 'pulmonary congestion', 'pulmonary edema',
                              'jugular venous distension', 'jvd', 'venous distension',
                              'dyspnea at rest', 'orthopnea',
                              'cardiogenic shock']
        # Imaging-only terms that should NOT by themselves trigger CHF in CRUSADE
        # (These may indicate systolic dysfunction but without clinical signs = Killip I)
        imaging_terms = ['lv dysfunction', 'ventricular dysfunction', 'reduced lv',
                         'reduced ejection', 'lvef', 'hypokinesis', 'wall motion abnormality']

        import re

        def is_negated(text, term):
            """Check if a term is negated in the given text."""
            # Find the position of the term in text
            idx = text.find(term)
            if idx == -1:
                return False
            # Check the 30 characters before the term for negation words
            prefix = text[max(0, idx - 30):idx]
            negation_patterns = [
                r'\bno\b', r'\bwithout\b', r'\babsent\b', r'\bnegative\b',
                r'\bdenies\b', r'\bdenied\b', r'\bnot\b', r'\bnor\b',
                r'\bno evidence\b', r'\bno sonographic evidence\b'
            ]
            for pattern in negation_patterns:
                if re.search(pattern, prefix):
                    return True
            return False

        for exam in exam_rows:
            for field in ['clinic_diag_name', 'exam_findings', 'exam_conclusion']:
                field_text = (exam.get(field, '') or '').lower()
                # Check clinical CHF terms, but only if not negated
                for term in clinical_chf_terms:
                    if term in field_text and not is_negated(field_text, term):
                        chf_signs = True
                        break
                if chf_signs:
                    break
            if chf_signs:
                break

        return {
            'sex': sex,
            'age': int(age) if age else 60,
            'heart_rate': heart_rate,
            'systolic_bp': systolic_bp,
            'hematocrit': hematocrit,
            'creatinine': creatinine,
            'weight': weight,
            'diabetes': diabetes,
            'vascular_disease': vascular_disease,
            'chf_signs': chf_signs,
            'warnings': warnings_list
        }

    finally:
        await manager.cleanup()


def calculate_crusade_score(data: dict) -> dict:
    """Calculate the CRUSADE Score for Post-MI Bleeding Risk."""

    sex = data['sex']
    age = int(data['age'])
    heart_rate = data['heart_rate']
    systolic_bp = data['systolic_bp']
    hematocrit = data['hematocrit']
    creatinine = data['creatinine']
    weight = data['weight']
    diabetes = data['diabetes']
    vascular_disease = data['vascular_disease']
    chf_signs = data['chf_signs']

    # Step 1: Calculate Creatinine Clearance using Cockcroft-Gault
    if sex == 'Female':
        crcl = ((140 - age) * weight * 0.85) / (72 * creatinine)
    else:
        crcl = ((140 - age) * weight) / (72 * creatinine)
    crcl = round(crcl, 1)

    # Step 2: Assign CRUSADE points
    points = 0

    # Sex
    sex_points = 8 if sex == 'Female' else 0
    points += sex_points

    # Heart Rate
    if heart_rate < 70:
        hr_points = 0
    elif 70 <= heart_rate <= 89:
        hr_points = 5
    elif 90 <= heart_rate <= 109:
        hr_points = 14
    elif 110 <= heart_rate <= 149:
        hr_points = 22
    else:  # >= 150
        hr_points = 34
    points += hr_points

    # Systolic BP
    if systolic_bp >= 160:
        sbp_points = 0
    elif 120 <= systolic_bp <= 159:
        sbp_points = 3
    elif 90 <= systolic_bp <= 119:
        sbp_points = 8
    elif 80 <= systolic_bp <= 89:
        sbp_points = 11
    else:  # < 80
        sbp_points = 15
    points += sbp_points

    # Hematocrit
    if hematocrit >= 43:
        hct_points = 0
    elif 36 <= hematocrit <= 42:
        hct_points = 4
    elif 31 <= hematocrit <= 35:
        hct_points = 8
    elif 25 <= hematocrit <= 30:
        hct_points = 11
    else:  # < 25
        hct_points = 16
    points += hct_points

    # Creatinine Clearance
    if crcl >= 90:
        crcl_points = 0
    elif 60 <= crcl < 90:
        crcl_points = 3
    elif 30 <= crcl < 60:
        crcl_points = 8
    elif 15 <= crcl < 30:
        crcl_points = 12
    else:  # < 15
        crcl_points = 14
    points += crcl_points

    # Signs of CHF at presentation
    chf_points = 7 if chf_signs else 0
    points += chf_points

    # History of Vascular Disease
    vascular_points = 6 if vascular_disease else 0
    points += vascular_points

    # History of Diabetes
    diabetes_points = 6 if diabetes else 0
    points += diabetes_points

    # Step 3: Determine risk category
    if points <= 20:
        risk_category = 'Very Low Risk'
        bleeding_rate = '3.1%'
    elif 21 <= points <= 30:
        risk_category = 'Low Risk'
        bleeding_rate = '5.5%'
    elif 31 <= points <= 40:
        risk_category = 'Moderate Risk'
        bleeding_rate = '8.6%'
    elif 41 <= points <= 50:
        risk_category = 'High Risk'
        bleeding_rate = '11.9%'
    else:
        risk_category = 'Very High Risk'
        bleeding_rate = '19.5%'

    return {
        'crusade_score': points,
        'risk_category': risk_category,
        'bleeding_rate': bleeding_rate,
        'crcl': crcl,
        'components': {
            'sex_points': sex_points,
            'heart_rate_points': hr_points,
            'systolic_bp_points': sbp_points,
            'hematocrit_points': hct_points,
            'crcl_points': crcl_points,
            'chf_points': chf_points,
            'vascular_disease_points': vascular_points,
            'diabetes_points': diabetes_points
        }
    }


async def main():
    parser = argparse.ArgumentParser(description='CRUSADE Score for Post-MI Bleeding Risk Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR database')
    args = parser.parse_args()

    # Get patient data
    data = await get_patient_data(args.patient_id)

    # Calculate CRUSADE score
    result = calculate_crusade_score(data)

    # Output
    print(f"\nCRUSADE Score for Post-MI Bleeding Risk")
    print(f"=" * 45)
    print(f"Patient ID: {args.patient_id}")
    print(f"\nPatient Inputs:")
    print(f"  Sex: {data['sex']} ({result['components']['sex_points']} pts)")
    print(f"  Age: {data['age']} years")
    print(f"  Heart Rate: {data['heart_rate']} bpm ({result['components']['heart_rate_points']} pts)")
    print(f"  Systolic BP: {data['systolic_bp']} mmHg ({result['components']['systolic_bp_points']} pts)")
    print(f"  Hematocrit: {data['hematocrit']}% ({result['components']['hematocrit_points']} pts)")
    print(f"  Creatinine: {data['creatinine']} mg/dL")
    print(f"  Creatinine Clearance (Cockcroft-Gault): {result['crcl']} mL/min ({result['components']['crcl_points']} pts)")
    print(f"  Signs of CHF: {'Yes' if data['chf_signs'] else 'No'} ({result['components']['chf_points']} pts)")
    print(f"  History of Vascular Disease: {'Yes' if data['vascular_disease'] else 'No'} ({result['components']['vascular_disease_points']} pts)")
    print(f"  History of Diabetes: {'Yes' if data['diabetes'] else 'No'} ({result['components']['diabetes_points']} pts)")
    print(f"\nResults:")
    print(f"  Total CRUSADE Score: {result['crusade_score']}")
    print(f"  Bleeding Risk Category: {result['risk_category']}")
    print(f"  Estimated In-Hospital Major Bleeding Rate: {result['bleeding_rate']}")
    if data.get('warnings'):
        print(f"\nWarnings:")
        for w in data['warnings']:
            print(f"  - {w}")


if __name__ == '__main__':
    asyncio.run(main())
