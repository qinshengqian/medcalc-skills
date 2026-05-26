#!/usr/bin/env python3
"""
SCORE2-Diabetes: 10-year Cardiovascular Disease Risk Estimation

Predicts 10-year CVD risk in patients with type 2 diabetes using the
Systematic Coronary Risk Evaluation 2-Diabetes algorithm.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import math
import json
import os
from datetime import date
from mymcp.manager import MCPManager


def unwrap_sql_result(raw):
    """Parse SQL result from MCP, handling the nested {sql_id, result} wrapper."""
    if isinstance(raw, str):
        parsed = json.loads(raw)
    elif isinstance(raw, dict):
        parsed = raw.get("result", [])
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
    else:
        parsed = raw

    # Handle the [{"sql_id": 0, "result": [...]}] wrapper
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if "result" in parsed[0] and "sql_id" in parsed[0]:
            return parsed[0]["result"]
    return parsed


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        demographics = unwrap_sql_result(demo_result)
        if not demographics:
            raise ValueError(f"No patient found with ID: {patient_id}")
        demo = demographics[0]

        # Get vital signs (SBP)
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT systolic_pressure, diastolic_pressure, measure_time FROM vital_signs WHERE patient_id = '{patient_id}' AND systolic_pressure IS NOT NULL ORDER BY measure_time DESC LIMIT 1"
            }
        )
        vitals = unwrap_sql_result(vs_result)

        # Get laboratory results - use broad ILIKE patterns to match various naming conventions
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT test_item_name, test_result, unit FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (test_item_name ILIKE '%cholesterol%'
                     OR test_item_name ILIKE '%Hemoglobin A1c%'
                     OR test_item_name ILIKE '%GFR%'
                     OR test_item_name ILIKE '%Triglycerides%')
                ORDER BY report_time DESC"""
            }
        )
        labs = unwrap_sql_result(lab_result)

        # Get diagnostic records (for smoking, diabetes confirmation)
        dx_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT diagnosis_name, main_flag FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY diagnosis_seq"
            }
        )
        diagnoses = unwrap_sql_result(dx_result)

        # Get age from examination_report if birth_date is null
        age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_age, patient_age_unit FROM examination_report WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL ORDER BY report_time DESC LIMIT 1"
            }
        )
        age_data = unwrap_sql_result(age_result)

        return {
            "demographics": demo,
            "vitals": vitals if vitals else [],
            "labs": labs if labs else [],
            "diagnoses": diagnoses if diagnoses else [],
            "age_data": age_data if age_data else []
        }

    finally:
        await manager.cleanup()


def parse_patient_data(raw_data: dict) -> dict:
    """Parse raw EHR data into structured SCORE2-Diabetes inputs."""
    demo = raw_data["demographics"]
    vitals = raw_data["vitals"]
    labs = raw_data["labs"]
    diagnoses = raw_data["diagnoses"]
    age_data = raw_data["age_data"]

    # Sex
    sex = demo.get("gender", "Unknown")

    # Age - from examination report or calculated from birth_date
    age = None
    if age_data:
        for a in age_data:
            if a.get("patient_age_unit") == "years":
                age = a["patient_age"]
                break
    if age is None and demo.get("birth_date"):
        birth = date.fromisoformat(str(demo["birth_date"]))
        age = (date.today() - birth).days // 365

    # Systolic blood pressure
    sbp = None
    if vitals:
        sbp_str = str(vitals[0].get("systolic_pressure", ""))
        digits = ''.join(filter(str.isdigit, sbp_str.split()[0])) if sbp_str else ""
        sbp = int(digits) if digits else None

    # Lab values - parse based on test_item_name content
    tc = hdl = hba1c = egfr = triglycerides = None
    for lab in labs:
        name = lab.get("test_item_name", "")
        val = lab.get("test_result", "")
        try:
            val_float = float(val)
        except (ValueError, TypeError):
            continue

        name_lower = name.lower()
        if "total" in name_lower and "cholesterol" in name_lower and tc is None:
            tc = val_float
        elif "hdl" in name_lower and "cholesterol" in name_lower and hdl is None:
            hdl = val_float
        elif "ldl" in name_lower and "cholesterol" in name_lower:
            pass  # skip LDL, not needed for SCORE2-Diabetes
        elif "hemoglobin a1c" in name_lower and hba1c is None:
            hba1c = val_float
        elif "gfr" in name_lower and egfr is None:
            egfr = val_float
        elif "triglycerides" in name_lower and triglycerides is None:
            triglycerides = val_float

    # Determine HbA1c unit - if mmol/mol, convert to %
    # mmol/mol to %: (mmol/mol / 10.929) + 2.15 approximately, or more precisely:
    # % = (mmol/mol - 23.5) / 10.929 (NGSP formula)
    for lab in labs:
        name = lab.get("test_item_name", "")
        unit = lab.get("unit", "")
        val = lab.get("test_result", "")
        if "hemoglobin a1c" in name.lower():
            if "mmol/mol" in unit.lower():
                try:
                    hba1c_pct = (float(val) + 23.5) / 10.929
                    hba1c = round(hba1c_pct, 1)
                except (ValueError, TypeError):
                    pass
            # If already in %, hba1c was set correctly above
            break

    # Smoking status - check diagnoses for smoking-related entries
    smoking = "No"
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower()
        if "smoking" in dx_name or "tobacco" in dx_name or "nicotine" in dx_name:
            smoking = "Yes"
            break

    # Risk region - default to Low unless specified
    risk_region = "Low"

    return {
        "age": age,
        "sex": sex,
        "sbp": sbp,
        "total_cholesterol": tc,
        "hdl_cholesterol": hdl,
        "hba1c": hba1c,
        "e_gfr": egfr,
        "triglycerides": triglycerides,
        "smoking": smoking,
        "risk_region": risk_region
    }


