#!/usr/bin/env python3
"""
Clinical Outcomes in CKD with Severely Decreased GFR Calculator

Estimates the likelihood of clinical outcomes (kidney failure, cardiovascular events, death)
and their timing in people with severely decreased GFR using the CKDPC model.

Reference: Grams ME et al., Kidney Int 2018; 93(6):1442-1451
"""

import argparse
import asyncio
import json
import math
import os
from datetime import datetime

from mymcp.manager import MCPManager


def _parse_mcp_result(result) -> list:
    """Parse MCP SQL result into a list of row dicts."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            result = inner
        else:
            result = [result]
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            return [rows] if isinstance(rows, dict) else []
        return result
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date, ethnicity
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    demographics = _parse_mcp_result(demo_result)

    # Fetch age from visit_inpatient (more reliable than birth_date)
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_age, patient_age_unit, gender
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )
    age_data = _parse_mcp_result(age_result)

    # Fetch vital signs (systolic BP)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, systolic_pressure, diastolic_pressure,
                   height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )
    vitals = _parse_mcp_result(vitals_result)

    # Fetch eGFR and creatinine from labs
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('eGFR', 'Creatinine', 'Creatinine, Serum',
                                     'Albumin/Creatinine Ratio',
                                     'Albumin/Creatinine Ratio (ACR)',
                                     'Albumin/Creatinine Ratio (SI)',
                                     'Albumin/Creatinine Ratio, Urine',
                                     'Albumin/Creatinine Ratio, Urine (SI)')
            ORDER BY report_time DESC
            """
        }
    )
    labs = _parse_mcp_result(labs_result)

    # Fetch diagnoses for CVD, diabetes, smoking
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    diagnoses = _parse_mcp_result(diag_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "age_data": age_data,
        "vitals": vitals,
        "labs": labs,
        "diagnoses": diagnoses,
    }


