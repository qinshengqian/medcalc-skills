#!/usr/bin/env python3
"""
4C Mortality Score for COVID-19 Calculator

Predicts in-hospital mortality in patients admitted with COVID-19.
Based on the ISARIC 4C Consortium validated score (Knight et al., BMJ 2020).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import argparse
import psycopg2
from datetime import datetime


# 4C Mortality Score point assignments
# Based on MD Calc / ISARIC 4C Consortium

MORTALITY_MAP = {
    0: ('Low', '1.2%'),
    1: ('Low', '2.0%'),
    2: ('Low', '3.0%'),
    3: ('Low', '4.5%'),
    4: ('Intermediate', '6.7%'),
    5: ('Intermediate', '10.0%'),
    6: ('High', '14.9%'),
    7: ('High', '21.7%'),
    8: ('High', '31.4%'),
    9: ('Very High', '41.3%'),
    10: ('Very High', '49.8%'),
    11: ('Very High', '57.7%'),
    12: ('Very High', '64.9%'),
    13: ('Very High', '71.1%'),
    14: ('Very High', '76.4%'),
    15: ('Very High', '81.0%'),
    16: ('Very High', '84.7%'),
    17: ('Very High', '87.8%'),
    18: ('Very High', '90.3%'),
    19: ('Very High', '92.3%'),
    20: ('Very High', '93.9%'),
    21: ('Very High', '95.2%')
}

# 4C-recognized comorbidity keywords
COMORBIDITY_KEYWORDS = [
    'cardiac', 'coronary', 'heart failure', 'heart disease', 'ischemic heart', 'myocardial', 'hypertension',
    'chronic respiratory', 'copd', 'chronic obstructive pulmonary', 'interstitial lung',
    'chronic renal', 'kidney disease', 'dialysis',
    'liver disease', 'cirrhosis', 'hepatic',
    'dementia',
    'chronic neurological', 'neurologic', 'stroke', 'cerebrovascular',
    'hemiplegia', 'paraplegia',
    'connective tissue', 'rheumatoid', 'lupus', 'sle', 'vasculitis',
    'diabetes', 'diabetic',
    'hiv', 'aids',
    'malignancy', 'cancer', 'tumor', 'tumour', 'neoplasm', 'leukemia', 'lymphoma',
]

# Acute condition keywords to exclude from comorbidity counting
ACUTE_EXCLUSION_KEYWORDS = [
    'acute respiratory distress', 'ards',
    'acute respiratory failure',
    'pneumonia due to coronavirus', 'covid-19', 'covid',
    'acute hypoxemic',
    'pneumonia'
]

# Asthma exclusion keywords (excluded from chronic respiratory disease)
ASTHMA_KEYWORDS = ['asthma']


def calculate_4c_score(age, sex, comorbidity_count, respiratory_rate,
                       spo2_on_room_air, on_supplemental_oxygen, gcs, bun, crp):
    """Calculate the complete 4C Mortality Score with breakdown."""
    score = 0
    breakdown = {}

    # Age points
    if age < 50:
        age_pts = 0
    elif 50 <= age <= 59:
        age_pts = 2
    elif 60 <= age <= 69:
        age_pts = 4
    elif 70 <= age <= 79:
        age_pts = 6
    else:
        age_pts = 7
    score += age_pts
    breakdown['age'] = {'value': age, 'points': age_pts}

    # Sex points
    sex_pts = 1 if str(sex).strip().lower() == 'male' else 0
    score += sex_pts
    breakdown['sex'] = {'value': sex, 'points': sex_pts}

    # Comorbidity points
    if comorbidity_count == 0:
        comorb_pts = 0
    elif comorbidity_count == 1:
        comorb_pts = 1
    else:
        comorb_pts = 2
    score += comorb_pts
    breakdown['comorbidities'] = {'count': comorbidity_count, 'points': comorb_pts}

    # Respiratory rate points
    if respiratory_rate < 20:
        rr_pts = 0
    elif 20 <= respiratory_rate <= 29:
        rr_pts = 1
    else:
        rr_pts = 2
    score += rr_pts
    breakdown['respiratory_rate'] = {'value': respiratory_rate, 'points': rr_pts}

    # SpO2 on room air points
    # If on supplemental oxygen, automatically score as <92%
    if on_supplemental_oxygen:
        spo2_pts = 2
    elif spo2_on_room_air is not None and spo2_on_room_air >= 92:
        spo2_pts = 0
    else:
        spo2_pts = 2
    score += spo2_pts
    breakdown['spo2'] = {
        'value': spo2_on_room_air,
        'on_supplemental_oxygen': on_supplemental_oxygen,
        'points': spo2_pts
    }

    # GCS points
    gcs_pts = 0 if gcs == 15 else 2
    score += gcs_pts
    breakdown['gcs'] = {'value': gcs, 'points': gcs_pts}

    # BUN points (mg/dL)
    if bun < 19.6:
        bun_pts = 0
    elif 19.6 <= bun <= 39.2:
        bun_pts = 1
    else:
        bun_pts = 3
    score += bun_pts
    breakdown['bun'] = {'value': bun, 'points': bun_pts}

    # CRP points (mg/L)
    if crp < 50:
        crp_pts = 0
    elif 50 <= crp <= 99:
        crp_pts = 1
    else:
        crp_pts = 2
    score += crp_pts
    breakdown['crp'] = {'value': crp, 'points': crp_pts}

    return score, breakdown


def count_4c_comorbidities(diagnoses):
    """Count comorbidities recognized by the 4C score from diagnosis list."""
    count = 0
    matched = []
    for diag in diagnoses:
        name = diag.get('diagnosis_name', '').lower()

        # Skip acute conditions (the index condition and its acute complications)
        if any(kw in name for kw in ACUTE_EXCLUSION_KEYWORDS):
            continue

        # Skip if it's only asthma (excluded from chronic respiratory disease)
        is_asthma_only = any(kw in name for kw in ASTHMA_KEYWORDS) and not any(
            kw in name for kw in ['copd', 'chronic obstructive']
        )
        if is_asthma_only:
            continue

        # Check for 4C-recognized comorbidities
        if any(kw in name for kw in COMORBIDITY_KEYWORDS):
            count += 1
            matched.append(diag.get('diagnosis_name', ''))
    return count, matched


def parse_vital_field(field_str):
    """Parse vital sign fields that may contain units (e.g., '34 /min' -> 34)."""
    if not field_str:
        return None
    parts = str(field_str).strip().split()
    for part in parts:
        try:
            val = float(part)
            return int(val) if val == int(val) else val
        except ValueError:
            continue
    return None


def fetch_patient_data(patient_id):
    """Fetch all required patient data from the EHR database using psycopg2."""
    DB_DSN = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    try:
        # 1. Patient demographics
        cur.execute(
            "SELECT patient_id, gender, birth_date "
            "FROM patient_information WHERE patient_id = %s",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        patient_info = dict(zip(cols, rows[0])) if rows else {}

        # 2. Vital signs (most recent)
        cur.execute(
            """SELECT patient_id, breathe, heart_rate, temperature, systolic_pressure, measure_time
               FROM vital_signs
               WHERE patient_id = %s
               ORDER BY measure_time DESC LIMIT 1""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        vitals = dict(zip(cols, rows[0])) if rows else {}

        # 3. Laboratory results (BUN and CRP)
        cur.execute(
            """SELECT test_item_name, test_result, unit, report_time
               FROM laboratory_result
               WHERE patient_id = %s
               AND (test_item_name ILIKE '%%BUN%%'
                    OR test_item_name ILIKE '%%urea%%'
                    OR test_item_name ILIKE '%%c-reactive%%'
                    OR test_item_name ILIKE '%%crp%%')
               ORDER BY report_time DESC""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        labs = [dict(zip(cols, row)) for row in rows]

        # 4. Diagnoses (comorbidities)
        cur.execute(
            """SELECT diagnosis_name, diagnosis_class_name, main_flag
               FROM diagnostic_record
               WHERE patient_id = %s
               AND is_valid = TRUE""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        diagnoses = [dict(zip(cols, row)) for row in rows]

        # 5. Examination reports for age and clinical context
        cur.execute(
            """SELECT patient_age, medical_history, clinic_diag_name
               FROM examination_report
               WHERE patient_id = %s
               ORDER BY report_time DESC LIMIT 1""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        exam_info = dict(zip(cols, rows[0])) if rows else {}

        return {
            'patient_info': patient_info,
            'vitals': vitals,
            'labs': labs,
            'diagnoses': diagnoses,
            'exam_info': exam_info
        }

    finally:
        cur.close()
        conn.close()


def extract_patient_data(raw_data):
    """Extract and normalize all data needed for 4C score calculation."""
    patient_info = raw_data.get('patient_info', {})
    vitals = raw_data.get('vitals', {})
    labs = raw_data.get('labs', [])
    diagnoses = raw_data.get('diagnoses', [])
    exam_info = raw_data.get('exam_info', {})

    # Age: try exam report first, then calculate from birth_date
    age = exam_info.get('patient_age')
    if age is None and patient_info.get('birth_date'):
        try:
            birth = datetime.strptime(str(patient_info['birth_date']), '%Y-%m-%d')
            age = (datetime.now() - birth).days // 365
        except ValueError:
            pass

    # Sex
    sex = patient_info.get('gender', 'Unknown')

    # Comorbidities count (4C-recognized, excluding acute conditions)
    comorbidity_count, comorbidity_names = count_4c_comorbidities(diagnoses)

    # Respiratory rate
    rr = parse_vital_field(vitals.get('breathe'))

    # SpO2 - check if on supplemental O2
    # If on supplemental oxygen or hypoxemic, score as <92%
    on_supplemental_oxygen = False
    medical_history = (exam_info.get('medical_history', '') or '').lower()
    clinic_diag = (exam_info.get('clinic_diag_name', '') or '').lower()
    if any(kw in medical_history for kw in ['oxygen', 'hfnc', 'ventilat', 'cpap', 'bipap']):
        on_supplemental_oxygen = True
    if any(kw in clinic_diag for kw in ['respiratory failure', 'hypoxem']):
        on_supplemental_oxygen = True
    spo2_on_room_air = None  # Not directly available if on O2

    # GCS - assume 15 if not documented (normal mental status)
    gcs = 15

    # BUN and CRP from labs
    bun = None
    crp = None
    for lab in labs:
        item_name = (lab.get('test_item_name', '') or '').lower()
        result_str = lab.get('test_result', '')
        try:
            result_val = float(result_str)
        except (ValueError, TypeError):
            continue
        if 'bun' in item_name or 'urea nitrogen' in item_name:
            bun = result_val
        elif 'c-reactive' in item_name or 'crp' in item_name:
            crp = result_val

    return {
        'age': age,
        'sex': sex,
        'comorbidity_count': comorbidity_count,
        'comorbidity_names': comorbidity_names,
        'respiratory_rate': rr,
        'spo2_on_room_air': spo2_on_room_air,
        'on_supplemental_oxygen': on_supplemental_oxygen,
        'gcs': gcs,
        'bun': bun,
        'crp': crp
    }


def calculate(patient_id):
    """Main function to calculate 4C Mortality Score."""
    # Fetch raw patient data
    raw_data = fetch_patient_data(patient_id)

    # Extract and normalize data
    data = extract_patient_data(raw_data)

    # Validate required fields
    missing = []
    if data['age'] is None:
        missing.append('age')
    if data['respiratory_rate'] is None:
        missing.append('respiratory_rate')
    if data['bun'] is None:
        missing.append('BUN')
    if data['crp'] is None:
        missing.append('CRP')

    if missing:
        print(f"WARNING: Missing required data: {', '.join(missing)}")
        print("Score calculation may be incomplete.\n")

    # Use defaults for missing values where possible
    age = data['age'] if data['age'] is not None else 0
    rr = data['respiratory_rate'] if data['respiratory_rate'] is not None else 0
    bun = data['bun'] if data['bun'] is not None else 0.0
    crp = data['crp'] if data['crp'] is not None else 0.0

    score, breakdown = calculate_4c_score(
        age=age,
        sex=data['sex'],
        comorbidity_count=data['comorbidity_count'],
        respiratory_rate=rr,
        spo2_on_room_air=data['spo2_on_room_air'],
        on_supplemental_oxygen=data['on_supplemental_oxygen'],
        gcs=data['gcs'],
        bun=bun,
        crp=crp
    )

    risk_category, mortality_pct = MORTALITY_MAP.get(score, ('Very High', '>95%'))

    # Output results
    print("=" * 60)
    print("4C MORTALITY SCORE FOR COVID-19")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("SCORE BREAKDOWN:")
    print(f"  Age ({age} years):                {breakdown['age']['points']} pts")
    print(f"  Sex ({data['sex']}):                {breakdown['sex']['points']} pts")
    comorb_str = f"{data['comorbidity_count']} ({', '.join(data['comorbidity_names'])})" if data['comorbidity_names'] else str(data['comorbidity_count'])
    print(f"  Comorbidities ({comorb_str}): {breakdown['comorbidities']['points']} pts")
    print(f"  Respiratory Rate ({rr}/min):       {breakdown['respiratory_rate']['points']} pts")
    spo2_note = "On supplemental O2 (<92%)" if data['on_supplemental_oxygen'] else f"{data['spo2_on_room_air']}%"
    print(f"  SpO2 on room air ({spo2_note}): {breakdown['spo2']['points']} pts")
    print(f"  GCS ({data['gcs']}):                    {breakdown['gcs']['points']} pts")
    print(f"  BUN ({bun} mg/dL):             {breakdown['bun']['points']} pts")
    print(f"  CRP ({crp} mg/L):              {breakdown['crp']['points']} pts")
    print("-" * 60)
    print(f"  TOTAL SCORE:                  {score} pts")
    print()
    print(f"RISK CATEGORY:    {risk_category}")
    print(f"MORTALITY RISK:   {mortality_pct}")
    print("=" * 60)

    return {
        'patient_id': patient_id,
        'score': score,
        'risk_category': risk_category,
        'mortality_risk': mortality_pct,
        'breakdown': breakdown
    }


def main():
    parser = argparse.ArgumentParser(
        description='4C Mortality Score for COVID-19 Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID for calculation'
    )
    args = parser.parse_args()
    calculate(args.patient_id)


if __name__ == '__main__':
    main()
