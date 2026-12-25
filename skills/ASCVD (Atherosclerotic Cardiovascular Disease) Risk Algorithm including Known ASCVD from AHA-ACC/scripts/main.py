#!/usr/bin/env python3
"""
ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC

Calculates 10-year ASCVD risk using the Pooled Cohort Equations (2013)
and provides statin therapy recommendations per 2018 AHA/ACC Cholesterol Guideline.

References:
1. Goff DC Jr, et al. 2013 ACC/AHA Guideline on the Assessment of Cardiovascular Risk.
   Circulation. 2014;129(25 Suppl 2):S49-S73.
2. Grundy SM, et al. 2018 AHA/ACC Guideline on the Management of Blood Cholesterol.
   Circulation. 2019;139(25):e1082-e1143.
"""

import argparse
import asyncio
import json
import math
import os
import sys
from mymcp.manager import MCPManager


# ==============================================================================
# Pooled Cohort Equations Coefficients (Goff et al. 2013)
# ==============================================================================

# White Female
WF_COEFF = {
    'ln_age': -29.799, 'ln_age_sq': 4.884,
    'ln_tc': 13.540, 'ln_tc_age': -3.114,
    'ln_hdl': -13.578, 'ln_hdl_age': 3.149,
    'ln_sbp_untreated': 2.019, 'ln_sbp_treated': 2.768,
    'smoker': 0.611, 'smoker_age': -0.622,
    'diabetes': 0.735,
}
WF_BASELINE_SURVIVAL = 0.9665
WF_MEAN = -29.18  # approximate

# White Male
WM_COEFF = {
    'ln_age': 12.344, 'ln_age_sq': 0.0,
    'ln_tc': 11.853, 'ln_tc_age': -2.664,
    'ln_hdl': -7.990, 'ln_hdl_age': 1.769,
    'ln_sbp_untreated': 1.764, 'ln_sbp_treated': 1.769,
    'smoker': 0.533, 'smoker_age': 0.0,
    'diabetes': 0.757,
}
WM_BASELINE_SURVIVAL = 0.9144
WM_MEAN = 61.18  # approximate

# African American Female
AAF_COEFF = {
    'ln_age': -86.608, 'ln_age_sq': 18.318,
    'ln_tc': 17.154, 'ln_tc_age': -3.736,
    'ln_hdl': -15.144, 'ln_hdl_age': 3.868,
    'ln_sbp_untreated': 2.705, 'ln_sbp_treated': 3.206,
    'smoker': 7.674, 'smoker_age': -1.496,
    'diabetes': 0.611,
}
AAF_BASELINE_SURVIVAL = 0.9533
AAF_MEAN = 86.61  # approximate

# African American Male
AAM_COEFF = {
    'ln_age': 2.469, 'ln_age_sq': 0.0,
    'ln_tc': 4.717, 'ln_tc_age': 0.0,
    'ln_hdl': -8.266, 'ln_hdl_age': 1.444,
    'ln_sbp_untreated': 2.053, 'ln_sbp_treated': 2.336,
    'smoker': 0.756, 'smoker_age': 0.0,
    'diabetes': 0.814,
}
AAM_BASELINE_SURVIVAL = 0.8954
AAM_MEAN = 19.54  # approximate


