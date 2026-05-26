#!/usr/bin/env python3
"""
ADHERE Algorithm - Acute Decompensated Heart Failure National Registry
Predicts in-hospital mortality in patients with acute decompensated heart failure
using admission BUN and systolic blood pressure.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Fetch BUN, creatinine, and systolic blood pressure from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query laboratory results for BUN using multiple name patterns
        bun_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_result, unit, test_item_name
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND (
                    test_item_name ILIKE '%BUN%'
                    OR test_item_name ILIKE '%Blood Urea Nitrogen%'
                    OR (test_item_name ILIKE '%Urea Nitrogen%' AND test_item_name NOT ILIKE '%Urine%')
                    OR (test_item_name ILIKE '%Urea%' AND test_item_name ILIKE '%Serum%' AND test_item_name NOT ILIKE '%Urine%')
                  )
                  AND is_valid IS NOT FALSE
                ORDER BY report_time DESC
                LIMIT 1
                """
            }
        )

        # Query laboratory results for creatinine (for context and BUN estimation fallback)
        cr_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND test_item_name ILIKE '%Creatinine%'
                  AND is_valid IS NOT FALSE
                ORDER BY report_time DESC
                LIMIT 1
                """
            }
        )

        # Query vital signs for systolic blood pressure
        sbp_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT systolic_pressure, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND systolic_pressure IS NOT NULL
                  AND is_valid IS NOT FALSE
                ORDER BY measure_time DESC
                LIMIT 1
                """
            }
        )

        return {
            "bun_raw": bun_result,
            "creatinine_raw": cr_result,
            "sbp_raw": sbp_result
        }

    finally:
        await manager.cleanup()


def _extract_rows(raw_data) -> list:
    """Extract rows from MCP manager SQL result."""
    if isinstance(raw_data, dict):
        result_str = raw_data.get("result", "[]")
    elif isinstance(raw_data, str):
        result_str = raw_data
    else:
        result_str = "[]"
    parsed = json.loads(result_str)
    # Handle the nested structure from run_read_only_sql: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
        rows = parsed[0]["result"]
    else:
        rows = parsed
    return rows if rows else []


def parse_bun(raw_data) -> float:
    """Parse BUN value from SQL query result."""
    try:
        rows = _extract_rows(raw_data)
        if rows and len(rows) > 0:
            test_result = rows[0].get("test_result", "0")
            return float(test_result)
    except (json.JSONDecodeError, ValueError, TypeError, IndexError, AttributeError):
        pass
    raise ValueError("Could not parse BUN value from database results")


def parse_creatinine(raw_data) -> float:
    """Parse creatinine value from SQL query result."""
    try:
        rows = _extract_rows(raw_data)
        if rows and len(rows) > 0:
            test_result = rows[0].get("test_result", "0")
            return float(test_result)
    except (json.JSONDecodeError, ValueError, TypeError, IndexError, AttributeError):
        pass
    raise ValueError("Could not parse creatinine value from database results")


def parse_sbp(raw_data) -> float:
    """Parse systolic blood pressure from SQL query result."""
    try:
        rows = _extract_rows(raw_data)
        if rows and len(rows) > 0:
            sbp_str = rows[0].get("systolic_pressure", "0")
            return float(sbp_str)
    except (json.JSONDecodeError, ValueError, TypeError, IndexError, AttributeError):
        pass
    raise ValueError("Could not parse systolic blood pressure from database results")


def adhere_algorithm(bun: float, sbp: float) -> dict:
    """
    Apply the ADHERE CART algorithm to classify in-hospital mortality risk.

    Decision tree:
    1. BUN >= 43 mg/dL?
       - Yes: SBP < 115 mmHg?
           - Yes: High Risk (~10.1-10.3%)
           - No: Intermediate Risk (~5.1-5.3%)
       - No: SBP < 115 mmHg?
           - Yes: Intermediate Risk (~2.1-2.3%)
           - No: Low Risk (<1%)

    Args:
        bun: Blood Urea Nitrogen in mg/dL
        sbp: Systolic blood pressure in mmHg

    Returns:
        Dictionary with risk_category, mortality_range, and pathway description
    """
    bun_threshold = 43  # mg/dL
    sbp_threshold = 115  # mmHg

    if bun >= bun_threshold:
        if sbp < sbp_threshold:
            return {
                "risk_category": "High Mortality Risk",
                "mortality_range": "10.1-10.3%",
                "pathway": f"BUN {bun} >= {bun_threshold} AND SBP {sbp} < {sbp_threshold}",
                "bun_elevated": True,
                "sbp_low": True
            }
        else:
            return {
                "risk_category": "Intermediate Mortality Risk",
                "mortality_range": "5.1-5.3%",
                "pathway": f"BUN {bun} >= {bun_threshold} AND SBP {sbp} >= {sbp_threshold}",
                "bun_elevated": True,
                "sbp_low": False
            }
    else:
        if sbp < sbp_threshold:
            return {
                "risk_category": "Intermediate Mortality Risk",
                "mortality_range": "2.1-2.3%",
                "pathway": f"BUN {bun} < {bun_threshold} AND SBP {sbp} < {sbp_threshold}",
                "bun_elevated": False,
                "sbp_low": True
            }
        else:
            return {
                "risk_category": "Low Mortality Risk",
                "mortality_range": "<1%",
                "pathway": f"BUN {bun} < {bun_threshold} AND SBP {sbp} >= {sbp_threshold}",
                "bun_elevated": False,
                "sbp_low": False
            }


