#!/usr/bin/env python3
"""
ASCVD (Atherosclerotic Cardiovascular Disease) Risk Algorithm
including Known ASCVD from AHA/ACC

Calculates 10-year ASCVD risk using the Pooled Cohort Equations (PCE)
and provides statin therapy recommendations per 2018 AHA/ACC guidelines.
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date, ethnicity
            FROM patient_information
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )
    demographics = json.loads(demo_result) if isinstance(demo_result, str) else demo_result

    # Get vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, systolic_pressure, diastolic_pressure, height, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 1
            """
        }
    )
    vitals = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result

    # Get lab results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%Total Cholesterol%'
                 OR test_item_name ILIKE '%HDL Cholesterol%'
                 OR test_item_name ILIKE '%LDL%'
                 OR test_item_name ILIKE '%Triglycerides%')
            ORDER BY report_time DESC
            """
        }
    )
    labs = json.loads(labs_result) if isinstance(labs_result, str) else labs_result

    # Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )
    diagnoses = json.loads(diag_result) if isinstance(diag_result, str) else diag_result

    # Get examination reports for age
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_age, exam_conclusion, exam_findings, exam_type
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 5
            """
        }
    )
    exams = json.loads(exam_result) if isinstance(exam_result, str) else exam_result

    # Get medication orders
    med_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, order_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (order_name ILIKE '%statin%'
                 OR order_name ILIKE '%atorvastatin%'
                 OR order_name ILIKE '%rosuvastatin%'
                 OR order_name ILIKE '%simvastatin%'
                 OR order_name ILIKE '%pravastatin%'
                 OR order_name ILIKE '%lovastatin%'
                 OR order_name ILIKE '%fluvastatin%'
                 OR order_name ILIKE '%pitavastatin%')
            """
        }
    )
    meds = json.loads(med_result) if isinstance(med_result, str) else med_result

    await manager.cleanup()

    return {
        "demographics": demographics,
        "vitals": vitals,
        "labs": labs,
        "diagnoses": diagnoses,
        "exams": exams,
        "medications": meds
    }


def parse_patient_data(raw_data: dict) -> dict:
    """Parse raw EHR data into structured patient parameters."""
    parsed = {}

    # Demographics
    demos = raw_data.get("demographics", [])
    if demos:
        d = demos[0] if isinstance(demos, list) else demos
        parsed["gender"] = d.get("gender", "")
        parsed["ethnicity"] = d.get("ethnicity")

    # Age from exams (most reliable source in this dataset)
    exams = raw_data.get("exams", [])
    age = None
    if exams:
        for e in exams:
            if e.get("patient_age"):
                age = e["patient_age"]
                break
    parsed["age"] = age

    # Vitals
    vitals = raw_data.get("vitals", [])
    if vitals:
        v = vitals[0] if isinstance(vitals, list) else vitals
        sp = v.get("systolic_pressure", "")
        if isinstance(sp, str):
            parsed["systolic_bp"] = float(sp.split()[0]) if sp else None
        else:
            parsed["systolic_bp"] = float(sp) if sp else None
    else:
        parsed["systolic_bp"] = None

    # Labs
    labs = raw_data.get("labs", [])
    for lab in labs:
        name = lab.get("test_item_name", "")
        result = lab.get("test_result")
        if result:
            try:
                val = float(result)
            except (ValueError, TypeError):
                continue
            if "Total Cholesterol" in name:
                parsed["total_cholesterol"] = val
            elif "HDL Cholesterol" in name or name == "HDL Cholesterol":
                parsed["hdl"] = val
            elif "LDL" in name:
                parsed["ldl"] = val
            elif "Triglycerides" in name:
                parsed["triglycerides"] = val

    # Diagnoses
    diagnoses = raw_data.get("diagnoses", [])
    parsed["diabetes"] = False
    parsed["hypertension"] = False
    parsed["known_ascvd"] = False
    parsed["dyslipidemia"] = False

    ascvd_keywords = ["acute coronary syndrome", "myocardial infarction", "MI",
                      "stable angina", "unstable angina", "coronary artery",
                      "revascularization", "stroke", "transient ischemic attack",
                      "TIA", "peripheral arterial disease", "PAD",
                      "atherosclerosis", "coronary heart disease"]

    for diag in diagnoses:
        name = diag.get("diagnosis_name", "").lower()
        code = diag.get("diagnosis_code", "")
        if "diabetes" in name:
            parsed["diabetes"] = True
        if "hypertension" in name:
            parsed["hypertension"] = True
        if "dyslipidemia" in name:
            parsed["dyslipidemia"] = True
        for kw in ascvd_keywords:
            if kw.lower() in name:
                parsed["known_ascvd"] = True
                break

    # Medications
    meds = raw_data.get("medications", [])
    parsed["on_statin"] = len(meds) > 0

    # Smoking - default to False if not found
    parsed["smoker"] = False

    # Race - determine from ethnicity field
    ethnicity = parsed.get("ethnicity")
    parsed["race_black"] = False  # Default to non-Black if not specified
    if ethnicity and "black" in str(ethnicity).lower():
        parsed["race_black"] = True

    return parsed


def calculate_ascvd_risk(age, sex, race_black, total_cholesterol, hdl,
                          systolic_bp, treated_bp, diabetes, smoker):
    """
    Calculate 10-year ASCVD risk using Pooled Cohort Equations.
    Based on Goff DC Jr, et al. Circulation. 2014;129(25 Suppl 2):S49-S73.
    """
    ln_age = math.log(age)
    ln_tc = math.log(total_cholesterol)
    ln_hdl = math.log(hdl)
    ln_sbp = math.log(systolic_bp)

    if sex == "Male":
        if race_black:
            # Black male coefficients
            coefficients = {
                'ln_age': 2.469,
                'ln_tc': 0.302,
                'ln_age_ln_tc': -0.018,
                'ln_hdl': -0.098,
                'ln_age_ln_hdl': 0.0,
                'ln_treated_sbp': 0.289,
                'ln_untreated_sbp': 0.302,
                'smoker': 0.525,
                'ln_age_smoker': -0.0,
                'diabetes': 0.445,
                'mean_term': 19.549,
                'baseline_survival': 0.8982
            }
        else:
            # Non-Black (White) male coefficients
            coefficients = {
                'ln_age': 12.344,
                'ln_tc': 11.853,
                'ln_age_ln_tc': -2.3304,
                'ln_hdl': -7.990,
                'ln_age_ln_hdl': 1.769,
                'ln_treated_sbp': 1.797,
                'ln_untreated_sbp': 1.764,
                'smoker': 7.837,
                'ln_age_smoker': -1.795,
                'diabetes': 0.658,
                'mean_term': 61.18,
                'baseline_survival': 0.9144
            }
    else:  # Female
        if race_black:
            # Black female coefficients
            coefficients = {
                'ln_age': -1.159,
                'ln_tc': 0.204,
                'ln_age_ln_tc': 0.0,
                'ln_hdl': -0.098,
                'ln_age_ln_hdl': 0.0,
                'ln_treated_sbp': 0.294,
                'ln_untreated_sbp': 0.302,
                'smoker': 0.525,
                'ln_age_smoker': -0.0,
                'diabetes': 0.627,
                'mean_term': 86.61,
                'baseline_survival': 0.9533
            }
        else:
            # Non-Black (White) female coefficients
            coefficients = {
                'ln_age': -29.799,
                'ln_tc': 4.884,
                'ln_age_ln_tc': 0.0,
                'ln_hdl': 13.540,
                'ln_age_ln_hdl': -3.114,
                'ln_treated_sbp': 2.019,
                'ln_untreated_sbp': 1.957,
                'smoker': 7.575,
                'ln_age_smoker': -1.665,
                'diabetes': 0.691,
                'mean_term': -29.18,
                'baseline_survival': 0.9665
            }

    c = coefficients

    # Calculate individual sum term
    individual_sum = (
        c['ln_age'] * ln_age +
        c['ln_tc'] * ln_tc +
        c['ln_age_ln_tc'] * ln_age * ln_tc +
        c['ln_hdl'] * ln_hdl +
        c['ln_age_ln_hdl'] * ln_age * ln_hdl +
        (c['ln_treated_sbp'] * ln_sbp if treated_bp else c['ln_untreated_sbp'] * ln_sbp) +
        c['smoker'] * (1 if smoker else 0) +
        c['ln_age_smoker'] * ln_age * (1 if smoker else 0) +
        c['diabetes'] * (1 if diabetes else 0)
    )

    # 10-year risk
    risk = 1 - c['baseline_survival'] ** math.exp(individual_sum - c['mean_term'])
    risk_pct = risk * 100

    return risk_pct


def determine_risk_category(risk_pct):
    """Determine ASCVD risk category."""
    if risk_pct < 5:
        return "Low (<5%)"
    elif risk_pct < 7.5:
        return "Borderline (5% to <7.5%)"
    elif risk_pct < 20:
        return "Intermediate (7.5% to <20%)"
    else:
        return "High (≥20%)"


def get_statin_recommendation(known_ascvd, ldl, diabetes, age, risk_pct, risk_enhancers=None):
    """
    Determine statin therapy recommendation per 2018 AHA/ACC guidelines.
    """
    if risk_enhancers is None:
        risk_enhancers = []

    # Step 1: Known ASCVD
    if known_ascvd:
        return {
            "statin_indicated": True,
            "intensity": "High-intensity",
            "rationale": "Known ASCVD - secondary prevention"
        }

    # Step 2: LDL-C >= 190 mg/dL
    if ldl and ldl >= 190:
        return {
            "statin_indicated": True,
            "intensity": "High-intensity",
            "rationale": "LDL-C ≥190 mg/dL"
        }

    # Step 3: Diabetes age 40-75
    if diabetes and 40 <= age <= 75:
        if risk_pct >= 7.5 or len(risk_enhancers) > 0:
            return {
                "statin_indicated": True,
                "intensity": "High-intensity",
                "rationale": f"Diabetes age 40-75 with 10-year ASCVD risk {risk_pct:.1f}% (≥7.5%) and/or risk enhancers present - consider high-intensity statin"
            }
        else:
            return {
                "statin_indicated": True,
                "intensity": "Moderate-intensity",
                "rationale": f"Diabetes age 40-75 with 10-year ASCVD risk {risk_pct:.1f}% (<7.5%) - moderate-intensity statin recommended"
            }

    # Step 4: Risk-based recommendations
    if risk_pct >= 20:
        return {
            "statin_indicated": True,
            "intensity": "High-intensity",
            "rationale": f"10-year ASCVD risk {risk_pct:.1f}% (≥20%)"
        }
    elif risk_pct >= 7.5:
        if len(risk_enhancers) > 0:
            return {
                "statin_indicated": True,
                "intensity": "Moderate-to-high intensity",
                "rationale": f"10-year ASCVD risk {risk_pct:.1f}% (7.5-20%) with risk enhancers"
            }
        return {
            "statin_indicated": True,
            "intensity": "Moderate-intensity",
            "rationale": f"10-year ASCVD risk {risk_pct:.1f}% (7.5-20%)"
        }
    elif risk_pct >= 5:
        if len(risk_enhancers) > 0:
            return {
                "statin_indicated": True,
                "intensity": "Moderate-intensity",
                "rationale": f"10-year ASCVD risk {risk_pct:.1f}% (5-7.5%) with risk enhancers favoring statin"
            }
        return {
            "statin_indicated": False,
            "intensity": "Consider moderate-intensity",
            "rationale": f"10-year ASCVD risk {risk_pct:.1f}% (borderline 5-7.5%) - clinician-patient discussion recommended"
        }
    else:
        return {
            "statin_indicated": False,
            "intensity": "Not recommended",
            "rationale": f"10-year ASCVD risk {risk_pct:.1f}% (<5%) - statin not generally recommended for primary prevention"
        }


def identify_risk_enhancers(parsed_data):
    """Identify risk enhancers from patient data."""
    enhancers = []

    ldl = parsed_data.get("ldl")
    tg = parsed_data.get("triglycerides")

    if ldl and ldl >= 160:
        enhancers.append(f"Persistently elevated LDL-C ({ldl} mg/dL ≥160)")

    if tg and tg >= 175:
        enhancers.append(f"Persistently elevated triglycerides ({tg} mg/dL ≥175)")

    if parsed_data.get("diabetes"):
        enhancers.append("Type 2 diabetes mellitus")

    # Check for metabolic syndrome components
    hdl = parsed_data.get("hdl")
    bp = parsed_data.get("systolic_bp")
    met_components = 0
    if tg and tg >= 150:
        met_components += 1
    if hdl and hdl < 40:
        met_components += 1
    if bp and bp >= 130:
        met_components += 1
    if parsed_data.get("diabetes"):
        met_components += 1
    # obesity is common with metabolic syndrome
    if met_components >= 3:
        enhancers.append("Metabolic syndrome features present")

    # CKD
    # Would need eGFR data - check if available

    return enhancers


async def main_async(patient_id: str):
    """Main async function."""
    # Get patient data
    raw_data = await get_patient_data(patient_id)

    # Parse data
    parsed = parse_patient_data(raw_data)

    # Print parsed data for debugging
    print("\n=== Patient Data (Parsed) ===")
    for k, v in parsed.items():
        print(f"  {k}: {v}")

    # Check for known ASCVD first
    known_ascvd = parsed.get("known_ascvd", False)

    if known_ascvd:
        print("\n=== ASCVD Risk Assessment ===")
        print("Known ASCVD: YES")
        print("10-year ASCVD Risk: HIGH (secondary prevention)")
        rec = get_statin_recommendation(
            known_ascvd=True,
            ldl=parsed.get("ldl"),
            diabetes=parsed.get("diabetes", False),
            age=parsed.get("age", 0),
            risk_pct=100.0
        )
        print(f"\nStatin Recommendation: {rec['intensity']}")
        print(f"Rationale: {rec['rationale']}")
        return

    # Calculate 10-year ASCVD risk using PCE
    age = parsed.get("age")
    if not age:
        print("ERROR: Could not determine patient age")
        return

    if age < 40 or age > 79:
        print(f"WARNING: Age {age} is outside the validated range (40-79) for PCE")

    sex = parsed.get("gender", "Male")
    race_black = parsed.get("race_black", False)
    tc = parsed.get("total_cholesterol")
    hdl = parsed.get("hdl")
    sbp = parsed.get("systolic_bp")
    treated_bp = parsed.get("hypertension", False)
    diabetes = parsed.get("diabetes", False)
    smoker = parsed.get("smoker", False)

    if not all([tc, hdl, sbp]):
        print("ERROR: Missing required values for ASCVD risk calculation")
        print(f"  Total Cholesterol: {tc}")
        print(f"  HDL: {hdl}")
        print(f"  Systolic BP: {sbp}")
        return

    risk_pct = calculate_ascvd_risk(
        age=age, sex=sex, race_black=race_black,
        total_cholesterol=tc, hdl=hdl,
        systolic_bp=sbp, treated_bp=treated_bp,
        diabetes=diabetes, smoker=smoker
    )

    risk_category = determine_risk_category(risk_pct)

    # Identify risk enhancers
    risk_enhancers = identify_risk_enhancers(parsed)

    # Get statin recommendation
    ldl = parsed.get("ldl")
    statin_rec = get_statin_recommendation(
        known_ascvd=known_ascvd,
        ldl=ldl,
        diabetes=diabetes,
        age=age,
        risk_pct=risk_pct,
        risk_enhancers=risk_enhancers
    )

    # Output results
    print("\n=== ASCVD Risk Assessment (AHA/ACC) ===")
    print(f"Age: {age}")
    print(f"Sex: {sex}")
    print(f"Race: {'Black' if race_black else 'Non-Black (default)'}")
    print(f"Total Cholesterol: {tc} mg/dL")
    print(f"HDL Cholesterol: {hdl} mg/dL")
    print(f"LDL Cholesterol: {ldl} mg/dL")
    print(f"Systolic BP: {sbp} mmHg ({'treated' if treated_bp else 'untreated'})")
    print(f"Diabetes: {'Yes' if diabetes else 'No'}")
    print(f"Smoker: {'Yes' if smoker else 'No'}")
    print(f"Known ASCVD: {'Yes' if known_ascvd else 'No'}")
    print()
    print(f"10-Year ASCVD Risk: {risk_pct:.1f}%")
    print(f"Risk Category: {risk_category}")

    if risk_enhancers:
        print(f"\nRisk Enhancers Present:")
        for enhancer in risk_enhancers:
            print(f"  - {enhancer}")

    print(f"\n=== Statin Therapy Recommendation ===")
    print(f"Statin Indicated: {'Yes' if statin_rec['statin_indicated'] else 'No'}")
    print(f"Intensity: {statin_rec['intensity']}")
    print(f"Rationale: {statin_rec['rationale']}")

    if not statin_rec['statin_indicated']:
        print("\nNote: If risk-enhancing factors are present, consider initiating moderate-intensity statin.")
        print("Coronary artery calcium scoring may help with decision-making.")


def main():
    parser = argparse.ArgumentParser(
        description="ASCVD Risk Algorithm including Known ASCVD from AHA/ACC"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
