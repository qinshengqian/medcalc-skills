#!/usr/bin/env python3
"""
McMahon Score for Rhabdomyolysis
Predicts mortality or need for renal replacement therapy (RRT) in rhabdomyolysis patients.
"""

import argparse
import json
import os
import re

import psycopg2
import psycopg2.extras


def get_db_connection():
    """Establish a database connection using the configured DSN."""
    dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(dsn)
    conn.set_session(autocommit=True, readonly=True)
    return conn


def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database."""
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Get patient age, gender, and admission_time from visit_inpatient
        cur.execute("""
            SELECT patient_age, gender, admission_time FROM visit_inpatient
            WHERE patient_id = %s
            ORDER BY admission_time DESC LIMIT 1
        """, (patient_id,))
        visit_row = cur.fetchone()
        if visit_row is None:
            raise ValueError(f"No visit_inpatient record found for patient {patient_id}")
        age = int(visit_row['patient_age'])
        gender = visit_row['gender']
        admission_time = visit_row.get('admission_time')  # May be None

        # Get lab values from laboratory_result using ILIKE for flexible name matching
        # Order by report_time ASC so first occurrence is the initial (admission) value
        cur.execute("""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = %s
            AND (
                test_item_name ILIKE '%%creatinine%%'
                OR test_item_name ILIKE '%%calcium%%'
                OR test_item_name ILIKE '%%phosph%%'
                OR test_item_name ILIKE '%%creatine k%%'
                OR test_item_name ILIKE '%%cpk%%'
                OR test_item_name ILIKE '%%bicarbonate%%'
                OR test_item_name ILIKE '%%co2%%'
                OR test_item_name ILIKE '%%hco3%%'
            )
            AND is_valid = true
            ORDER BY report_time ASC
        """, (patient_id,))
        lab_rows = cur.fetchall()

        # Extract initial admission values (first value on or after admission_time)
        # For McMahon score, "initial" means the first value on this admission
        labs = {}
        pre_admission_labs = {}
        for row in lab_rows:
            name = row['test_item_name'].lower()
            val = row['test_result']
            report_time = row.get('report_time')
            # Skip non-numeric results (e.g., '1+' for dipstick protein)
            try:
                val_float = float(val)
            except (ValueError, TypeError):
                continue

            # If admission_time or report_time is None, treat all labs as admission labs
            is_admission_lab = (admission_time is None) or (report_time is None) or (report_time >= admission_time)

            # Map to canonical names, excluding urine creatinine from serum creatinine
            canonical = None
            if 'creatinine' in name and 'urine' not in name:
                canonical = 'creatinine'
            elif 'calcium' in name:
                canonical = 'calcium'
            elif 'phosph' in name:
                canonical = 'phosphate'
            elif 'creatine k' in name or 'cpk' in name:
                canonical = 'ck'
            elif 'bicarbonate' in name or 'co2' in name or 'hco3' in name:
                canonical = 'bicarbonate'

            if canonical is None:
                continue

            if is_admission_lab:
                if canonical not in labs:
                    labs[canonical] = val_float
            else:
                if canonical not in pre_admission_labs:
                    pre_admission_labs[canonical] = val_float

        # Fall back to pre-admission values if no admission value found
        for canonical in ['creatinine', 'calcium', 'phosphate', 'ck', 'bicarbonate']:
            if canonical not in labs and canonical in pre_admission_labs:
                labs[canonical] = pre_admission_labs[canonical]

        # Check for favorable cause of rhabdomyolysis
        cur.execute("""
            SELECT diagnosis_name FROM diagnostic_record
            WHERE patient_id = %s AND is_valid = true
        """, (patient_id,))
        diag_rows = cur.fetchall()
        diagnoses = [d['diagnosis_name'].lower() for d in diag_rows]

        # Check admission record for cause details
        cur.execute("""
            SELECT present_illness, past_medical_history, admission_diagnosis
            FROM admission_record
            WHERE patient_id = %s AND is_valid = true
            ORDER BY create_time DESC LIMIT 1
        """, (patient_id,))
        adm_row = cur.fetchone()

        # Check order_inpatient for statin use
        cur.execute("""
            SELECT order_name FROM order_inpatient
            WHERE patient_id = %s
            AND drug_flag = '1' AND is_valid = true
        """, (patient_id,))
        order_rows = cur.fetchall()
        medications = [o['order_name'].lower() for o in order_rows]

        cur.close()

        # Determine if cause is favorable (seizures, syncope, exercise, statins, myositis)
        favorable_keywords = ['seizure', 'syncope', 'exercise', 'myositis',
                              'epilepsy', 'convulsion', 'faint']
        all_text = ' '.join(diagnoses)
        if adm_row:
            all_text += ' ' + (adm_row.get('present_illness') or '')
            all_text += ' ' + (adm_row.get('past_medical_history') or '')
            all_text += ' ' + (adm_row.get('admission_diagnosis') or '')
        all_text_lower = all_text.lower()

        # Check for negation patterns before keywords
        favorable_cause = False
        for kw in favorable_keywords:
            pattern = r'(?:(?:no|without|denies|negative for|not)\s+(?:history of\s+)?' + re.escape(kw) + r')'
            if kw in all_text_lower and not re.search(pattern, all_text_lower):
                favorable_cause = True
                break

        # Check medications specifically for statin drugs
        statin_meds = [m for m in medications if 'statin' in m]
        if statin_meds:
            favorable_cause = True

        # Also check for statin in diagnosis/admission text without negation
        statin_pattern = r'(?:(?:no|without|denies|negative for|not)\s+(?:history of\s+)?statin)'
        if 'statin' in all_text_lower and not re.search(statin_pattern, all_text_lower):
            favorable_cause = True

        return {
            'age': age,
            'gender': gender,
            'creatinine': labs.get('creatinine', None),
            'calcium': labs.get('calcium', None),
            'ck': labs.get('ck', None),
            'phosphate': labs.get('phosphate', None),
            'bicarbonate': labs.get('bicarbonate', None),
            'favorable_cause': favorable_cause
        }
    finally:
        conn.close()


def calculate_mcmahon_score(data: dict) -> dict:
    """Calculate the McMahon Score for Rhabdomyolysis."""
    score = 0.0
    details = {}
    warnings = []

    # Age
    age = data['age']
    if age <= 50:
        age_pts = 0
    elif 51 <= age <= 70:
        age_pts = 1.5
    elif 71 <= age <= 80:
        age_pts = 2.5
    else:
        age_pts = 3
    score += age_pts
    details['age_points'] = age_pts

    # Sex
    if data['gender'].lower() == 'female':
        sex_pts = 1
    else:
        sex_pts = 0
    score += sex_pts
    details['sex_points'] = sex_pts

    # Initial Creatinine (mg/dL)
    cr = data['creatinine']
    if cr is None:
        warnings.append('Creatinine value not found - cannot score accurately')
        cr_pts = None
    elif cr < 1.4:
        cr_pts = 0
    elif 1.4 <= cr <= 2.2:
        cr_pts = 1.5
    else:
        cr_pts = 3
    if cr_pts is not None:
        score += cr_pts
    details['creatinine_points'] = cr_pts

    # Initial Calcium (mg/dL)
    ca = data['calcium']
    if ca is None:
        warnings.append('Calcium value not found - defaulting to >=7.5 (0 points).')
        ca_pts = 0  # Default: assume normal calcium if not measured
    elif ca >= 7.5:
        ca_pts = 0
    else:
        ca_pts = 2
    score += ca_pts
    details['calcium_points'] = ca_pts

    # Initial CPK (U/L)
    ck = data['ck']
    if ck is None:
        warnings.append('CK/CPK value not found - cannot fully assess rhabdomyolysis severity. Score calculated without CK component (assumed <=40,000).')
        ck_pts = 0  # Default: assume <=40,000 if not measured
    elif ck <= 40000:
        ck_pts = 0
    else:
        ck_pts = 2
    score += ck_pts
    details['ck_points'] = ck_pts

    # Cause
    if data['favorable_cause']:
        cause_pts = 0
    else:
        cause_pts = 3
    score += cause_pts
    details['cause_points'] = cause_pts

    # Initial Phosphate (mg/dL)
    phos = data['phosphate']
    if phos is None:
        warnings.append('Phosphate value not found - cannot score accurately')
        phos_pts = None
    elif phos < 4.0:
        phos_pts = 0
    elif 4.0 <= phos <= 5.4:
        phos_pts = 1.5
    else:
        phos_pts = 3
    if phos_pts is not None:
        score += phos_pts
    details['phosphate_points'] = phos_pts

    # Initial Bicarbonate (mEq/L)
    bicarb = data['bicarbonate']
    if bicarb is None:
        warnings.append('Bicarbonate value not found - cannot score accurately')
        bicarb_pts = None
    elif bicarb >= 19:
        bicarb_pts = 0
    else:
        bicarb_pts = 2
    if bicarb_pts is not None:
        score += bicarb_pts
    details['bicarbonate_points'] = bicarb_pts

    # Risk category
    if score < 6:
        risk_category = "Low risk"
        risk_detail = "~3% risk of death or AKI requiring RRT. Recommend usual care."
    elif score <= 10:
        risk_category = "High risk"
        risk_detail = "Significantly elevated risk of RRT or death. Renal protective therapies should be considered irrespective of admission CPK."
    else:
        risk_category = "Very high risk"
        risk_detail = "52-61% risk of RRT or death. Intensive monitoring and early nephrology/ICU involvement."

    return {
        'mcmahon_score': score,
        'risk_category': risk_category,
        'risk_detail': risk_detail,
        'score_breakdown': details,
        'warnings': warnings,
        'inputs': data
    }


def main():
    parser = argparse.ArgumentParser(description='McMahon Score for Rhabdomyolysis')
    parser.add_argument('--patient_id', type=str, required=True,
                        help='Patient ID')
    args = parser.parse_args()

    data = get_patient_data(args.patient_id)
    result = calculate_mcmahon_score(data)

    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