# ASCVD diagnoses that constitute known ASCVD
ASCVD_DIAGNOSES = [
    'acute coronary syndrome',
    'myocardial infarction',
    'stable angina', 'unstable angina',
    'coronary artery bypass', 'revascularization', 'stent', 'angioplasty',
    'stroke', 'cerebrovascular accident',
    'transient ischemic attack',
    'peripheral arterial disease',
    'atherosclerosis', 'coronary artery disease',
    'carotid stenosis', 'carotid artery disease',
]


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    result = {}

    # 1. Get demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, gender, ethnicity, birth_date
                       FROM patient_information
                       WHERE patient_id = '{patient_id}'"""
        }
    )
    demo_data = json.loads(demo_result) if isinstance(demo_result, str) else demo_result
    if demo_data and len(demo_data) > 0:
        rows = demo_data[0].get("result", demo_data) if isinstance(demo_data[0], dict) and "result" in demo_data[0] else demo_data
        if isinstance(rows, list) and len(rows) > 0:
            row = rows[0]
            if isinstance(row, dict):
                result['gender'] = row.get('gender', '')
                result['ethnicity'] = row.get('ethnicity', '')

    # 2. Get age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_age FROM visit_inpatient
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       ORDER BY create_time DESC LIMIT 1"""
        }
    )
    age_data = json.loads(age_result) if isinstance(age_result, str) else age_result
    if isinstance(age_data, list) and len(age_data) > 0:
        rows = age_data[0].get("result", age_data) if isinstance(age_data[0], dict) and "result" in age_data[0] else age_data
        if isinstance(rows, list) and len(rows) > 0:
            row = rows[0]
            if isinstance(row, dict):
                result['age'] = row.get('patient_age')

    # 3. Get blood pressure
    bp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT systolic_pressure, diastolic_pressure
                       FROM vital_signs
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       AND systolic_pressure IS NOT NULL
                       ORDER BY measure_time DESC LIMIT 1"""
        }
    )
    bp_data = json.loads(bp_result) if isinstance(bp_result, str) else bp_result
    if isinstance(bp_data, list) and len(bp_data) > 0:
        rows = bp_data[0].get("result", bp_data) if isinstance(bp_data[0], dict) and "result" in bp_data[0] else bp_data
        if isinstance(rows, list) and len(rows) > 0:
            row = rows[0]
            if isinstance(row, dict):
                result['systolic_bp'] = float(row.get('systolic_pressure', 0))
                result['diastolic_bp'] = float(row.get('diastolic_pressure', 0))

    # 4. Get lipid panel
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit
                       FROM laboratory_result
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       AND (test_item_name ILIKE '%cholesterol%' OR test_item_name ILIKE '%LDL%'
                            OR test_item_name ILIKE '%HDL%' OR test_item_name ILIKE '%triglyceride%'
                            OR test_item_name ILIKE '%eGFR%' OR test_item_name ILIKE '%creatinine%')
                       ORDER BY report_time DESC LIMIT 15"""
        }
    )
    lab_data = json.loads(lab_result) if isinstance(lab_result, str) else lab_result
    if isinstance(lab_data, list) and len(lab_data) > 0:
        rows = lab_data[0].get("result", lab_data) if isinstance(lab_data[0], dict) and "result" in lab_data[0] else lab_data
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    name = row.get('test_item_name', '').lower()
                    val = row.get('test_result', '')
                    if 'total cholesterol' in name or ('cholesterol' in name and 'ldl' not in name and 'hdl' not in name and 'non-hdl' not in name and 'vldl' not in name):
                        result['total_cholesterol'] = float(val)
                    elif 'ldl' in name:
                        result['ldl_cholesterol'] = float(val)
                    elif 'hdl' in name:
                        result['hdl_cholesterol'] = float(val)
                    elif 'triglyceride' in name:
                        result['triglycerides'] = float(val)
                    elif 'egfr' in name:
                        result['egfr'] = float(val)

    # 5. Get diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name FROM diagnostic_record
                       WHERE patient_id = '{patient_id}' AND is_valid = true"""
        }
    )
    diag_data = json.loads(diag_result) if isinstance(diag_result, str) else diag_result
    diagnoses = []
    if isinstance(diag_data, list) and len(diag_data) > 0:
        rows = diag_data[0].get("result", diag_data) if isinstance(diag_data[0], dict) and "result" in diag_data[0] else diag_data
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    d = row.get('diagnosis_name', '')
                    if d:
                        diagnoses.append(d.lower())
    result['diagnoses'] = diagnoses
    result['diabetes'] = any('diabetes' in d for d in diagnoses)
    result['hypertension'] = any('hypertension' in d for d in diagnoses)

    # Check for known ASCVD
    result['known_ascvd'] = any(
        any(term in d for term in ASCVD_DIAGNOSES)
        for d in diagnoses
    )

    # 6. Get smoking status from exam history
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT medical_history FROM examination_report
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       ORDER BY report_time DESC LIMIT 5"""
        }
    )
    exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    result['smoker'] = False  # default
    if isinstance(exam_data, list) and len(exam_data) > 0:
        rows = exam_data[0].get("result", exam_data) if isinstance(exam_data[0], dict) and "result" in exam_data[0] else exam_data
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    history = (row.get('medical_history', '') or '').lower()
                    if 'non-smoker' in history or 'never smoked' in history:
                        result['smoker'] = False
                        break
                    elif 'smoker' in history or 'smoking' in history:
                        result['smoker'] = True

    # Antihypertensive treatment inferred from hypertension diagnosis
    result['on_antihypertensive'] = result.get('hypertension', False)

    await manager.cleanup()
    return result


