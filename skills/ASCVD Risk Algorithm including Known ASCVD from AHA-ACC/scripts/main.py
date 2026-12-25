#!/usr/bin/env python3
"""
ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm including Known ASCVD from AHA/ACC

Determines 10-year risk of hard ASCVD using the Pooled Cohort Equations (2013)
and provides statin therapy recommendations based on the 2018 AHA/ACC Cholesterol Guideline.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for all required patient data."""
    
    # Query demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.patient_id, p.gender, p.birth_date, p.ethnicity,
                   v.patient_age, v.patient_age_unit
            FROM patient_information p
            LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )
    demographics = json.loads(demo_result) if isinstance(demo_result, str) else demo_result
    
    # Query lab results (lipid panel, HbA1c, eGFR)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%cholesterol%'
                   OR test_item_name ILIKE '%LDL%'
                   OR test_item_name ILIKE '%HDL%'
                   OR test_item_name ILIKE '%triglyceride%'
                   OR test_item_name ILIKE '%HbA1c%'
                   OR test_item_name ILIKE '%glycated%'
                   OR test_item_name ILIKE '%hemoglobin A1%'
                   OR test_item_name ILIKE '%eGFR%'
                   OR test_item_name ILIKE '%creatinine%')
            ORDER BY report_time DESC
            """
        }
    )
    labs = json.loads(lab_result) if isinstance(lab_result, str) else lab_result
    
    # Query vital signs (blood pressure)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND systolic_pressure IS NOT NULL
            ORDER BY measure_time ASC
            LIMIT 3
            """
        }
    )
    vitals = json.loads(vs_result) if isinstance(vs_result, str) else vs_result
    
    # Query diagnoses
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        }
    )
    diagnoses = json.loads(dx_result) if isinstance(dx_result, str) else dx_result
    
    # Query admission record for personal history (smoking, ASCVD)
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT personal_history, past_medical_history, family_history
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )
    history = json.loads(adm_result) if isinstance(adm_result, str) else adm_result
    
    return {
        "demographics": demographics,
        "labs": labs,
        "vitals": vitals,
        "diagnoses": diagnoses,
        "history": history
    }


def _extract_rows(data):
    """Extract the list of rows from SQL query result format."""
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return data
    return []


def parse_patient_data(raw_data: dict) -> dict:
    """Parse raw query results into structured patient data for ASCVD calculation."""
    parsed = {}
    
    # Demographics
    demo_rows = _extract_rows(raw_data.get("demographics", []))
    if demo_rows:
        d = demo_rows[0]
        parsed["age"] = d.get("patient_age")
        parsed["sex"] = d.get("gender", "")
        parsed["race"] = d.get("ethnicity", "")
    
    # Lab results - get most recent values
    lab_rows = _extract_rows(raw_data.get("labs", []))
    for lab in lab_rows:
        name = lab.get("test_item_name", "").lower()
        value = lab.get("test_result")
        if value is None:
            continue
        try:
            val = float(value)
        except (ValueError, TypeError):
            continue
        
        if "total cholesterol" in name:
            parsed["total_cholesterol"] = val
        elif "ldl" in name:
            parsed["ldl_cholesterol"] = val
        elif "hdl" in name:
            parsed["hdl_cholesterol"] = val
        elif "triglyceride" in name:
            parsed["triglycerides"] = val
        elif "hemoglobin a1c" in name and "ifcc" not in name:
            parsed["hba1c"] = val
        elif "egfr" in name:
            parsed["egfr"] = val
    
    # Vital signs - use the most recent (first) reading
    vital_rows = _extract_rows(raw_data.get("vitals", []))
    if vital_rows:
        v = vital_rows[0]
        try:
            parsed["systolic_bp"] = int(v.get("systolic_pressure", 120))
            parsed["diastolic_bp"] = int(v.get("diastolic_pressure", 80))
        except (ValueError, TypeError):
            parsed["systolic_bp"] = 120
            parsed["diastolic_bp"] = 80
    
    # Diagnoses
    dx_rows = _extract_rows(raw_data.get("diagnoses", []))
    parsed["diabetes"] = False
    parsed["hypertension"] = False
    parsed["has_ascvd"] = False
    
    for dx in dx_rows:
        name = dx.get("diagnosis_name", "").lower()
        if "diabetes" in name:
            parsed["diabetes"] = True
        if "hypertension" in name:
            parsed["hypertension"] = True
        if any(term in name for term in ["acute coronary", "myocardial infarction", "angina", 
                                           "revascularization", "stroke", "transient ischemic",
                                           "peripheral arterial", "ascvd"]):
            parsed["has_ascvd"] = True
    
    # Antihypertensive treatment
    parsed["on_antihypertensive"] = parsed.get("hypertension", False)
    
    # History - smoking status and ASCVD check
    hist_rows = _extract_rows(raw_data.get("history", []))
    parsed["smoker"] = False
    if hist_rows:
        h = hist_rows[0]
        personal = (h.get("personal_history") or "").lower()
        past = (h.get("past_medical_history") or "").lower()
        
        if "current smoker" in personal or "smoker" in personal:
            if "never" not in personal and "former" not in personal:
                parsed["smoker"] = True
        if "never" in personal:
            parsed["smoker"] = False
        
        # Check for ASCVD in past medical history
        # Avoid false positive from 'no ASCVD' phrasing
        negation_words = ["no ", "without ", "negative for ", "denies "]
        ascvd_terms = ["ascvd", "myocardial infarction", "stroke", "angina", "coronary artery",
                        "acute coronary", "peripheral arterial disease"]
        for term in ascvd_terms:
            if term in past:
                # Check if negated
                idx = past.index(term)
                preceding = past[max(0, idx-15):idx]
                if not any(neg in preceding for neg in negation_words):
                    parsed["has_ascvd"] = True
                    break
    
    return parsed


