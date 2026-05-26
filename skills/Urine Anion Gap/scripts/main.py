#!/usr/bin/env python3
"""
Urine Anion Gap (UAG) Calculator

Calculates UAG = Urine Na + Urine K - Urine Cl
to differentiate renal vs. extrarenal causes of non-anion gap metabolic acidosis.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_urine_electrolytes(patient_id: str, manager: MCPManager) -> dict:
    """Query urine electrolyte values from the laboratory_result table."""
    query = (
        "SELECT test_item_name, test_result, unit, sample_name, report_time "
        "FROM laboratory_result "
        f"WHERE patient_id = '{patient_id}' "
        "AND sample_name ILIKE '%urine%' "
        "AND (LOWER(test_item_name) LIKE '%sodium%urine%' "
        "     OR LOWER(test_item_name) LIKE '%urine%sodium%' "
        "     OR LOWER(test_item_name) LIKE '%potassium%urine%' "
        "     OR LOWER(test_item_name) LIKE '%urine%potassium%' "
        "     OR LOWER(test_item_name) LIKE '%chloride%urine%' "
        "     OR LOWER(test_item_name) LIKE '%urine%chloride%') "
        "ORDER BY report_time DESC"
    )

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse the result - the response format is:
    # [{"sql_id": 0, "result": [{...}, {...}, ...]}]
    rows = None
    if isinstance(result, str):
        parsed = json.loads(result)
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                rows = first["result"]
            else:
                rows = parsed
        elif isinstance(parsed, dict) and "result" in parsed:
            rows = parsed["result"]
        else:
            rows = parsed if isinstance(parsed, list) else [parsed]
    elif isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            rows = result[0]["result"]
        else:
            rows = result
    elif isinstance(result, dict) and "result" in result:
        rows = result["result"]

    if rows is None:
        return {}

    urine_values = {}
    for row in rows:
        if isinstance(row, str):
            try:
                row = json.loads(row)
            except (json.JSONDecodeError, TypeError):
                continue
        if not isinstance(row, dict):
            continue
        item_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result")
        if test_result is None:
            continue
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if "sodium" in item_name:
            if "urine_sodium" not in urine_values:
                urine_values["urine_sodium"] = value
        elif "potassium" in item_name:
            if "urine_potassium" not in urine_values:
                urine_values["urine_potassium"] = value
        elif "chloride" in item_name:
            if "urine_chloride" not in urine_values:
                urine_values["urine_chloride"] = value

    return urine_values


def calculate_uag(urine_sodium: float, urine_potassium: float, urine_chloride: float) -> dict:
    """Calculate Urine Anion Gap and provide interpretation."""
    uag = urine_sodium + urine_potassium - urine_chloride

    if uag < 0:
        interpretation = (
            f"NEGATIVE UAG ({uag:.1f} mEq/L): Indicates appropriate renal acidification. "
            f"The kidneys are excreting NH4+ (as NH4Cl), suggesting an EXTRARENAL cause "
            f"of the non-anion gap metabolic acidosis (e.g., diarrhea, pancreatic fistula, "
            f"ureteral diversion)."
        )
    elif uag > 0:
        interpretation = (
            f"POSITIVE UAG ({uag:.1f} mEq/L): Indicates impaired renal acidification. "
            f"The kidneys are NOT excreting adequate NH4+, suggesting a RENAL cause "
            f"of the non-anion gap metabolic acidosis (e.g., distal RTA, proximal RTA, "
            f"Type 4 RTA/hypoaldosteronism)."
        )
    else:
        interpretation = (
            f"UAG = 0 ({uag:.1f} mEq/L): Indeterminate result. Consider urine osmolar gap "
            f"or urine pH for further clarification of the acid-base disorder."
        )

    return {
        "urine_sodium": urine_sodium,
        "urine_potassium": urine_potassium,
        "urine_chloride": urine_chloride,
        "urine_anion_gap": uag,
        "interpretation": interpretation
    }


async def main(patient_id: str):
    """Main entry point for Urine Anion Gap calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get urine electrolyte values from the database
        urine_values = await get_urine_electrolytes(patient_id, manager)

        missing = []
        if "urine_sodium" not in urine_values:
            missing.append("Urine Sodium")
        if "urine_potassium" not in urine_values:
            missing.append("Urine Potassium")
        if "urine_chloride" not in urine_values:
            missing.append("Urine Chloride")

        if missing:
            print(f"ERROR: Missing required urine electrolyte values: {', '.join(missing)}")
            print(f"Found values: {urine_values}")
            return

        u_na = urine_values["urine_sodium"]
        u_k = urine_values["urine_potassium"]
        u_cl = urine_values["urine_chloride"]

        # Step 2: Calculate Urine Anion Gap
        result = calculate_uag(u_na, u_k, u_cl)

        # Step 3: Output results
        print("=" * 60)
        print("URINE ANION GAP (UAG) CALCULATION")
        print("=" * 60)
        print(f"Patient ID:           {patient_id}")
        print(f"Urine Sodium (UNa):   {result['urine_sodium']:.1f} mEq/L")
        print(f"Urine Potassium (UK): {result['urine_potassium']:.1f} mEq/L")
        print(f"Urine Chloride (UCI): {result['urine_chloride']:.1f} mEq/L")
        print("-" * 60)
        print("UAG = UNa + UK - UCI")
        print(f"UAG = {result['urine_sodium']:.1f} + {result['urine_potassium']:.1f} - {result['urine_chloride']:.1f}")
        print(f"UAG = {result['urine_anion_gap']:.1f} mEq/L")
        print("-" * 60)
        print(f"INTERPRETATION: {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Urine Anion Gap Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
