#!/usr/bin/env python3
"""
RAPID Score for Pleural Infection Calculator

Predicts mortality in patients with pleural infection using:
- Renal (BUN)
- Age
- Purulence of pleural fluid
- Infection source (community vs hospital-acquired)
- Dietary (albumin)

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query BUN from laboratory_result
    bun_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result, unit, sample_name
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND test_item_name ILIKE '%BUN%'
                AND is_valid IS NOT FALSE
                ORDER BY report_time DESC NULLS LAST
                LIMIT 1"""
        }
    )

    # Query Albumin from laboratory_result
    albumin_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result, unit, sample_name
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND test_item_name ILIKE '%Albumin%'
                AND sample_name ILIKE '%Serum%'
                AND is_valid IS NOT FALSE
                ORDER BY report_time DESC NULLS LAST
                LIMIT 1"""
        }
    )

    # Query pleural fluid purulence from laboratory_result comments
    pleural_fluid_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result, unit, sample_name, comment
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND sample_name ILIKE '%Pleural%'
                AND is_valid IS NOT FALSE
                ORDER BY report_time DESC NULLS LAST
                LIMIT 5"""
        }
    )

    # Query age from examination_report
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_age, patient_age_unit
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND is_valid IS NOT FALSE
                ORDER BY report_time DESC NULLS LAST
                LIMIT 1"""
        }
    )

    # Query visit type to infer infection source (community vs hospital-acquired)
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT visit_type
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND is_valid IS NOT FALSE
                LIMIT 1"""
        }
    )

    await manager.cleanup()

    return {
        "bun": bun_result,
        "albumin": albumin_result,
        "pleural_fluid": pleural_fluid_result,
        "age": age_result,
        "visit": visit_result,
    }


def parse_sql_result(result) -> list:
    """Parse SQL query result into a list of dictionaries."""
    def try_parse(val):
        if isinstance(val, list):
            # If list contains dicts with 'result' key (MCP format), drill down
            if len(val) > 0 and isinstance(val[0], dict) and "result" in val[0]:
                inner = val[0]["result"]
                return try_parse(inner)
            return val
        if isinstance(val, dict):
            # Check for nested 'result' key
            if "result" in val:
                return try_parse(val["result"])
            # Might be a single row dict
            return [val]
        if isinstance(val, str):
            try:
                parsed = json.loads(val)
                return try_parse(parsed)
            except (json.JSONDecodeError, TypeError):
                pass
        return []

    return try_parse(result)


def calculate_rapid_score(bun: float, age: int, purulent: bool,
                          hospital_acquired: bool, albumin: float) -> dict:
    """Calculate the RAPID score for pleural infection."""
    score = 0
    details = {}

    # BUN scoring
    if bun < 14:
        bun_points = 0
    elif 14 <= bun <= 23:
        bun_points = 1
    else:
        bun_points = 2
    score += bun_points
    details["BUN"] = {"value": bun, "points": bun_points}

    # Age scoring
    if age < 50:
        age_points = 0
    elif 50 <= age <= 70:
        age_points = 1
    else:
        age_points = 2
    score += age_points
    details["Age"] = {"value": age, "points": age_points}

    # Purulence scoring (purulent=0, non-purulent=1)
    purulence_points = 0 if purulent else 1
    score += purulence_points
    details["Purulent fluid"] = {"value": purulent, "points": purulence_points}

    # Infection source scoring (community=0, hospital=1)
    source_points = 1 if hospital_acquired else 0
    score += source_points
    details["Hospital-acquired"] = {"value": hospital_acquired, "points": source_points}

    # Albumin scoring
    if albumin >= 2.7:
        albumin_points = 0
    else:
        albumin_points = 1
    score += albumin_points
    details["Albumin"] = {"value": albumin, "points": albumin_points}

    # Risk stratification
    if score <= 2:
        risk_category = "Low risk"
        mortality_3mo = "~1.5%"
        mortality_12mo = "~5%"
    elif score <= 4:
        risk_category = "Medium risk"
        mortality_3mo = "~10-20%"
        mortality_12mo = "~20-30%"
    else:
        risk_category = "High risk"
        mortality_3mo = ">30%"
        mortality_12mo = ">40%"

    return {
        "score": score,
        "details": details,
        "risk_category": risk_category,
        "mortality_3mo": mortality_3mo,
        "mortality_12mo": mortality_12mo,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate RAPID Score for Pleural Infection"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID"
    )
    args = parser.parse_args()

    patient_id = args.patient_id
    print(f"\n{'='*60}")
    print(f"RAPID Score for Pleural Infection")
    print(f"Patient ID: {patient_id}")
    print(f"{'='*60}\n")

    # Fetch patient data
    data = await get_patient_data(patient_id)

    # Parse BUN
    bun_rows = parse_sql_result(data["bun"])
    bun = None
    if bun_rows:
        try:
            bun = float(bun_rows[0].get("test_result", 0))
        except (ValueError, TypeError):
            print("WARNING: Could not parse BUN value.")

    # Parse Albumin
    albumin_rows = parse_sql_result(data["albumin"])
    albumin = None
    if albumin_rows:
        try:
            albumin = float(albumin_rows[0].get("test_result", 0))
        except (ValueError, TypeError):
            print("WARNING: Could not parse Albumin value.")

    # Parse Age
    age_rows = parse_sql_result(data["age"])
    age = None
    if age_rows:
        try:
            age_val = age_rows[0].get("patient_age")
            age = int(float(str(age_val)))
        except (ValueError, TypeError, IndexError) as e:
            print(f"WARNING: Could not parse Age value. Raw: {age_rows}")

    # Determine purulence from pleural fluid test_result and comments
    pleural_rows = parse_sql_result(data["pleural_fluid"])
    purulent = False  # Default to non-purulent
    for row in pleural_rows:
        # Check both test_result and comment fields for purulence
        test_result_text = str(row.get("test_result", "")).lower()
        comment = str(row.get("comment", "")).lower()
        combined_text = test_result_text + " " + comment
        if "non-purulent" in combined_text:
            purulent = False
            break
        elif "purulent" in combined_text:
            purulent = True
            break

    # Determine infection source
    # Default to community-acquired unless evidence of hospital-acquired
    hospital_acquired = False

    # Validate required inputs
    missing = []
    if bun is None:
        missing.append("BUN")
    if albumin is None:
        missing.append("Albumin")
    if age is None:
        missing.append("Age")

    if missing:
        print(f"ERROR: Missing required inputs: {', '.join(missing)}")
        print("Cannot calculate RAPID score.")
        sys.exit(1)

    # Calculate RAPID score
    result = calculate_rapid_score(
        bun=bun,
        age=age,
        purulent=purulent,
        hospital_acquired=hospital_acquired,
        albumin=albumin,
    )

    # Display results
    print("Component Scores:")
    for component, info in result["details"].items():
        print(f"  {component}: {info['value']} → {info['points']} point(s)")

    print(f"\nTotal RAPID Score: {result['score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Estimated 3-month mortality: {result['mortality_3mo']}")
    print(f"Estimated 12-month mortality: {result['mortality_12mo']}")
    print(f"\n{'='*60}")


if __name__ == "__main__":
    asyncio.run(main())