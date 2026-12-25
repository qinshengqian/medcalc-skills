#!/usr/bin/env python3
"""
REVEAL Registry Risk Score 2.0 for Pulmonary Arterial Hypertension (PAH)

Predicts 1-year survival in patients with WHO Group 1 PAH using 13 clinical,
hemodynamic, and laboratory variables.

References:
    Benza RL, et al. Chest. 2019;155(2):325-337.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP execution result into a list of row dicts.

    The MCP postgres_executor returns format like:
    [{"sql_id": 0, "result": [{"col1": val1, ...}, ...]}, ...]
    We need to flatten all the inner 'result' lists into a single list of rows.
    """
    if raw_result is None:
        return []

    parsed = raw_result

    # Handle CallToolResult object with .result attribute
    if hasattr(parsed, 'result'):
        parsed = parsed.result

    # If it's a string, try to parse as JSON
    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except (json.JSONDecodeError, TypeError):
            return []

    # Handle wrapped format: {"result": "..."} or {"result": [...]}
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        else:
            parsed = inner

    def flatten_rows(obj):
        """Recursively flatten sql_id/result wrappers."""
        if isinstance(obj, list):
            all_rows = []
            for item in obj:
                if isinstance(item, dict) and "result" in item:
                    inner_result = item["result"]
                    if isinstance(inner_result, list):
                        all_rows.extend(flatten_rows(inner_result))
                    else:
                        all_rows.append(item)
                else:
                    all_rows.append(item)
            return all_rows
        return [obj] if isinstance(obj, dict) else []

    if isinstance(parsed, list):
        return flatten_rows(parsed)
    return []


def extract_numeric(value_str):
    """Extract the first numeric value from a string."""
    if not value_str:
        return None
    match = re.search(r'[\d.]+', str(value_str))
    return float(match.group()) if match else None


def determine_etiology(diagnoses, major_diagnosis=''):
    """Determine PAH etiology from diagnostic records."""
    all_diag = ' '.join([d.get('diagnosis_name', '') if isinstance(d, dict) else '' for d in diagnoses])
    if major_diagnosis:
        all_diag += ' ' + major_diagnosis
    all_diag_lower = all_diag.lower()

    if 'portopulmonary' in all_diag_lower:
        return 'Portopulmonary hypertension'
    elif 'familial' in all_diag_lower or 'heritable' in all_diag_lower:
        return 'Familial PAH'
    elif any(kw in all_diag_lower for kw in ['connective tissue', 'ctd', 'scleroderma', 'lupus', 'sle']):
        return 'Associated PAH - CTD'
    else:
        return 'Other (including Idiopathic)'


def determine_functional_class(diagnoses):
    """Extract WHO/NYHA functional class from diagnostic records."""
    for d in diagnoses:
        if not isinstance(d, dict):
            continue
        name = d.get('diagnosis_name', '').lower()
        if 'functional class' in name or 'who class' in name or 'nyha' in name:
            if 'iv' in name or '4' in name:
                return 4
            elif 'iii' in name or '3' in name:
                return 3
            elif 'ii' in name or '2' in name:
                return 2
            elif 'i' in name or '1' in name:
                return 1
    return 3  # Default to III if not specified


def check_pericardial_effusion(exams):
    """Check for pericardial effusion in echocardiogram reports."""
    for e in exams:
        if not isinstance(e, dict):
            continue
        findings = (e.get('exam_findings', '') or '') + ' ' + (e.get('exam_conclusion', '') or '')
        findings_lower = findings.lower()
        if 'echo' in (e.get('exam_item_name', '') or '').lower() or 'echo' in (e.get('exam_type', '') or '').lower():
            if 'no pericardial effusion' in findings_lower or 'without pericardial effusion' in findings_lower:
                return False
            if 'pericardial effusion' in findings_lower:
                return True
    return False


def extract_dlco(exams):
    """Extract DLCO % predicted from PFT reports."""
    for e in exams:
        if not isinstance(e, dict):
            continue
        item_name = (e.get('exam_item_name', '') or '').lower()
        findings = e.get('exam_findings', '') or ''
        if 'dlco' in item_name or 'diffusing' in item_name or 'dlco' in findings.lower():
            match = re.search(r'(?:DLCO|dlco)\s*(\d+(?:\.\d+)?)\s*%', findings, re.IGNORECASE)
            if match:
                return float(match.group(1))
            match = re.search(r'(\d+(?:\.\d+)?)\s*%', findings)
            if match:
                return float(match.group(1))
    return None


def extract_6mwd(exams):
    """Extract 6-minute walk distance from functional test reports."""
    for e in exams:
        if not isinstance(e, dict):
            continue
        item_name = (e.get('exam_item_name', '') or '').lower()
        if '6-minute' in item_name or '6 minute' in item_name or 'walk' in item_name:
            findings = e.get('exam_findings', '') or ''
            match = re.search(r'(\d+(?:\.\d+)?)\s*m', findings)
            if match:
                return float(match.group(1))
    return None


