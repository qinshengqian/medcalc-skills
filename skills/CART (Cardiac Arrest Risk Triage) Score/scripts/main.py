#!/usr/bin/env python3
"""
CART (Cardiac Arrest Risk Triage) Score Calculator

Predicts risk of in-hospital cardiac arrest based on vital signs and age.
Developed by Churpek and Edelson.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch vital signs and age data from EHR for CART score calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient age from visit_inpatient (patient_age field)
        age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, patient_age, patient_name, gender,
                       current_dept_name, current_ward_name
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC LIMIT 1
                """
            }
        )

        # Get most recent vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, measure_time, breathe, heart_rate, pulse,
                       systolic_pressure, diastolic_pressure, temperature,
                       dept_name, ward_name
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND breathe IS NOT NULL AND heart_rate IS NOT NULL
                  AND diastolic_pressure IS NOT NULL
                ORDER BY measure_time DESC NULLS LAST
                LIMIT 1
                """
            }
        )

        # Parse results - SQL results are wrapped in [{"sql_id": 0, "result": [...]}]
        age_raw = json.loads(age_result) if isinstance(age_result, str) else age_result
        vitals_raw = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result

        # Extract the actual data from the nested structure
        age_data = None
        if age_raw and isinstance(age_raw, list) and len(age_raw) > 0:
            inner = age_raw[0].get("result", [])
            age_data = inner[0] if inner else None

        vitals_data = None
        if vitals_raw and isinstance(vitals_raw, list) and len(vitals_raw) > 0:
            inner = vitals_raw[0].get("result", [])
            vitals_data = inner[0] if inner else None

        return {
            "age_info": age_data,
            "vitals": vitals_data
        }
    finally:
        await manager.cleanup()


def calculate_cart_score(resp_rate: int, heart_rate: int, diastolic_bp: int, age: int) -> dict:
    """
    Calculate the CART (Cardiac Arrest Risk Triage) Score.

    Parameters:
        resp_rate: Respiratory rate in breaths/min
        heart_rate: Heart rate in beats/min
        diastolic_bp: Diastolic blood pressure in mmHg
        age: Patient age in years

    Returns:
        Dictionary with score components and total score
    """
    score = 0
    components = {}

    # Respiratory rate scoring
    if resp_rate < 21:
        rr_points = 0
    elif 21 <= resp_rate <= 23:
        rr_points = 8
    elif 24 <= resp_rate <= 25:
        rr_points = 12
    elif 26 <= resp_rate <= 29:
        rr_points = 15
    else:  # >29
        rr_points = 22
    components["respiratory_rate"] = {
        "value": resp_rate,
        "points": rr_points,
        "range": get_rr_range(resp_rate)
    }
    score += rr_points

    # Heart rate scoring
    if heart_rate < 110:
        hr_points = 0
    elif 110 <= heart_rate <= 139:
        hr_points = 4
    else:  # >139
        hr_points = 13
    components["heart_rate"] = {
        "value": heart_rate,
        "points": hr_points,
        "range": get_hr_range(heart_rate)
    }
    score += hr_points

    # Diastolic BP scoring
    if diastolic_bp > 49:
        dbp_points = 0
    elif 40 <= diastolic_bp <= 49:
        dbp_points = 4
    elif 35 <= diastolic_bp <= 39:
        dbp_points = 6
    else:  # <35
        dbp_points = 13
    components["diastolic_bp"] = {
        "value": diastolic_bp,
        "points": dbp_points,
        "range": get_dbp_range(diastolic_bp)
    }
    score += dbp_points

    # Age scoring
    if age is not None:
        if age < 55:
            age_points = 0
        elif 55 <= age <= 69:
            age_points = 4
        else:  # >69
            age_points = 9
        components["age"] = {
            "value": age,
            "points": age_points,
            "range": get_age_range(age)
        }
        score += age_points
    else:
        components["age"] = {
            "value": None,
            "points": 0,
            "range": "Unknown - age points not assigned"
        }

    return {
        "total_score": score,
        "components": components,
        "risk_category": get_risk_category(score)
    }


def get_rr_range(rr):
    if rr < 21:
        return "<21 (0 pts)"
    elif 21 <= rr <= 23:
        return "21-23 (+8 pts)"
    elif 24 <= rr <= 25:
        return "24-25 (+12 pts)"
    elif 26 <= rr <= 29:
        return "26-29 (+15 pts)"
    else:
        return ">29 (+22 pts)"


def get_hr_range(hr):
    if hr < 110:
        return "<110 (0 pts)"
    elif 110 <= hr <= 139:
        return "110-139 (+4 pts)"
    else:
        return ">139 (+13 pts)"


def get_dbp_range(dbp):
    if dbp > 49:
        return ">49 (0 pts)"
    elif 40 <= dbp <= 49:
        return "40-49 (+4 pts)"
    elif 35 <= dbp <= 39:
        return "35-39 (+6 pts)"
    else:
        return "<35 (+13 pts)"


def get_age_range(age):
    if age < 55:
        return "<55 (0 pts)"
    elif 55 <= age <= 69:
        return "55-69 (+4 pts)"
    else:
        return ">69 (+9 pts)"


def get_risk_category(score):
    """Categorize risk based on CART score."""
    if score < 9:
        return "Low risk"
    elif 9 <= score < 20:
        return "Moderate risk - consider enhanced monitoring"
    else:
        return "High risk - immediate escalation of care recommended"


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate CART (Cardiac Arrest Risk Triage) Score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for calculation"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    if not data["vitals"]:
        print(f"ERROR: No vital signs data found for patient {patient_id}")
        return

    vitals = data["vitals"]

    # Extract values
    try:
        resp_rate = int(vitals["breathe"])
        heart_rate = int(vitals["heart_rate"])
        diastolic_bp = int(vitals["diastolic_pressure"])
    except (ValueError, TypeError, KeyError) as e:
        print(f"ERROR: Could not parse vital signs values: {e}")
        return

    # Get age
    age = None
    if data["age_info"] and data["age_info"].get("patient_age"):
        try:
            age = int(data["age_info"]["patient_age"])
        except (ValueError, TypeError):
            age = None

    # Calculate CART score
    result = calculate_cart_score(resp_rate, heart_rate, diastolic_bp, age)

    # Print results
    print("=" * 60)
    print("CART (Cardiac Arrest Risk Triage) Score")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Component Breakdown:")
    print("-" * 40)
    for component, details in result["components"].items():
        label = component.replace("_", " ").title()
        print(f"  {label}: {details['value']} → Range: {details['range']} → +{details['points']} pts")
    print("-" * 40)
    print(f"\nTotal CART Score: {result['total_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print("=" * 60)
    print()
    print("Clinical Notes:")
    print("- Patients with high CART Scores may benefit from escalation of care.")
    print("- Use clinical judgment in addition to risk stratification scores")
    print("  to make decisions related to disposition.")


if __name__ == "__main__":
    asyncio.run(main())