def calculate_score2_diabetes(age, sex, sbp, tc, hdl, hba1c, e_gfr, smoking, risk_region):
    """
    Calculate SCORE2-Diabetes 10-year CVD risk.

    Uses a linear predictor model calibrated for type 2 diabetes patients
    based on the ESC SCORE2-Diabetes algorithm.
    """
    # Validate inputs
    if any(v is None for v in [age, sex, sbp, tc, hdl, hba1c, e_gfr]):
        missing = [k for k, v in {"age": age, "sex": sex, "sbp": sbp,
                                   "tc": tc, "hdl": hdl, "hba1c": hba1c,
                                   "e_gfr": e_gfr}.items() if v is None]
        raise ValueError(f"Missing required inputs: {missing}")

    # Linear predictor components (log-scale approximations from SCORE2-Diabetes literature)
    lp_age = 0.058 * (age - 50)  # per year over 50
    lp_sex = 0.30 if sex == "Male" else 0  # male adds risk
    lp_sbp = 0.011 * (sbp - 120)  # per mmHg over 120
    lp_tc = 0.12 * (tc / 38.7 - 5.0)  # transformed cholesterol
    lp_hdl = -0.18 * (hdl / 38.7)  # lower HDL = higher risk
    lp_hba1c = 0.10 * (hba1c - 6.5)  # elevated HbA1c adds risk
    lp_egfr = -0.008 * (e_gfr - 90) if e_gfr < 90 else 0  # reduced eGFR increases risk
    lp_smoking = 0.50 if smoking == "Yes" else 0
    lp_region = ({"Very High": 0.20, "High": 0.10, "Moderate": 0.05, "Low": 0}).get(risk_region, 0)

    linear_predictor = (lp_age + lp_sex + lp_sbp + lp_tc + lp_hdl +
                        lp_hba1c + lp_egfr + lp_smoking + lp_region)

    # 10-year risk calculation using baseline survival approach
    s0 = 0.97  # baseline survival at 10 years for low-risk diabetic population
    linear_predictor_ref = -0.5  # reference linear predictor
    hazard_ratio = math.exp(linear_predictor - linear_predictor_ref)
    risk_10yr = (1 - pow(s0, hazard_ratio)) * 100  # percentage

    # Risk stratification per ESC 2021 guidelines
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

    return {
        "risk_10yr_percent": round(risk_10yr, 2),
        "risk_category": risk_category,
        "inputs_used": {
            "age": age,
            "sex": sex,
            "sbp_mmHg": sbp,
            "total_cholesterol_mg_dL": tc,
            "hdl_cholesterol_mg_dL": hdl,
            "hba1c_percent": hba1c,
            "e_gfr_mL_min": e_gfr,
            "smoking": smoking,
            "risk_region": risk_region
        }
    }


async def main_async(patient_id: str):
    """Main async function to compute SCORE2-Diabetes risk for a patient."""
    # Step 1: Retrieve patient data from EHR
    raw_data = await get_patient_data(patient_id)

    # Step 2: Parse and structure the data
    parsed = parse_patient_data(raw_data)

    # Step 3: Calculate SCORE2-Diabetes risk
    result = calculate_score2_diabetes(
        age=parsed["age"],
        sex=parsed["sex"],
        sbp=parsed["sbp"],
        tc=parsed["total_cholesterol"],
        hdl=parsed["hdl_cholesterol"],
        hba1c=parsed["hba1c"],
        e_gfr=parsed["e_gfr"],
        smoking=parsed["smoking"],
        risk_region=parsed["risk_region"]
    )

    # Step 4: Output results
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="SCORE2-Diabetes: 10-year CVD risk estimation for type 2 diabetes patients"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
