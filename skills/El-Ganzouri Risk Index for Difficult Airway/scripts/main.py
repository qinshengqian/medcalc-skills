#!/usr/bin/env python3
"""
El-Ganzouri Risk Index (EGRI) for Difficult Airway Calculator

Calculates the EGRI score based on 7 multivariate predictors of difficult intubation.
Data is retrieved from the EHR database using MCP SQL queries.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database for EGRI calculation."""

    # Query examination_report for airway assessment findings
    exam_query = f"""
    SELECT exam_findings, medical_history, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND exam_type ILIKE '%airway%'
    ORDER BY exam_time DESC
    LIMIT 1;
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query vital_signs for weight
    vital_query = f"""
    SELECT weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 1;
    """

    vital_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vital_query}
    )

    # Query anethesia_record for weight and prior airway history
    anesthesia_query = f"""
    SELECT weight, preoperative_diagnosis, tracheal_intubation_type
    FROM anethesia_record
    WHERE patient_id = '{patient_id}'
    ORDER BY anesthesia_start_time DESC
    LIMIT 1;
    """

    anesthesia_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": anesthesia_query}
    )

    return {
        "exam": exam_result,
        "vitals": vital_result,
        "anesthesia": anesthesia_result
    }


def parse_exam_findings(exam_findings: str) -> dict:
    """Parse airway exam findings text to extract EGRI parameters."""
    params = {}

    if not exam_findings:
        return params

    # Parse Mallampati class - IV must come before I{1,4} to avoid matching 'I' from 'IV'
    mallampati_match = re.search(r"Mallampati\s+class\s+(IV|I{1,3})", exam_findings, re.IGNORECASE)
    if mallampati_match:
        params["mallampati_class"] = mallampati_match.group(1).upper()

    # Parse mouth opening / inter-incisor distance
    mouth_match = re.search(r"(?:inter-incisor\s+distance|Mouth\s+opening)\s+([\d.]+)\s*cm", exam_findings, re.IGNORECASE)
    if mouth_match:
        params["mouth_opening_cm"] = float(mouth_match.group(1))
    elif re.search(r"Mouth\s+opening\s*<\s*[34]\s*cm", exam_findings, re.IGNORECASE):
        # If only stated as <3 or <4 cm, flag as limited
        params["mouth_opening_cm"] = 2.0  # conservative default

    # Parse thyromental distance
    tmd_match = re.search(r"[Tt]hyromental\s+distance\s+([\d.]+)\s*cm", exam_findings)
    if tmd_match:
        params["thyromental_distance_cm"] = float(tmd_match.group(1))

    # Parse neck mobility
    neck_match = re.search(r"[Nn]eck\s+mobility[^.]*?(?:approximately|about|approx\.?)\s*([\d.]+)\s*degrees?", exam_findings)
    if neck_match:
        params["neck_movement_degrees"] = float(neck_match.group(1))
    else:
        # Broader pattern
        neck_match2 = re.search(r"(?:flexion|extension|mobility)[^.]*?([\d.]+)\s*degrees?", exam_findings, re.IGNORECASE)
        if neck_match2:
            params["neck_movement_degrees"] = float(neck_match2.group(1))

    # Parse prognath / jaw protrusion
    if re.search(r"unable\s+to\s+advance\s+lower\s+(?:incisors|jaw)", exam_findings, re.IGNORECASE):
        params["ability_to_prognath"] = False
    elif re.search(r"no\s+effective\s+prognath", exam_findings, re.IGNORECASE):
        params["ability_to_prognath"] = False
    elif re.search(r"(?:can|able\s+to)\s+(?:advance|protrude|prognath)", exam_findings, re.IGNORECASE):
        params["ability_to_prognath"] = True

    return params


def parse_medical_history(medical_history: str) -> dict:
    """Parse medical history for prior difficult intubation."""
    params = {}

    if not medical_history:
        params["history_difficult_intubation"] = "None"
        return params

    history_lower = medical_history.lower()

    if re.search(r"difficult\s+intubation", history_lower) and not re.search(r"no\s+(?:\w+\s+)*difficult\s+intubation", history_lower):
        if re.search(r"(?:possible|possible|questionable|maybe|uncertain)", history_lower):
            params["history_difficult_intubation"] = "Questionable"
        else:
            params["history_difficult_intubation"] = "Definite"
    else:
        params["history_difficult_intubation"] = "None"

    return params


def calculate_egri(
    mouth_opening_cm: float,
    thyromental_distance_cm: float,
    mallampati_class: str,
    neck_movement_degrees: float,
    ability_to_prognath: bool,
    weight_kg: float,
    history_difficult_intubation: str
) -> dict:
    """
    Calculate the El-Ganzouri Risk Index (EGRI) score.

    Returns dict with total score, component scores, and risk category.
    """
    components = {}

    # 1. Mouth opening
    if mouth_opening_cm >= 4:
        components["mouth_opening"] = {"value": mouth_opening_cm, "points": 0, "criteria": ">=4 cm"}
    else:
        components["mouth_opening"] = {"value": mouth_opening_cm, "points": 1, "criteria": "<4 cm"}

    # 2. Thyromental distance
    if thyromental_distance_cm > 6.5:
        components["thyromental_distance"] = {"value": thyromental_distance_cm, "points": 0, "criteria": ">6.5 cm"}
    elif 6.0 <= thyromental_distance_cm <= 6.5:
        components["thyromental_distance"] = {"value": thyromental_distance_cm, "points": 1, "criteria": "6.0-6.5 cm"}
    else:
        components["thyromental_distance"] = {"value": thyromental_distance_cm, "points": 2, "criteria": "<6.0 cm"}

    # 3. Modified Mallampati Classification
    if mallampati_class == "I":
        components["mallampati_class"] = {"value": mallampati_class, "points": 0, "criteria": "Class I"}
    elif mallampati_class == "II":
        components["mallampati_class"] = {"value": mallampati_class, "points": 1, "criteria": "Class II"}
    elif mallampati_class in ["III", "IV"]:
        components["mallampati_class"] = {"value": mallampati_class, "points": 2, "criteria": f"Class {mallampati_class}"}
    else:
        components["mallampati_class"] = {"value": mallampati_class, "points": 0, "criteria": "Unknown"}

    # 4. Neck movement
    if neck_movement_degrees > 90:
        components["neck_movement"] = {"value": neck_movement_degrees, "points": 0, "criteria": ">90 degrees"}
    elif 80 <= neck_movement_degrees <= 90:
        components["neck_movement"] = {"value": neck_movement_degrees, "points": 1, "criteria": "80-90 degrees"}
    else:
        components["neck_movement"] = {"value": neck_movement_degrees, "points": 2, "criteria": "<80 degrees"}

    # 5. Ability to prognath
    if ability_to_prognath:
        components["ability_to_prognath"] = {"value": "Yes", "points": 0, "criteria": "Able to prognath"}
    else:
        components["ability_to_prognath"] = {"value": "No", "points": 1, "criteria": "Unable to prognath"}

    # 6. Weight
    if weight_kg < 90:
        components["weight"] = {"value": weight_kg, "points": 0, "criteria": "<90 kg"}
    elif 90 <= weight_kg <= 110:
        components["weight"] = {"value": weight_kg, "points": 1, "criteria": "90-110 kg"}
    else:
        components["weight"] = {"value": weight_kg, "points": 2, "criteria": ">110 kg"}

    # 7. History of difficult intubation
    if history_difficult_intubation == "None":
        components["history_difficult_intubation"] = {"value": "None", "points": 0, "criteria": "No history"}
    elif history_difficult_intubation == "Questionable":
        components["history_difficult_intubation"] = {"value": "Questionable", "points": 1, "criteria": "Questionable history"}
    else:
        components["history_difficult_intubation"] = {"value": "Definite", "points": 2, "criteria": "Definite history"}

    # Calculate total score
    total_score = sum(comp["points"] for comp in components.values())

    # Determine risk category
    if total_score <= 3:
        risk_category = "Low"
    elif total_score <= 7:
        risk_category = "Intermediate"
    else:
        risk_category = "High"

    return {
        "egri_score": total_score,
        "risk_category": risk_category,
        "components": components
    }


def extract_result_text(result) -> str:
    """Extract text from MCP result object."""
    if isinstance(result, str):
        return result
    elif isinstance(result, dict):
        if "result" in result:
            return result["result"]
        return json.dumps(result)
    elif isinstance(result, list):
        return json.dumps(result)
    return str(result)


def parse_sql_results(result_text: str) -> list:
    """Parse SQL query results from MCP output."""
    try:
        data = json.loads(result_text)
        if isinstance(data, list) and len(data) > 0:
            # Check if it's wrapped in a result field
            if "result" in data[0]:
                inner_raw = data[0]["result"]
                # Handle case where result is already parsed (list/dict)
                if isinstance(inner_raw, list):
                    return inner_raw
                elif isinstance(inner_raw, dict):
                    return [inner_raw]
                elif isinstance(inner_raw, str):
                    inner = json.loads(inner_raw)
                    if isinstance(inner, list):
                        return inner
                    return [inner]
            return data
        return data if isinstance(data, list) else [data]
    except (json.JSONDecodeError, KeyError, IndexError):
        return []


def get_weight(vitals_data: list, anesthesia_data: list) -> float:
    """Extract weight from vitals or anesthesia records."""
    # Try vitals first
    for record in vitals_data:
        if isinstance(record, dict) and record.get("weight"):
            try:
                return float(record["weight"])
            except (ValueError, TypeError):
                pass

    # Try anesthesia records
    for record in anesthesia_data:
        if isinstance(record, dict) and record.get("weight"):
            try:
                return float(record["weight"])
            except (ValueError, TypeError):
                pass

    return 0.0


async def main():
    parser = argparse.ArgumentParser(description="Calculate El-Ganzouri Risk Index (EGRI)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        raw_data = await fetch_patient_data(manager, patient_id)

        # Parse examination findings
        exam_text = extract_result_text(raw_data["exam"])
        exam_records = parse_sql_results(exam_text)

        exam_findings = ""
        medical_history = ""
        if exam_records and isinstance(exam_records, list):
            first_record = exam_records[0] if len(exam_records) > 0 else {}
            if isinstance(first_record, dict):
                # Could be nested under result key
                if "result" in first_record:
                    inner_raw = first_record["result"]
                    if isinstance(inner_raw, list) and len(inner_raw) > 0:
                        first_record = inner_raw[0]
                    elif isinstance(inner_raw, dict):
                        first_record = inner_raw
                    elif isinstance(inner_raw, str):
                        inner = parse_sql_results(inner_raw)
                        if inner:
                            first_record = inner[0] if isinstance(inner, list) else inner
                exam_findings = first_record.get("exam_findings", "")
                medical_history = first_record.get("medical_history", "")

        # Parse vitals for weight
        vitals_text = extract_result_text(raw_data["vitals"])
        vitals_records = parse_sql_results(vitals_text)

        # Parse anesthesia records
        anesthesia_text = extract_result_text(raw_data["anesthesia"])
        anesthesia_records = parse_sql_results(anesthesia_text)

        # Extract weight
        weight_kg = get_weight(vitals_records, anesthesia_records)

        # Parse airway exam parameters
        airway_params = parse_exam_findings(exam_findings)
        history_params = parse_medical_history(medical_history)

        # Set defaults for missing values
        mouth_opening_cm = airway_params.get("mouth_opening_cm", 3.0)
        thyromental_distance_cm = airway_params.get("thyromental_distance_cm", 6.5)
        mallampati_class = airway_params.get("mallampati_class", "I")
        neck_movement_degrees = airway_params.get("neck_movement_degrees", 90.0)
        ability_to_prognath = airway_params.get("ability_to_prognath", True)
        history_difficult_intubation = history_params.get("history_difficult_intubation", "None")

        # Calculate EGRI
        result = calculate_egri(
            mouth_opening_cm=mouth_opening_cm,
            thyromental_distance_cm=thyromental_distance_cm,
            mallampati_class=mallampati_class,
            neck_movement_degrees=neck_movement_degrees,
            ability_to_prognath=ability_to_prognath,
            weight_kg=weight_kg,
            history_difficult_intubation=history_difficult_intubation
        )

        # Output results
        print("=" * 60)
        print("EL-GANZOURI RISK INDEX (EGRI) FOR DIFFICULT AIRWAY")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("COMPONENT SCORES:")
        print("-" * 40)
        for comp_name, comp_data in result["components"].items():
            print(f"  {comp_name}: {comp_data['value']} -> {comp_data['points']} point(s) [{comp_data['criteria']}]")
        print("-" * 40)
        print(f"\nTOTAL EGRI SCORE: {result['egri_score']} / 12")
        print(f"RISK CATEGORY: {result['risk_category']}")
        print()
        if result["risk_category"] == "High":
            print("CLINICAL RECOMMENDATION: High risk - Strongly consider")
            print("  video-assisted laryngoscopy, awake intubation, or advanced")
            print("  airway techniques. Ensure difficult airway equipment is")
            print("  immediately available. Consider calling for help.")
        elif result["risk_category"] == "Intermediate":
            print("CLINICAL RECOMMENDATION: Intermediate risk - Consider")
            print("  video-assisted laryngoscopy. Have backup airway equipment")
            print("  available.")
        else:
            print("CLINICAL RECOMMENDATION: Low risk - Standard airway")
            print("  management typically appropriate.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())