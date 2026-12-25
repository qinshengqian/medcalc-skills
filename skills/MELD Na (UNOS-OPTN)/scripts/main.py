#!/usr/bin/env python3
"""
MELD Na (UNOS/OPTN) Calculator

Calculates the Model for End-Stage Liver Disease with Sodium score
for liver transplant prioritization.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_labs(patient_id: str) -> dict:
    """Retrieve relevant lab values and clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for the patient
    sql = f"""
    SELECT test_item_name, test_result, unit, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC NULLS LAST
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    # Query past medical history for dialysis information
    history_sql = f"""
    SELECT past_medical_history
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    LIMIT 1
    """
    history_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": history_sql}
    )

    await manager.cleanup()

    # Parse lab results
    labs = {}
    if result:
        outer = json.loads(result) if isinstance(result, str) else result
        rows = []
        if isinstance(outer, list) and len(outer) > 0:
            first = outer[0]
            if isinstance(first, dict):
                inner = first.get("result", [])
                if isinstance(inner, list):
                    rows = inner
                else:
                    rows = outer
            else:
                rows = outer
        elif isinstance(outer, dict):
            inner = outer.get("result", [])
            if isinstance(inner, list):
                rows = inner
        for row in rows:
            if isinstance(row, dict):
                item_name = row.get("test_item_name", "")
                test_result = row.get("test_result", "")
                if item_name:
                    labs[item_name] = test_result

    # Parse dialysis history
    dialysis_in_past_week = False
    history_text = ""
    if history_result:
        hist_outer = json.loads(history_result) if isinstance(history_result, str) else history_result
        hist_rows = []
        if isinstance(hist_outer, list) and len(hist_outer) > 0:
            first = hist_outer[0]
            if isinstance(first, dict):
                inner = first.get("result", [])
                if isinstance(inner, list):
                    hist_rows = inner
                else:
                    hist_rows = hist_outer
            else:
                hist_rows = hist_outer
        elif isinstance(hist_outer, dict):
            inner = hist_outer.get("result", [])
            if isinstance(inner, list):
                hist_rows = inner
        for row in hist_rows:
            if isinstance(row, dict):
                history_text = row.get("past_medical_history", "") or ""
                if history_text:
                    break
        # Check for explicit dialysis mentions
        dialysis_keywords = ["dialysis"]
        # Default: if past_medical_history explicitly negates dialysis, keep False
        negation_patterns = [
            "no dialysis", "no history of dialysis", "not on dialysis",
            "not on hemodialysis", "not on peritoneal dialysis", "not receiving dialysis",
            "without dialysis", "never on dialysis", "no renal replacement therapy"
        ]
        if any(pat in history_text.lower() for pat in negation_patterns):
            dialysis_in_past_week = False
        elif any(kw in history_text.lower() for kw in dialysis_keywords):
            # If dialysis mentioned but not negated, check further context
            if "dialysis sessions in the past week" in history_text.lower() and "no" in history_text.lower():
                dialysis_in_past_week = False
            else:
                dialysis_in_past_week = True

    return {
        "labs": labs,
        "dialysis_in_past_week": dialysis_in_past_week
    }


def calculate_meld_na(creatinine: float, bilirubin: float, inr: float,
                       sodium: float, dialysis_in_past_week: bool = False) -> dict:
    """
    Calculate the MELD Na (UNOS/OPTN) score.

    Parameters:
        creatinine: Serum creatinine in mg/dL
        bilirubin: Total serum bilirubin in mg/dL
        inr: International Normalized Ratio
        sodium: Serum sodium in mEq/L
        dialysis_in_past_week: Whether patient received dialysis ≥2x or CVVHD ≥24h in the past week

    Returns:
        Dictionary with MELD Na score and calculation details
    """
    # Step 1: Apply capping rules
    # If on dialysis, creatinine is set to 4.0
    if dialysis_in_past_week:
        creatinine_capped = 4.0
    else:
        creatinine_capped = max(1.0, min(creatinine, 4.0))

    bilirubin_capped = max(1.0, min(bilirubin, 4.0))
    inr_capped = max(1.0, min(inr, 4.0))
    sodium_clamped = max(125, min(sodium, 148))

    # Step 2: Calculate MELD Na using the UNOS/OPTN formula
    meld_na = (0.378 * math.log(creatinine_capped) +
               1.120 * math.log(bilirubin_capped) +
               0.957 * math.log(inr_capped) +
               1.320 * (137 - sodium_clamped) / 10 +
               0.643)

    # Step 3: Multiply by 10 and round
    meld_na_score = round(meld_na * 10)

    # Step 4: Clamp to 6–40
    meld_na_score = max(6, min(meld_na_score, 40))

    # Interpretation
    if meld_na_score < 10:
        mortality_risk = "~1.9%"
        interpretation = "Lower mortality risk; consider hepatology referral if ≥10"
    elif meld_na_score < 20:
        mortality_risk = "~6.0%"
        interpretation = "Moderate mortality risk; transplant evaluation may be warranted"
    elif meld_na_score < 30:
        mortality_risk = "~19.6%"
        interpretation = "High mortality risk; transplant evaluation strongly recommended"
    elif meld_na_score < 40:
        mortality_risk = "~52.6%"
        interpretation = "Very high mortality risk; urgent transplant evaluation"
    else:
        mortality_risk = "~71.3%+"
        interpretation = "Extremely high mortality risk; maximum transplant priority"

    return {
        "meld_na_score": meld_na_score,
        "creatinine_raw": creatinine,
        "creatinine_capped": creatinine_capped,
        "bilirubin_raw": bilirubin,
        "bilirubin_capped": bilirubin_capped,
        "inr_raw": inr,
        "inr_capped": inr_capped,
        "sodium_raw": sodium,
        "sodium_clamped": sodium_clamped,
        "dialysis_in_past_week": dialysis_in_past_week,
        "estimated_3_month_mortality": mortality_risk,
        "interpretation": interpretation
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate MELD Na (UNOS/OPTN) score for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Retrieve patient data from EHR
    patient_data = await get_patient_labs(patient_id)
    labs = patient_data["labs"]
    dialysis_in_past_week = patient_data["dialysis_in_past_week"]

    # Extract lab values with flexible name matching
    creatinine = None
    bilirubin = None
    inr = None
    sodium = None

    for item_name, test_result in labs.items():
        name_lower = item_name.lower()
        if "creatinine" in name_lower and creatinine is None:
            try:
                creatinine = float(test_result)
            except (ValueError, TypeError):
                pass
        elif "total bilirubin" in name_lower and bilirubin is None:
            try:
                bilirubin = float(test_result)
            except (ValueError, TypeError):
                pass
        elif "bilirubin" in name_lower and "indirect" not in name_lower and bilirubin is None:
            try:
                bilirubin = float(test_result)
            except (ValueError, TypeError):
                pass
        elif item_name == "INR" or (name_lower == "inr") and inr is None:
            try:
                inr = float(test_result)
            except (ValueError, TypeError):
                pass
        elif "sodium" in name_lower and sodium is None:
            try:
                sodium = float(test_result)
            except (ValueError, TypeError):
                pass

    # Validate required inputs
    missing = []
    if creatinine is None:
        missing.append("Creatinine")
    if bilirubin is None:
        missing.append("Total Bilirubin")
    if inr is None:
        missing.append("INR")
    if sodium is None:
        missing.append("Sodium")

    if missing:
        print(f"ERROR: Missing required lab values: {', '.join(missing)}")
        print(f"Available lab items: {list(labs.keys())}")
        sys.exit(1)

    # Calculate MELD Na
    result = calculate_meld_na(
        creatinine=creatinine,
        bilirubin=bilirubin,
        inr=inr,
        sodium=sodium,
        dialysis_in_past_week=dialysis_in_past_week
    )

    # Output results
    print(f"=" * 50)
    print(f"MELD Na (UNOS/OPTN) Score for Patient {patient_id}")
    print(f"=" * 50)
    print(f"Creatinine:        {result['creatinine_raw']:.1f} mg/dL (capped: {result['creatinine_capped']:.1f})")
    print(f"Total Bilirubin:   {result['bilirubin_raw']:.1f} mg/dL (capped: {result['bilirubin_capped']:.1f})")
    print(f"INR:               {result['inr_raw']:.1f} (capped: {result['inr_capped']:.1f})")
    print(f"Sodium:            {result['sodium_raw']:.0f} mEq/L (clamped: {result['sodium_clamped']:.0f})")
    print(f"Dialysis (past week): {result['dialysis_in_past_week']}")
    print(f"-" * 50)
    print(f"MELD Na Score:     {result['meld_na_score']}")
    print(f"3-Month Mortality: {result['estimated_3_month_mortality']}")
    print(f"Interpretation:    {result['interpretation']}")
    print(f"=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