def calculate_pooled_cohort_risk(age, sex, race, total_cholesterol, hdl_cholesterol,
                                  systolic_bp, on_antihypertensive, diabetes, smoker):
    """
    Calculate 10-year ASCVD risk using the Pooled Cohort Equations.
    Returns risk as a percentage.
    """
    # Select coefficients based on race and sex
    race_lower = (race or '').lower()
    sex_lower = (sex or '').lower()

    is_african_american = 'african' in race_lower or 'black' in race_lower

    if is_african_american:
        if sex_lower == 'female':
            coeff = AAF_COEFF
            S0 = AAF_BASELINE_SURVIVAL
            mean_lp = AAF_MEAN
        else:
            coeff = AAM_COEFF
            S0 = AAM_BASELINE_SURVIVAL
            mean_lp = AAM_MEAN
    else:
        # Default to White equations for all other races
        if sex_lower == 'female':
            coeff = WF_COEFF
            S0 = WF_BASELINE_SURVIVAL
            mean_lp = WF_MEAN
        else:
            coeff = WM_COEFF
            S0 = WM_BASELINE_SURVIVAL
            mean_lp = WM_MEAN

    # Calculate linear predictor
    ln_age = math.log(age)
    ln_tc = math.log(total_cholesterol)
    ln_hdl = math.log(hdl_cholesterol)
    ln_sbp = math.log(systolic_bp)

    lp = (
        coeff['ln_age'] * ln_age +
        coeff.get('ln_age_sq', 0) * (ln_age ** 2) +
        coeff['ln_tc'] * ln_tc +
        coeff['ln_tc_age'] * ln_age * ln_tc +
        coeff['ln_hdl'] * ln_hdl +
        coeff['ln_hdl_age'] * ln_age * ln_hdl +
        coeff['smoker'] * (1 if smoker else 0) +
        coeff.get('smoker_age', 0) * (1 if smoker else 0) * ln_age +
        coeff['diabetes'] * (1 if diabetes else 0)
    )

    # Add systolic BP term based on treatment status
    if on_antihypertensive:
        lp += coeff['ln_sbp_treated'] * ln_sbp
    else:
        lp += coeff['ln_sbp_untreated'] * ln_sbp

    # Calculate 10-year risk
    risk = 1.0 - (S0 ** math.exp(lp - mean_lp))

    # Cap risk at 100% and floor at 0%
    risk = max(0.0, min(1.0, risk))

    return risk * 100


def classify_risk(risk_percent):
    """Classify 10-year ASCVD risk into category."""
    if risk_percent >= 20:
        return 'High'
    elif risk_percent >= 7.5:
        return 'Intermediate'
    elif risk_percent >= 5:
        return 'Borderline'
    else:
        return 'Low'


