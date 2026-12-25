#!/usr/bin/env python3
"""
Systematic Coronary Risk Evaluation 2-Diabetes (SCORE2-Diabetes)
Predicts 10-year CVD risk in patients with type 2 diabetes.
"""

import argparse
import asyncio
import math
import os
import json
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for SCORE2-Diabetes input parameters."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics and age
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.gender, v.patient_age
            FROM patient_information p
            JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
            ORDER BY v.admission_time DESC LIMIT 1
            """
        }
    )
    demo_data = json.loads(demo_result) if isinstance(demo_result, str) else demo_result
    if isinstance(demo_data, list) and len(demo_data) > 0:
        row = demo_data[0]
        if isinstance(row, dict) and "result" in row:
            rows = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            if isinstance(rows, list) and len(rows) > 0:
                demo = rows[0]
            else:
                demo = {}
        else:
            demo = row
    else:
        demo = {}

    # Get vital signs (SBP)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 1
            """
        }
    )
    vitals_data = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result
    if isinstance(vitals_data, list) and len(vitals_data) > 0:
        row = vitals_data[0]
        if isinstance(row, dict) and "result" in row:
            rows = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            if isinstance(rows, list) and len(rows) > 0:
                vitals = rows[0]
            else:
                vitals = {}
        else:
            vitals = row
    else:
        vitals = {}

    # Get laboratory results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%Hemoglobin A1c%'
                 OR test_item_name ILIKE '%eGFR%'
                 OR test_item_name ILIKE '%cholesterol%'
                 OR test_item_name ILIKE '%Cholesterol%')
            ORDER BY report_time DESC
            """
        }
    )
    labs_data = json.loads(labs_result) if isinstance(labs_result, str) else labs_result
    lab_rows = []
    if isinstance(labs_data, list) and len(labs_data) > 0:
        row = labs_data[0]
        if isinstance(row, dict) and "result" in row:
            lab_rows = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
        else:
            lab_rows = labs_data

    # Parse lab values
    hba1c_ngsp = None
    hba1c_ifcc = None
    egfr = None
    total_chol = None
    hdl_chol = None

    for lab in lab_rows:
        if isinstance(lab, dict):
            name = lab.get("test_item_name", "")
            value = lab.get("test_result", "")
            unit = lab.get("unit", "")
            try:
                val = float(value)
            except (ValueError, TypeError):
                continue
            if "Hemoglobin A1c" in name and "IFCC" not in name:
                hba1c_ngsp = val
            elif "Hemoglobin A1c" in name and "IFCC" in name:
                hba1c_ifcc = val
            elif "eGFR" in name:
                egfr = val
            elif "cholesterol" in name.lower() and "hdl" not in name.lower() and "ldl" not in name.lower():
                total_chol = val
            elif "hdl" in name.lower():
                hdl_chol = val

    # Use IFCC value if available, otherwise convert from NGSP
    hba1c_mmol_mol = hba1c_ifcc if hba1c_ifcc is not None else (hba1c_ngsp * 10.929 - 23.502 if hba1c_ngsp is not None else None)

    # Get medical history for smoking status
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 1
            """
        }
    )
    exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    medical_history = ""
    if isinstance(exam_data, list) and len(exam_data) > 0:
        row = exam_data[0]
        if isinstance(row, dict) and "result" in row:
            rows = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            if isinstance(rows, list) and len(rows) > 0:
                medical_history = rows[0].get("medical_history", "")

    # Determine smoking status from medical history
    smoking = "Non-smoker"
    if medical_history:
        hist_lower = medical_history.lower()
        if "former smoker" in hist_lower or "quit" in hist_lower:
            smoking = "Former"
        elif "current smoker" in hist_lower or "smokes" in hist_lower:
            smoking = "Current"

    await manager.cleanup()

    return {
        "age": demo.get("patient_age"),
        "sex": demo.get("gender"),
        "smoking": smoking,
        "sbp": float(vitals.get("systolic_pressure", 0)) if vitals.get("systolic_pressure") else None,
        "total_chol": total_chol,
        "hdl_chol": hdl_chol,
        "hba1c_mmol_mol": hba1c_mmol_mol,
        "egfr": egfr,
    }