def calculate_ascvd_risk(patient: dict) -> dict:
    """
    Calculate 10-year ASCVD risk using the Pooled Cohort Equations (2013)
    and determine statin therapy recommendation per 2018 AHA/ACC Cholesterol Guideline.
    """
    
    # Extract required parameters
    age = patient.get("age", 0)
    sex = patient.get("sex", "")
    race = patient.get("race", "")
    tc = patient.get("total_cholesterol", 0)
    hdl = patient.get("hdl_cholesterol", 0)
    sbp = patient.get("systolic_bp", 120)
    on_htn_meds = patient.get("on_antihypertensive", False)
    diabetes = patient.get("diabetes", False)
    smoker = patient.get("smoker", False)
    has_ascvd = patient.get("has_ascvd", False)
    ldl = patient.get("ldl_cholesterol", 0)
    tg = patient.get("triglycerides", 0)
    egfr = patient.get("egfr", 90)
    
    # Step 1: Check for known ASCVD
    if has_ascvd:
        return {
            "ten_year_ascvd_risk": "N/A (Clinical ASCVD)",
            "risk_category": "High Risk (Clinical ASCVD)",
            "statin_recommendation": "High-intensity statin (atorvastatin 40-80 mg or rosuvastatin 20-40 mg)",
            "risk_enhancers": ["Known atherosclerotic cardiovascular disease"],
            "pce_risk_percent": None
        }
    
    # Step 2: Check LDL threshold
    if ldl >= 190:
        return {
            "ten_year_ascvd_risk": "N/A (LDL ≥ 190 mg/dL)",
            "risk_category": "High Risk (LDL-C ≥ 190 mg/dL)",
            "statin_recommendation": "High-intensity statin (atorvastatin 40-80 mg or rosuvastatin 20-40 mg)",
            "risk_enhancers": [f"Severely elevated LDL-C: {ldl} mg/dL"],
            "pce_risk_percent": None
        }
    
    # Step 3: Calculate Pooled Cohort Equations 10-year risk
    # Coefficients for White Male (Goff et al. 2013)
    if sex.lower() == "male" and race.lower() in ["white", "caucasian"]:
        mean_xb = 61.182
        baseline_survival = 0.9144
        coeffs = {
            "age": 12.344,
            "tc": 11.853,
            "tc_age": -2.664,
            "hdl": -7.990,
            "hdl_age": 1.769,
            "sbp_untreated": 1.764,
            "sbp_treated": 1.769,
            "diabetes": 0.757,
            "smoker": 0.533
        }
    elif sex.lower() == "male" and race.lower() in ["black", "african american"]:
        mean_xb = 19.542
        baseline_survival = 0.8954
        coeffs = {
            "age": 2.469,
            "tc": 0,
            "tc_age": 0,
            "hdl": 0,
            "hdl_age": 0,
            "sbp_untreated": 1.809,
            "sbp_treated": 1.957,
            "diabetes": 0.896,
            "smoker": 0.703
        }
    elif sex.lower() == "female" and race.lower() in ["white", "caucasian"]:
        mean_xb = -12.049
        baseline_survival = 0.9665
        coeffs = {
            "age": -29.799,
            "tc": 4.884,
            "tc_age": -0.239,
            "hdl": 13.540,
            "hdl_age": -0.901,
            "sbp_untreated": 1.769,
            "sbp_treated": 1.957,
            "diabetes": 0.757,
            "smoker": 0.533
        }
    else:  # African American Female
        mean_xb = 86.608
        baseline_survival = 0.9533
        coeffs = {
            "age": 17.114,
            "tc": 0.940,
            "tc_age": -0.153,
            "hdl": 18.920,
            "hdl_age": -4.475,
            "sbp_untreated": 2.030,
            "sbp_treated": 2.634,
            "diabetes": 0.896,
            "smoker": 0.703
        }
    
    # Calculate individual Xβ
    ln_age = math.log(age)
    ln_tc = math.log(tc)
    ln_hdl = math.log(hdl)
    ln_sbp = math.log(sbp)
    
    xb = (
        coeffs["age"] * ln_age +
        coeffs["tc"] * ln_tc +
        coeffs["tc_age"] * ln_tc * ln_age +
        coeffs["hdl"] * ln_hdl +
        coeffs["hdl_age"] * ln_hdl * ln_age +
        (coeffs["sbp_treated"] * ln_sbp if on_htn_meds else coeffs["sbp_untreated"] * ln_sbp) +
        (coeffs["diabetes"] if diabetes else 0) +
        (coeffs["smoker"] if smoker else 0)
    )
    
    # 10-year risk
    risk = 1 - baseline_survival ** math.exp(xb - mean_xb)
    risk_percent = round(risk * 100, 1)
    
    # Step 4: Risk category and statin recommendation
    risk_enhancers = []
    
    # Identify risk enhancers
    if diabetes:
        risk_enhancers.append("Type 2 diabetes mellitus")
    if ldl >= 160:
        risk_enhancers.append(f"Persistently elevated LDL-C ≥ 160 mg/dL (current: {ldl} mg/dL)")
    if tg >= 175:
        risk_enhancers.append(f"Persistently elevated triglycerides ≥ 175 mg/dL (current: {tg} mg/dL)")
    if egfr < 60:
        risk_enhancers.append(f"Chronic kidney disease (eGFR: {egfr} mL/min/1.73m²)")
    
    # Determine risk category and statin recommendation
    if 40 <= age <= 75 and diabetes:
        if risk_percent >= 20:
            risk_category = "High Risk (Diabetes + 10-year risk ≥ 20%)"
            statin_rec = "High-intensity statin (atorvastatin 40-80 mg or rosuvastatin 20-40 mg)"
        else:
            risk_category = "Moderate Risk (Diabetes, age 40-75, 10-year risk < 20%)"
            statin_rec = "Moderate-intensity statin (atorvastatin 10-20 mg, rosuvastatin 5-10 mg, or simvastatin 20-40 mg)"
    elif risk_percent >= 20:
        risk_category = "High Risk (10-year ASCVD risk ≥ 20%)"
        statin_rec = "High-intensity statin (atorvastatin 40-80 mg or rosuvastatin 20-40 mg)"
    elif risk_percent >= 7.5:
        risk_category = "Intermediate Risk (7.5-20%)"
        statin_rec = "Consider moderate-to-high intensity statin after clinician-patient discussion"
        if risk_enhancers:
            statin_rec += "; risk enhancers favor statin initiation"
    elif risk_percent >= 5:
        risk_category = "Borderline Risk (5-7.5%)"
        statin_rec = "Consider statin if risk enhancers present"
    else:
        risk_category = "Low Risk (<5%)"
        statin_rec = "Lifestyle therapy; statin generally not indicated"
    
    return {
        "ten_year_ascvd_risk": f"{risk_percent}%",
        "risk_category": risk_category,
        "statin_recommendation": statin_rec,
        "risk_enhancers": risk_enhancers if risk_enhancers else ["None identified"],
        "pce_risk_percent": risk_percent
    }