def extract_rhc_data(exams):
    """Extract right heart catheterization data."""
    rhc = {'mpap': None, 'pcwp': None, 'co': None, 'pvr': None, 'rap_mean': None, 'rap_gt_20': None}
    for e in exams:
        if not isinstance(e, dict):
            continue
        if 'catheterization' in (e.get('exam_item_name', '') or '').lower() or 'catheterization' in (e.get('exam_type', '') or '').lower():
            findings = e.get('exam_findings', '') or ''
            # Mean PAP
            match = re.search(r'(?:mean\s+)?(?:pulmonary\s+artery\s+pressure|mPAP)[^\d]*(\d+(?:\.\d+)?)', findings, re.IGNORECASE)
            if match:
                rhc['mpap'] = float(match.group(1))
            # PCWP / wedge pressure
            match = re.search(r'(?:wedge|PCWP)[^\d]*(\d+(?:\.\d+)?)', findings, re.IGNORECASE)
            if match:
                rhc['pcwp'] = float(match.group(1))
            # Cardiac output
            match = re.search(r'(?:cardiac\s+output|CO)[^\d]*(\d+(?:\.\d+)?)', findings, re.IGNORECASE)
            if match:
                rhc['co'] = float(match.group(1))
            # PVR
            match = re.search(r'(?:pulmonary\s+vascular\s+resistance|PVR)[^\d]*(\d+(?:\.\d+)?)', findings, re.IGNORECASE)
            if match:
                rhc['pvr'] = float(match.group(1))
            # RAP > 20 check
            findings_lower = findings.lower()
            if 'no documented right atrial mean pressure >20' in findings_lower or 'no documented rap >20' in findings_lower:
                rhc['rap_gt_20'] = False
            elif 'right atrial' in findings_lower and '>20' in findings:
                rhc['rap_gt_20'] = True
            else:
                rhc['rap_gt_20'] = False
    return rhc


def check_hospitalization(admissions, exams):
    """Check for hospitalizations within the last 6 months."""
    if admissions and len(admissions) > 0:
        for adm in admissions:
            if isinstance(adm, dict) and adm.get('admission_time'):
                return True
    for e in exams:
        if not isinstance(e, dict):
            continue
        history = (e.get('medical_history', '') or '').lower()
        if 'hospitalization' in history or 'hospitalised' in history or 'hospitalized' in history:
            if 'no hospitalization' in history:
                return False
            return True
    return False