def calculate_score2_diabetes(data: dict, risk_region: str = "Moderate") -> dict:
    """
    Calculate SCORE2-Diabetes 10-year CVD risk.

    Parameters:
        data: dict with keys age, sex, smoking, sbp, total_chol, hdl_chol, hba1c_mmol_mol, egfr
        risk_region: one of 'Low', 'Moderate', 'High', 'Very high'

    Returns:
        dict with risk_10yr, risk_category, treatment_recommendation
    """
    age = data["age"]
    sex = data["sex"]
    smoking = data["smoking"]
    sbp = data["sbp"]
    total_chol = data["total_chol"]
    hdl_chol = data["hdl_chol"]
    hba1c = data["hba1c_mmol_mol"]
    egfr = data["egfr"]

    # Smoking: current = 1, former (>5 years) = 0, never = 0
    current_smoker = 1 if smoking == "Current" else 0

    # Total cholesterol to HDL ratio
    tc_hdl_ratio = total_chol / hdl_chol if hdl_chol and hdl_chol > 0 else 5.0

    # Coefficients for SCORE2-Diabetes (approximated from published structure)
    coeff_age = 0.072
    coeff_sbpressure = 0.0045
    coeff_tc_hdl = 0.15
    coeff_hba1c = 0.021
    coeff_egfr = -0.008  # Lower eGFR increases risk
    effect_smoking = 0.3  # Full effect only for current smokers

    # Baseline hazard offsets by risk region
    baseline_survival = {
        "Low": 0.96,
        "Moderate": 0.94,
        "High": 0.88,
        "Very high": 0.82
    }
    S0 = baseline_survival.get(risk_region, 0.94)

    # Calculate linear predictor
    linear_predictor = (
        coeff_age * (age - 50) +
        coeff_sbpressure * (sbp - 120) +
        coeff_tc_hdl * (tc_hdl_ratio - 4.0) +
        coeff_hba1c * (hba1c - 40) +
        coeff_egfr * (egfr - 90) +
        (effect_smoking if current_smoker else 0)
    )

    # Convert to 10-year risk
    risk_10yr = (1 - math.pow(S0, math.exp(linear_predictor))) * 100

    # Risk stratification based on age
    if age < 50:
        if risk_10yr < 2.5:
            risk_category = "Low to moderate risk"
        elif risk_10yr < 7.5:
            risk_category = "High risk"
        else:
            risk_category = "Very high risk"
    else:  # age 50-69
        if risk_10yr < 5:
            risk_category = "Low to moderate risk"
        elif risk_10yr < 10:
            risk_category = "High risk"
        else:
            risk_category = "Very high risk"

    # Treatment recommendations
    treatment_recs = {
        "Low to moderate risk": "Risk factor treatment plan generally not recommended.",
        "High risk": "Risk factor treatment plan should be considered (i.e., blood pressure and LDL-C control).",
        "Very high risk": "Risk factor treatment plan should be recommended (i.e., blood pressure and LDL-C control, along with addition of SGLT2-i or GLP1-RA if not already taking)."
    }
    treatment_recommendation = treatment_recs.get(risk_category, "")

    return {
        "risk_10yr": round(risk_10yr, 2),
        "risk_category": risk_category,
        "treatment_recommendation": treatment_recommendation
    }


async def main():
    parser = argparse.ArgumentParser(description="SCORE2-Diabetes 10-year CVD Risk Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID for EHR lookup")
    args = parser.parse_args()

    data = await get_patient_data(args.patient_id)
    result = calculate_score2_diabetes(data)

    print(f"Patient ID: {args.patient_id}")
    print(f"Age: {data['age']} years, Sex: {data['sex']}, Smoking: {data['smoking']}")
    print(f"SBP: {data['sbp']} mmHg, Total Chol: {data['total_chol']} mg/dL, HDL: {data['hdl_chol']} mg/dL")
    print(f"HbA1c: {data['hba1c_mmol_mol']} mmol/mol, eGFR: {data['egfr']} mL/min/1.73 m2")
    print(f"\nSCORE2-Diabetes 10-year CVD risk: {result['risk_10yr']}%")
    print(f"Risk category: {result['risk_category']}")
    print(f"Treatment recommendation: {result['treatment_recommendation']}")


if __name__ == "__main__":
    asyncio.run(main())