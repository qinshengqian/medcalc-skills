#!/usr/bin/env python3
"""
Lipid Lowering Guidelines using Framingham (2008)

Calculates 10-year cardiovascular disease risk using the Framingham (2008) model
and provides lipid-lowering therapy recommendations based on risk strata and LDL cholesterol levels.

Reference: D'Agostino RB Sr et al. General cardiovascular risk profile for use in primary care:
the Framingham Heart Study. Circulation. 2008;117(6):743-753.
"""

import argparse
import asyncio
import json
import math
import os
from mymcp.manager import MCPManager


def extract_sql_rows(result):
    """Extract rows from MCP SQL executor result format."""
    if isinstance(result, str):
        result = json.loads(result)
    # Result format: [{"sql_id": 0, "result": [{...}, ...]}]
    if isinstance(result, list) and len(result) > 0:
        entry = result[0]
        if isinstance(entry, dict) and "result" in entry:
            return entry["result"]
    # Fallback: if it's already a list of dicts
    if isinstance(result, list):
        return result
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient demographics
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, gender, birth_date, ethnicity
                FROM patient_information
                WHERE patient_id = '{patient_id}'"""
            }
        )
        demographics = extract_sql_rows(demo_result)

        # Query vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, systolic_pressure, diastolic_pressure,
                heart_rate, height, weight, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                ORDER BY measure_time DESC NULLS LAST
                LIMIT 1"""
            }
        )
        vitals = extract_sql_rows(vitals_result)

        # Query lipid panel and relevant labs
        labs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, test_item_name, test_result, unit,
                abnormal_flag, normal_low, normal_high, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND test_item_name IN (
                    'Cholesterol, Total', 'HDL Cholesterol',
                    'Triglycerides', 'LDL Cholesterol (calculated)',
                    'Hemoglobin A1c'
                )
                ORDER BY report_time DESC NULLS LAST"""
            }
        )
        labs = extract_sql_rows(labs_result)

        # Query examination reports for medical history
        exams_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, medical_history, patient_age, patient_age_unit,
                exam_conclusion, exam_findings
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC NULLS LAST
                LIMIT 5"""
            }
        )
        exams = extract_sql_rows(exams_result)

        # Query diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, diagnosis_name, main_flag, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                AND is_valid = true"""
            }
        )
        diagnoses = extract_sql_rows(diag_result)

        return {
            "demographics": demographics,
            "vitals": vitals,
            "labs": labs,
            "exams": exams,
            "diagnoses": diagnoses
        }
    finally:
        await manager.cleanup()


def parse_patient_data(raw_data: dict) -> dict:
    """Parse raw EHR data into structured inputs for calculation."""
    parsed = {}

    # Demographics
    demo_rows = raw_data.get("demographics", [])
    if demo_rows and len(demo_rows) > 0:
        demo = demo_rows[0]
        parsed["sex"] = demo.get("gender", "")
        parsed["birth_date"] = demo.get("birth_date")
    else:
        parsed["sex"] = ""
        parsed["birth_date"] = None

    # Age from examination report (more reliable in this EHR)
    exam_rows = raw_data.get("exams", [])
    if exam_rows and len(exam_rows) > 0:
        parsed["age"] = exam_rows[0].get("patient_age", 0)
    else:
        parsed["age"] = 0

    # Medical history from examination report
    parsed["medical_history"] = ""
    if exam_rows and len(exam_rows) > 0:
        parsed["medical_history"] = exam_rows[0].get("medical_history", "")

    # Vital signs
    vitals_rows = raw_data.get("vitals", [])
    if vitals_rows and len(vitals_rows) > 0:
        vitals = vitals_rows[0]
        try:
            parsed["systolic_bp"] = float(vitals.get("systolic_pressure", 0) or 0)
        except (ValueError, TypeError):
            parsed["systolic_bp"] = 0.0
        try:
            parsed["diastolic_bp"] = float(vitals.get("diastolic_pressure", 0) or 0)
        except (ValueError, TypeError):
            parsed["diastolic_bp"] = 0.0
    else:
        parsed["systolic_bp"] = 0.0
        parsed["diastolic_bp"] = 0.0

    # Laboratory results
    lab_rows = raw_data.get("labs", [])
    parsed["total_chol"] = None
    parsed["hdl"] = None
    parsed["triglycerides"] = None
    parsed["ldl_calculated"] = None
    parsed["hba1c"] = None

    for lab in lab_rows:
        item_name = lab.get("test_item_name", "")
        test_result = lab.get("test_result", "")
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if "Total" in item_name and "Cholesterol" in item_name:
            if parsed["total_chol"] is None:
                parsed["total_chol"] = value
        elif "HDL" in item_name:
            if parsed["hdl"] is None:
                parsed["hdl"] = value
        elif "Triglycerides" in item_name:
            if parsed["triglycerides"] is None:
                parsed["triglycerides"] = value
        elif "LDL" in item_name:
            if parsed["ldl_calculated"] is None:
                parsed["ldl_calculated"] = value
        elif "Hemoglobin A1c" in item_name:
            if parsed["hba1c"] is None:
                parsed["hba1c"] = value

    # Diagnoses
    diag_rows = raw_data.get("diagnoses", [])
    parsed["diagnoses_list"] = [d.get("diagnosis_name", "") for d in diag_rows]

    # Determine clinical flags from medical history and diagnoses
    med_hist = parsed.get("medical_history", "").lower()
    diag_text = " ".join(parsed["diagnoses_list"]).lower()
    combined_text = med_hist + " " + diag_text

    # Hypertension treatment
    # Check for negation patterns first
    htn_negation = any(
        neg in combined_text
        for neg in ["not on antihypertensive", "not on blood pressure", "no antihypertensive",
                    "no hypertension medication", "not on hypertension"]
    )
    if htn_negation:
        parsed["on_hypertension_tx"] = False
    else:
        parsed["on_hypertension_tx"] = (
            ("antihypertensive" in combined_text)
            or ("on blood pressure medication" in combined_text)
            or ("hypertension medication" in combined_text)
            or ("on antihypertensive" in combined_text)
        )

    # Smoking status
    if "non-smoker" in combined_text or "never smoked" in combined_text:
        parsed["smoker"] = False
    elif "current smoker" in combined_text or ("smoker" in combined_text and "non" not in combined_text):
        parsed["smoker"] = True
    else:
        parsed["smoker"] = False

    # Diabetes status
    if "not diabetic" in combined_text or "non-diabetic" in combined_text or "no diabetes" in combined_text:
        parsed["diabetic"] = False
    elif "diabetic" in combined_text or "diabetes" in combined_text:
        parsed["diabetic"] = True
    else:
        parsed["diabetic"] = False

    # Known vascular disease
    if "no known" in combined_text and ("atherosclerotic" in combined_text or "vascular" in combined_text or "cad" in combined_text):
        parsed["known_vascular_disease"] = False
    elif any(kw in combined_text for kw in ["coronary artery disease", "peripheral vascular", "stroke", "myocardial infarction"]):
        parsed["known_vascular_disease"] = True
    else:
        parsed["known_vascular_disease"] = False

    return parsed


