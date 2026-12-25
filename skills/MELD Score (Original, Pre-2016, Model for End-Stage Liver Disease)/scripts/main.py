#!/usr/bin/env python3
"""
MELD Score (Original, Pre-2016) Calculator

Calculates the Model for End-Stage Liver Disease (MELD) score using:
  MELD = 3.78 * ln(bilirubin) + 11.2 * ln(INR) + 9.57 * ln(creatinine) + 6.43

Lab values are retrieved from the EHR database for the specified patient_id.
Each parameter has a minimum value of 1.0. Creatinine is capped at 4.0 for dialysis patients.
Final score is rounded to the nearest integer, bounded between 6 and 40.
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


def build_query(test_item_pattern: str, patient_id: str) -> str:
    """Build SQL query for fetching the most recent lab value."""
    return (
        "SELECT test_result, report_time FROM laboratory_result "
        "WHERE patient_id = '" + patient_id + "' "
        "AND (" + test_item_pattern + ") "
        "AND is_valid = true "
        "ORDER BY report_time DESC LIMIT 1"
    )


async def fetch_lab_values(manager: MCPManager, patient_id: str) -> dict:
    """Fetch the most recent bilirubin, INR, and creatinine from the EHR."""

    bilirubin_query = build_query(
        "test_item_name ILIKE '%total bilirubin%' OR test_item_name ILIKE '%bilirubin%'",
        patient_id
    )

    inr_query = build_query(
        "test_item_name ILIKE '%INR%'",
        patient_id
    )

    creatinine_query = build_query(
        "test_item_name ILIKE '%creatinine%'",
        patient_id
    )

    results = {}
    for name, query in [("bilirubin", bilirubin_query), ("inr", inr_query), ("creatinine", creatinine_query)]:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )
        parsed = json.loads(result)
        # Result format: [{"sql_id": 0, "result": [{...}, ...]}]
        if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
            rows = parsed[0].get("result", [])
        elif isinstance(parsed, dict):
            rows = parsed.get("result", [])
        else:
            rows = []
        if rows and len(rows) > 0:
            row = rows[0]
            val = row.get("test_result", None)
            if val is not None:
                results[name] = float(val)
                results[name + "_time"] = row.get("report_time", "")
            else:
                results[name] = None
        else:
            results[name] = None

    return results


def calculate_meld(bilirubin: float, inr: float, creatinine: float, on_dialysis: bool = False) -> dict:
    """
    Calculate the original (pre-2016) MELD score.

    Parameters:
        bilirubin: Total serum bilirubin in mg/dL
        inr: International Normalized Ratio
        creatinine: Serum creatinine in mg/dL
        on_dialysis: Whether patient is on renal replacement therapy

    Returns:
        Dictionary with MELD score and calculation details
    """

    # Apply minimum value of 1.0 for each parameter
    bilirubin_adj = max(bilirubin, 1.0)
    inr_adj = max(inr, 1.0)
    creatinine_adj = max(creatinine, 1.0)

    # Cap creatinine at 4.0 for dialysis patients
    if on_dialysis:
        creatinine_adj = min(creatinine_adj, 4.0)
        creatinine_adj = max(creatinine_adj, 1.0)

    # Calculate MELD
    ln_bili = math.log(bilirubin_adj)
    ln_inr = math.log(inr_adj)
    ln_cr = math.log(creatinine_adj)

    meld_raw = 3.78 * ln_bili + 11.2 * ln_inr + 9.57 * ln_cr + 6.43

    # Round to nearest integer
    meld_rounded = round(meld_raw)

    # Bound between 6 and 40
    meld_final = max(6, min(40, meld_rounded))

    return {
        "bilirubin_raw": bilirubin,
        "bilirubin_adjusted": bilirubin_adj,
        "inr_raw": inr,
        "inr_adjusted": inr_adj,
        "creatinine_raw": creatinine,
        "creatinine_adjusted": creatinine_adj,
        "on_dialysis": on_dialysis,
        "ln_bilirubin": round(ln_bili, 4),
        "ln_inr": round(ln_inr, 4),
        "ln_creatinine": round(ln_cr, 4),
        "component_bilirubin": round(3.78 * ln_bili, 4),
        "component_inr": round(11.2 * ln_inr, 4),
        "component_creatinine": round(9.57 * ln_cr, 4),
        "constant": 6.43,
        "meld_raw": round(meld_raw, 2),
        "meld_rounded": meld_rounded,
        "meld_final": meld_final,
    }


def interpret_meld(score: int) -> str:
    """Provide clinical interpretation of the MELD score."""
    if score < 9:
        return "Low severity (~1.9% 3-month mortality)"
    elif score <= 19:
        return "Moderate severity (~6.0% 3-month mortality)"
    elif score <= 29:
        return "High severity (~19.6% 3-month mortality)"
    elif score <= 39:
        return "Very high severity (~52.6% 3-month mortality)"
    else:
        return "Extremely high severity (~71.3% 3-month mortality)"


async def main():
    parser = argparse.ArgumentParser(description="Calculate MELD Score (Original, Pre-2016)")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR")
    parser.add_argument("--on_dialysis", action="store_true", default=False,
                        help="Whether the patient is on dialysis (caps creatinine at 4.0)")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch lab values from EHR
        lab_values = await fetch_lab_values(manager, args.patient_id)

        # Validate all required values are present
        missing = [k for k in ["bilirubin", "inr", "creatinine"] if lab_values.get(k) is None]
        if missing:
            print(f"ERROR: Could not retrieve the following lab values: {', '.join(missing)}")
            print("Please ensure these tests have been ordered and resulted.")
            sys.exit(1)

        bilirubin = lab_values["bilirubin"]
        inr = lab_values["inr"]
        creatinine = lab_values["creatinine"]

        # Calculate MELD score
        result = calculate_meld(bilirubin, inr, creatinine, args.on_dialysis)

        # Output results
        print("=" * 60)
        print("MELD Score (Original, Pre-2016) Calculation")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("Lab Values Used:")
        print(f"  Total Bilirubin: {bilirubin} mg/dL (adjusted: {result['bilirubin_adjusted']})")
        print(f"  INR: {inr} (adjusted: {result['inr_adjusted']})")
        print(f"  Creatinine: {creatinine} mg/dL (adjusted: {result['creatinine_adjusted']})")
        if args.on_dialysis:
            print(f"  Dialysis: Yes (creatinine capped at 4.0)")
        print()
        print("Calculation Breakdown:")
        print(f"  3.78 x ln({result['bilirubin_adjusted']}) = 3.78 x {result['ln_bilirubin']} = {result['component_bilirubin']}")
        print(f"  11.2 x ln({result['inr_adjusted']}) = 11.2 x {result['ln_inr']} = {result['component_inr']}")
        print(f"  9.57 x ln({result['creatinine_adjusted']}) = 9.57 x {result['ln_creatinine']} = {result['component_creatinine']}")
        print(f"  + 6.43 (constant)")
        print()
        print(f"  MELD (raw) = {result['meld_raw']}")
        print(f"  MELD (rounded) = {result['meld_rounded']}")
        print(f"  MELD (final, bounded 6-40) = {result['meld_final']}")
        print()
        print(f"Interpretation: {interpret_meld(result['meld_final'])}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
