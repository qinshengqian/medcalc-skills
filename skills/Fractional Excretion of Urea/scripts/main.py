#!/usr/bin/env python3
"""
Fractional Excretion of Urea (FEUrea) Calculator

Calculates FEUrea to differentiate prerenal azotemia from intrinsic renal injury,
especially useful when diuretics or sodium bicarbonate infusions confound FENa.

Formula:
    FEUrea (%) = (Urine Urea Nitrogen × Serum Creatinine) / (Serum BUN × Urine Creatinine) × 100

Interpretation:
    FEUrea < 35%  → Prerenal azotemia (favorable response to volume)
    FEUrea 35-50% → Indeterminate
    FEUrea > 50%  → Intrinsic renal injury / ATN
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for FEUrea-related lab values."""

    # Query for serum BUN, serum creatinine, urine urea nitrogen, urine creatinine
    query = """
    SELECT test_item_name, test_result, unit, sample_name, report_time
    FROM laboratory_result
    WHERE patient_id = %s
      AND (
        test_item_name ILIKE '%%BUN%%'
        OR test_item_name ILIKE '%%Creatinine%%'
        OR test_item_name ILIKE '%%Urea Nitrogen%%'
        OR test_item_name ILIKE '%%Urea%%'
      )
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 50
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query.replace("%s", f"'{patient_id}'")}
    )

    # Handle result from MCPManager - could be string or structured object
    raw = result
    if isinstance(raw, dict) and "result" in raw:
        raw = raw["result"]
    if isinstance(raw, str):
        raw = raw.strip()
        # Remove leading "Output:\n" or similar prefixes if present
        import re
        json_match = re.search(r'\[.*\]', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(0)
        try:
            lab_data = json.loads(raw)
        except json.JSONDecodeError:
            lab_data = []
    else:
        lab_data = raw if isinstance(raw, list) else []

    # Parse results - extract relevant values
    # Collect ALL values to select the most clinically appropriate ones
    serum_bun_values = []  # list of (value, report_time)
    serum_creatinine_values = []  # list of (value, report_time)
    urine_urea_nitrogen_values = []  # list of (value, report_time)
    urine_creatinine_values = []  # list of (value, report_time)

    # Unwrap nested MCP result structure: [{'sql_id': 0, 'result': [...]}]
    actual_rows = []
    if isinstance(lab_data, list):
        for item in lab_data:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    actual_rows.extend(inner)
                elif isinstance(inner, dict):
                    actual_rows.append(inner)
            elif isinstance(item, dict):
                actual_rows.append(item)

    for row_data in actual_rows:
        if not isinstance(row_data, dict):
            continue
        item_name = row_data.get("test_item_name", "")
        sample = row_data.get("sample_name", "")
        report_time = row_data.get("report_time")
        try:
            value = float(row_data.get("test_result", 0))
        except (ValueError, TypeError):
            continue

        item_lower = item_name.lower().strip()
        sample_lower = (sample or "").lower().strip()

        # Determine if this is a urine or serum/plasma/blood sample
        is_urine = "urine" in item_lower or "urine" in sample_lower
        is_serum = not is_urine and (
            sample_lower in ["plasma", "serum", "blood"]
            or sample_lower == ""  # NULL sample_name assumed serum if not urine
        )

        # Serum BUN (matches 'BUN', 'Blood Urea Nitrogen', 'Urea Nitrogen' in serum samples)
        if is_serum and ("bun" in item_lower or "urea nitrogen" in item_lower or "blood urea" in item_lower):
            serum_bun_values.append((value, report_time))

        # Serum Creatinine (not urine)
        if "creatinine" in item_lower and is_serum:
            serum_creatinine_values.append((value, report_time))

        # Urine Urea Nitrogen
        if "urea" in item_lower and is_urine:
            urine_urea_nitrogen_values.append((value, report_time))

        # Urine Creatinine
        if "creatinine" in item_lower and is_urine:
            urine_creatinine_values.append((value, report_time))

    def pick_best(values_list):
        """Select the most clinically appropriate value.
        Prefer the most recent (by report_time). If timestamps are missing,
        for serum creatinine in AKI context, prefer the highest value
        (as creatinine is typically rising). For other values, take the first.
        """
        if not values_list:
            return None
        if len(values_list) == 1:
            return values_list[0][0]
        # Try to find values with valid timestamps
        with_time = [(v, t) for v, t in values_list if t is not None]
        if with_time:
            # Most recent by timestamp
            with_time.sort(key=lambda x: x[1], reverse=True)
            return with_time[0][0]
        # No timestamps available - for serum creatinine, pick highest
        # (in AKI with rising creatinine, highest = most current)
        # For other values, pick the first encountered
        return values_list[0][0]

    def pick_highest_creatinine(values_list):
        """For serum creatinine in AKI, select the highest value
        as it represents the most current level when creatinine is rising."""
        if not values_list:
            return None
        # Try to find values with valid timestamps first
        with_time = [(v, t) for v, t in values_list if t is not None]
        if with_time:
            with_time.sort(key=lambda x: x[1], reverse=True)
            return with_time[0][0]
        # No timestamps - pick highest value (most current in rising AKI)
        return max(v for v, t in values_list)

    serum_bun = pick_best(serum_bun_values)
    serum_creatinine = pick_highest_creatinine(serum_creatinine_values)
    urine_urea_nitrogen = pick_best(urine_urea_nitrogen_values)
    urine_creatinine = pick_best(urine_creatinine_values)

    # Collect all serum creatinine values for reference
    all_creatinine = [v for v, t in serum_creatinine_values]

    return {
        "serum_bun": serum_bun,
        "serum_creatinine": serum_creatinine,
        "urine_urea_nitrogen": urine_urea_nitrogen,
        "urine_creatinine": urine_creatinine,
        "all_serum_creatinine_values": all_creatinine
    }


def calculate_fe_urea(serum_bun: float, serum_creatinine: float,
                      urine_urea_nitrogen: float, urine_creatinine: float) -> dict:
    """Calculate Fractional Excretion of Urea."""

    if serum_bun is None or serum_creatinine is None or urine_urea_nitrogen is None or urine_creatinine is None:
        missing = []
        if serum_bun is None:
            missing.append("Serum BUN")
        if serum_creatinine is None:
            missing.append("Serum Creatinine")
        if urine_urea_nitrogen is None:
            missing.append("Urine Urea Nitrogen")
        if urine_creatinine is None:
            missing.append("Urine Creatinine")
        return {"error": f"Missing required values: {', '.join(missing)}"}

    if serum_bun == 0 or urine_creatinine == 0:
        return {"error": "Division by zero: Serum BUN and Urine Creatinine must be non-zero"}

    fe_urea = (urine_urea_nitrogen * serum_creatinine) / (serum_bun * urine_creatinine) * 100

    # Interpretation
    if fe_urea < 35:
        interpretation = "Prerenal azotemia — kidneys are appropriately reabsorbing urea; volume resuscitation may be beneficial"
        category = "Prerenal"
    elif fe_urea <= 50:
        interpretation = "Indeterminate — falls in the gray zone; clinical correlation required"
        category = "Indeterminate"
    else:
        interpretation = "Intrinsic renal injury (ATN) — tubular damage with impaired urea reabsorption; consider renal replacement therapy planning"
        category = "Intrinsic AKI / ATN"

    return {
        "fe_urea_percent": round(fe_urea, 1),
        "category": category,
        "interpretation": interpretation,
        "inputs": {
            "serum_bun_mg_dL": serum_bun,
            "serum_creatinine_mg_dL": serum_creatinine,
            "urine_urea_nitrogen_mg_dL": urine_urea_nitrogen,
            "urine_creatinine_mg_dL": urine_creatinine
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="Fractional Excretion of Urea (FEUrea) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab values from database
        lab_values = await get_lab_values(args.patient_id, manager)

        print(f"\n{'='*60}")
        print(f"Fractional Excretion of Urea (FEUrea) Calculator")
        print(f"Patient ID: {args.patient_id}")
        print(f"{'='*60}")

        print(f"\n--- Laboratory Values ---")
        for key, value in lab_values.items():
            if key == "all_serum_creatinine_values":
                continue  # handled separately below
            label = key.replace("_", " ").title()
            unit = "mg/dL"
            print(f"  {label}: {value} {unit}" if value is not None else f"  {label}: NOT FOUND")
        if lab_values.get("all_serum_creatinine_values"):
            all_cr = lab_values["all_serum_creatinine_values"]
            print(f"  All Serum Creatinine values: {all_cr} mg/dL")
            print(f"  >> Using highest value ({lab_values['serum_creatinine']} mg/dL) as current in rising AKI")

        # Calculate FEUrea
        result = calculate_fe_urea(
            serum_bun=lab_values["serum_bun"],
            serum_creatinine=lab_values["serum_creatinine"],
            urine_urea_nitrogen=lab_values["urine_urea_nitrogen"],
            urine_creatinine=lab_values["urine_creatinine"]
        )

        print(f"\n--- Calculation ---")
        if "error" in result:
            print(f"  Error: {result['error']}")
        else:
            print(f"  FEUrea = (U_Urea × S_Cr) / (S_BUN × U_Cr) × 100")
            print(f"  FEUrea = ({lab_values['urine_urea_nitrogen']} × {lab_values['serum_creatinine']}) / ({lab_values['serum_bun']} × {lab_values['urine_creatinine']}) × 100")
            numerator = lab_values['urine_urea_nitrogen'] * lab_values['serum_creatinine']
            denominator = lab_values['serum_bun'] * lab_values['urine_creatinine']
            print(f"  FEUrea = {numerator} / {denominator} × 100")
            print(f"  FEUrea = {round(numerator/denominator * 100, 1)}%")

            print(f"\n--- Result ---")
            print(f"  FEUrea: {result['fe_urea_percent']}%")
            print(f"  Category: {result['category']}")
            print(f"  Interpretation: {result['interpretation']}")

        print(f"\n{'='*60}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