def calculate_framingham_risk(data: dict) -> dict:
    """
    Calculate 10-year Framingham CVD risk using the 2008 model.
    
    Based on: D'Agostino RB Sr et al. General cardiovascular risk profile
    for use in primary care: the Framingham Heart Study.
    Circulation. 2008;117(6):743-753.
    
    Uses Cox regression coefficients with log-transformed continuous variables.
    """
    age = data["age"]
    sex = data["sex"]
    total_chol = data.get("total_chol") or 150
    hdl = data.get("hdl") or 50
    systolic_bp = data.get("systolic_bp") or 120
    on_htn_tx = data.get("on_hypertension_tx", False)
    smoker = data.get("smoker", False)
    diabetic = data.get("diabetic", False)

    # Cox regression coefficients from D'Agostino et al. 2008
    # Using log-transformed continuous variables
    ln_age = math.log(max(age, 1))
    ln_tc = math.log(max(total_chol, 1))
    ln_hdl = math.log(max(hdl, 1))
    ln_sbp = math.log(max(systolic_bp, 1))

    if sex.lower() in ["male", "m"]:
        # ===== MALE COEFFICIENTS (D'Agostino 2008 Table 4) =====
        beta_ln_age = 3.06117
        beta_ln_tc = 1.12370
        beta_ln_hdl = -0.93263
        beta_ln_sbp_untreated = 1.93303
        beta_ln_sbp_treated = 1.99881
        beta_smoking = 0.65451
        beta_diabetes = 0.57367
        mean_lp = 23.9802
        S0 = 0.88936  # Baseline survival at 10 years for men
    else:
        # ===== FEMALE COEFFICIENTS (D'Agostino 2008 Table 4) =====
        beta_ln_age = 2.32888
        beta_ln_tc = 1.20904
        beta_ln_hdl = -0.70833
        beta_ln_sbp_untreated = 2.76157
        beta_ln_sbp_treated = 2.82263
        beta_smoking = 0.52873
        beta_diabetes = 0.69154
        mean_lp = 26.1931
        S0 = 0.95012  # Baseline survival at 10 years for women

    # Calculate individual component contributions
    age_comp = beta_ln_age * ln_age
    tc_comp = beta_ln_tc * ln_tc
    hdl_comp = beta_ln_hdl * ln_hdl
    if on_htn_tx:
        bp_comp = beta_ln_sbp_treated * ln_sbp
    else:
        bp_comp = beta_ln_sbp_untreated * ln_sbp
    smoke_comp = beta_smoking if smoker else 0
    diabetes_comp = beta_diabetes if diabetic else 0

    # Total linear predictor
    total_lp = age_comp + tc_comp + hdl_comp + bp_comp + smoke_comp + diabetes_comp

    # 10-year risk: Risk = 1 - S0^exp(total_lp - mean_lp)
    risk_10yr = 1 - S0 ** math.exp(total_lp - mean_lp)
    risk_10yr = max(0.0, min(1.0, risk_10yr))
    risk_percent = round(risk_10yr * 100, 1)

    return {
        "risk_10yr_percent": risk_percent,
        "total_linear_predictor": round(total_lp, 4),
        "mean_linear_predictor": round(mean_lp, 4),
        "components": {
            "age_contribution": round(age_comp, 4),
            "total_chol_contribution": round(tc_comp, 4),
            "hdl_contribution": round(hdl_comp, 4),
            "sbp_contribution": round(bp_comp, 4),
            "smoking_contribution": round(smoke_comp, 4),
            "diabetes_contribution": round(diabetes_comp, 4)
        }
    }


