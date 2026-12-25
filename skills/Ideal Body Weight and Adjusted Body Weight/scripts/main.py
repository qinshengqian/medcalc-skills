#!/usr/bin/env python3
"""
Ideal Body Weight (IBW) and Adjusted Body Weight (AdjBW) Calculator

Calculates IBW using the Devine formula and AdjBW for patients whose
actual weight exceeds 130% of IBW. Essential for accurate renal function
estimation and chemotherapy dosing in obese patients.

Usage:
    python main.py --patient_id <PATIENT_ID>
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
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    # Extract the first number (integer or decimal) from the string
    match = re.search(r'[\d.]+', str(value))
    if match:
        return float(match.group())
    return 0.0


def parse_mcp_result(result) -> list:
    """Parse MCP execution result into a list of dicts.
    
    The MCP result format is a JSON string like:
    [{"sql_id": 0, "result": [{...row data...}]}]
    """
    # Parse string to JSON if needed
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # Handle the nested structure: list of {"sql_id": ..., "result": [...]}
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            result_val = first["result"]
            # Result can be a string message (e.g., "No results returned")
            if isinstance(result_val, str):
                return []
            if isinstance(result_val, list):
                return result_val
            return []
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient demographics, vitals, and lab data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics and vital signs
    sql_query = f"""
    SELECT
        pi.patient_id,
        pi.gender,
        vs.height,
        vs.weight,
        vs.measure_time
    FROM patient_information pi
    LEFT JOIN vital_signs vs ON pi.patient_id = vs.patient_id
    WHERE pi.patient_id = '{patient_id}'
      AND vs.is_valid = true
    ORDER BY vs.measure_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    data = parse_mcp_result(result)

    if not data or len(data) == 0:
        await manager.cleanup()
        raise ValueError(f"No patient data found for patient_id: {patient_id}")

    patient_row = data[0]

    # Query creatinine
    cr_query = f"""
    SELECT
        test_result,
        unit,
        report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name = 'Creatinine'
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 3
    """

    cr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": cr_query}
    )

    cr_data = parse_mcp_result(cr_result)

    await manager.cleanup()

    return {
        "patient_id": patient_row.get("patient_id"),
        "gender": patient_row.get("gender"),
        "height_cm": parse_numeric(patient_row.get("height", 0)),
        "actual_weight_kg": parse_numeric(patient_row.get("weight", 0)),
        "creatinine_results": cr_data if cr_data else []
    }


def calculate_ibw(gender: str, height_cm: float) -> float:
    """
    Calculate Ideal Body Weight using the Devine formula.

    Males:   IBW = 50 + 2.3 * (height_in - 60)
    Females: IBW = 45.5 + 2.3 * (height_in - 60)
    """
    height_in = height_cm / 2.54
    if gender and gender.lower() == "male":
        ibw = 50 + 2.3 * (height_in - 60)
    else:
        ibw = 45.5 + 2.3 * (height_in - 60)
    return round(ibw, 2)


def calculate_adjusted_bw(ibw_kg: float, actual_weight_kg: float) -> float:
    """
    Calculate Adjusted Body Weight.
    AdjBW = IBW + 0.4 * (Actual Weight - IBW)
    """
    adj_bw = ibw_kg + 0.4 * (actual_weight_kg - ibw_kg)
    return round(adj_bw, 2)


def main():
    parser = argparse.ArgumentParser(
        description="Calculate IBW and Adjusted Body Weight for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to look up"
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    patient_data = asyncio.run(get_patient_data(args.patient_id))

    gender = patient_data["gender"]
    height_cm = patient_data["height_cm"]
    actual_weight_kg = patient_data["actual_weight_kg"]

    if not gender or height_cm == 0 or actual_weight_kg == 0:
        print(f"ERROR: Missing required data. Gender={gender}, Height={height_cm}, Weight={actual_weight_kg}")
        sys.exit(1)

    height_in = round(height_cm / 2.54, 2)

    print("=" * 60)
    print(f"Patient ID: {patient_data['patient_id']}")
    print(f"Gender: {gender}")
    print(f"Height: {height_cm} cm ({height_in} inches)")
    print(f"Actual Weight: {actual_weight_kg} kg")
    print("=" * 60)

    # Step 1: Calculate IBW
    ibw_kg = calculate_ibw(gender, height_cm)
    print("\n--- Ideal Body Weight (Devine Formula) ---")
    print(f"IBW: {ibw_kg} kg")

    # Step 2: Check if actual weight > 130% of IBW
    threshold = 1.3 * ibw_kg
    is_over_130 = actual_weight_kg > threshold
    print("\n--- Weight Comparison ---")
    print(f"130% of IBW: {round(threshold, 2)} kg")
    print(f"Actual Weight ({actual_weight_kg} kg) > 130% IBW ({round(threshold, 2)} kg)? {is_over_130}")
    print(f"Percent of IBW: {round(actual_weight_kg / ibw_kg * 100, 1)}%")

    # Step 3: Calculate AdjBW if applicable
    if is_over_130:
        adj_bw_kg = calculate_adjusted_bw(ibw_kg, actual_weight_kg)
        print("\n--- Adjusted Body Weight ---")
        print("AdjBW = IBW + 0.4 x (Actual - IBW)")
        print(f"AdjBW = {ibw_kg} + 0.4 x ({actual_weight_kg} - {ibw_kg})")
        print(f"AdjBW = {ibw_kg} + 0.4 x {round(actual_weight_kg - ibw_kg, 2)}")
        print(f"AdjBW = {round(adj_bw_kg, 2)} kg")
        recommended = "Adjusted Body Weight"
        recommended_weight = adj_bw_kg
    else:
        adj_bw_kg = None
        print("\n--- Adjusted Body Weight ---")
        print("Not applicable (actual weight <= 130% of IBW)")
        recommended = "Actual Body Weight"
        recommended_weight = actual_weight_kg

    print("\n" + "=" * 60)
    print(f"RECOMMENDATION: Use {recommended} ({recommended_weight} kg)")
    print("=" * 60)

    # Display creatinine context if available
    if patient_data["creatinine_results"]:
        print("\n--- Creatinine Context ---")
        for cr in patient_data["creatinine_results"]:
            if isinstance(cr, dict):
                print(f"  {cr.get('report_time', 'N/A')}: {cr.get('test_result', 'N/A')} {cr.get('unit', 'N/A')}")
            else:
                print(f"  {cr}")

    # Summary output as JSON
    summary = {
        "patient_id": patient_data["patient_id"],
        "gender": gender,
        "height_cm": height_cm,
        "height_in": height_in,
        "actual_weight_kg": actual_weight_kg,
        "ibw_kg": ibw_kg,
        "percent_of_ibw": round(actual_weight_kg / ibw_kg * 100, 1),
        "is_over_130_percent_ibw": is_over_130,
        "threshold_130_percent_ibw": round(threshold, 2),
        "adjusted_bw_kg": adj_bw_kg,
        "recommended_weight_type": recommended,
        "recommended_weight_kg": recommended_weight
    }
    print("\n--- JSON Summary ---")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
