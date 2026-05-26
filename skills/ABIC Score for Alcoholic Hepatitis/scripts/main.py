#!/usr/bin/env python3
"""
ABIC Score for Alcoholic Hepatitis Calculator

Predicts survival in alcoholic hepatitis by stratifying patients into
low, intermediate, and high risk categories for 90-day and 1-year mortality.

Formula: ABIC = (Age x 0.1) + (Bilirubin x 0.08) + (INR x 0.6) + (Creatinine x 1.4)

Risk Categories:
  - ABIC < 6.71: Low risk (~0% 90-day mortality)
  - ABIC 6.71-<9.0: Intermediate risk (~30% 90-day mortality)
  - ABIC >= 9.0: High risk (~75% 90-day mortality)

Reference: Dominguez M, et al. Am J Gastroenterol. 2008;103(11):2747-2756.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import argparse
import asyncio
import psycopg2
from datetime import datetime


def fetch_patient_data(patient_id):
    """Fetch all required patient data from the EHR database using psycopg2."""
    DB_DSN = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    try:
        # Fetch patient age from visit_inpatient (most recent visit)
        cur.execute(
            """SELECT patient_age, patient_age_unit
               FROM visit_inpatient
               WHERE patient_id = %s
               ORDER BY admission_time DESC
               LIMIT 1""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        visit_info = dict(zip(cols, rows[0])) if rows else {}

        # Fetch admission lab values for Total Bilirubin, INR, and Creatinine
        cur.execute(
            """SELECT test_item_name, test_result, unit, report_time
               FROM laboratory_result
               WHERE patient_id = %s
               AND LOWER(test_item_name) IN ('total bilirubin', 'inr', 'creatinine')
               AND is_valid = true
               ORDER BY report_time ASC""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        labs = [dict(zip(cols, row)) for row in rows]

        return {
            'visit_info': visit_info,
            'labs': labs,
        }

    finally:
        cur.close()
        conn.close()


def extract_patient_data(raw_data):
    """Extract and normalize all data needed for ABIC score calculation."""
    visit_info = raw_data.get('visit_info', {})
    labs = raw_data.get('labs', [])

    # Age from visit_inpatient
    age = visit_info.get('patient_age')
    age_unit = visit_info.get('patient_age_unit', '')
    if age is not None and 'year' in str(age_unit).lower():
        age = int(age)
    elif age is not None:
        age = int(age)  # assume years if unit not specified
    else:
        age = None

    # Lab values - use earliest (admission) values
    bilirubin = None
    inr = None
    creatinine = None

    for lab in labs:
        item_name = lab.get('test_item_name', '')
        result_str = lab.get('test_result', '')
        try:
            result_val = float(result_str)
        except (ValueError, TypeError):
            continue

        name_lower = item_name.lower()
        if 'total bilirubin' in name_lower or (name_lower == 'total bilirubin'):
            if bilirubin is None:
                bilirubin = result_val
        elif name_lower == 'inr':
            if inr is None:
                inr = result_val
        elif 'creatinine' in name_lower:
            if creatinine is None:
                creatinine = result_val

    return {
        'age': age,
        'bilirubin': bilirubin,
        'inr': inr,
        'creatinine': creatinine,
    }


def calculate_abic(age, bilirubin, inr, creatinine):
    """
    Calculate the ABIC Score for Alcoholic Hepatitis.

    Formula: ABIC = (Age x 0.1) + (Bilirubin x 0.08) + (INR x 0.6) + (Creatinine x 1.4)
    """
    age_comp = age * 0.1
    bilirubin_comp = bilirubin * 0.08
    inr_comp = inr * 0.6
    creatinine_comp = creatinine * 1.4

    abic_score = age_comp + bilirubin_comp + inr_comp + creatinine_comp

    if abic_score < 6.71:
        risk_category = 'Low risk'
        mortality_90d = '~0%'
        interpretation = (
            'Low risk of 90-day mortality. '
            'Supportive care generally sufficient; steroids likely not indicated.'
        )
    elif abic_score < 9.0:
        risk_category = 'Intermediate risk'
        mortality_90d = '~30%'
        interpretation = (
            'Intermediate risk of 90-day mortality. '
            'Consider inpatient management and corticosteroid therapy.'
        )
    else:
        risk_category = 'High risk'
        mortality_90d = '~75%'
        interpretation = (
            'High risk of 90-day mortality. '
            'Aggressive inpatient management; steroids indicated; '
            'early transplant evaluation recommended.'
        )

    return {
        'abic_score': round(abic_score, 2),
        'risk_category': risk_category,
        'mortality_90d': mortality_90d,
        'interpretation': interpretation,
        'components': {
            'age_contribution': round(age_comp, 2),
            'bilirubin_contribution': round(bilirubin_comp, 2),
            'inr_contribution': round(inr_comp, 2),
            'creatinine_contribution': round(creatinine_comp, 2),
        },
        'inputs': {
            'age': age,
            'bilirubin': bilirubin,
            'inr': inr,
            'creatinine': creatinine,
        },
    }


async def main_async(patient_id):
    """Main async function to calculate ABIC Score."""
    # Fetch raw patient data
    raw_data = fetch_patient_data(patient_id)

    # Extract and normalize data
    data = extract_patient_data(raw_data)

    # Validate required fields
    missing = []
    if data['age'] is None:
        missing.append('age')
    if data['bilirubin'] is None:
        missing.append('bilirubin')
    if data['inr'] is None:
        missing.append('INR')
    if data['creatinine'] is None:
        missing.append('creatinine')

    if missing:
        print(f"ERROR: Missing required inputs: {', '.join(missing)}")
        print(f"Retrieved data: {json.dumps(data, indent=2, default=str)}")
        return

    # Calculate ABIC Score
    result = calculate_abic(
        age=float(data['age']),
        bilirubin=float(data['bilirubin']),
        inr=float(data['inr']),
        creatinine=float(data['creatinine']),
    )

    # Output results
    print('=' * 60)
    print('ABIC Score for Alcoholic Hepatitis')
    print('=' * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print('Inputs:')
    print(f"  Age:              {result['inputs']['age']} years")
    print(f"  Total Bilirubin:  {result['inputs']['bilirubin']} mg/dL")
    print(f"  INR:              {result['inputs']['inr']}")
    print(f"  Creatinine:       {result['inputs']['creatinine']} mg/dL")
    print()
    print('Score Components:')
    print(f"  Age x 0.1          = {result['components']['age_contribution']}")
    print(f"  Bilirubin x 0.08   = {result['components']['bilirubin_contribution']}")
    print(f"  INR x 0.6          = {result['components']['inr_contribution']}")
    print(f"  Creatinine x 1.4   = {result['components']['creatinine_contribution']}")
    print()
    print(f"ABIC Score: {result['abic_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Estimated 90-day Mortality: {result['mortality_90d']}")
    print()
    print(f"Interpretation: {result['interpretation']}")
    print('=' * 60)

    return result


def main():
    parser = argparse.ArgumentParser(
        description='Calculate ABIC Score for Alcoholic Hepatitis'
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