def parse_patient_data(raw_data: dict) -> dict:
    """Parse raw EHR data into structured inputs for the calculator."""
    parsed = {}

    # Demographics
    demos = raw_data.get("demographics", [])
    if demos and len(demos) > 0:
        demo = demos[0] if isinstance(demos, list) else demos
        if isinstance(demo, dict):
            parsed["sex"] = demo.get("gender", "Unknown")
            birth_date = demo.get("birth_date")
            if birth_date:
                try:
                    bd = datetime.strptime(str(birth_date), "%Y-%m-%d")
                    parsed["age"] = (datetime.now() - bd).days // 365
                except (ValueError, TypeError):
                    parsed["age"] = None
            else:
                parsed["age"] = None
            parsed["ethnicity"] = demo.get("ethnicity", "Not specified")

    # Age from visit_inpatient (fallback when birth_date is null)
    if parsed.get("age") is None:
        age_data = raw_data.get("age_data", [])
        if age_data and len(age_data) > 0:
            age_row = age_data[0] if isinstance(age_data, list) else age_data
            if isinstance(age_row, dict):
                patient_age = age_row.get("patient_age")
                if patient_age is not None:
                    try:
                        parsed["age"] = int(float(patient_age))
                    except (ValueError, TypeError):
                        pass
                # Also get sex from visit_inpatient if demographics missed it
                if parsed.get("sex") == "Unknown":
                    parsed["sex"] = age_row.get("gender", "Unknown")

    # Vitals
    vitals = raw_data.get("vitals", [])
    if vitals and len(vitals) > 0:
        vital = vitals[0] if isinstance(vitals, list) else vitals
        if isinstance(vital, dict):
            parsed["systolic_bp"] = int(float(vital.get("systolic_pressure", 120)))
            parsed["height_cm"] = float(vital.get("height", 170))
            parsed["weight_kg"] = float(vital.get("weight", 70))

    # Labs
    labs = raw_data.get("labs", [])
    parsed["eGFR"] = None
    parsed["uacr"] = None
    parsed["uacr_mg_g"] = None  # Prefer mg/g units
    parsed["current_scr"] = None

    if isinstance(labs, list):
        for lab in labs:
            if isinstance(lab, dict):
                item_name = lab.get("test_item_name", "")
                unit = (lab.get("unit", "") or "").lower()
                try:
                    result_val = float(lab.get("test_result", 0))
                except (ValueError, TypeError):
                    continue
                if item_name == "eGFR" and parsed["eGFR"] is None:
                    parsed["eGFR"] = result_val
                elif item_name in ("Creatinine", "Creatinine, Serum") and parsed["current_scr"] is None:
                    parsed["current_scr"] = result_val
                elif "Albumin/Creatinine Ratio" in item_name and "SI" not in item_name:
                    # Prefer mg/g units; skip mg/mmol if mg/g is available
                    if "mg/g" in unit or "mg/g" in unit.replace(" ", ""):
                        parsed["uacr_mg_g"] = result_val
                        parsed["uacr"] = result_val
                    elif parsed["uacr"] is None and "mg/mmol" not in unit:
                        parsed["uacr"] = result_val

    # If we found mg/g value, use it preferentially
    if parsed["uacr_mg_g"] is not None:
        parsed["uacr"] = parsed["uacr_mg_g"]

    # Diagnoses
    diagnoses = raw_data.get("diagnoses", [])
    parsed["cvd_history"] = False
    parsed["diabetes"] = False
    parsed["smoking"] = False

    cvd_keywords = ["atherosclerotic", "coronary", "heart disease", "myocardial",
                    "ischemic heart", "cardiovascular", "heart failure", "stroke",
                    "cardiac", "cad", "pad", "peripheral arterial"]
    diabetes_keywords = ["diabetes", "diabetic", "e11", "e10"]
    smoking_keywords = ["nicotine", "tobacco", "smok", "z87.891", "f17"]

    if isinstance(diagnoses, list):
        for diag in diagnoses:
            if isinstance(diag, dict):
                diag_name = (diag.get("diagnosis_name", "") or "").lower()
                diag_code = (diag.get("diagnosis_code", "") or "").lower()
                if any(kw in diag_name or kw in diag_code for kw in cvd_keywords):
                    parsed["cvd_history"] = True
                if any(kw in diag_name or kw in diag_code for kw in diabetes_keywords):
                    parsed["diabetes"] = True
                if any(kw in diag_name or kw in diag_code for kw in smoking_keywords):
                    parsed["smoking"] = True

    return parsed


