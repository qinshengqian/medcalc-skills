#!/usr/bin/env python3
"""
Shock Index, Pediatric Age-Adjusted (SIPA) Calculator

Calculates the shock index (HR / SBP) adjusted for pediatric age-specific
thresholds to predict mortality and identify occult shock in children
with blunt trauma.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def _parse_mcp_result(raw_result) -> list:
    """Parse MCP SQL execution result into a list of row dicts."""
    data = raw_result
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    # Result format: [{"sql_id": N, "result": [{...}, ...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"] if isinstance(first["result"], list) else []
    if isinstance(data, dict) and "result" in data:
        return data["result"] if isinstance(data["result"], list) else []
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR for patient age, heart rate, and systolic blood pressure."""

    # Get patient age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, patient_age, patient_age_unit "
                "FROM visit_inpatient "
                "WHERE patient_id = '" + patient_id + "' "
                "AND is_valid = true "
                "ORDER BY admission_time DESC NULLS LAST LIMIT 1"
            )
        },
    )

    age_rows = _parse_mcp_result(age_result)
    if not age_rows:
        # Fallback: try examination_report for age
        age_result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT patient_id, patient_age, patient_age_unit "
                    "FROM examination_report "
                    "WHERE patient_id = '" + patient_id + "' "
                    "AND is_valid = true "
                    "LIMIT 1"
                )
            },
        )
        age_rows = _parse_mcp_result(age_result2)

    # Get vital signs - max HR and min SBP
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, "
                "  MAX(CAST(heart_rate AS FLOAT)) AS max_hr, "
                "  MIN(CAST(systolic_pressure AS FLOAT)) AS min_sbp "
                "FROM vital_signs "
                "WHERE patient_id = '" + patient_id + "' "
                "AND is_valid = true "
                "AND heart_rate IS NOT NULL "
                "AND heart_rate != '' "
                "AND systolic_pressure IS NOT NULL "
                "AND systolic_pressure != '' "
                "GROUP BY patient_id"
            )
        },
    )

    vitals_rows = _parse_mcp_result(vitals_result)

    # Extract age values
    age = None
    age_unit = None
    if age_rows:
        age = age_rows[0].get("patient_age")
        age_unit = age_rows[0].get("patient_age_unit", "years")

    # Extract vitals values
    max_hr = None
    min_sbp = None
    if vitals_rows:
        max_hr = vitals_rows[0].get("max_hr")
        min_sbp = vitals_rows[0].get("min_sbp")

    return {
        "patient_id": patient_id,
        "age": int(age) if age is not None else None,
        "age_unit": age_unit,
        "max_heart_rate": float(max_hr) if max_hr is not None else None,
        "min_systolic_bp": float(min_sbp) if min_sbp is not None else None,
    }


def calculate_sipa(age: int, max_hr: float, min_sbp: float) -> dict:
    """Calculate SIPA and determine if elevated based on age-adjusted threshold."""

    # Calculate Shock Index
    sipa_value = max_hr / min_sbp

    # Determine age-adjusted threshold
    # Based on Acker et al. published criteria:
    # Ages 1-6: threshold = 1.2
    # Ages 6-12: threshold = 1.0
    # Ages >12: threshold = 0.9
    if age <= 6:
        threshold = 1.2
    elif age <= 12:
        threshold = 1.0
    else:
        threshold = 0.9

    interpretation = "Elevated" if sipa_value > threshold else "Normal"

    return {
        "sipa_value": round(sipa_value, 2),
        "age_adjusted_threshold": threshold,
        "interpretation": interpretation,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Shock Index, Pediatric Age-Adjusted (SIPA) Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID for EHR lookup"
    )
    args = parser.parse_args()

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data from EHR
        data = await get_patient_data(args.patient_id, manager)

        # Validate required data
        if data["age"] is None:
            print(json.dumps({"error": "Patient age not found in EHR"}))
            sys.exit(1)
        if data["max_heart_rate"] is None or data["min_systolic_bp"] is None:
            print(json.dumps({"error": "Heart rate or systolic BP not found in EHR"}))
            sys.exit(1)
        if data["min_systolic_bp"] == 0:
            print(json.dumps({"error": "Systolic BP is zero, cannot calculate SIPA"}))
            sys.exit(1)

        # Check age eligibility (4-16 years per mdcalc)
        if data["age"] < 1 or data["age"] > 16:
            print(
                json.dumps({
                    "warning": "SIPA validated for ages 4-16; result may not be applicable",
                    "patient_age": data["age"],
                })
            )

        # Calculate SIPA
        result = calculate_sipa(data["age"], data["max_heart_rate"], data["min_systolic_bp"])

        # Combine and output
        output = {
            "patient_id": data["patient_id"],
            "age": data["age"],
            "age_unit": data["age_unit"],
            "max_heart_rate": data["max_heart_rate"],
            "min_systolic_bp": data["min_systolic_bp"],
            "sipa_value": result["sipa_value"],
            "age_adjusted_threshold": result["age_adjusted_threshold"],
            "interpretation": result["interpretation"],
        }

        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
