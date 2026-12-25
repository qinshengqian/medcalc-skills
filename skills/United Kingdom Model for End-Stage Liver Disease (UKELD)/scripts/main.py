#!/usr/bin/env python3
"""
UKELD (United Kingdom Model for End-Stage Liver Disease) Calculator

Calculates the UKELD score for a patient based on laboratory values
retrieved from the EHR database. The UKELD score predicts mortality
in end-stage liver disease patients and determines eligibility for
the UK liver transplant waiting list.

Formula:
UKELD = (5.11 × ln(bilirubin_µmol/L)) + (9.76 × ln(INR))
        + (3.78 × ln(creatinine_µmol/L)) - (11.7 × ln(sodium_mmol/L))
        + 67.3

A score >= 49 indicates eligibility for UK transplant listing (>9% 1-year mortality).
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


# Conversion factors
BILIRUBIN_MGDL_TO_UMOL = 17.1
CREATININE_MGDL_TO_UMOL = 88.4

# UKELD coefficients
COEF_BILIRUBIN = 5.11
COEF_INR = 9.76
COEF_CREATININE = 3.78
COEF_SODIUM = -11.7
INTERCEPT = 67.3

# Transplant listing threshold
UKELD_THRESHOLD = 49


async def get_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve required lab values from the EHR database."""

    query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
      AND test_item_name IN ('Bilirubin, Total', 'INR', 'Creatinine', 'Sodium')
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse the SQL result
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    # Extract rows from nested result format: [{'sql_id': 0, 'result': [...]}]
    rows = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    rows.extend(inner)
            elif isinstance(item, dict) and "test_item_name" in item:
                rows.append(item)
            else:
                rows.append(item)
    elif isinstance(data, dict) and "result" in data:
        rows = data["result"] if isinstance(data["result"], list) else []

    # Extract lab values (most recent per test)
    labs = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = row.get("test_item_name", "")
        value = row.get("test_result", "")
        unit = row.get("unit", "")

        if name and name not in labs:  # First occurrence = most recent due to DESC sort
            try:
                labs[name] = {"value": float(value), "unit": unit}
            except (ValueError, TypeError):
                continue

    return labs


def calculate_ukeld(bilirubin_mgdl: float, inr: float,
                    creatinine_mgdl: float, sodium_meq_l: float) -> dict:
    """Calculate the UKELD score."""

    # Convert units
    bilirubin_umol = bilirubin_mgdl * BILIRUBIN_MGDL_TO_UMOL
    creatinine_umol = creatinine_mgdl * CREATININE_MGDL_TO_UMOL

    # Apply logarithmic formula
    ln_bilirubin = math.log(bilirubin_umol)
    ln_inr = math.log(inr)
    ln_creatinine = math.log(creatinine_umol)
    ln_sodium = math.log(sodium_meq_l)

    ukeld_score = (COEF_BILIRUBIN * ln_bilirubin
                   + COEF_INR * ln_inr
                   + COEF_CREATININE * ln_creatinine
                   + COEF_SODIUM * ln_sodium
                   + INTERCEPT)

    # Determine eligibility
    eligible = ukeld_score >= UKELD_THRESHOLD

    return {
        "ukeld_score": round(ukeld_score, 2),
        "inputs": {
            "bilirubin_mgdl": bilirubin_mgdl,
            "bilirubin_umol_l": round(bilirubin_umol, 2),
            "inr": inr,
            "creatinine_mgdl": creatinine_mgdl,
            "creatinine_umol_l": round(creatinine_umol, 2),
            "sodium_meq_l": sodium_meq_l
        },
        "threshold": UKELD_THRESHOLD,
        "meets_listing_threshold": eligible,
        "interpretation": (
            f"UKELD {ukeld_score:.2f} >= {UKELD_THRESHOLD}: "
            f"Meets threshold for UK liver transplant waiting list "
            f"(>9% 1-year mortality)"
            if eligible
            else f"UKELD {ukeld_score:.2f} < {UKELD_THRESHOLD}: "
            f"Does NOT meet threshold for UK liver transplant waiting list"
        )
    }


async def main_async(patient_id: str):
    """Main async entry point."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab values from database
        labs = await get_lab_values(patient_id, manager)

        # Map test names to values
        bilirubin = labs.get("Bilirubin, Total", {}).get("value")
        inr = labs.get("INR", {}).get("value")
        creatinine = labs.get("Creatinine", {}).get("value")
        sodium = labs.get("Sodium", {}).get("value")

        # Validate all required values are present
        missing = []
        if bilirubin is None:
            missing.append("Bilirubin, Total")
        if inr is None:
            missing.append("INR")
        if creatinine is None:
            missing.append("Creatinine")
        if sodium is None:
            missing.append("Sodium")

        if missing:
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            print(f"Available labs: {json.dumps(labs, indent=2)}")
            sys.exit(1)

        # Calculate UKELD
        result = calculate_ukeld(bilirubin, inr, creatinine, sodium)

        # Output results
        print("=" * 60)
        print("UKELD (United Kingdom Model for End-Stage Liver Disease)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Inputs:")
        print(f"  Bilirubin:      {result['inputs']['bilirubin_mgdl']} mg/dL "
              f"({result['inputs']['bilirubin_umol_l']} µmol/L)")
        print(f"  INR:            {result['inputs']['inr']}")
        print(f"  Creatinine:     {result['inputs']['creatinine_mgdl']} mg/dL "
              f"({result['inputs']['creatinine_umol_l']} µmol/L)")
        print(f"  Sodium:         {result['inputs']['sodium_meq_l']} mEq/L")
        print()
        print(f"UKELD Score: {result['ukeld_score']}")
        print(f"Listing Threshold: {result['threshold']}")
        print(f"Meets Listing Threshold: {result['meets_listing_threshold']}")
        print(f"Interpretation: {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate UKELD score for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))
