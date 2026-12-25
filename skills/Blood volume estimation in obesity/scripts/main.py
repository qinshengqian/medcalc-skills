#!/usr/bin/env python3
"""
Blood Volume Estimation in Obesity

Estimates total blood volume using Nadler's formula, which is more accurate
than simple weight-based estimates in obese patients.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_numeric(value):
    """Extract numeric value from a string that may include units (e.g., '180 cm', '118 kg')."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    # Remove common unit suffixes and whitespace
    import re
    match = re.search(r'[-+]?[0-9]*\.?[0-9]+', s)
    if match:
        return float(match.group())
    return None


def parse_mcp_result(raw_result) -> list:
    """Parse MCP SQL query result, handling the nested format:
    [{"sql_id": 0, "result": [actual_data_rows]}]
    Returns the list of actual data rows.
    """
    data = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(data, str):
        data = json.loads(data)

    # If data is a list of {"sql_id": ..., "result": [...]} wrappers
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            # Unwrap: combine result lists from all sql_id entries
            rows = []
            for entry in data:
                if isinstance(entry, dict) and "result" in entry:
                    inner = entry["result"]
                    if isinstance(inner, list):
                        rows.extend(inner)
            return rows
        else:
            # Data is already the row list
            return data
    elif isinstance(data, dict) and "result" in data:
        inner = data["result"]
        return inner if isinstance(inner, list) else [inner]
    return []


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve sex, height, and weight from the EHR database."""

    # Query vital_signs for height and weight
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        },
    )
    vs_rows = parse_mcp_result(vs_result)

    height_cm = None
    weight_kg = None
    if vs_rows and len(vs_rows) > 0:
        row = vs_rows[0]
        if isinstance(row, dict):
            h = row.get("height", None)
            w = row.get("weight", None)
            height_cm = parse_numeric(h)
            weight_kg = parse_numeric(w)
        elif isinstance(row, (list, tuple)):
            height_cm = parse_numeric(row[0])
            weight_kg = parse_numeric(row[1])

    # Fallback: check anesthesia_record
    if height_cm is None or weight_kg is None:
        ar_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT height, weight
                FROM anethesia_record
                WHERE patient_id = '{patient_id}'
                LIMIT 1
                """
            },
        )
        ar_rows = parse_mcp_result(ar_result)
        if ar_rows and len(ar_rows) > 0:
            row = ar_rows[0]
            if isinstance(row, dict):
                if height_cm is None:
                    h = row.get("height", None)
                    height_cm = parse_numeric(h)
                if weight_kg is None:
                    w = row.get("weight", None)
                    weight_kg = parse_numeric(w)
            elif isinstance(row, (list, tuple)):
                if height_cm is None:
                    height_cm = parse_numeric(row[0])
                if weight_kg is None:
                    weight_kg = parse_numeric(row[1])

    # Query patient_information for gender
    pi_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        },
    )
    pi_rows = parse_mcp_result(pi_result)

    sex = None
    if pi_rows and len(pi_rows) > 0:
        row = pi_rows[0]
        if isinstance(row, dict):
            sex = row.get("gender", None)
        elif isinstance(row, (list, tuple)):
            sex = row[0]

    return {
        "sex": sex,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
    }


def calculate_blood_volume(sex: str, height_cm: float, weight_kg: float) -> dict:
    """
    Calculate blood volume using Nadler's formula.

    Nadler's formula (height in meters, weight in kg, result in liters):
      Males:   TBV = 0.3669 * H^3 + 0.03219 * W + 0.6041
      Females: TBV = 0.3561 * H^3 + 0.03308 * W + 0.1833

    Standard weight-based estimate:
      Males:   70 mL/kg
      Females: 65 mL/kg
    """
    height_m = height_cm / 100.0

    # BMI
    bmi = weight_kg / (height_m ** 2)

    # Nadler's formula
    is_male = sex is not None and sex.lower() in ("male", "m", "1")
    if is_male:
        tbv_nadler = (0.3669 * (height_m ** 3)) + (0.03219 * weight_kg) + 0.6041
        standard_ml_per_kg = 70
    else:
        tbv_nadler = (0.3561 * (height_m ** 3)) + (0.03308 * weight_kg) + 0.1833
        standard_ml_per_kg = 65

    # Standard weight-based estimate
    tbv_standard = (standard_ml_per_kg * weight_kg) / 1000.0

    # Overestimation by standard method
    overestimation = tbv_standard - tbv_nadler

    return {
        "sex": sex,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "bmi": round(bmi, 1),
        "obesity": bmi >= 30,
        "total_blood_volume_L": round(tbv_nadler, 2),
        "total_blood_volume_mL": round(tbv_nadler * 1000, 0),
        "standard_estimate_L": round(tbv_standard, 2),
        "standard_estimate_mL": round(tbv_standard * 1000, 0),
        "standard_ml_per_kg": standard_ml_per_kg,
        "overestimation_L": round(overestimation, 2),
        "overestimation_mL": round(overestimation * 1000, 0),
        "formula": "Nadler",
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Blood Volume Estimation in Obesity using Nadler's Formula"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID from the EHR database"
    )
    args = parser.parse_args()

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Retrieve patient data
        patient_data = await get_patient_data(manager, args.patient_id)

        if patient_data["height_cm"] is None or patient_data["weight_kg"] is None:
            print(f"ERROR: Could not retrieve height and/or weight for patient {args.patient_id}")
            sys.exit(1)
        if patient_data["sex"] is None:
            print(f"ERROR: Could not retrieve sex/gender for patient {args.patient_id}")
            sys.exit(1)

        # Calculate blood volume
        result = calculate_blood_volume(
            sex=patient_data["sex"],
            height_cm=patient_data["height_cm"],
            weight_kg=patient_data["weight_kg"],
        )

        # Output results
        print("=" * 60)
        print("BLOOD VOLUME ESTIMATION IN OBESITY")
        print("=" * 60)
        print(f"Patient ID:      {args.patient_id}")
        print(f"Sex:             {result['sex']}")
        print(f"Height:          {result['height_cm']} cm")
        print(f"Weight:          {result['weight_kg']} kg")
        print(f"BMI:             {result['bmi']} kg/m²")
        print(f"Obese (BMI≥30):  {'Yes' if result['obesity'] else 'No'}")
        print("-" * 60)
        print(f"Nadler TBV:      {result['total_blood_volume_L']} L ({result['total_blood_volume_mL']:.0f} mL)")
        print(f"Standard ({result['standard_ml_per_kg']} mL/kg): {result['standard_estimate_L']} L ({result['standard_estimate_mL']:.0f} mL)")
        print(f"Overestimation:  {result['overestimation_L']} L ({result['overestimation_mL']:.0f} mL)")
        print("=" * 60)

        if result['obesity']:
            print("\n⚠️  OBESITY NOTE:")
            print(f"    Standard weight-based estimate overestimates blood volume by {result['overestimation_L']} L")
            print("    in this obese patient. Nadler's formula is preferred for accuracy.")
            print("    Using the standard method would lead to inappropriately high")
            print("    transfusion thresholds and fluid targets.")

        print(f"\nJSON Output: {json.dumps(result, indent=2)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())