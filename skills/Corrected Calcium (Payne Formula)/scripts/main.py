#!/usr/bin/env python3
"""
Corrected Calcium (Payne Formula) Calculator

Corrects total serum calcium for hypoalbuminemia using the Payne formula:
Corrected Calcium = Total Calcium + 0.8 * (4.0 - Albumin)

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_sql_result(raw_result):
    """
    Parse MCP SQL result into a list of row dicts.
    
    Expected format: [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    """
    if raw_result is None:
        return []

    result = raw_result

    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    # Handle list format: [{"sql_id": 0, "result": [...]}]
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            # Extract the inner result list
            inner_result = first["result"]
            if isinstance(inner_result, list):
                return inner_result
            if isinstance(inner_result, str):
                try:
                    return json.loads(inner_result)
                except json.JSONDecodeError:
                    return []
        # If it's already a list of row dicts
        if isinstance(first, dict) and "test_item_name" in first:
            return result

    # Handle dict with 'result' key
    if isinstance(result, dict):
        if 'result' in result:
            inner = result['result']
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []

    return []


async def get_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Query the database for calcium and albumin values."""

    # Query for calcium
    calcium_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '%calcium%total%'
    ORDER BY report_time DESC
    LIMIT 1
    """
    calcium_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": calcium_query}
    )

    # Query for albumin
    albumin_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '%albumin%'
    ORDER BY report_time DESC
    LIMIT 1
    """
    albumin_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": albumin_query}
    )

    calcium_rows = parse_mcp_sql_result(calcium_result)
    albumin_rows = parse_mcp_sql_result(albumin_result)

    calcium_data = calcium_rows[0] if calcium_rows else None
    albumin_data = albumin_rows[0] if albumin_rows else None

    return {
        "calcium": calcium_data,
        "albumin": albumin_data
    }


def calculate_corrected_calcium(total_calcium: float, albumin: float) -> dict:
    """
    Calculate corrected calcium using the Payne formula.

    Corrected Calcium = Total Calcium + 0.8 * (4.0 - Albumin)

    Normal albumin reference: 4.0 g/dL
    Correction factor: 0.8 mg/dL per 1 g/dL albumin decrease
    Normal calcium range: 8.6 - 10.2 mg/dL
    """
    normal_albumin = 4.0
    correction_factor = 0.8

    albumin_deficit = normal_albumin - albumin
    correction = correction_factor * albumin_deficit
    corrected_calcium = total_calcium + correction

    # Interpretation
    if corrected_calcium < 8.6:
        interpretation = "Genuine hypocalcemia - corrected calcium is below normal range"
        clinical_significance = "High"
    elif corrected_calcium > 10.2:
        interpretation = "Corrected hypercalcemia"
        clinical_significance = "High"
    else:
        interpretation = "Apparent hypocalcemia only - corrected calcium is within normal range"
        clinical_significance = "Low"

    return {
        "total_calcium": total_calcium,
        "albumin": albumin,
        "normal_albumin_reference": normal_albumin,
        "correction_factor": correction_factor,
        "albumin_deficit": round(albumin_deficit, 2),
        "correction_amount": round(correction, 2),
        "corrected_calcium": round(corrected_calcium, 2),
        "normal_calcium_range": "8.6 - 10.2 mg/dL",
        "interpretation": interpretation,
        "clinical_significance": clinical_significance
    }


async def main():
    parser = argparse.ArgumentParser(description="Corrected Calcium (Payne Formula) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab values from database
        lab_values = await get_lab_values(patient_id, manager)

        # Extract values
        calcium_data = lab_values.get("calcium")
        albumin_data = lab_values.get("albumin")

        if not calcium_data:
            print(f"ERROR: No calcium data found for patient {patient_id}")
            sys.exit(1)

        if not albumin_data:
            print(f"ERROR: No albumin data found for patient {patient_id}")
            sys.exit(1)

        total_calcium = float(calcium_data.get("test_result", 0))
        albumin = float(albumin_data.get("test_result", 0))
        calcium_normal_low = calcium_data.get("normal_low", "N/A")
        calcium_normal_high = calcium_data.get("normal_high", "N/A")
        albumin_normal_low = albumin_data.get("normal_low", "N/A")
        albumin_normal_high = albumin_data.get("normal_high", "N/A")

        # Calculate corrected calcium
        result = calculate_corrected_calcium(total_calcium, albumin)

        # Output results
        print("=" * 60)
        print("CORRECTED CALCIUM (PAYNE FORMULA)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"\nInput Values:")
        print(f"  Total Calcium:   {total_calcium} mg/dL (Normal: {calcium_normal_low} - {calcium_normal_high} mg/dL)")
        print(f"  Albumin:         {albumin} g/dL (Normal: {albumin_normal_low} - {albumin_normal_high} g/dL)")
        print(f"\nCalculation:")
        print(f"  Formula: Corrected Ca = Total Ca + 0.8 x (4.0 - Albumin)")
        print(f"  Albumin deficit: {result['albumin_deficit']} g/dL")
        print(f"  Correction:      +{result['correction_amount']} mg/dL")
        print(f"\nResult:")
        print(f"  Corrected Calcium: {result['corrected_calcium']} mg/dL")
        print(f"  Normal Range:      {result['normal_calcium_range']}")
        print(f"\nInterpretation:")
        print(f"  {result['interpretation']}")
        print(f"  Clinical Significance: {result['clinical_significance']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