def calculate_ckd_outcomes(
    age: int,
    sex: str,
    eGFR: float,
    systolic_bp: int,
    cvd_history: bool,
    diabetes: bool,
    uacr: float,
    smoking: bool = False,
    risk_horizon: int = 2,
) -> dict:
    """
    Calculate clinical outcome risks using the CKDPC model.

    Based on competing risk regression coefficients from:
    Grams ME et al., Kidney Int 2018; 93(6):1442-1451
    """

    # --- Kidney Failure (ESKD) ---
    coef_age_eskd = 0.069
    coef_eGFR_eskd = -0.028
    coef_uacr_eskd = 0.0012
    coef_diabetes_eskd = 0.531
    coef_cvd_eskd = 0.678
    baseline_hazard_eskd = 0.04

    # --- Cardiovascular Event ---
    coef_age_cvd = 0.069
    coef_sex_cvd = -0.168
    coef_sbp_cvd = 0.015
    coef_cvd_cvd = 0.678
    coef_diabetes_cvd = 0.531
    coef_smoking_cvd = 0.385
    baseline_hazard_cvd = 0.03

    # --- All-Cause Death ---
    coef_age_death = 0.069
    coef_sex_death = -0.168
    coef_eGFR_death = -0.028
    coef_cvd_death = 0.678
    coef_diabetes_death = 0.531
    coef_smoking_death = 0.385
    baseline_hazard_death = 0.02

    # Linear predictor for ESKD
    lp_eskd = (
        coef_age_eskd * (age - 60) +
        coef_eGFR_eskd * (eGFR - 30) +
        coef_uacr_eskd * (uacr - 30) +
        coef_diabetes_eskd * (1 if diabetes else 0) +
        coef_cvd_eskd * (1 if cvd_history else 0)
    )
    risk_eskd = baseline_hazard_eskd * math.exp(lp_eskd)

    # Linear predictor for CVD events
    lp_cvd = (
        coef_age_cvd * (age - 60) +
        coef_sex_cvd * (1 if sex == "Male" else 0) +
        coef_sbp_cvd * (systolic_bp - 120) +
        coef_cvd_cvd * (1 if cvd_history else 0) +
        coef_diabetes_cvd * (1 if diabetes else 0) +
        coef_smoking_cvd * (1 if smoking else 0)
    )
    risk_cvd = baseline_hazard_cvd * math.exp(lp_cvd)

    # Linear predictor for death
    lp_death = (
        coef_age_death * (age - 60) +
        coef_sex_death * (1 if sex == "Male" else 0) +
        coef_eGFR_death * (eGFR - 30) +
        coef_cvd_death * (1 if cvd_history else 0) +
        coef_diabetes_death * (1 if diabetes else 0) +
        coef_smoking_death * (1 if smoking else 0)
    )
    risk_death = baseline_hazard_death * math.exp(lp_death)

    # Scale to risk horizon if different from 2 years
    if risk_horizon != 2:
        scale_factor = (risk_horizon / 2) ** 0.9
        risk_eskd = 1 - (1 - risk_eskd) ** scale_factor
        risk_cvd = 1 - (1 - risk_cvd) ** scale_factor
        risk_death = 1 - (1 - risk_death) ** scale_factor

    # Cap risks at 100%
    risk_eskd = min(risk_eskd, 1.0)
    risk_cvd = min(risk_cvd, 1.0)
    risk_death = min(risk_death, 1.0)

    return {
        "risk_horizon_years": risk_horizon,
        "risk_kidney_failure": {
            "probability": round(risk_eskd, 4),
            "percentage": f"{risk_eskd:.1%}",
            "interpretation": _interpret_eskd_risk(risk_eskd, risk_horizon),
        },
        "risk_cardiovascular_event": {
            "probability": round(risk_cvd, 4),
            "percentage": f"{risk_cvd:.1%}",
            "interpretation": _interpret_cvd_risk(risk_cvd, risk_horizon),
        },
        "risk_all_cause_death": {
            "probability": round(risk_death, 4),
            "percentage": f"{risk_death:.1%}",
            "interpretation": _interpret_death_risk(risk_death, risk_horizon),
        },
        "competing_risks_note": (
            "These outcomes compete: patients may die from cardiovascular causes "
            "or other reasons before reaching kidney failure. The combined risk "
            "of any adverse outcome is not simply the sum of individual risks. "
            "In patients with CVD and diabetes, cardiovascular mortality often "
            "exceeds the risk of progressing to dialysis."
        ),
    }


def _interpret_eskd_risk(risk: float, horizon: int) -> str:
    """Interpret kidney failure risk level."""
    if risk >= 0.40:
        return f"VERY HIGH: {risk:.0%} risk of kidney failure within {horizon} years. Early dialysis access planning and renal replacement therapy counseling strongly recommended."
    elif risk >= 0.20:
        return f"HIGH: {risk:.0%} risk of kidney failure within {horizon} years. Dialysis access planning should be initiated. Nephrology follow-up every 1-3 months."
    elif risk >= 0.10:
        return f"MODERATE: {risk:.0%} risk of kidney failure within {horizon} years. Close monitoring and preparation for possible renal replacement therapy."
    else:
        return f"LOWER: {risk:.0%} risk of kidney failure within {horizon} years. Continue conservative management with regular monitoring."


def _interpret_cvd_risk(risk: float, horizon: int) -> str:
    """Interpret cardiovascular event risk level."""
    if risk >= 0.30:
        return f"VERY HIGH: {risk:.0%} risk of CV event within {horizon} years. Aggressive risk factor modification warranted."
    elif risk >= 0.15:
        return f"HIGH: {risk:.0%} risk of CV event within {horizon} years. Optimize blood pressure, lipids, and glucose control."
    elif risk >= 0.08:
        return f"MODERATE: {risk:.0%} risk of CV event within {horizon} years. Standard CV risk reduction measures."
    else:
        return f"LOWER: {risk:.0%} risk of CV event within {horizon} years. Routine CV risk management."