def determine_statin_recommendation(known_ascvd, ldl_cholesterol, diabetes, age,
                                     risk_percent, risk_enhancers):
    """
    Determine statin therapy recommendation per 2018 AHA/ACC Cholesterol Guideline.
    """
    if known_ascvd:
        return 'High-intensity statin (clinical ASCVD)'

    if ldl_cholesterol >= 190:
        return 'High-intensity statin (LDL-C >= 190 mg/dL)'

    if diabetes and 40 <= age <= 75 and 70 <= ldl_cholesterol <= 189:
        if risk_percent >= 7.5 or len(risk_enhancers) >= 2:
            return 'High-intensity statin (diabetes with elevated risk)'
        else:
            return 'Moderate-intensity statin (diabetes age 40-75)'

    if not diabetes and 40 <= age <= 75 and 70 <= ldl_cholesterol <= 189:
        if risk_percent >= 20:
            return 'High-intensity statin (10-year risk >= 20%)'
        elif risk_percent >= 7.5:
            if len(risk_enhancers) >= 2:
                return 'High-intensity statin (intermediate risk with enhancers)'
            return 'Moderate-to-high intensity statin (intermediate risk)'
        elif risk_percent >= 5:
            if risk_enhancers:
                return 'Consider moderate-intensity statin (borderline risk with enhancers)'
            return 'Statin may be considered (borderline risk without enhancers)'
        else:
            return 'Statin not indicated (low risk)'

    return 'Insufficient data for statin recommendation'


def identify_risk_enhancers(patient_data):
    """Identify ASCVD risk enhancers per 2018 AHA/ACC guidelines."""
    enhancers = []

    # Family history of premature ASCVD - cannot determine from EHR
    # (would need additional data)

    # Persistently elevated LDL-C >= 160 mg/dL
    ldl = patient_data.get('ldl_cholesterol', 0)
    if ldl >= 160:
        enhancers.append(f'Persistently elevated LDL-C ({ldl} mg/dL >= 160)')

    # Chronic kidney disease (eGFR < 60)
    egfr = patient_data.get('egfr')
    if egfr is not None and egfr < 60:
        enhancers.append(f'Chronic kidney disease (eGFR {egfr} mL/min/1.73m2)')

    # Metabolic syndrome (≥3 of: large waist, elevated TG, low HDL, elevated BP, elevated glucose)
    metabolic_count = 0
    if patient_data.get('triglycerides', 0) >= 150:
        metabolic_count += 1
    if patient_data.get('hdl_cholesterol', 999) < 40 if patient_data.get('gender') == 'Male' else patient_data.get('hdl_cholesterol', 999) < 50:
        metabolic_count += 1
    if patient_data.get('systolic_bp', 0) >= 130 or patient_data.get('diastolic_bp', 0) >= 85:
        metabolic_count += 1
    if patient_data.get('diabetes', False):
        metabolic_count += 1
    if metabolic_count >= 3:
        enhancers.append(f'Metabolic syndrome ({metabolic_count}/5 criteria)')

    # Persistently elevated triglycerides >= 175 mg/dL
    tg = patient_data.get('triglycerides', 0)
    if tg >= 175:
        enhancers.append(f'Persistently elevated triglycerides ({tg} mg/dL >= 175)')

    return enhancers