def apply_lipid_guidelines(risk_percent: float, ldl: float) -> dict:
    """
    Apply lipid-lowering guidelines based on Framingham (2008) risk strata and LDL levels.
    
    Risk Categories:
    - High Risk: 10-year risk >= 20%
    - Moderate Risk: 10-year risk 10-19%
    - Low Risk: 10-year risk < 10%
    """
    if risk_percent >= 20:
        risk_category = "High"
        statin_recommendation = "High-intensity statin indicated"
        ldl_goal = "<70 mg/dL"
        clinical_action = (
            f"With a 10-year Framingham CVD risk of {risk_percent}% (High Risk) "
            f"and LDL of {ldl} mg/dL, high-intensity statin therapy is indicated "
            f"to achieve an LDL goal of <70 mg/dL. Lifestyle modification should accompany pharmacotherapy."
        )
    elif risk_percent >= 10:
        risk_category = "Moderate"
        if ldl >= 130:
            statin_recommendation = "Moderate to high-intensity statin recommended"
            ldl_goal = "<100 mg/dL"
        elif ldl >= 100:
            statin_recommendation = "Moderate-intensity statin considered"
            ldl_goal = "<100 mg/dL"
        else:
            statin_recommendation = "Lifestyle modification; consider statin if other risk enhancers present"
            ldl_goal = "<100 mg/dL"
        clinical_action = (
            f"With a 10-year Framingham CVD risk of {risk_percent}% (Moderate Risk) "
            f"and LDL of {ldl} mg/dL, {statin_recommendation.lower()}. "
            f"LDL goal: {ldl_goal}. Risk enhancers (family history, metabolic syndrome, etc.) "
            f"should be considered in shared decision-making."
        )
    else:
        risk_category = "Low"
        if ldl >= 190:
            statin_recommendation = "High-intensity statin recommended"
            ldl_goal = "<100 mg/dL"
        elif ldl >= 160:
            statin_recommendation = "Moderate-intensity statin considered"
            ldl_goal = "<130 mg/dL"
        elif ldl >= 130:
            statin_recommendation = "Lifestyle modification preferred; statin if additional risk factors"
            ldl_goal = "<130 mg/dL"
        else:
            statin_recommendation = "Lifestyle modification; no statin indicated at this time"
            ldl_goal = "<130 mg/dL"
        clinical_action = (
            f"With a 10-year Framingham CVD risk of {risk_percent}% (Low Risk) "
            f"and LDL of {ldl} mg/dL, {statin_recommendation.lower()}. "
            f"LDL goal: {ldl_goal}."
        )

    return {
        "risk_category": risk_category,
        "statin_recommendation": statin_recommendation,
        "ldl_goal": ldl_goal,
        "clinical_action": clinical_action
    }


async def main_async(patient_id: str):
    """Main async function to compute lipid-lowering guidelines."""
    # Step 1: Fetch patient data from EHR
    raw_data = await fetch_patient_data(patient_id)

    # Step 2: Parse patient data
    parsed = parse_patient_data(raw_data)

    # Step 3: Calculate Framingham 10-year CVD risk
    risk_result = calculate_framingham_risk(parsed)

    # Step 4: Apply lipid-lowering guidelines
    ldl = parsed.get("ldl_calculated") or 0
    guideline_result = apply_lipid_guidelines(risk_result["risk_10yr_percent"], ldl)

    # Step 5: Compile and display results
    output = {
        "patient_id": patient_id,
        "patient_profile": {
            "age": parsed.get("age"),
            "sex": parsed.get("sex"),
            "total_cholesterol_mg_dL": parsed.get("total_chol"),
            "hdl_cholesterol_mg_dL": parsed.get("hdl"),
            "triglycerides_mg_dL": parsed.get("triglycerides"),
            "ldl_cholesterol_mg_dL": parsed.get("ldl_calculated"),
            "systolic_bp_mmHg": parsed.get("systolic_bp"),
            "diastolic_bp_mmHg": parsed.get("diastolic_bp"),
            "on_hypertension_treatment": parsed.get("on_hypertension_tx"),
            "smoker": parsed.get("smoker"),
            "diabetic": parsed.get("diabetic"),
            "known_vascular_disease": parsed.get("known_vascular_disease")
        },
        "framingham_risk": risk_result,
        "lipid_lowering_guidelines": guideline_result
    }

    print(json.dumps(output, indent=2))
    return output


def main():
    parser = argparse.ArgumentParser(
        description="Lipid Lowering Guidelines using Framingham (2008)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()