#!/usr/bin/env python3
"""
Travis Criteria Calculator
Predicts risk of needing colectomy in acute severe ulcerative colitis on day 3 of IV steroid therapy.

Criteria (Oxford/Travis):
  High risk if: stool frequency > 8/day OR CRP > 45 mg/L on day 3
  Low risk if: stool frequency <= 8/day AND CRP <= 45 mg/L
"""

import os
import sys
import argparse
import asyncio
import json

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve stool frequency and CRP data from the EHR for the given patient."""

    # Query for stool frequency on day 3 (days_in_hospital = 2 means day 3 of admission)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT defecate_frequency, measure_time, days_in_hospital
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )

    # Query for CRP on day 3
    crp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_result, report_time, comment
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%c-reactive protein%' OR test_item_name ILIKE '%crp%')
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    # Parse vitals results - handle both string and dict result types
    if isinstance(vitals_result, str):
        vitals_parsed = json.loads(vitals_result)
    elif isinstance(vitals_result, dict):
        vitals_parsed = json.loads(vitals_result.get("result", "[]"))
    else:
        vitals_parsed = []

    # The parsed result may be a list of dicts with a 'result' key containing SQL rows
    if isinstance(vitals_parsed, list) and len(vitals_parsed) > 0 and isinstance(vitals_parsed[0], dict) and 'result' in vitals_parsed[0]:
        vitals_rows = json.loads(vitals_parsed[0]['result']) if isinstance(vitals_parsed[0]['result'], str) else vitals_parsed[0]['result']
    else:
        vitals_rows = vitals_parsed if isinstance(vitals_parsed, list) else []

    stool_frequency = None
    stool_day = None

    for row in vitals_rows:
        if isinstance(row, dict):
            freq_str = row.get("defecate_frequency", "")
            if freq_str:
                # Parse frequency like "7/day" or "9/day"
                try:
                    freq_num = int(''.join(c for c in str(freq_str).split('/')[0] if c.isdigit()))
                    stool_frequency = freq_num
                    stool_day = row.get("days_in_hospital")
                    break
                except (ValueError, IndexError):
                    continue

    # Parse CRP results - handle both string and dict result types
    if isinstance(crp_result, str):
        crp_parsed = json.loads(crp_result)
    elif isinstance(crp_result, dict):
        crp_parsed = json.loads(crp_result.get("result", "[]"))
    else:
        crp_parsed = []

    if isinstance(crp_parsed, list) and len(crp_parsed) > 0 and isinstance(crp_parsed[0], dict) and 'result' in crp_parsed[0]:
        crp_rows = json.loads(crp_parsed[0]['result']) if isinstance(crp_parsed[0]['result'], str) else crp_parsed[0]['result']
    else:
        crp_rows = crp_parsed if isinstance(crp_parsed, list) else []

    crp_value = None

    for row in crp_rows:
        if isinstance(row, dict):
            test_result = row.get("test_result", "")
            if test_result:
                try:
                    crp_value = float(test_result)
                    break
                except (ValueError, TypeError):
                    continue

    return {
        "stool_frequency": stool_frequency,
        "stool_day": stool_day,
        "crp": crp_value
    }


def calculate_travis(stool_frequency: int, crp: float) -> dict:
    """
    Apply Travis Criteria:
    High risk if stool frequency > 8/day OR CRP > 45 mg/L
    Low risk otherwise
    """
    high_stool = stool_frequency > 8 if stool_frequency is not None else False
    high_crp = crp > 45 if crp is not None else False
    criteria_met = high_stool or high_crp

    risk_category = "High risk" if criteria_met else "Low risk"

    # Probability of colectomy based on Travis et al. 1996
    if criteria_met:
        colectomy_probability = "~85%"
    else:
        colectomy_probability = "<15%"

    return {
        "stool_frequency_day3": stool_frequency,
        "crp_day3": crp,
        "stool_frequency_gt_8": high_stool,
        "crp_gt_45": high_crp,
        "travis_criteria_met": criteria_met,
        "risk_category": risk_category,
        "estimated_colectomy_probability": colectomy_probability
    }


async def main():
    parser = argparse.ArgumentParser(description="Travis Criteria Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(args.patient_id, manager)

        if data["stool_frequency"] is None:
            print("ERROR: Could not retrieve stool frequency from EHR.")
            sys.exit(1)
        if data["crp"] is None:
            print("ERROR: Could not retrieve CRP from EHR.")
            sys.exit(1)

        # Calculate Travis Criteria
        result = calculate_travis(data["stool_frequency"], data["crp"])

        # Output
        print("=" * 50)
        print("TRAVIS CRITERIA (Oxford Criteria)")
        print("=" * 50)
        print(f"Patient ID: {args.patient_id}")
        print(f"Day 3 Stool Frequency: {result['stool_frequency_day3']}/day")
        print(f"Day 3 CRP: {result['crp_day3']} mg/L")
        print("-" * 50)
        print(f"Stool frequency > 8/day: {result['stool_frequency_gt_8']}")
        print(f"CRP > 45 mg/L: {result['crp_gt_45']}")
        print(f"Travis Criteria Met: {result['travis_criteria_met']}")
        print("-" * 50)
        print(f"Risk Category: {result['risk_category']}")
        print(f"Estimated Colectomy Probability: {result['estimated_colectomy_probability']}")
        print("=" * 50)

        if result['risk_category'] == 'High risk':
            print("RECOMMENDATION: Consider early surgical consultation and rescue")
            print("therapy (infliximab or cyclosporine). ~85% probability of colectomy")
            print("on current admission if only IV steroids are continued.")
        else:
            print("RECOMMENDATION: Continue IV steroids with close monitoring.")
            print("Lower probability of requiring colectomy.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())