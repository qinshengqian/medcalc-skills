#!/usr/bin/env python3
"""
SEX-SHOCK Risk Score for the Development of Cardiogenic Shock

Estimates the risk of in-hospital cardiogenic shock in patients with acute coronary syndrome (ACS).
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        query = f"""
        SELECT jsonb_build_object(
          'patient', to_jsonb(p) - 'medical_institution_code' - 'campus_name' - 'create_time' - 'update_time' - 'is_valid' - 'operator_id' - 'operator_name',
          'vitals', (
            SELECT jsonb_agg((to_jsonb(v) - 'medical_institution_code' - 'campus_name' - 'create_time' - 'update_time' - 'is_valid' - 'operator_id' - 'operator_name') ORDER BY v.measure_time DESC)
            FROM vital_signs v
            WHERE v.patient_id = p.patient_id
          ),
          'labs', (
            SELECT jsonb_agg((to_jsonb(l) - 'medical_institution_code' - 'campus_name' - 'create_time' - 'update_time' - 'is_valid' - 'operator_id' - 'operator_name') ORDER BY l.report_time DESC)
            FROM laboratory_result l
            WHERE l.patient_id = p.patient_id
          ),
          'exams', (
            SELECT jsonb_agg((to_jsonb(e) - 'medical_institution_code' - 'campus_name' - 'create_time' - 'update_time' - 'is_valid' - 'operator_id' - 'operator_name') ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
          ),
          'diagnoses', (
            SELECT jsonb_agg((to_jsonb(d) - 'medical_institution_code' - 'campus_name' - 'create_time' - 'update_time' - 'is_valid' - 'operator_id' - 'operator_name') ORDER BY d.diagnosis_time DESC)
            FROM diagnostic_record d
            WHERE d.patient_id = p.patient_id
          ),
          'admissions', (
            SELECT jsonb_agg((to_jsonb(a) - 'medical_institution_code' - 'campus_name' - 'create_time' - 'update_time' - 'is_valid' - 'operator_id' - 'operator_name') ORDER BY COALESCE(a.admission_time, a.record_time) DESC)
            FROM admission_record a
            WHERE a.patient_id = p.patient_id
          ),
          'visits', (
            SELECT jsonb_agg((to_jsonb(vst) - 'medical_institution_code' - 'campus_name' - 'create_time' - 'update_time' - 'is_valid' - 'operator_id' - 'operator_name') ORDER BY COALESCE(vst.admission_time, vst.discharge_time) DESC)
            FROM visit_inpatient vst
            WHERE vst.patient_id = p.patient_id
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

        # Parse the result - handle various formats from MCP
        if result:
            result_data = json.loads(result) if isinstance(result, str) else result
            if isinstance(result_data, list) and len(result_data) > 0:
                rows = result_data
                if 'result' in rows[0]:
                    inner_raw = rows[0]['result']
                    inner = json.loads(inner_raw) if isinstance(inner_raw, str) else inner_raw
                    if isinstance(inner, list) and len(inner) > 0:
                        row = inner[0]
                    elif isinstance(inner, dict):
                        row = inner
                    else:
                        row = rows[0]
                else:
                    row = rows[0]

                # Extract the jsonb_build_object content
                if 'jsonb_build_object' in row:
                    obj_raw = row['jsonb_build_object']
                    return json.loads(obj_raw) if isinstance(obj_raw, str) else obj_raw
                return row
        return {}
    finally:
        await manager.cleanup()


def parse_numeric(value):
    """Extract numeric value from a string that may contain units."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    match = re.search(r'[\d.]+', s)
    if match:
        try:
            return float(match.group())
        except ValueError:
            return None
    return None


def normalize_dashes(text):
    """Normalize various Unicode dash characters to regular hyphens for reliable matching."""
    return re.sub(r'[\u2013\u2014\u2212\u2010\u2011\u2012\u2015\u0097\u2016]', '-', text)


def extract_variables(data: dict) -> dict:
    """Extract SEX-SHOCK variables from patient data."""
    variables = {}

    # Patient demographics
    patient = data.get('patient', {})
    visits = data.get('visits', [])
    variables['sex'] = patient.get('gender', visits[0].get('gender', 'Unknown') if visits else 'Unknown')
    variables['age'] = visits[0].get('patient_age', 0) if visits else 0
    variables['age_gt_70'] = variables['age'] > 70

    # Vitals
    vitals = data.get('vitals', [])
    if vitals:
        v = vitals[0]
        sbp = parse_numeric(v.get('systolic_pressure', 0))
        dbp = parse_numeric(v.get('diastolic_pressure', 0))
        hr = parse_numeric(v.get('heart_rate', 0) or v.get('pulse', 0))
        sbp = sbp if sbp else 0
        dbp = dbp if dbp else 0
        hr = hr if hr else 0
        variables['sbp'] = sbp
        variables['dbp'] = dbp
        variables['pulse_pressure'] = sbp - dbp
        variables['heart_rate'] = hr
        variables['sbp_lt_125_and_pp_lt_45'] = (sbp < 125) and ((sbp - dbp) < 45)
        variables['heart_rate_gt_90'] = hr > 90
    else:
        variables['sbp'] = 0
        variables['dbp'] = 0
        variables['pulse_pressure'] = 0
        variables['heart_rate'] = 0
        variables['sbp_lt_125_and_pp_lt_45'] = False
        variables['heart_rate_gt_90'] = False

    # Labs - glucose and CRP
    labs = data.get('labs', [])
    variables['glycemia_mmol'] = None
    variables['crp'] = None
    variables['glycemia_mg_dl'] = None
    for lab in labs:
        item_name = (lab.get('test_item_name', '') or '').lower()
        test_result_str = lab.get('test_result', '')
        test_result_num = parse_numeric(test_result_str)

        if 'glucose' in item_name and test_result_num is not None:
            unit = (lab.get('unit', '') or '').lower().strip()
            # Physiological sanity check: glucose < 25 is almost certainly mmol/L
            # (25 mg/dL = 1.4 mmol/L would be lethal hypoglycemia)
            # Normal fasting: 3.9-5.6 mmol/L (70-100 mg/dL)
            # Diabetes threshold: ~7.0 mmol/L (126 mg/dL)
            if 'mmol' in unit or test_result_num < 25:
                # Already in mmol/L (or value is physiologically consistent with mmol/L)
                variables['glycemia_mmol'] = test_result_num
                variables['glycemia_mg_dl'] = test_result_num * 18.0
            else:
                # Assume mg/dL (convert to mmol/L by dividing by 18)
                variables['glycemia_mg_dl'] = test_result_num
                variables['glycemia_mmol'] = test_result_num / 18.0

        if ('c-reactive protein' in item_name or 'crp' in item_name) and test_result_num is not None:
            variables['crp'] = test_result_num

    variables['glycemia_gt_10'] = (variables['glycemia_mmol'] is not None) and (variables['glycemia_mmol'] > 10)

    # Exams - ECG and Echo
    exams = data.get('exams', [])
    variables['st_elevation'] = False
    variables['lvef'] = None
    for exam in exams:
        exam_type = (exam.get('exam_type', '') or '').lower()
        findings = (exam.get('exam_findings', '') or '').lower()
        conclusion = (exam.get('exam_conclusion', '') or '').lower()
        intact_report = (exam.get('intact_exam_report', '') or '').lower()
        summary_note = (exam.get('summary_note', '') or '').lower()

        combined_text = findings + ' ' + conclusion + ' ' + intact_report + ' ' + summary_note

        # Normalize Unicode dashes for reliable matching
        combined_text_norm = normalize_dashes(combined_text)

        # Check for ST elevation - broader pattern matching with normalized dashes
        # With negation handling: 'no ST elevation', 'without ST elevation', etc.
        # Also check 'cardiology' exam type as ECGs may be filed there
        is_ecg_report = ('ecg' in exam_type or 'electrocardiogram' in exam_type or 'ekg' in exam_type or
                         ('cardiol' in exam_type and ('st' in combined_text_norm or 'rhythm' in combined_text_norm or 'qrs' in combined_text_norm)))
        if is_ecg_report:
            negation_patterns = [
                'no st elevation', 'no st-elevation',
                'no st segment elevation', 'no st-segment elevation',
                'without st elevation', 'without st-elevation',
                'absent st elevation', 'absent st-segment elevation',
                'no significant st elevation',
                'no ste', 'no stemi'
            ]
            has_negation = any(p in combined_text_norm for p in negation_patterns)
            if not has_negation:
                st_patterns = [
                    'st elevation', 'st-elevation',
                    'st segment elevation', 'st-segment elevation',
                    'ste in', 'stemi'
                ]
                for pattern in st_patterns:
                    if pattern in combined_text_norm:
                        variables['st_elevation'] = True
                        break

        # Check for LVEF in echo
        if 'echo' in exam_type or 'echocardiograph' in exam_type or 'ultrasound' in exam_type:
            lvef_match = re.search(r'lvef\s*[~\u2248approx ]*(?:\w+\s+)*?(\d+)', combined_text)
            if lvef_match:
                val = int(lvef_match.group(1))
                if 10 <= val <= 80:  # sanity check for LVEF range
                    variables['lvef'] = val
            if variables['lvef'] is None:
                ef_match = re.search(r'ejection fraction\s*[~\u2248approx ]*(?:\w+\s+)*?(\d+)', combined_text)
                if ef_match:
                    val = int(ef_match.group(1))
                    if 10 <= val <= 80:  # sanity check for LVEF range
                        variables['lvef'] = val
            if variables['lvef'] is None:
                ef_short_match = re.search(r'\bef\s*[~\u2248approx ]*\s*(\d+)', combined_text)
                if ef_short_match:
                    val = int(ef_short_match.group(1))
                    if 10 <= val <= 80:  # sanity check for LVEF range
                        variables['lvef'] = val

    # Diagnoses - Killip class and cardiac arrest
    diagnoses = data.get('diagnoses', [])
    variables['killip_class_iii'] = False
    variables['cardiac_arrest'] = False
    for diag in diagnoses:
        diag_name = (diag.get('diagnosis_name', '') or '').lower()
        if 'killip class iii' in diag_name or 'killip iii' in diag_name:
            variables['killip_class_iii'] = True
        if 'cardiac arrest' in diag_name and not re.search(r'no\s+cardiac\s+arrest|without\s+cardiac\s+arrest|denies\s+cardiac\s+arrest', diag_name):
            variables['cardiac_arrest'] = True

    # Also check admission record for cardiac arrest and Killip class
    admissions = data.get('admissions', [])
    for adm in admissions:
        present_illness = (adm.get('present_illness', '') or '').lower()
        physical_exam = (adm.get('physical_examination', '') or '').lower()
        # Check for cardiac arrest with negation handling
        if 'cardiac arrest' in present_illness:
            if not re.search(r'no\s+cardiac\s+arrest|without\s+cardiac\s+arrest|denies\s+cardiac\s+arrest', present_illness):
                variables['cardiac_arrest'] = True
        if 'cardiac arrest' in physical_exam:
            if not re.search(r'no\s+cardiac\s+arrest|without\s+cardiac\s+arrest|denies\s+cardiac\s+arrest', physical_exam):
                variables['cardiac_arrest'] = True
        if 'killip class iii' in present_illness or 'killip class iii' in physical_exam:
            variables['killip_class_iii'] = True

    # PCI status - check exam reports and orders
    variables['pci_received'] = False
    for exam in exams:
        exam_conclusion = (exam.get('exam_conclusion', '') or '').lower()
        exam_findings = (exam.get('exam_findings', '') or '').lower()
        combined_pci_text = exam_conclusion + ' ' + exam_findings
        # Check for negation patterns first - comprehensive list
        pci_negation_patterns = [
            'no pci', 'not pci', 'without pci', 'pci was not',
            'pci not performed', 'no percutaneous',
            'no stent', 'without stenting', 'stenting was not',
            'no angioplasty', 'without angioplasty',
            'diagnostic only', 'diagnostic cath', 'no intervention',
            'without intervention', 'medical therapy'
        ]
        pci_negation = any(p in combined_pci_text for p in pci_negation_patterns)
        # Also check for positive PCI indicators
        pci_positive = any(p in combined_pci_text for p in [
            'stent placed', 'stent implanted', 'stent deployed',
            'pci performed', 'pci was performed', 'successful pci',
            'angioplasty performed', 'balloon angioplasty',
            'percutaneous intervention performed'
        ])
        if pci_positive and not pci_negation:
            variables['pci_received'] = True

    return variables


def calculate_sex_shock_score(variables: dict) -> dict:
    """Calculate the SEX-SHOCK Risk Score."""
    score = 0
    details = []

    # Age >70 years: Yes = 1, No = 0
    age_pts = 1 if variables.get('age_gt_70', False) else 0
    score += age_pts
    details.append(('Age >70', variables.get('age'), age_pts))

    # Sex: Female = 1, Male = 0
    sex_pts = 1 if variables.get('sex', 'Male') == 'Female' else 0
    score += sex_pts
    details.append(('Sex (Female=1)', variables.get('sex'), sex_pts))

    # Received PCI: No = 1, Yes = 0
    pci_pts = 1 if not variables.get('pci_received', False) else 0
    score += pci_pts
    details.append(('No PCI', not variables.get('pci_received', False), pci_pts))

    # Glycemia >10 mmol/L: Yes = 1, No = 0
    glyc_pts = 1 if variables.get('glycemia_gt_10', False) else 0
    score += glyc_pts
    details.append(('Glycemia >10 mmol/L', f"{variables.get('glycemia_mmol', 'N/A'):.1f} mmol/L" if variables.get('glycemia_mmol') else 'N/A', glyc_pts))

    # SBP <125 and PP <45 mmHg: Yes = 1, No = 0
    sbp_pp_pts = 1 if variables.get('sbp_lt_125_and_pp_lt_45', False) else 0
    score += sbp_pp_pts
    details.append(('SBP<125 & PP<45', f"SBP={variables.get('sbp')}, PP={variables.get('pulse_pressure')}", sbp_pp_pts))

    # Heart rate >90/min: Yes = 1, No = 0
    hr_pts = 1 if variables.get('heart_rate_gt_90', False) else 0
    score += hr_pts
    details.append(('HR >90/min', variables.get('heart_rate'), hr_pts))

    # Killip class III: Yes = 1, No = 0
    killip_pts = 1 if variables.get('killip_class_iii', False) else 0
    score += killip_pts
    details.append(('Killip class III', variables.get('killip_class_iii'), killip_pts))

    # Presentation as cardiac arrest: Yes = 1, No = 0
    arrest_pts = 1 if variables.get('cardiac_arrest', False) else 0
    score += arrest_pts
    details.append(('Cardiac arrest', variables.get('cardiac_arrest'), arrest_pts))

    # LVEF: <35% = 2, 35-50% = 1, >50% = 0
    lvef = variables.get('lvef')
    if lvef is not None:
        if lvef < 35:
            lvef_pts = 2
        elif 35 <= lvef <= 50:
            lvef_pts = 1
        else:
            lvef_pts = 0
    else:
        lvef_pts = 0
    score += lvef_pts
    details.append(('LVEF', f"{lvef}%" if lvef is not None else 'N/A', lvef_pts))

    # ST-segment elevation: Yes = 1, No = 0
    st_pts = 1 if variables.get('st_elevation', False) else 0
    score += st_pts
    details.append(('ST elevation', variables.get('st_elevation'), st_pts))

    # CRP (mg/L): continuous variable, weighted as 0.027 per mg/L
    crp = variables.get('crp')
    if crp is not None:
        crp_pts = 0.027 * crp
    else:
        crp_pts = 0
    score += crp_pts
    details.append(('CRP (0.027\u00d7mg/L)', f"{crp} mg/L" if crp is not None else 'N/A', round(crp_pts, 3)))

    # Calculate probability using logistic regression
    log_odds = -1.956 + (0.667 * score)
    probability_shock = 1 / (1 + math.exp(-log_odds))

    return {
        'score': round(score, 3),
        'probability_shock_percent': round(probability_shock * 100, 2),
        'details': details,
        'components': {
            'age_gt_70': variables.get('age_gt_70'),
            'age': variables.get('age'),
            'sex': variables.get('sex'),
            'pci_received': variables.get('pci_received'),
            'glycemia_mg_dL': variables.get('glycemia_mg_dl'),
            'glycemia_mmol_L': round(variables.get('glycemia_mmol'), 1) if variables.get('glycemia_mmol') else None,
            'glycemia_gt_10': variables.get('glycemia_gt_10'),
            'sbp': variables.get('sbp'),
            'pulse_pressure': variables.get('pulse_pressure'),
            'sbp_lt_125_and_pp_lt_45': variables.get('sbp_lt_125_and_pp_lt_45'),
            'heart_rate': variables.get('heart_rate'),
            'heart_rate_gt_90': variables.get('heart_rate_gt_90'),
            'killip_class_iii': variables.get('killip_class_iii'),
            'cardiac_arrest': variables.get('cardiac_arrest'),
            'lvef': variables.get('lvef'),
            'st_elevation': variables.get('st_elevation'),
            'crp_mg_L': variables.get('crp')
        }
    }


async def main_async(patient_id: str):
    """Main async function."""
    data = await fetch_patient_data(patient_id)
    if not data:
        print(f"No data found for patient_id: {patient_id}")
        sys.exit(1)

    # Ensure data is a dict (may be returned as JSON string)
    if isinstance(data, str):
        data = json.loads(data)

    variables = extract_variables(data)
    result = calculate_sex_shock_score(variables)

    print(f"\nSEX-SHOCK Risk Score for Patient {patient_id}")
    print(f"=" * 55)
    print(f"\nInput Parameters:")
    for key, value in result['components'].items():
        print(f"  {key}: {value}")
    print(f"\nScore Components:")
    for name, value, pts in result['details']:
        print(f"  {name}: {value} \u2192 {pts} pts")
    print(f"\nResults:")
    print(f"  SEX-SHOCK Score: {result['score']}")
    print(f"  Estimated Probability of In-Hospital Cardiogenic Shock: {result['probability_shock_percent']}%")


def main():
    parser = argparse.ArgumentParser(description='SEX-SHOCK Risk Score Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
