#!/usr/bin/env python3
"""
Prognosis in Alcoholic Hepatitis Calculator

Estimates 90-day mortality prognosis in alcoholic hepatitis using the
MELD (Model for End-Stage Liver Disease) score.

Formula: MELD = 3.78 * ln(bilirubin) + 11.2 * ln(INR) + 9.57 * ln(creatinine) + 6.43

References:
  Dunn W, Jamil LH, et al. MELD accurately predicts mortality in patients
  with alcoholic hepatitis. Hepatology. 2005;41(2):353-8.
  Sheth M, et al. Utility of the MELD score in assessing prognosis of
  patients with alcoholic hepatitis. BMC Gastroenterology. 2002;2:2.
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


async def fetch_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Fetch the most recent creatinine, total bilirubin, and INR for a patient."""

    query = f"""
    SELECT test_item_name, test_result, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE 'Creatinine' OR test_item_name ILIKE '%Bilirubin%Total%' OR test_item_name ILIKE 'INR')
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query},
    )

    # Parse the SQL result
    rows = []
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # Handle the nested structure from run_read_only_sql
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and "result" in parsed[0]:
            rows = parsed[0]["result"]
        else:
            rows = parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        rows = parsed["result"]

    # Extract the most recent value for each lab
    labs = {}
    for row in rows:
        item_name = row.get("test_item_name", "")
        test_result = row.get("test_result", "")
        if item_name and item_name not in labs and test_result:
            try:
                labs[item_name] = float(test_result)
            except (ValueError, TypeError):
                pass

    return labs


def calculate_meld(creatinine_mg_dL: float, bilirubin_mg_dL: float, inr: float) -> dict:
    """
    Calculate the MELD score (Original, Pre-2016) for prognosis in alcoholic hepatitis.

    Parameters
    ----------
    creatinine_mg_dL : float
        Serum creatinine in mg/dL. Capped at 4.0 if > 4.0 or if on dialysis.
    bilirubin_mg_dL : float
        Total serum bilirubin in mg/dL. Minimum value of 1.0 for calculation.
    inr : float
        International Normalized Ratio. Minimum value of 1.0 for calculation.

    Returns
    -------
    dict with meld_score and mortality_estimate
    """
    # Apply caps and minimums per MELD formula rules
    # Creatinine: cap at 4.0 mg/dL
    cr = min(creatinine_mg_dL, 4.0)
    cr = max(cr, 1.0)  # minimum 1.0 for calculation

    # Bilirubin: minimum 1.0 for calculation
    bili = max(bilirubin_mg_dL, 1.0)

    # INR: minimum 1.0 for calculation
    inr_val = max(inr, 1.0)

    # MELD formula (Original, Pre-2016)
    meld_score = (
        3.78 * math.log(bili)
        + 11.2 * math.log(inr_val)
        + 9.57 * math.log(cr)
        + 6.43
    )

    meld_score = round(meld_score, 1)

    # Determine 90-day mortality estimate based on MELD score
    if meld_score >= 30:
        mortality_estimate = ">50%"
        severity = "Severe"
        clinical_note = (
            "Very high short-term mortality. Urgent transplant evaluation should "
            "be considered. Corticosteroid trial warranted if no contraindications."
        )
    elif meld_score >= 21:
        mortality_estimate = "20-40%"
        severity = "Moderate-Severe"
        clinical_note = (
            "Significant mortality risk. Corticosteroid trial may be warranted. "
            "Close monitoring and serial MELD assessment recommended."
        )
    elif meld_score >= 11:
        mortality_estimate = "10-20%"
        severity = "Moderate"
        clinical_note = (
            "Moderate disease severity. Monitor closely; reassess MELD score "
            "with any clinical change."
        )
    else:
        mortality_estimate = "<10%"
        severity = "Mild"
        clinical_note = (
            "Lower short-term mortality risk. Corticosteroids generally not "
            "indicated. Supportive care and alcohol cessation counseling."
        )

    return {
        "meld_score": meld_score,
        "ninety_day_mortality_estimate": mortality_estimate,
        "severity_category": severity,
        "clinical_note": clinical_note,
        "inputs": {
            "creatinine_mg_dL": creatinine_mg_dL,
            "creatinine_used_for_calc": cr,
            "total_bilirubin_mg_dL": bilirubin_mg_dL,
            "bilirubin_used_for_calc": bili,
            "inr": inr,
            "inr_used_for_calc": inr_val,
        },
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Prognosis in Alcoholic Hepatitis - MELD Score Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID to look up lab values"
    )
    parser.add_argument(
        "--creatinine", type=float, default=None,
        help="Override: Serum creatinine in mg/dL"
    )
    parser.add_argument(
        "--bilirubin", type=float, default=None,
        help="Override: Total bilirubin in mg/dL"
    )
    parser.add_argument(
        "--inr", type=float, default=None,
        help="Override: INR value"
    )
    args = parser.parse_args()

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch lab values from database unless overridden
        cr = args.creatinine
        bili = args.bilirubin
        inr = args.inr

        if cr is None or bili is None or inr is None:
            labs = await fetch_lab_values(args.patient_id, manager)

            def get_lab(labs_dict, key_variants):
                """Look up a lab value using case-insensitive key matching."""
                for variant in key_variants:
                    for k, v in labs_dict.items():
                        if k.lower() == variant.lower():
                            return v
                return None

            if cr is None:
                cr = get_lab(labs, ["Creatinine"])
                if cr is None:
                    print(
                        "ERROR: Creatinine value not found in database. "
                        "Please provide --creatinine argument.",
                        file=sys.stderr,
                    )
                    sys.exit(1)

            if bili is None:
                bili = get_lab(labs, ["Total Bilirubin", "Total bilirubin", "Bilirubin, Total"])
                if bili is None:
                    print(
                        "ERROR: Total Bilirubin value not found in database. "
                        "Please provide --bilirubin argument.",
                        file=sys.stderr,
                    )
                    sys.exit(1)

            if inr is None:
                inr = get_lab(labs, ["INR"])
                if inr is None:
                    print(
                        "ERROR: INR value not found in database. "
                        "Please provide --inr argument.",
                        file=sys.stderr,
                    )
                    sys.exit(1)

        # Calculate MELD score and prognosis
        result = calculate_meld(cr, bili, inr)

        # Output results
        print("=" * 60)
        print("PROGNOSIS IN ALCOHOLIC HEPATITIS")
        print("Based on MELD Score (Original, Pre-2016)")
        print("=" * 60)
        print(f"Patient ID:              {args.patient_id}")
        print(f"Creatinine:              {result['inputs']['creatinine_mg_dL']} mg/dL "
              f"(used: {result['inputs']['creatinine_used_for_calc']})")
        print(f"Total Bilirubin:         {result['inputs']['total_bilirubin_mg_dL']} mg/dL "
              f"(used: {result['inputs']['bilirubin_used_for_calc']})")
        print(f"INR:                     {result['inputs']['inr']} "
              f"(used: {result['inputs']['inr_used_for_calc']})")
        print("-" * 60)
        print(f"MELD Score:              {result['meld_score']}")
        print(f"Severity Category:       {result['severity_category']}")
        print(f"Estimated 90-Day Mortality: {result['ninety_day_mortality_estimate']}")
        print("-" * 60)
        print(f"Clinical Note: {result['clinical_note']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