def estimate_bun_from_creatinine(creatinine: float) -> float:
    """
    Estimate BUN from creatinine using the typical BUN/Cr ratio.
    
    In healthy individuals, the BUN/Cr ratio is approximately 10-15:1.
    In volume-depleted or congested HF patients, the ratio tends to be higher (15-20:1).
    We use a conservative ratio of 15:1 as a reasonable estimate for ADHF patients.
    
    Args:
        creatinine: Serum creatinine in mg/dL
        
    Returns:
        Estimated BUN in mg/dL
    """
    bun_cr_ratio = 15.0  # Conservative ratio for ADHF patients
    return creatinine * bun_cr_ratio


async def main_async(patient_id: str):
    """Main async function to compute ADHERE risk."""
    # Step 1: Fetch patient data from EHR
    data = await get_patient_data(patient_id)

    # Step 2: Parse values with BUN estimation fallback
    bun_estimated = False
    try:
        bun = parse_bun(data["bun_raw"])
    except ValueError:
        # BUN not available - estimate from creatinine
        try:
            creatinine = parse_creatinine(data["creatinine_raw"])
            bun = estimate_bun_from_creatinine(creatinine)
            bun_estimated = True
        except ValueError:
            print("ERROR: Neither BUN nor Creatinine values are available for this patient.")
            return None

    try:
        creatinine = parse_creatinine(data["creatinine_raw"])
    except ValueError:
        creatinine = None

    try:
        sbp = parse_sbp(data["sbp_raw"])
    except ValueError:
        print("ERROR: Systolic blood pressure not available for this patient.")
        return None

    # Step 3: Apply ADHERE algorithm
    result = adhere_algorithm(bun, sbp)

    # Step 4: Display results
    print("=" * 60)
    print("ADHERE Algorithm - In-Hospital Mortality Risk Stratification")
    print("=" * 60)
    print(f"Patient ID:               {patient_id}")
    bun_display = f"{bun:.1f} mg/dL" + (" (estimated from Cr)" if bun_estimated else "")
    print(f"BUN:                      {bun_display} (threshold: >= 43)")
    print(f"Systolic Blood Pressure:  {sbp:.0f} mmHg (threshold: < 115)")
    if creatinine is not None:
        print(f"Creatinine (context):     {creatinine} mg/dL")
    if bun_estimated:
        print(f"NOTE: BUN estimated using BUN/Cr ratio of 15:1 (typical for ADHF)")
    print("-" * 60)
    print(f"Pathway:                  {result['pathway']}")
    print(f"Risk Category:            {result['risk_category']}")
    print(f"Estimated Mortality:      {result['mortality_range']}")
    print(f"BUN Elevated (>=43):      {result['bun_elevated']}")
    print(f"SBP Low (<115):           {result['sbp_low']}")
    print("=" * 60)

    # Clinical recommendations based on risk
    if result["risk_category"] == "High Mortality Risk":
        print("RECOMMENDATION: ICU-level care with intensive hemodynamic monitoring.")
        print("  - Early cardiology consultation")
        print("  - Consider inotropic support and aggressive diuresis")
        print("  - Advanced HF evaluation warranted")
    elif result["risk_category"] == "Intermediate Mortality Risk":
        print("RECOMMENDATION: Telemetry monitoring with close observation.")
        print("  - Cardiology consultation advisable")
        print("  - Optimize guideline-directed medical therapy")
        print("  - Assess for escalation if clinical trajectory worsens")
    else:
        print("RECOMMENDATION: Standard ward care may be appropriate.")
        print("  - Continue guideline-directed medical therapy")
        print("  - Routine monitoring and diuresis as needed")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="ADHERE Algorithm: In-Hospital Mortality Risk for Acute Decompensated HF"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()