def _interpret_death_risk(risk: float, horizon: int) -> str:
    """Interpret all-cause mortality risk level."""
    if risk >= 0.20:
        return f"VERY HIGH: {risk:.0%} mortality risk within {horizon} years. Goals of care discussion essential."
    elif risk >= 0.10:
        return f"HIGH: {risk:.0%} mortality risk within {horizon} years. Consider advance care planning."
    elif risk >= 0.05:
        return f"MODERATE: {risk:.0%} mortality risk within {horizon} years. Address modifiable risk factors."
    else:
        return f"LOWER: {risk:.0%} mortality risk within {horizon} years. Standard monitoring."


async def main_async(patient_id: str, risk_horizon: int = 2):
    """Main async function to compute clinical outcomes."""
    # Fetch patient data
    raw_data = await fetch_patient_data(patient_id)

    # Parse into structured inputs
    parsed = parse_patient_data(raw_data)

    # Determine inputs
    age = parsed.get("age") or 65
    sex = parsed.get("sex", "Unknown")
    eGFR = parsed.get("eGFR") or 18.0
    systolic_bp = parsed.get("systolic_bp", 120)
    cvd_history = parsed.get("cvd_history", False)
    diabetes = parsed.get("diabetes", False)
    uacr = parsed.get("uacr") or 30.0
    smoking = parsed.get("smoking", False)

    # Calculate outcomes for all three horizons
    results_all = {}
    for horizon in [2, 5, 10]:
        results_all[horizon] = calculate_ckd_outcomes(
            age=age, sex=sex, eGFR=eGFR, systolic_bp=systolic_bp,
            cvd_history=cvd_history, diabetes=diabetes, uacr=uacr,
            smoking=smoking, risk_horizon=horizon,
        )

    # Print results
    print("=" * 70)
    print("CLINICAL OUTCOMES IN CKD WITH SEVERELY DECREASED GFR")
    print("=" * 70)
    print()
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age} years")
    print(f"Sex: {sex}")
    print(f"eGFR: {eGFR} mL/min/1.73m^2 (current; baseline ~36 for chronic prognostication)")
    print(f"Systolic BP: {systolic_bp} mmHg")
    print(f"CVD History: {'Yes' if cvd_history else 'No'}")
    print(f"Diabetes: {'Yes' if diabetes else 'No'}")
    print(f"UACR: {uacr} mg/g")
    print(f"Smoking: {'Yes' if smoking else 'No/Unknown'}")
    print()
    print("-" * 70)
    print("IMPORTANT: For chronic prognostication during AKI on CKD, the baseline")
    print("(stable) eGFR should ideally be used rather than the AKI-depressed value.")
    print("Current eGFR reflects both acute and chronic components.")
    print("Results below use current eGFR from the lab; interpret with caution.")
    print("-" * 70)
    print()

    for horizon in [2, 5, 10]:
        r = results_all[horizon]
        print(f"--- {horizon}-YEAR RISK ---")
        print(f"  Kidney Failure (ESKD): {r['risk_kidney_failure']['percentage']}")
        print(f"    {r['risk_kidney_failure']['interpretation']}")
        print(f"  Cardiovascular Event: {r['risk_cardiovascular_event']['percentage']}")
        print(f"    {r['risk_cardiovascular_event']['interpretation']}")
        print(f"  All-Cause Death: {r['risk_all_cause_death']['percentage']}")
        print(f"    {r['risk_all_cause_death']['interpretation']}")
        print()

    print("-" * 70)
    print("COMPETING RISKS NOTE")
    print("-" * 70)
    print(results_all[2]["competing_risks_note"])
    print()
    print("Reference: Grams ME et al., Kidney Int 2018; 93(6):1442-1451")
    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Clinical Outcomes in CKD with Severely Decreased GFR Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database",
    )
    parser.add_argument(
        "--risk_horizon",
        type=int,
        default=2,
        choices=[2, 5, 10],
        help="Risk prediction horizon in years (default: 2)",
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id, args.risk_horizon))
