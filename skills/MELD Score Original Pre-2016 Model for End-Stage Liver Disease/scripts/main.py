#!/usr/bin/env python3
"""
MELD Score (Original, Pre-2016) Calculator
Quantifies end-stage liver disease severity for transplant planning and prognosis.

Formula: MELD = 3.78 × ln(bilirubin) + 11.2 × ln(INR) + 9.57 × ln(creatinine) + 6.43
Score range: 6-40 for transplant allocation
"""

import argparse
import asyncio
import math
import os
import json
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Query the database for bilirubin, INR, and creatinine values."""

    # Query for the most recent bilirubin, INR, and creatinine
    query = """
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%total bilirubin%'
           OR test_item_name ILIKE '%bilirubin%'
           OR test_item_name ILIKE '%INR%'
           OR test_item_name ILIKE '%creatinine%')
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """.replace('{patient_id}', patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse the result - handle various formats from MCP
    rows = []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            print(f"ERROR: Could not parse result as JSON")
            return {}
        # Result is typically a list of {sql_id, result: [rows]} dicts
        if isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, dict) and "result" in item:
                    rows.extend(item["result"])
                elif isinstance(item, dict) and "test_item_name" in item:
                    rows.append(item)
        elif isinstance(parsed, dict) and "result" in parsed:
            rows = parsed["result"]
    elif isinstance(result, dict):
        if "result" in result:
            rows = result["result"]
        else:
            rows = [result]
    elif isinstance(result, list):
        for item in result:
            if isinstance(item, dict) and "result" in item:
                rows.extend(item["result"])
            elif isinstance(item, dict) and "test_item_name" in item:
                rows.append(item)

    # Extract the most recent values for each parameter
    lab_values = {}
    for row in rows:
        if isinstance(row, dict):
            test_name = row.get("test_item_name", "").lower()
            test_result = row.get("test_result")
            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue

            if "bilirubin" in test_name and "total" in test_name and "bilirubin" not in lab_values:
                lab_values["bilirubin"] = value
            elif "bilirubin" in test_name and "bilirubin" not in lab_values:
                lab_values["bilirubin"] = value
            elif "inr" in test_name and "inr" not in lab_values:
                lab_values["inr"] = value
            elif "creatinine" in test_name and "creatinine" not in lab_values:
                lab_values["creatinine"] = value

    return lab_values


def calculate_meld(bilirubin: float, inr: float, creatinine: float) -> dict:
    """
    Calculate the Original (Pre-2016) MELD score.

    Formula: MELD = 3.78 × ln(bilirubin) + 11.2 × ln(INR) + 9.57 × ln(creatinine) + 6.43

    Minimum value for each variable is 1 (to avoid ln(0)).
    Score is rounded to the nearest integer, capped at 6-40 for transplant allocation.
    """

    # Apply minimum of 1 to each variable
    bili = max(bilirubin, 1.0)
    inr_val = max(inr, 1.0)
    creat = max(creatinine, 1.0)

    # Calculate MELD
    meld_raw = 3.78 * math.log(bili) + 11.2 * math.log(inr_val) + 9.57 * math.log(creat) + 6.43

    # Round to nearest integer
    meld_rounded = round(meld_raw)

    # Cap at 6-40 for transplant allocation
    meld_final = max(6, min(40, meld_rounded))

    # Determine mortality risk category
    if meld_final < 10:
        mortality_risk = "Low (~1.9% 3-month mortality)"
        category = "Low risk"
    elif meld_final < 20:
        mortality_risk = "Moderate (~6.0% 3-month mortality)"
        category = "Moderate risk"
    elif meld_final < 30:
        mortality_risk = "High (~19.6% 3-month mortality)"
        category = "High risk"
    elif meld_final < 40:
        mortality_risk = "Very high (~52.6% 3-month mortality)"
        category = "Very high risk"
    else:
        mortality_risk = "Extremely high (~71.3% 3-month mortality)"
        category = "Extremely high risk"

    return {
        "meld_score_raw": round(meld_raw, 3),
        "meld_score": meld_final,
        "mortality_risk": mortality_risk,
        "category": category,
        "components": {
            "bilirubin_mg_dL": bilirubin,
            "INR": inr,
            "creatinine_mg_dL": creatinine,
            "ln_bilirubin": round(math.log(bili), 4),
            "ln_INR": round(math.log(inr_val), 4),
            "ln_creatinine": round(math.log(creat), 4)
        },
        "calculation_steps": (
            f"MELD = 3.78 × ln({bili}) + 11.2 × ln({inr_val}) + 9.57 × ln({creat}) + 6.43\n"
            f"     = 3.78 × {math.log(bili):.4f} + 11.2 × {math.log(inr_val):.4f} + 9.57 × {math.log(creat):.4f} + 6.43\n"
            f"     = {3.78 * math.log(bili):.3f} + {11.2 * math.log(inr_val):.3f} + {9.57 * math.log(creat):.3f} + 6.43\n"
            f"     = {meld_raw:.3f}\n"
            f"     = {meld_final} (rounded and capped 6-40)"
        )
    }


async def main(patient_id: str):
    """Main function to calculate MELD score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab values from database
        lab_values = await get_lab_values(patient_id, manager)

        if not all(k in lab_values for k in ["bilirubin", "inr", "creatinine"]):
            missing = [k for k in ["bilirubin", "inr", "creatinine"] if k not in lab_values]
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            print(f"Found values: {lab_values}")
            return

        # Calculate MELD score
        result = calculate_meld(
            bilirubin=lab_values["bilirubin"],
            inr=lab_values["inr"],
            creatinine=lab_values["creatinine"]
        )

        # Print results
        print("=" * 60)
        print("MELD Score (Original, Pre-2016) Calculation")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        print(f"\nInput Values:")
        print(f"  Total Bilirubin:  {result['components']['bilirubin_mg_dL']} mg/dL")
        print(f"  INR:              {result['components']['INR']}")
        print(f"  Creatinine:       {result['components']['creatinine_mg_dL']} mg/dL")
        print(f"\nCalculation:")
        print(f"  {result['calculation_steps']}")
        print(f"\nResult:")
        print(f"  MELD Score:       {result['meld_score']}")
        print(f"  Mortality Risk:   {result['mortality_risk']}")
        print(f"  Category:         {result['category']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate MELD Score (Original, Pre-2016)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