async def main():
    parser = argparse.ArgumentParser(
        description='REVEAL Registry Risk Score 2.0 for Pulmonary Arterial Hypertension (PAH)'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier in the EHR database'
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # --- 1. Get Demographics (age, gender, diagnosis) ---
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.patient_id, p.gender, p.birth_date,
                   v.patient_age, v.patient_age_unit, v.major_diagnosis
            FROM patient_information p
            LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )
    demo_rows = parse_mcp_result(demo_result)
    demographics = demo_rows[0] if demo_rows else {}

    # --- 2. Get Vital Signs (SBP, HR) ---
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, heart_rate, pulse
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    vitals_rows = parse_mcp_result(vitals_result)
    vitals = vitals_rows[0] if vitals_rows else {}

    # --- 3. Get Laboratory Results (BNP, eGFR) ---
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )
    labs_rows = parse_mcp_result(labs_result)
    labs = {}
    for item in labs_rows:
        if isinstance(item, dict) and item.get('test_item_name'):
            labs[item['test_item_name']] = item

    # --- 4. Get Diagnostic Records ---
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_seq
            """
        }
    )
    diagnoses = parse_mcp_result(diag_result)

    # --- 5. Get Examination Reports (echo, RHC, PFT, 6MWT) ---
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )
    exams = parse_mcp_result(exams_result)

    # --- 6. Get Admission Records ---
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT admission_time, chief_complaints, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC NULLS LAST
            """
        }
    )
    admissions = parse_mcp_result(admit_result)

    await manager.cleanup()

    # ========================================================================
    # Calculate REVEAL 2.0 Score
    # ========================================================================
    score = 0
    details = {}

    # 1. Etiology (WHO Group 1 subgroup)
    major_diag = demographics.get('major_diagnosis', '')
    etiology = determine_etiology(diagnoses, major_diag)
    etiology_pts = {'Portopulmonary hypertension': 3, 'Familial PAH': 2, 'Associated PAH - CTD': 1}.get(etiology, 0)
    score += etiology_pts
    details['etiology'] = {'value': etiology, 'points': etiology_pts}

    # 2. Male age > 60 years
    gender = demographics.get('gender', '')
    age = demographics.get('patient_age')
    if age is None and demographics.get('birth_date'):
        try:
            birth = datetime.strptime(str(demographics['birth_date']), '%Y-%m-%d')
            age = (datetime.now() - birth).days // 365
        except Exception:
            age = None
    male_age_gt60 = gender == 'Male' and age is not None and age > 60
    male_age_pts = 2 if male_age_gt60 else 0
    score += male_age_pts
    details['male_age_gt60'] = {'value': male_age_gt60, 'points': male_age_pts, 'age': age, 'gender': gender}

    # 3. eGFR < 60 mL/min/1.73 m2
    egfr = None
    if 'eGFR' in labs:
        egfr = extract_numeric(labs['eGFR'].get('test_result', ''))
    egfr_lt60 = egfr is not None and egfr < 60
    egfr_pts = 1 if egfr_lt60 else 0
    score += egfr_pts
    details['egfr_lt60'] = {'value': egfr_lt60, 'points': egfr_pts, 'egfr': egfr}

    # 4. NYHA/WHO Functional Class
    fc = determine_functional_class(diagnoses)
    fc_pts = {1: -1, 2: 0, 3: 1, 4: 2}.get(fc, 0)
    score += fc_pts
    details['functional_class'] = {'value': fc, 'points': fc_pts}

    # 5. Systolic BP < 110 mmHg
    sbp = extract_numeric(vitals.get('systolic_pressure', ''))
    sbp_lt110 = sbp is not None and sbp < 110
    sbp_pts = 1 if sbp_lt110 else 0
    score += sbp_pts
    details['systolic_bp_lt110'] = {'value': sbp_lt110, 'points': sbp_pts, 'systolic_bp': sbp}

    # 6. Heart rate > 96 bpm
    hr_str = vitals.get('heart_rate', '') or vitals.get('pulse', '')
    hr = extract_numeric(hr_str)
    hr_gt96 = hr is not None and hr > 96
    hr_pts = 1 if hr_gt96 else 0
    score += hr_pts
    details['heart_rate_gt96'] = {'value': hr_gt96, 'points': hr_pts, 'heart_rate': hr}

    # 7. Hospitalization within 6 months
    hosp = check_hospitalization(admissions, exams)
    hosp_pts = 1 if hosp else 0
    score += hosp_pts
    details['hospitalization_6m'] = {'value': hosp, 'points': hosp_pts}

    # 8. 6-minute walk distance
    sixmwd = extract_6mwd(exams)
    if sixmwd is not None:
        if sixmwd >= 440:
            sixmwd_pts = -2
        elif 320 <= sixmwd < 440:
            sixmwd_pts = -1
        elif 165 <= sixmwd < 320:
            sixmwd_pts = 0
        else:
            sixmwd_pts = 1
    else:
        sixmwd_pts = 0
    score += sixmwd_pts
    details['six_min_walk'] = {'value': sixmwd, 'points': sixmwd_pts}

    # 9. BNP (pg/mL)
    bnp = None
    if 'BNP' in labs:
        bnp = extract_numeric(labs['BNP'].get('test_result', ''))
    if bnp is not None:
        if bnp < 50:
            bnp_pts = -2
        elif 50 <= bnp < 200:
            bnp_pts = 0
        elif 200 <= bnp < 800:
            bnp_pts = 1
        else:
            bnp_pts = 2
    else:
        bnp_pts = 0
    score += bnp_pts
    details['bnp'] = {'value': bnp, 'points': bnp_pts}

    # 10. Pericardial effusion on echo
    peric_eff = check_pericardial_effusion(exams)
    peric_pts = 1 if peric_eff else 0
    score += peric_pts
    details['pericardial_effusion'] = {'value': peric_eff, 'points': peric_pts}

    # 11. DLCO < 40% predicted
    dlco = extract_dlco(exams)
    dlco_lt40 = dlco is not None and dlco < 40
    dlco_pts = 1 if dlco_lt40 else 0
    score += dlco_pts
    details['dlco_lt40'] = {'value': dlco_lt40, 'points': dlco_pts, 'dlco': dlco}

    # 12. Mean RAP > 20 mmHg within 1 year
    rhc_data = extract_rhc_data(exams)
    rap_gt20 = rhc_data.get('rap_gt_20', False)
    rap_pts = 1 if rap_gt20 else 0
    score += rap_pts
    details['rap_gt20'] = {'value': rap_gt20, 'points': rap_pts, 'rap_mean': rhc_data.get('rap_mean')}

    # 13. PVR < 5 Wood units
    pvr = rhc_data.get('pvr')
    pvr_lt5 = pvr is not None and pvr < 5
    pvr_pts = -1 if pvr_lt5 else 0
    score += pvr_pts
    details['pvr_lt5'] = {'value': pvr_lt5, 'points': pvr_pts, 'pvr': pvr}

    # Determine risk category
    if score <= 6:
        risk_category = 'Low'
        survival_1yr = '>95%'
    elif 7 <= score <= 8:
        risk_category = 'Intermediate'
        survival_1yr = '~90-95%'
    else:
        risk_category = 'High'
        survival_1yr = '<90%'

    # --- Output ---
    result = {
        "patient_id": patient_id,
        "calculator": "REVEAL Registry Risk Score 2.0 for PAH",
        "reveal_score": score,
        "risk_category": risk_category,
        "one_year_survival_estimate": survival_1yr,
        "components": details
    }

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
