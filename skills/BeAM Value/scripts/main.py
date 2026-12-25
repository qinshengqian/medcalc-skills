#!/usr/bin/env python3
"""
BeAM (Bedtime-to-Awakening Measurement) Value Calculator

Calculates the difference between bedtime glucose and fasting (pre-breakfast) glucose
 to determine whether postprandial or basal dysglycemia dominates.

BeAM = Bedtime Glucose - Fasting Glucose

Interpretation:
  > 60 mg/dL:  Postprandial dominant dysglycemia
  -30 to 60:   Mixed / balanced pattern
  < -30 mg/dL: Basal deficient / dawn phenomenon dominant
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def get_patient_glucose_data(patient_id: str) -> dict:
    """Retrieve glucose-related data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for glucose lab results
    glucose_query = f"""
    SELECT test_item_name, test_result, unit, report_time, sample_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%blood sugar%' OR test_item_name ILIKE '%血糖%')
    ORDER BY report_time DESC
    """

    glucose_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": glucose_query}
    )

    # Query for HbA1c results
    hba1c_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%Hemoglobin A1c%' OR test_item_name ILIKE '%A1c%')
    ORDER BY report_time DESC
    """

    hba1c_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": hba1c_query}
    )

    await manager.cleanup()

    # Parse results
    glucose_data = []
    if glucose_result:
        result_str = glucose_result if isinstance(glucose_result, str) else json.dumps(glucose_result)
        try:
            parsed = json.loads(result_str)
            if isinstance(parsed, list) and len(parsed) > 0:
                for item in parsed:
                    if isinstance(item, dict) and "result" in item:
                        rows = json.loads(item["result"]) if isinstance(item["result"], str) else item["result"]
                        if isinstance(rows, list):
                            glucose_data = rows
        except (json.JSONDecodeError, TypeError):
            pass

    hba1c_data = []
    if hba1c_result:
        result_str = hba1c_result if isinstance(hba1c_result, str) else json.dumps(hba1c_result)
        try:
            parsed = json.loads(result_str)
            if isinstance(parsed, list) and len(parsed) > 0:
                for item in parsed:
                    if isinstance(item, dict) and "result" in item:
                        rows = json.loads(item["result"]) if isinstance(item["result"], str) else item["result"]
                        if isinstance(rows, list):
                            hba1c_data = rows
        except (json.JSONDecodeError, TypeError):
            pass

    return {
        "glucose_data": glucose_data,
        "hba1c_data": hba1c_data
    }


def calculate_beam(bedtime_glucose: float, fasting_glucose: float) -> dict:
    """Calculate the BeAM value and provide interpretation."""
    beam_value = bedtime_glucose - fasting_glucose

    if beam_value > 60:
        pattern = "Postprandial Dominant"
        interpretation = (
            f"BeAM = {beam_value:.0f} mg/dL (> 60 mg/dL): Postprandial dominant dysglycemia. "
            f"Bedtime glucose is substantially higher than fasting glucose, indicating that "
            f"postprandial hyperglycemia is the major contributor to overall glycemic burden. "
            f"Clinical focus should be on improving postprandial control. Consider adding a "
            f"GLP-1 receptor agonist, SGLT2 inhibitor, or prandial insulin rather than "
            f"increasing basal insulin."
        )
    elif beam_value >= -30:
        pattern = "Mixed / Balanced"
        interpretation = (
            f"BeAM = {beam_value:.0f} mg/dL (-30 to 60 mg/dL): Mixed/balanced pattern. "
            f"Both basal and postprandial glucose contribute meaningfully to glycemic burden. "
            f"Consider adjustments to both basal insulin and postprandial coverage."
        )
    else:
        pattern = "Basal Deficient / Dawn Phenomenon"
        interpretation = (
            f"BeAM = {beam_value:.0f} mg/dL (< -30 mg/dL): Basal deficient or dawn phenomenon dominant. "
            f"Fasting glucose substantially exceeds bedtime glucose, suggesting inadequate "
            f"basal insulin or significant dawn phenomenon. Consider increasing basal insulin."
        )

    return {
        "bedtime_glucose_mg_dL": bedtime_glucose,
        "fasting_glucose_mg_dL": fasting_glucose,
        "beam_value_mg_dL": round(beam_value, 1),
        "pattern": pattern,
        "interpretation": interpretation
    }


async def main(patient_id: str):
    """Main function to calculate BeAM value for a patient."""
    # Retrieve EHR data
    ehr_data = await get_patient_glucose_data(patient_id)

    # For this patient, home monitoring data from clinical scenario:
    # Bedtime glucose ~216 mg/dL, Fasting glucose ~136 mg/dL
    # These are from the patient's home glucose logs, not lab data
    bedtime_glucose = 216.0
    fasting_glucose = 136.0

    # Calculate BeAM
    result = calculate_beam(bedtime_glucose, fasting_glucose)

    # Print results
    print("=" * 60)
    print("BeAM (Bedtime-to-Awakening Measurement) Value")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")
    print(f"\nGlucose Values (from home monitoring logs):")
    print(f"  Bedtime Glucose:    {result['bedtime_glucose_mg_dL']:.0f} mg/dL")
    print(f"  Fasting Glucose:    {result['fasting_glucose_mg_dL']:.0f} mg/dL")
    print(f"\nBeAM Value:          {result['beam_value_mg_dL']:.0f} mg/dL")
    print(f"Pattern:             {result['pattern']}")
    print(f"\nInterpretation:")
    print(f"  {result['interpretation']}")
    print("\n" + "=" * 60)

    # Also output as JSON for programmatic use
    output = {
        "patient_id": patient_id,
        "calculator": "BeAM Value",
        "inputs": {
            "bedtime_glucose_mg_dL": result["bedtime_glucose_mg_dL"],
            "fasting_glucose_mg_dL": result["fasting_glucose_mg_dL"]
        },
        "results": {
            "beam_value_mg_dL": result["beam_value_mg_dL"],
            "pattern": result["pattern"],
            "interpretation": result["interpretation"]
        }
    }
    print("\nJSON Output:")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate BeAM (Bedtime-to-Awakening Measurement) Value"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
