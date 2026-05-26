#!/usr/bin/env python3
"""
Hypoglycemia Risk Score Calculator

Predicts 12-month risk of hypoglycemic episodes in T2DM patients based on
history of ED or hospital admissions where hypoglycemia was the primary diagnosis.

Reference: https://www.mdcalc.com/calc/4031/hypoglycemia-risk-score
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def query_hypoglycemia_events(patient_id: str) -> int:
    """
    Query the EHR database for prior ED/hospital admissions where hypoglycemia
    was the PRIMARY diagnosis (principal diagnosis in hospital or primary
    diagnosis in ED).

    Returns:
        int: Number of prior hypoglycemia-related ED/hospital visits
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: Search diagnostic_record for hypoglycemia as primary diagnosis
    # Only count where main_flag = '1' (principal/primary diagnosis)
    # ICD-10 codes for hypoglycemia in diabetes: E10.0, E10.1, E11.0, E11.1, E13.0, E13.1
    # Also search diagnosis_name for hypoglycemia
    diagnostic_query = f"""
    SELECT COUNT(DISTINCT visit_id) as hypoglycemia_diagnoses
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND main_flag = '1'
      AND is_valid = true
      AND (
        diagnosis_code ILIKE 'E10.0%'
        OR diagnosis_code ILIKE 'E10.1%'
        OR diagnosis_code ILIKE 'E11.0%'
        OR diagnosis_code ILIKE 'E11.1%'
        OR diagnosis_code ILIKE 'E13.0%'
        OR diagnosis_code ILIKE 'E13.1%'
        OR diagnosis_code ILIKE 'E16.%'
        OR diagnosis_name ILIKE '%hypoglycemia%'
        OR diagnosis_name ILIKE '%hypoglycaemia%'
      )
    """

    result_diagnostic = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diagnostic_query}
    )

    diagnostic_count = 0
    if result_diagnostic:
        try:
            data = json.loads(result_diagnostic) if isinstance(result_diagnostic, str) else result_diagnostic
            if isinstance(data, dict) and "result" in data:
                inner = json.loads(data["result"]) if isinstance(data["result"], str) else data["result"]
                if isinstance(inner, list) and len(inner) > 0:
                    diagnostic_count = int(inner[0].get("hypoglycemia_diagnoses", 0))
            elif isinstance(data, list) and len(data) > 0:
                diagnostic_count = int(data[0].get("hypoglycemia_diagnoses", 0))
            elif isinstance(data, dict):
                diagnostic_count = int(data.get("hypoglycemia_diagnoses", 0))
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            diagnostic_count = 0

    # Query 2: Search admission_record for hypoglycemia as primary diagnosis
    # Only check admission_diagnosis and discharge_diagnosis (NOT chief_complaints)
    # since the score requires hypoglycemia to be the PRIMARY diagnosis
    admission_query = f"""
    SELECT COUNT(DISTINCT visit_id) as hypoglycemia_admissions
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND (
        admission_diagnosis ILIKE '%hypoglycemia%'
        OR discharge_diagnosis ILIKE '%hypoglycemia%'
      )
      AND is_valid = true
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_query}
    )

    admission_count = 0
    if result_admission:
        try:
            data = json.loads(result_admission) if isinstance(result_admission, str) else result_admission
            if isinstance(data, dict) and "result" in data:
                inner = json.loads(data["result"]) if isinstance(data["result"], str) else data["result"]
                if isinstance(inner, list) and len(inner) > 0:
                    admission_count = int(inner[0].get("hypoglycemia_admissions", 0))
            elif isinstance(data, list) and len(data) > 0:
                admission_count = int(data[0].get("hypoglycemia_admissions", 0))
            elif isinstance(data, dict):
                admission_count = int(data.get("hypoglycemia_admissions", 0))
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            admission_count = 0

    await manager.cleanup()

    # Use the maximum count to avoid double-counting the same visit
    return max(admission_count, diagnostic_count)


def calculate_hypoglycemia_risk_score(prior_events: int) -> tuple:
    """
    Calculate the Hypoglycemia Risk Score based on prior hypoglycemia events.

    Scoring:
        0 events  -> Score 0 (Low risk)
        1-2 events -> Score 1 (Moderate risk)
        >=3 events  -> Score 2 (High risk)

    Args:
        prior_events: Number of prior ED/hospital admissions due to hypoglycemia

    Returns:
        tuple: (risk_score, risk_category)
    """
    if prior_events == 0:
        return (0, "Low")
    elif 1 <= prior_events <= 2:
        return (1, "Moderate")
    else:  # >= 3
        return (2, "High")


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Hypoglycemia Risk Score for a T2DM patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    print(f"=" * 60)
    print(f"Hypoglycemia Risk Score Calculator")
    print(f"=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Query for prior hypoglycemia events
    prior_events = await query_hypoglycemia_events(patient_id)
    print(f"Prior hypoglycemia-related ED/hospital visits (primary diagnosis): {prior_events}")

    # Calculate risk score
    risk_score, risk_category = calculate_hypoglycemia_risk_score(prior_events)

    print()
    print(f"--- Results ---")
    print(f"Hypoglycemia Risk Score: {risk_score}")
    print(f"12-Month Hypoglycemia Risk Category: {risk_category}")
    print()

    # Interpretation
    if risk_score == 0:
        print("Interpretation: Low risk. No prior hypoglycemia-related ED/hospital visits.")
        print("  Standard monitoring and glycemic management are appropriate.")
    elif risk_score == 1:
        print("Interpretation: Moderate risk. 1-2 prior hypoglycemia-related visits.")
        print("  Consider targeted interventions: CGM, regimen simplification, patient education.")
    else:
        print("Interpretation: High risk. >=3 prior hypoglycemia-related visits.")
        print("  Priority for intensive intervention: simplified regimens, CGM,")
        print("  psychosocial support, less aggressive A1C targets.")


if __name__ == "__main__":
    asyncio.run(main())
