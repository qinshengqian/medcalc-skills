#!/usr/bin/env python3
"""
Lansky Play-Performance Scale for Pediatric Functional Status

Uses parent description of child's activity to assess functional status
in children <16 years old. Maps clinical indicators to Lansky score (0-100).

Lansky Scale:
  100: Fully active, normal
   90: Minor restrictions in strenuous physical activity
   80: Active, but gets tired more quickly
   70: Greater restriction of play and less time spent in play activity
   60: Up and around, but active play minimal; keeps busy with quieter activities
   50: Lying around much of the day, but gets dressed; no active playing, participates in quiet play
   40: Mainly in bed; participates in quiet activities
   30: Bedbound; needing assistance even for quiet play
   20: Sleeping often; play entirely limited to very passive activities
   10: Doesn't play; does not get out of bed
    0: Unresponsive
"""

import os
import sys
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


# Lansky scale definitions
LANSKY_SCALE = {
    100: "Fully active, normal",
    90: "Minor restrictions in strenuous physical activity",
    80: "Active, but gets tired more quickly",
    70: "Greater restriction of play and less time spent in play activity",
    60: "Up and around, but active play minimal; keeps busy by being involved in quieter activities",
    50: "Lying around much of the day, but gets dressed; no active playing, participates in all quiet play and activities",
    40: "Mainly in bed; participates in quiet activities",
    30: "Bedbound; needing assistance even for quiet play",
    20: "Sleeping often; play entirely limited to very passive activities",
    10: "Doesn't play; does not get out of bed",
    0: "Unresponsive"
}


def parse_mcp_result(result) -> list:
    """Parse MCP execute result into a list of records.

    MCP returns a JSON string like: [{"sql_id": 0, "result": [...records...]}]
    We need to extract the inner 'result' list.
    """
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            return result[0]["result"]
        return result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            if isinstance(parsed, dict) and "result" in parsed:
                return parsed["result"]
            return [parsed]
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, list):
                return inner
            return [inner]
        return [result]
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient clinical data relevant to Lansky scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM patient_information WHERE patient_id = '{patient_id}'"}
    )
    patient_info = parse_mcp_result(patient_result)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM diagnostic_record WHERE patient_id = '{patient_id}'"}
    )
    diag_info = parse_mcp_result(diag_result)

    # Query visit records for clinical context
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM visit_inpatient WHERE patient_id = '{patient_id}'"}
    )
    visit_info = parse_mcp_result(visit_result)

    # Query vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM vital_signs WHERE patient_id = '{patient_id}'"}
    )
    vs_info = parse_mcp_result(vs_result)

    await manager.cleanup()

    return {
        "patient_info": patient_info,
        "diagnostic_records": diag_info,
        "visit_records": visit_info,
        "vital_signs": vs_info
    }


def determine_lansky_score(patient_data: dict) -> tuple:
    """
    Determine Lansky Play-Performance score based on clinical indicators.

    Key indicators:
    - Diagnostic records (low weight-for-length, failure to thrive, etc.)
    - Visit major diagnosis (growth concern, decreased stamina)
    - Vital signs (weight, height proportions)
    - Clinical observations (fatigue, reduced subcutaneous fat)

    Returns:
        tuple: (lansky_score, functional_category)
    """
    # Extract diagnostic information
    diagnoses = patient_data.get("diagnostic_records", [])
    diagnosis_names = [d.get("diagnosis_name", "").lower() for d in diagnoses] if diagnoses else []

    # Extract visit information
    visits = patient_data.get("visit_records", [])
    major_diagnosis = ""
    if visits:
        major_diagnosis = visits[0].get("major_diagnosis", "").lower() if visits else ""

    # Clinical indicator scoring
    fatigue_indicators = 0

    # Check for decreased stamina / easy fatigability
    if any(kw in major_diagnosis for kw in ["decreased stamina", "fatigue", "tires easily", "decreased activity"]):
        fatigue_indicators += 1

    # Check for low weight / undernutrition
    if any(kw in " ".join(diagnosis_names) for kw in ["low weight", "underweight", "failure to thrive", "malnutrition", "undernutrition"]):
        fatigue_indicators += 1

    # Check for growth concerns
    if any(kw in major_diagnosis for kw in ["growth concern", "growth failure", "poor growth"]):
        fatigue_indicators += 1

    # Determine Lansky score based on clinical picture
    #
    # If child is fully active with no restrictions -> 100
    # If minor restrictions in strenuous activity only -> 90
    # If active but tires more quickly -> 80
    # If greater restriction of play, less time in play -> 70
    # If up and around but active play minimal -> 60
    # Below 60 indicates increasingly severe impairment

    if fatigue_indicators >= 1 and any(kw in major_diagnosis for kw in ["decreased stamina", "tires easily"]):
        # Child is active but fatigues more quickly -> Lansky 80
        lansky_score = 80
    elif fatigue_indicators >= 2:
        # Multiple nutritional/metabolic concerns affecting activity -> Lansky 70
        lansky_score = 70
    elif fatigue_indicators >= 1:
        # Some concern but primarily nutritional -> Lansky 80
        lansky_score = 80
    elif any(kw in " ".join(diagnosis_names) for kw in ["low weight", "underweight"]):
        # Low weight but no reported functional impact -> Lansky 90
        lansky_score = 90
    else:
        # No functional concerns identified -> Lansky 100
        lansky_score = 100

    functional_category = LANSKY_SCALE.get(lansky_score, "Unknown")
    return lansky_score, functional_category


async def main():
    parser = argparse.ArgumentParser(description="Lansky Play-Performance Scale Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data from EHR
    patient_data = await get_patient_data(patient_id)

    # Determine Lansky score
    lansky_score, functional_category = determine_lansky_score(patient_data)

    # Output results
    result = {
        "patient_id": patient_id,
        "lansky_score": lansky_score,
        "functional_category": functional_category,
        "interpretation": None
    }

    if lansky_score >= 80:
        result["interpretation"] = "Mild functional impairment: child is active but may fatigue more quickly than peers. Consider nutritional optimization and monitoring."
    elif lansky_score >= 60:
        result["interpretation"] = "Moderate functional impairment: play activity is noticeably restricted. Further evaluation for underlying causes is warranted."
    elif lansky_score >= 40:
        result["interpretation"] = "Severe functional impairment: child is predominantly sedentary. Urgent evaluation and intervention recommended."
    else:
        result["interpretation"] = "Very severe impairment: child is essentially non-functional. Immediate intervention required."

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
