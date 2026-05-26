#!/usr/bin/env python3
"""
MELD-Na (Model for End-Stage Liver Disease with Sodium) Score Calculator

Calculates the MELD-Na score incorporating bilirubin, INR, creatinine, and sodium.
Used for liver transplant prioritization and mortality risk assessment.
"""

import argparse
import math
import asyncio
import os
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str) -> dict:
    """Query lab values from the EHR database for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for Total Bilirubin, INR, Creatinine, and Sodium
    sql = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%Total Bilirubin%'
           OR test_item_name ILIKE '%Bilirubin, Total%'
           OR test_item_name ILIKE '%bilirubin%'
           OR test_item_name ILIKE '%总胆红素%'
           OR test_item_name = 'INR'
           OR test_item_name ILIKE '%creatinine%'
           OR test_item_name ILIKE '%肌酐%'
           OR test_item_name ILIKE '%sodium%'
           OR test_item_name ILIKE '%钠%')
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()

    # Parse results - handle various result formats
    import json
    rows = []
    if isinstance(result, dict) and "result" in result:
        raw = result["result"]
        if isinstance(raw, str):
            parsed = json.loads(raw)
        else:
            parsed = raw
        # The SQL result may be wrapped in a list with sql_id and result keys
        if isinstance(parsed, list) and len(parsed) > 0:
            if isinstance(parsed[0], dict) and "result" in parsed[0]:
                rows = parsed[0]["result"]
            else:
                rows = parsed
        else:
            rows = parsed if isinstance(parsed, list) else []
    elif isinstance(result, list):
        rows = result
    elif isinstance(result, str):
        parsed = json.loads(result)
        if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
            rows = parsed[0]["result"]
        else:
            rows = parsed

    lab_values = {}
    for row in rows:
        name = row.get("test_item_name", "")
        try:
            value = float(row.get("test_result", 0))
        except (ValueError, TypeError):
            continue
        if "bilirubin" in name.lower() or "总胆红素" in name:
            if "total" in name.lower() or "总胆红素" in name:
                lab_values["bilirubin"] = value
        elif name == "INR":
            lab_values["inr"] = value
        elif "creatinine" in name.lower() or "肌酐" in name:
            lab_values["creatinine"] = value
        elif "sodium" in name.lower() or "钠" in name.lower() or name == "Na":
            lab_values["sodium"] = value

    return lab_values


def calculate_meld_na(bilirubin: float, inr: float, creatinine: float, sodium: float, on_dialysis: bool = False) -> dict:
    """
    Calculate MELD-Na score.

    Parameters:
        bilirubin: Total bilirubin in mg/dL (floor at 1.0)
        inr: International Normalized Ratio (floor at 1.0)
        creatinine: Serum creatinine in mg/dL (floor at 0.8, cap at 4.0)
        sodium: Serum sodium in mEq/L (bounded 125-137 for calculation)
        on_dialysis: Whether patient is on dialysis (cap creatinine at 4.0)

    Returns:
        Dictionary with MELD score, MELD-Na score, and intermediate values
    """

    # Step 1: Apply variable bounds
    cr_bound = max(0.8, min(4.0, creatinine))
    if on_dialysis:
        cr_bound = 4.0
    bili_bound = max(1.0, bilirubin)
    inr_bound = max(1.0, inr)

    # Step 2: Calculate MELD score
    meld_raw = (9.57 * math.log(cr_bound) +
                3.78 * math.log(bili_bound) +
                11.20 * math.log(inr_bound) +
                6.43)
    meld = round(meld_raw)

    # Step 3: Calculate MELD-Na
    if meld < 12:
        meld_na = meld
    else:
        # Bound sodium between 125 and 137
        na_bound = max(125, min(137, sodium))
        meld_na_raw = meld + 1.32 * (137 - na_bound) - 0.033 * meld * (137 - na_bound)
        meld_na = round(meld_na_raw)

    # Step 4: Apply cap at 40
    meld_na = min(40, meld_na)

    return {
        "inputs": {
            "bilirubin_raw": bilirubin,
            "bilirubin_used": bili_bound,
            "inr_raw": inr,
            "inr_used": inr_bound,
            "creatinine_raw": creatinine,
            "creatinine_used": cr_bound,
            "sodium_raw": sodium,
            "sodium_used": max(125, min(137, sodium)) if meld >= 12 else sodium,
        },
        "meld_score": meld,
        "meld_na_score": meld_na,
    }


def interpret_meld_na(score: int) -> str:
    """Return interpretation of MELD-Na score."""
    if score < 15:
        return "Lower risk (<5% 90-day mortality). May not need transplant soon."
    elif score < 20:
        return "Moderate risk (~6-10% 90-day mortality). Transplant evaluation indicated."
    elif score < 30:
        return "High risk (~10-30% 90-day mortality). Active transplant listing."
    elif score < 40:
        return "Very high risk (~30-50% 90-day mortality). High transplant priority."
    else:
        return "Extremely high risk (>50% 90-day mortality). Highest transplant priority."


async def main():
    parser = argparse.ArgumentParser(description="MELD-Na Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    # Get lab values
    lab_values = await get_lab_values(args.patient_id)

    if not all(k in lab_values for k in ["bilirubin", "inr", "creatinine", "sodium"]):
        print(f"Warning: Missing lab values. Found: {list(lab_values.keys())}")
        print(f"Available values: {lab_values}")
        return

    # Calculate MELD-Na
    result = calculate_meld_na(
        bilirubin=lab_values["bilirubin"],
        inr=lab_values["inr"],
        creatinine=lab_values["creatinine"],
        sodium=lab_values["sodium"],
    )

    # Output results
    print("=" * 60)
    print("MELD-Na Score for Liver Cirrhosis")
    print("=" * 60)
    print(f"\nPatient ID: {args.patient_id}")
    print(f"\n--- Input Parameters ---")
    print(f"Total Bilirubin: {result['inputs']['bilirubin_raw']} mg/dL (used: {result['inputs']['bilirubin_used']})")
    print(f"INR: {result['inputs']['inr_raw']} (used: {result['inputs']['inr_used']})")
    print(f"Creatinine: {result['inputs']['creatinine_raw']} mg/dL (used: {result['inputs']['creatinine_used']})")
    print(f"Sodium: {result['inputs']['sodium_raw']} mEq/L (used: {result['inputs']['sodium_used']})")
    print(f"\n--- Results ---")
    print(f"MELD Score: {result['meld_score']}")
    print(f"MELD-Na Score: {result['meld_na_score']}")
    print(f"\n--- Interpretation ---")
    print(f"{interpret_meld_na(result['meld_na_score'])}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())