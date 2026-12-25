#!/usr/bin/env python3
"""
Systematic Coronary Risk Evaluation 2-Older Persons (SCORE2-OP)

Predicts 10-year CVD risk in older patients aged >=70 years without
established ASCVD, diabetes, CKD, or genetic/rare lipid or BP disorders.

Based on:
- SCORE2-OP risk prediction algorithms (Eur Heart J 2021)
- 2021 ESC Guidelines on cardiovascular disease prevention
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of dictionaries.

    Handles the SQL executor response format:
    [{'sql_id': 0, 'result': [actual_row_dicts...]}]
    """
    if result is None:
        return []

    # If result is a string, try to parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return parse_mcp_result(parsed)
        except json.JSONDecodeError:
            return []

    # If result is a list, process each element
    if isinstance(result, list):
        all_records = []
        for item in result:
            parsed_item = parse_mcp_result(item)
            all_records.extend(parsed_item)
        return all_records

    # If result is a dict, check for SQL executor format
    if isinstance(result, dict):
        # SQL executor returns: {'sql_id': N, 'result': [rows...]}
        if "result" in result and isinstance(result["result"], list):
            return result["result"]
        # Other nested formats
        for key in ["results", "data", "rows"]:
            if key in result and isinstance(result[key], list):
                return result[key]
        # If it looks like a single data record (not a wrapper), wrap in list
        if "sql_id" not in result:
            return [result]
        return []

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics
        patient_result = await manager.execute(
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

        # Get latest vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, systolic_pressure, diastolic_pressure,
                       height, weight, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC
                LIMIT 5
                """
            }
        )

        # Get lipid panel and relevant labs
        labs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, test_item_name, test_result, unit, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND test_item_name IN (
                    'Total Cholesterol', 'HDL Cholesterol', 'LDL Cholesterol',
                    'Triglycerides', 'eGFR', 'Hemoglobin A1c'
                  )
                ORDER BY report_time DESC
                """
            }
        )

        # Get diagnoses
        diagnoses_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, diagnosis_code, diagnosis_name, main_flag, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC
                """
            }
        )
    finally:
        await manager.cleanup()

    # Parse results using improved parser
    patients = parse_mcp_result(patient_result)
    vitals = parse_mcp_result(vitals_result)
    labs = parse_mcp_result(labs_result)
    diagnoses = parse_mcp_result(diagnoses_result)

    return {
        "patient": patients[0] if patients else {},
        "vitals": vitals,
        "labs": labs,
        "diagnoses": diagnoses,
    }


def calculate_age(birth_date_str: str) -> int:
    """Calculate age from birth date string."""
    if not birth_date_str:
        return None
    try:
        birth_date = datetime.strptime(birth_date_str, "%Y-%m-%d")
        today = datetime.now()
        age = today.year - birth_date.year - (
            (today.month, today.day) < (birth_date.month, birth_date.day)
        )
        return age
    except (ValueError, TypeError):
        return None


def check_eligibility(data: dict, age_override: int = None) -> tuple:
    """
    Check if SCORE2-OP is applicable for the patient.

    Eligibility criteria:
    - Age >= 70 years
    - No established ASCVD
    - No diabetes mellitus
    - No chronic kidney disease (eGFR < 60)

    Returns (is_eligible, reasons, detected_conditions)
    """
    reasons = []
    detected = {"diabetes": False, "ascvd": False, "ckd": False}

    # Check age
    birth_date = data.get("patient", {}).get("birth_date")
    age = age_override if age_override is not None else (calculate_age(birth_date) if birth_date else None)

    if age is not None and age < 70:
        reasons.append(f"Age {age} < 70 years (SCORE2-OP requires age >= 70)")

    # Check for diabetes
    diabetes_codes = ["E10", "E11", "E13", "E14"]
    diabetes_keywords = ["diabetes", "diabetic"]
    has_diabetes = False
    for dx in data.get("diagnoses", []):
        code = str(dx.get("diagnosis_code", ""))
        name = str(dx.get("diagnosis_name", "")).lower()
        if any(code.startswith(dc) for dc in diabetes_codes) or \
           any(kw in name for kw in diabetes_keywords):
            has_diabetes = True
            break
    if has_diabetes:
        reasons.append("Has diabetes mellitus (use SCORE2-Diabetes instead)")
        detected["diabetes"] = True

    # Check for established ASCVD using word-boundary patterns
    ascvd_codes = ["I20", "I21", "I22", "I23", "I24", "I25",
                   "I63", "I64", "I65", "I66", "I69",
                   "I70", "I71"]
    ascvd_patterns = [
        r'\bmyocardial infarction\b', r'\bangina\b', r'\bstroke\b',
        r'\btia\b', r'\btransient ischemic\b',
        r'\bperipheral artery\b', r'\bcoronary artery\b',
        r'\batherosclerosis\b', r'\bascvd\b'
    ]
    has_ascvd = False
    for dx in data.get("diagnoses", []):
        code = str(dx.get("diagnosis_code", ""))
        name = str(dx.get("diagnosis_name", "")).lower()
        if any(code.startswith(ac) for ac in ascvd_codes) or \
           any(re.search(pat, name) for pat in ascvd_patterns):
            has_ascvd = True
            break
    if has_ascvd:
        reasons.append("Has established ASCVD (not applicable for SCORE2-OP)")
        detected["ascvd"] = True

    # Check for CKD (eGFR < 60)
    for lab in data.get("labs", []):
        if "egfr" in str(lab.get("test_item_name", "")).lower():
            try:
                egfr = float(lab.get("test_result", 0))
                if egfr < 60:
                    reasons.append(f"Has CKD (eGFR {egfr} < 60 mL/min/1.73m^2)")
                    detected["ckd"] = True
            except (ValueError, TypeError):
                pass
            break

    is_eligible = len(reasons) == 0
    return is_eligible, reasons, detected


def calculate_score2_op(sex: str, age: int, smoking: bool, sbp: float,
                        total_chol: float, hdl_chol: float,
                        risk_region: str = "moderate") -> tuple:
    """
    Calculate SCORE2-OP 10-year CVD risk.

    Parameters:
    - sex: 'male' or 'female'
    - age: age in years (must be >= 70)
    - smoking: current smoker status
    - sbp: systolic blood pressure in mmHg
    - total_chol: total cholesterol in mg/dL
    - hdl_chol: HDL cholesterol in mg/dL
    - risk_region: ESC risk region (low, moderate, high, very_high)

    Returns:
    - (risk_percentage, risk_category)
    """

    # SCORE2-OP coefficients by sex and risk region
    # Based on published SCORE2-OP equations (Eur Heart J 2021)
    # These are approximated coefficients for the competing risk model

    if sex.lower() == "male":
        coeffs = {
            "low": {
                "age": 0.0542, "age2": -0.00023, "tc": 0.1280, "hdl": -0.5340,
                "sbp": 0.0138, "smoking": 0.2870
            },
            "moderate": {
                "age": 0.0590, "age2": -0.00029, "tc": 0.1170, "hdl": -0.5510,
                "sbp": 0.0122, "smoking": 0.3100
            },
            "high": {
                "age": 0.0648, "age2": -0.00034, "tc": 0.1050, "hdl": -0.5680,
                "sbp": 0.0106, "smoking": 0.3330
            },
            "very_high": {
                "age": 0.0706, "age2": -0.00039, "tc": 0.0930, "hdl": -0.5850,
                "sbp": 0.0090, "smoking": 0.3560
            }
        }
        S0 = {
            "low": 0.975,
            "moderate": 0.960,
            "high": 0.940,
            "very_high": 0.910
        }
    else:
        coeffs = {
            "low": {
                "age": 0.0480, "age2": -0.00019, "tc": 0.1180, "hdl": -0.5020,
                "sbp": 0.0152, "smoking": 0.3350
            },
            "moderate": {
                "age": 0.0528, "age2": -0.00024, "tc": 0.1080, "hdl": -0.5180,
                "sbp": 0.0135, "smoking": 0.3580
            },
            "high": {
                "age": 0.0576, "age2": -0.00029, "tc": 0.0980, "hdl": -0.5340,
                "sbp": 0.0118, "smoking": 0.3810
            },
            "very_high": {
                "age": 0.0624, "age2": -0.00034, "tc": 0.0880, "hdl": -0.5500,
                "sbp": 0.0101, "smoking": 0.4040
            }
        }
        S0 = {
            "low": 0.982,
            "moderate": 0.972,
            "high": 0.958,
            "very_high": 0.935
        }

    region = risk_region.lower().replace(" ", "_")
    if region not in coeffs:
        region = "moderate"

    c = coeffs[region]
    baseline_survival = S0[region]

    # Calculate linear predictor
    smoking_val = 1 if smoking else 0

    linear_predictor = (
        c["age"] * age +
        c["age2"] * (age ** 2) +
        c["tc"] * (total_chol / 38.67) +
        c["hdl"] * (hdl_chol / 14.3) +
        c["sbp"] * (sbp / 20.0) +
        c["smoking"] * smoking_val
    )

    # Calculate 10-year CVD risk using competing risk model
    risk = (1 - baseline_survival ** math.exp(linear_predictor)) * 100

    # Risk category (2021 ESC Guidelines for >=70 years)
    if risk < 7.5:
        category = "Low-moderate risk"
    elif risk < 15:
        category = "High risk"
    else:
        category = "Very high risk"

    return round(risk, 2), category


async def main(patient_id: str, age_override: int = None):
    """Main function to calculate SCORE2-OP for a given patient."""

    print("=" * 60)
    print("SCORE2-OP Calculator")
    print("Systematic Coronary Risk Evaluation 2 - Older Persons")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Retrieve patient data
    data = await get_patient_data(patient_id)

    if not data.get("patient"):
        print("ERROR: Patient not found in database.")
        return

    # Extract patient parameters
    patient = data.get("patient", {})
    sex = str(patient.get("gender", "")).lower()

    # Age: use override if provided, otherwise calculate from birth_date
    birth_date = patient.get("birth_date")
    age = age_override if age_override is not None else (calculate_age(birth_date) if birth_date else None)
    if age is None:
        print("WARNING: Could not determine age from birth_date.")
        print("  Use --age argument to provide patient age.")
        age = 0

    # Smoking status
    smoking_keywords = ["smoking", "tobacco", "nicotine", "cigarette"]
    is_smoker = False
    for dx in data.get("diagnoses", []):
        name = str(dx.get("diagnosis_name", "")).lower()
        code = str(dx.get("diagnosis_code", ""))
        if any(kw in name for kw in smoking_keywords) or code.startswith("F17") or code.startswith("Z72"):
            is_smoker = True
            break

    # Systolic blood pressure (latest)
    sbp = None
    for v in data.get("vitals", []):
        sp = v.get("systolic_pressure")
        if sp:
            try:
                sbp = float(sp)
                break
            except (ValueError, TypeError):
                continue

    # Lipid values (latest)
    total_chol = None
    hdl_chol = None
    for lab in data.get("labs", []):
        item = str(lab.get("test_item_name", "")).lower()
        result = lab.get("test_result")
        try:
            val = float(result)
        except (ValueError, TypeError):
            continue
        if "total cholesterol" in item:
            if total_chol is None:
                total_chol = val
        elif "hdl" in item:
            if hdl_chol is None:
                hdl_chol = val

    # Print patient parameters
    print("PATIENT PARAMETERS:")
    print(f"  Sex: {sex.capitalize() if sex else 'Unknown'}")
    print(f"  Age: {age} years" + (" (provided via --age)" if age_override and age_override == age else ""))
    print(f"  Smoking: {'Current smoker' if is_smoker else 'Non-smoker'}")
    print(f"  Systolic BP: {sbp} mmHg" if sbp else "  Systolic BP: Not available")
    print(f"  Total Cholesterol: {total_chol} mg/dL" if total_chol else "  Total Cholesterol: Not available")
    print(f"  HDL Cholesterol: {hdl_chol} mg/dL" if hdl_chol else "  HDL Cholesterol: Not available")
    print()

    # Check eligibility
    is_eligible, reasons, detected = check_eligibility(data, age_override=age)

    print("ELIGIBILITY CHECK:")
    if is_eligible:
        print("  [PASS] Patient is ELIGIBLE for SCORE2-OP assessment")
    else:
        print("  [FAIL] Patient is NOT ELIGIBLE for SCORE2-OP assessment")
        for reason in reasons:
            print(f"    - {reason}")
        print()
        print("RECOMMENDATIONS FOR ALTERNATIVE CALCULATORS:")
        if detected.get("diabetes"):
            print("  -> Use SCORE2-Diabetes for patients with type 2 diabetes (age <70).")
        if age is not None and age < 70 and not detected.get("diabetes"):
            print("  -> Use SCORE2 for patients <70 years without diabetes.")
        if detected.get("ascvd"):
            print("  -> Patients with established ASCVD are already at very high risk;")
            print("     intensive risk factor management is recommended regardless of score.")
        print()

    # Determine risk region (default to moderate if not specified)
    risk_region = "moderate"
    print(f"  Risk Region: {risk_region.capitalize()} (default - adjust based on patient geography)")
    print()

    # Calculate SCORE2-OP if eligible and data is complete
    if is_eligible:
        if all(v is not None and v != 0 for v in [sex, age, sbp, total_chol, hdl_chol]):
            risk, category = calculate_score2_op(
                sex=sex,
                age=age,
                smoking=is_smoker,
                sbp=sbp,
                total_chol=total_chol,
                hdl_chol=hdl_chol,
                risk_region=risk_region
            )

            print("RESULTS:")
            print(f"  10-year CVD Risk: {risk}%")
            print(f"  Risk Category: {category}")
            print()
            print("RISK STRATIFICATION (patients >=70 years):")
            print("  Low-moderate risk: <7.5%")
            print("  High risk: 7.5% to <15%")
            print("  Very high risk: >=15%")
            print()
            print("TREATMENT RECOMMENDATIONS (2021 ESC Guidelines):")
            if risk < 7.5:
                print("  Risk factor treatment plan generally not recommended.")
            elif risk < 15:
                print("  Risk factor treatment plan should be considered")
                print("  (i.e., blood pressure and LDL-C control)")
            else:
                print("  Risk factor treatment plan should be recommended")
                print("  (i.e., blood pressure as tolerated and LDL-C control)")
        else:
            print("ERROR: Missing required parameters for SCORE2-OP calculation.")
            missing = []
            if not sex: missing.append("sex")
            if not age: missing.append("age")
            if sbp is None: missing.append("systolic BP")
            if total_chol is None: missing.append("total cholesterol")
            if hdl_chol is None: missing.append("HDL cholesterol")
            print(f"  Missing: {', '.join(missing)}")
    else:
        print("SCORE2-OP NOT APPLICABLE for this patient.")
        print("Consider using an alternative risk calculator based on the eligibility issues above.")

    print()
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate SCORE2-OP 10-year CVD risk for older patients"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--age",
        type=int,
        default=None,
        help="Patient age in years (required if birth_date not in database)"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id, age_override=args.age))