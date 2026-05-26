#!/usr/bin/env python3
"""
Fat Free Mass (FFM) Calculator

Estimates fat free mass (lean body mass) using the Janmahasatian et al. (2005) formula
based on sex, weight, and BMI. Also computes body fat mass and body fat percentage.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient demographics and anthropometric data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient information and vital signs
    query = f"""
    SELECT pi.gender, vi.patient_age, vs.height, vs.weight
    FROM patient_information pi
    LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
    LEFT JOIN vital_signs vs ON pi.patient_id = vs.patient_id
    WHERE pi.patient_id = '{patient_id}'
      AND vs.height IS NOT NULL AND vs.weight IS NOT NULL
    ORDER BY vs.measure_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    await manager.cleanup()

    # Parse the result
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    # Handle different possible result formats
    # MCP SQL results typically come as: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(data, list):
        if len(data) > 0 and isinstance(data[0], dict) and "result" in data[0]:
            inner = data[0]["result"]
            rows = inner if isinstance(inner, list) else json.loads(inner)
        elif len(data) > 0 and isinstance(data[0], dict) and "gender" in data[0]:
            rows = data
        else:
            rows = data
    elif isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            rows = inner if isinstance(inner, list) else json.loads(inner)
        else:
            rows = [data]
    else:
        raise ValueError(f"Unexpected data format for patient_id: {patient_id}")

    if not rows or len(rows) == 0:
        raise ValueError(f"No height/weight data available for patient_id: {patient_id}")

    row = rows[0]
    return {
        "sex": row.get("gender", ""),
        "age": row.get("patient_age"),
        "height_cm": float(row.get("height", 0)),
        "weight_kg": float(row.get("weight", 0))
    }


def calculate_ffm(sex: str, weight_kg: float, height_cm: float) -> dict:
    """
    Calculate Fat Free Mass using the Janmahasatian formula.

    Parameters:
        sex: Biological sex ('Male' or 'Female')
        weight_kg: Body weight in kilograms
        height_cm: Height in centimeters

    Returns:
        Dictionary with BMI, FFM, body fat mass, and body fat percentage.
    """
    # Step 1: Calculate BMI
    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)

    # Step 2: Calculate FFM using Janmahasatian formula
    sex_normalized = sex.strip().lower()
    if sex_normalized == "male":
        ffm = (9270 * weight_kg) / (6680 + 216 * bmi)
    elif sex_normalized == "female":
        ffm = (9270 * weight_kg) / (8780 + 244 * bmi)
    else:
        raise ValueError(f"Unknown sex value: '{sex}'. Expected 'Male' or 'Female'.")

    # Step 3: Calculate body fat mass and percentage
    body_fat_mass = weight_kg - ffm
    body_fat_percentage = (body_fat_mass / weight_kg) * 100

    return {
        "bmi": round(bmi, 2),
        "ffm_kg": round(ffm, 2),
        "body_fat_mass_kg": round(body_fat_mass, 2),
        "body_fat_percentage": round(body_fat_percentage, 2),
        "sex": sex,
        "weight_kg": weight_kg,
        "height_cm": height_cm
    }


async def main():
    parser = argparse.ArgumentParser(description="Fat Free Mass (FFM) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Step 1: Get patient data from EHR
    patient_data = await get_patient_data(args.patient_id)

    print(f"Patient Data Retrieved:")
    print(f"  Sex: {patient_data['sex']}")
    print(f"  Age: {patient_data['age']}")
    print(f"  Height: {patient_data['height_cm']} cm")
    print(f"  Weight: {patient_data['weight_kg']} kg")
    print()

    # Step 2: Calculate FFM
    results = calculate_ffm(
        sex=patient_data["sex"],
        weight_kg=patient_data["weight_kg"],
        height_cm=patient_data["height_cm"]
    )

    # Step 3: Output results
    print(f"=" * 50)
    print(f"Fat Free Mass (FFM) Calculation Results")
    print(f"=" * 50)
    print(f"  BMI:                     {results['bmi']} kg/m²")
    print(f"  Fat Free Mass (FFM):     {results['ffm_kg']} kg")
    print(f"  Body Fat Mass:           {results['body_fat_mass_kg']} kg")
    print(f"  Body Fat Percentage:     {results['body_fat_percentage']}%")
    print(f"=" * 50)

    # Interpretation
    bf_pct = results["body_fat_percentage"]
    sex_lower = results["sex"].lower()
    if sex_lower == "male":
        if bf_pct < 10:
            classification = "Essential / Low body fat"
        elif bf_pct < 25:
            classification = "Normal body fat"
        elif bf_pct < 35:
            classification = "Overfat / Elevated body fat"
        else:
            classification = "Obese / High body fat"
    else:  # female
        if bf_pct < 18:
            classification = "Essential / Low body fat"
        elif bf_pct < 30:
            classification = "Normal body fat"
        elif bf_pct < 40:
            classification = "Overfat / Elevated body fat"
        else:
            classification = "Obese / High body fat"

    print(f"  Body Fat Classification: {classification}")
    print(f"=" * 50)

    # Return JSON output
    output = {"ffm_calculation": results, "body_fat_classification": classification}
    print()
    print(f"JSON Output:")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