async def main(patient_id: str):
    """Main calculation function."""
    # Step 1: Retrieve patient data
    patient_data = await get_patient_data(patient_id)

    # Extract parameters with defaults
    age = patient_data.get('age', 0)
    sex = patient_data.get('gender', 'Male')
    race = patient_data.get('ethnicity', 'White')
    total_cholesterol = patient_data.get('total_cholesterol', 0)
    hdl_cholesterol = patient_data.get('hdl_cholesterol', 0)
    ldl_cholesterol = patient_data.get('ldl_cholesterol', 0)
    systolic_bp = patient_data.get('systolic_bp', 0)
    on_antihypertensive = patient_data.get('on_antihypertensive', False)
    diabetes = patient_data.get('diabetes', False)
    smoker = patient_data.get('smoker', False)
    known_ascvd = patient_data.get('known_ascvd', False)

    # Step 2: Calculate 10-year ASCVD risk using Pooled Cohort Equations
    if age >= 40 and age <= 79 and total_cholesterol > 0 and hdl_cholesterol > 0 and systolic_bp > 0:
        ten_year_risk = calculate_pooled_cohort_risk(
            age, sex, race, total_cholesterol, hdl_cholesterol,
            systolic_bp, on_antihypertensive, diabetes, smoker
        )
    else:
        ten_year_risk = None

    # Step 3: Classify risk
    if ten_year_risk is not None:
        risk_category = classify_risk(ten_year_risk)
    else:
        risk_category = 'Cannot calculate'

    # Step 4: Identify risk enhancers
    risk_enhancers = identify_risk_enhancers(patient_data)

    # Step 5: Determine statin recommendation
    if ten_year_risk is not None:
        statin_rec = determine_statin_recommendation(
            known_ascvd, ldl_cholesterol, diabetes, age,
            ten_year_risk, risk_enhancers
        )
    else:
        statin_rec = 'Cannot determine - insufficient data for risk calculation'

    # Step 6: Output results
    print("=" * 70)
    print("ASCVD Risk Algorithm including Known ASCVD (AHA/ACC)")
    print("=" * 70)
    print()
    print("PATIENT INPUTS:")
    print(f"  Age:                     {age}")
    print(f"  Sex:                     {sex}")
    print(f"  Race:                    {race}")
    print(f"  Total Cholesterol:       {total_cholesterol} mg/dL")
    print(f"  HDL Cholesterol:         {hdl_cholesterol} mg/dL")
    print(f"  LDL Cholesterol:         {ldl_cholesterol} mg/dL")
    print(f"  Systolic BP:             {systolic_bp} mmHg")
    print(f"  On Antihypertensive:     {'Yes' if on_antihypertensive else 'No'}")
    print(f"  Diabetes:                {'Yes' if diabetes else 'No'}")
    print(f"  Current Smoker:          {'Yes' if smoker else 'No'}")
    print(f"  Known ASCVD:             {'Yes' if known_ascvd else 'No'}")
    print()
    print("RESULTS:")
    if ten_year_risk is not None:
        print(f"  10-Year ASCVD Risk:      {ten_year_risk:.1f}%")
    else:
        print(f"  10-Year ASCVD Risk:      Cannot calculate")
    print(f"  Risk Category:           {risk_category}")
    print(f"  Known ASCVD:             {'Yes' if known_ascvd else 'No'}")
    if risk_enhancers:
        print(f"  Risk Enhancers:")
        for enh in risk_enhancers:
            print(f"    - {enh}")
    else:
        print(f"  Risk Enhancers:          None identified")
    print()
    print("STATIN RECOMMENDATION:")
    print(f"  {statin_rec}")
    print()

    # LDL-C range for applicability
    if 70 <= ldl_cholesterol <= 189:
        print("  LDL-C within 70-189 mg/dL range: Tool applicable for primary prevention")
    elif ldl_cholesterol >= 190:
        print("  LDL-C >= 190 mg/dL: High-intensity statin regardless of risk score")
    print()

    # Additional context for diabetes patients
    if diabetes and not known_ascvd:
        print("DIABETES-SPECIFIC CONSIDERATIONS:")
        print("  - Diabetes alone qualifies for at least moderate-intensity statin")
        print("    (age 40-75, LDL 70-189 mg/dL)")
        if ten_year_risk is not None and ten_year_risk >= 7.5:
            print("  - 10-year risk >= 7.5% supports consideration of high-intensity statin")
        print()

    print("=" * 70)

    # Return structured result
    return {
        "ten_year_ascvd_risk": round(ten_year_risk, 1) if ten_year_risk is not None else None,
        "risk_category": risk_category,
        "known_ascvd": known_ascvd,
        "statin_recommendation": statin_rec,
        "risk_enhancers": risk_enhancers,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="ASCVD Risk Algorithm including Known ASCVD from AHA/ACC"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
