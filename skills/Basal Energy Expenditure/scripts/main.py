#!/usr/bin/env python3
"""
Basal Energy Expenditure (BEE) Calculator
Uses the Harris-Benedict equation with adjusted body weight for obese patients.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_numeric(value) -> float:
    """Extract numeric value from a string that may contain units (e.g., '175 cm', '120 kg')."""
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    match = re.search(r'[\d.]+', s)
    if match:
        return float(match.group())
    raise ValueError(f"Cannot parse numeric value from: {s}")


def parse_sql_result(raw_result) -> list:
    """Parse SQL query result from MCP executor into a list of row dicts."""
    data = raw_result
    if isinstance(data, str):
        data = json.loads(data)
    # If it's a list, it might be the rows directly, or a list with a 'result' key
    if isinstance(data, list):
        # Check if it's [{"sql_id": ..., "result": [...]}]
        if len(data) > 0 and isinstance(data[0], dict) and "result" in data[0]:
            rows = data[0]["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows
        else:
            # It's already a list of row dicts
            return data
    elif isinstance(data, dict):
        if "result" in data:
            rows = data["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows
        else:
            return [data]
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query patient demographics and vitals from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, vi.patient_age
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )

    demo_rows = parse_sql_result(demo_result)
    if not demo_rows:
        await manager.cleanup()
        raise ValueError(f"No demographic data found for patient {patient_id}")

    patient = demo_rows[0]
    gender = patient.get("gender", "").strip().lower()
    age = patient.get("patient_age")

    # Query vital signs for height and weight
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 5;
            """
        }
    )

    vitals_rows = parse_sql_result(vitals_result)
    if not vitals_rows:
        await manager.cleanup()
        raise ValueError(f"No height/weight data found for patient {patient_id}")

    # Use the most recent measurement
    latest = vitals_rows[0]
    height_cm = parse_numeric(latest["height"])
    weight_kg = parse_numeric(latest["weight"])

    await manager.cleanup()

    return {
        "gender": gender,
        "age": age,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
    }


def calculate_ibw(gender: str, height_cm: float) -> float:
    """Calculate Ideal Body Weight using Devine formula."""
    height_in = height_cm / 2.54
    if gender == "male":
        ibw = 50 + 2.3 * (height_in - 60)
    else:
        ibw = 45.5 + 2.3 * (height_in - 60)
    return max(ibw, 0)  # Ensure non-negative


def determine_weight(actual_weight: float, ibw: float) -> tuple:
    """
    Determine appropriate weight for BEE calculation.
    Returns (weight_to_use, weight_type).
    If actual weight >= 130% of IBW, use Adjusted Body Weight.
    """
    ratio = actual_weight / ibw if ibw > 0 else 1.0

    if ratio >= 1.3:
        # Use Adjusted Body Weight
        adj_bw = ibw + 0.4 * (actual_weight - ibw)
        return round(adj_bw, 1), "Adjusted"
    else:
        return round(actual_weight, 1), "Actual"


def calculate_bee(gender: str, weight_kg: float, height_cm: float, age: int) -> float:
    """Calculate BEE using Harris-Benedict equation."""
    if gender == "male":
        bee = 66.5 + (13.75 * weight_kg) + (5.003 * height_cm) - (6.775 * age)
    else:
        bee = 655.1 + (9.563 * weight_kg) + (1.850 * height_cm) - (4.676 * age)
    return round(bee, 1)


async def main():
    parser = argparse.ArgumentParser(description="Calculate Basal Energy Expenditure")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    # Get patient data
    data = await get_patient_data(args.patient_id)

    gender = data["gender"]
    age = data["age"]
    height_cm = data["height_cm"]
    actual_weight = data["weight_kg"]

    # Calculate IBW
    ibw = calculate_ibw(gender, height_cm)
    ibw_rounded = round(ibw, 1)

    # Determine weight to use
    weight_used, weight_type = determine_weight(actual_weight, ibw)

    # Calculate BEE
    bee = calculate_bee(gender, weight_used, height_cm, age)

    # Output results
    results = {
        "patient_id": args.patient_id,
        "gender": gender.capitalize(),
        "age": age,
        "height_cm": height_cm,
        "actual_weight_kg": actual_weight,
        "ibw_kg": ibw_rounded,
        "weight_used_kg": weight_used,
        "weight_type": weight_type,
        "bee_kcal_day": bee,
    }

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    asyncio.run(main())