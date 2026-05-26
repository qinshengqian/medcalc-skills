#!/usr/bin/env python3
"""
BUN Creatinine Ratio Calculator

Calculates the BUN/Creatinine ratio from the most recent simultaneous
lab values to help differentiate prerenal azotemia from intrinsic renal injury.
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_lab_results(patient_id: str):
    """Query the database for the most recent BUN and Creatinine values."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for the most recent BUN result
    bun_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%urea nitrogen%')
      AND test_item_name NOT ILIKE '%urine%'
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 1;
    """

    bun_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": bun_query}
    )

    # Query for the most recent Serum Creatinine result
    cr_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%Cr%')
      AND test_item_name NOT ILIKE '%urine%'
      AND test_item_name NOT ILIKE '%kinase%'
      AND test_item_name NOT LIKE '%CK%'
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 1;
    """

    cr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": cr_query}
    )

    await manager.cleanup()

    return bun_result, cr_result


def parse_lab_result(raw_result):
    """Parse the raw SQL result JSON and extract value, unit, and report_time.
    
    Expected format from MCPManager:
    '[{"sql_id": 0, "result": [{"test_item_name": "...", "test_result": "...", ...}]}]'
    """
    try:
        data = raw_result
        
        # If it's a string, try to parse as JSON
        if isinstance(data, str):
            data = json.loads(data)
        
        # Format: [{"sql_id": 0, "result": [<rows>]}]
        if isinstance(data, list) and len(data) > 0:
            first_item = data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
                if isinstance(rows, list) and len(rows) > 0:
                    row = rows[0]
                    if isinstance(row, dict) and "test_result" in row:
                        return {
                            "value": float(row["test_result"]),
                            "unit": row.get("unit", ""),
                            "name": row.get("test_item_name", ""),
                            "report_time": row.get("report_time", "")
                        }
    except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
        print(f"DEBUG: Parse error: {e}")
        print(f"DEBUG: Raw result type: {type(raw_result)}")
        print(f"DEBUG: Raw result repr: {repr(raw_result)[:500]}")
    return None


def interpret_ratio(ratio: float) -> str:
    """Provide clinical interpretation of the BUN/Creatinine ratio."""
    if ratio > 20:
        return (
            "Ratio > 20:1 — Consistent with prerenal azotemia (renal hypoperfusion). "
            "Enhanced urea reabsorption due to slow tubular flow suggests volume-responsive AKI. "
            "Consider aggressive volume resuscitation and treating the underlying cause of hypoperfusion."
        )
    elif ratio >= 10:
        return (
            "Ratio 10-20:1 — Suggests intrinsic renal injury (e.g., Acute Tubular Necrosis). "
            "Tubular dysfunction impairs urea reabsorption. "
            "Ratios in the upper portion of this range (15-20) may indicate a mixed prerenal + intrinsic component. "
            "Focus on managing the underlying cause of intrinsic injury and consider renal replacement therapy if indicated."
        )
    else:
        return (
            "Ratio < 10:1 — Suggests postrenal obstruction, low protein intake, liver disease, "
            "or rhabdomyolysis (where massive creatinine release from muscle depresses the ratio). "
            "Evaluate for urinary obstruction and consider the clinical context."
        )


async def main(patient_id: str):
    """Main function to calculate BUN/Creatinine ratio."""
    print(f"=" * 60)
    print(f"BUN/Creatinine Ratio Calculator")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Fetch lab results
    bun_raw, cr_raw = await get_lab_results(patient_id)

    bun_data = parse_lab_result(bun_raw)
    cr_data = parse_lab_result(cr_raw)

    if not bun_data:
        print("ERROR: Could not retrieve BUN value from the database.")
        return

    if not cr_data:
        print("ERROR: Could not retrieve Creatinine value from the database.")
        return

    bun_value = bun_data["value"]
    cr_value = cr_data["value"]
    bun_time = bun_data["report_time"]
    cr_time = cr_data["report_time"]
    bun_name = bun_data["name"]
    cr_name = cr_data["name"]

    # Display input values
    print(f"\nInput Values:")
    print(f"  {bun_name}: {bun_value} {bun_data['unit']} (reported: {bun_time})")
    print(f"  {cr_name}: {cr_value} {cr_data['unit']} (reported: {cr_time})")

    # Calculate ratio
    if cr_value == 0:
        print("\nERROR: Creatinine is 0 — cannot calculate ratio.")
        return

    ratio = bun_value / cr_value

    # Display result
    print(f"\n{'=' * 60}")
    print(f"RESULT")
    print(f"{'=' * 60}")
    print(f"  BUN/Creatinine Ratio: {ratio:.1f}")
    print(f"\nInterpretation:")
    print(f"  {interpret_ratio(ratio)}")

    return ratio


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate BUN/Creatinine Ratio")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