async def main_async(patient_id: str):
    """Main async function to orchestrate the ASCVD risk calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Step 1: Query patient data
        raw_data = await query_patient_data(patient_id, manager)
        
        # Step 2: Parse patient data
        patient = parse_patient_data(raw_data)
        
        # Step 3: Calculate ASCVD risk
        result = calculate_ascvd_risk(patient)
        
        # Output results
        print("=" * 70)
        print("ASCVD Risk Algorithm including Known ASCVD (AHA/ACC)")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print(f"Age: {patient.get('age')} | Sex: {patient.get('sex')} | Race: {patient.get('race')}")
        print(f"Total Cholesterol: {patient.get('total_cholesterol')} mg/dL")
        print(f"HDL Cholesterol: {patient.get('hdl_cholesterol')} mg/dL")
        print(f"LDL Cholesterol: {patient.get('ldl_cholesterol')} mg/dL")
        print(f"Triglycerides: {patient.get('triglycerides')} mg/dL")
        print(f"Systolic BP: {patient.get('systolic_bp')} mmHg")
        print(f"On Antihypertensive: {'Yes' if patient.get('on_antihypertensive') else 'No'}")
        print(f"Diabetes: {'Yes' if patient.get('diabetes') else 'No'}")
        print(f"Current Smoker: {'Yes' if patient.get('smoker') else 'No'}")
        print(f"Known ASCVD: {'Yes' if patient.get('has_ascvd') else 'No'}")
        print("-" * 70)
        print(f"10-Year ASCVD Risk: {result['ten_year_ascvd_risk']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Statin Recommendation: {result['statin_recommendation']}")
        print(f"Risk Enhancers: {', '.join(result['risk_enhancers'])}")
        print("=" * 70)
        
        return result
        
    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="ASCVD Risk Algorithm including Known ASCVD from AHA/ACC"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    
    result = asyncio.run(main_async(args.patient_id))
    return result


if __name__ == "__main__":
    main()