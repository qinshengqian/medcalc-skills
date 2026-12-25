#!/usr/bin/env python3
"""
Respiratory Distress Observation Scale (RDOS) Calculator

Quantifies respiratory distress in patients unable to self-report symptoms.
Uses observable clinical signs: heart rate, respiratory rate, restlessness,
paradoxical breathing, accessory muscle use, grunting, nasal flaring, and look of fear.

Usage:
    python main.py --patient_id <PATIENT_ID>
    python main.py --patient_id <PATIENT_ID> --paradoxical_breathing 2 --accessory_muscle_use 2 --grunting 2 --nasal_flaring 2
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch vital signs and examination reports from EHR for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs
    vitals_query = f"""
    SELECT heart_rate, breathe, pulse, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    ORDER BY measure_time DESC
    LIMIT 5;
    """

    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_query}
    )

    # Query examination reports for respiratory distress signs
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, summary_note,
           medical_history, clinic_diag_name, exam_type, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    LIMIT 10;
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    await manager.cleanup()

    # Parse results
    vitals_data = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result
    exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result

    return {"vitals": vitals_data, "exams": exam_data}


def parse_heart_rate(vitals_data: list) -> int:
    """Extract the most recent heart rate from vital signs."""
    for record in vitals_data:
        hr = record.get("heart_rate") or record.get("pulse")
        if hr is not None:
            try:
                return int(float(str(hr).strip()))
            except (ValueError, TypeError):
                continue
    return None


def parse_respiratory_rate(vitals_data: list) -> int:
    """Extract the most recent respiratory rate from vital signs."""
    for record in vitals_data:
        rr = record.get("breathe")
        if rr is not None:
            try:
                return int(float(str(rr).strip()))
            except (ValueError, TypeError):
                continue
    return None


def search_clinical_text(exam_data: list, keywords: list) -> bool:
    """Search examination reports for keywords indicating a clinical sign."""
    text_fields = ["exam_findings", "exam_conclusion", "intact_exam_report",
                   "summary_note", "medical_history", "clinic_diag_name"]
    for record in exam_data:
        for field in text_fields:
            text = record.get(field, "") or ""
            text_lower = text.lower()
            for keyword in keywords:
                if keyword.lower() in text_lower:
                    return True
    return False


def assess_restlessness(exam_data: list) -> int:
    """Assess restlessness from clinical text. Returns 0, 1, or 2."""
    if search_clinical_text(exam_data, ["agitat", "restless", "frequent movement"]):
        return 2
    if search_clinical_text(exam_data, ["occasional movement", "slight movement"]):
        return 1
    return 0


def assess_paradoxical_breathing(exam_data: list) -> int:
    """Assess paradoxical breathing from clinical text. Returns 0 or 2."""
    if search_clinical_text(exam_data, ["paradoxical", "abdomen moves in", "abdominal paradox"]):
        return 2
    return 0


def assess_accessory_muscle_use(exam_data: list) -> int:
    """Assess accessory muscle use from clinical text. Returns 0, 1, or 2."""
    if search_clinical_text(exam_data, ["pronounced accessory", "pronounced rise", "marked accessory",
                                        "significant accessory muscle"]):
        return 2
    if search_clinical_text(exam_data, ["accessory muscle", "clavicle rise", "intercostal",
                                        "retraction", "retracting"]):
        return 1
    return 0


def assess_grunting(exam_data: list) -> int:
    """Assess grunting from clinical text. Returns 0 or 2."""
    if search_clinical_text(exam_data, ["grunting", "grunt", "end-expiratory sound"]):
        return 2
    return 0


def assess_nasal_flaring(exam_data: list) -> int:
    """Assess nasal flaring from clinical text. Returns 0 or 2."""
    if search_clinical_text(exam_data, ["nasal flaring", "flaring", "nare"]):
        return 2
    return 0


def assess_look_of_fear(exam_data: list) -> int:
    """Assess look of fear from clinical text. Returns 0 or 2."""
    if search_clinical_text(exam_data, ["look of fear", "fearful", "terrified", "anxious",
                                        "eyes wide", "brow furrowed"]):
        return 2
    return 0


def calculate_rdos(heart_rate: int, respiratory_rate: int, restlessness: int,
                   paradoxical_breathing: int, accessory_muscle_use: int,
                   grunting: int, nasal_flaring: int, look_of_fear: int) -> dict:
    """Calculate the RDOS score based on all components."""
    # Heart rate scoring
    if heart_rate is not None:
        if heart_rate < 90:
            hr_score = 0
        elif 90 <= heart_rate <= 109:
            hr_score = 1
        else:
            hr_score = 2
    else:
        hr_score = 0

    # Respiratory rate scoring
    if respiratory_rate is not None:
        if respiratory_rate <= 18:
            rr_score = 0
        elif 19 <= respiratory_rate <= 30:
            rr_score = 1
        else:
            rr_score = 2
    else:
        rr_score = 0

    total_score = (hr_score + rr_score + restlessness + paradoxical_breathing +
                   accessory_muscle_use + grunting + nasal_flaring + look_of_fear)

    # Interpretation
    if total_score >= 8:
        severity = "Severe respiratory distress - urgent intervention required"
    elif total_score >= 4:
        severity = "Moderate to severe respiratory distress - consider intervention"
    elif total_score >= 3:
        severity = "Borderline respiratory distress - monitor closely"
    else:
        severity = "No significant respiratory distress"

    components = {
        "heart_rate": {"value": heart_rate, "score": hr_score},
        "respiratory_rate": {"value": respiratory_rate, "score": rr_score},
        "restlessness": {"score": restlessness},
        "paradoxical_breathing": {"score": paradoxical_breathing},
        "accessory_muscle_use": {"score": accessory_muscle_use},
        "grunting": {"score": grunting},
        "nasal_flaring": {"score": nasal_flaring},
        "look_of_fear": {"score": look_of_fear}
    }

    return {
        "rdos_score": total_score,
        "severity": severity,
        "components": components
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate RDOS for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    # Optional bedside observation overrides (take priority over EHR-derived values)
    parser.add_argument("--restlessness", type=int, choices=[0, 1, 2],
                        help="Restlessness: 0=None, 1=Occasional, 2=Frequent")
    parser.add_argument("--paradoxical_breathing", type=int, choices=[0, 2],
                        help="Paradoxical breathing: 0=Absent, 2=Present")
    parser.add_argument("--accessory_muscle_use", type=int, choices=[0, 1, 2],
                        help="Accessory muscle use: 0=None, 1=Slight, 2=Pronounced")
    parser.add_argument("--grunting", type=int, choices=[0, 2],
                        help="Grunting: 0=Absent, 2=Present")
    parser.add_argument("--nasal_flaring", type=int, choices=[0, 2],
                        help="Nasal flaring: 0=Absent, 2=Present")
    parser.add_argument("--look_of_fear", type=int, choices=[0, 2],
                        help="Look of fear: 0=Absent, 2=Present")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    vitals_data = data.get("vitals", [])
    exam_data = data.get("exams", [])

    # Parse vital signs
    heart_rate = parse_heart_rate(vitals_data)
    respiratory_rate = parse_respiratory_rate(vitals_data)

    # Parse SQL result format
    if isinstance(vitals_data, list) and len(vitals_data) > 0:
        first = vitals_data[0]
        if isinstance(first, dict) and "result" in first:
            parsed_vitals = json.loads(first["result"]) if isinstance(first["result"], str) else first["result"]
            heart_rate = parse_heart_rate(parsed_vitals)
            respiratory_rate = parse_respiratory_rate(parsed_vitals)

    if isinstance(exam_data, list) and len(exam_data) > 0:
        first = exam_data[0]
        if isinstance(first, dict) and "result" in first:
            parsed_exams = json.loads(first["result"]) if isinstance(first["result"], str) else first["result"]
        else:
            parsed_exams = exam_data
    else:
        parsed_exams = exam_data

    # Assess observational components from clinical text (EHR-derived baseline)
    ehr_restlessness = assess_restlessness(parsed_exams if isinstance(parsed_exams, list) else [])
    ehr_paradoxical = assess_paradoxical_breathing(parsed_exams if isinstance(parsed_exams, list) else [])
    ehr_accessory = assess_accessory_muscle_use(parsed_exams if isinstance(parsed_exams, list) else [])
    ehr_grunting = assess_grunting(parsed_exams if isinstance(parsed_exams, list) else [])
    ehr_nasal = assess_nasal_flaring(parsed_exams if isinstance(parsed_exams, list) else [])
    ehr_fear = assess_look_of_fear(parsed_exams if isinstance(parsed_exams, list) else [])

    # CLI arguments override EHR-derived values when provided
    restlessness = args.restlessness if args.restlessness is not None else ehr_restlessness
    paradoxical_breathing = args.paradoxical_breathing if args.paradoxical_breathing is not None else ehr_paradoxical
    accessory_muscle_use = args.accessory_muscle_use if args.accessory_muscle_use is not None else ehr_accessory
    grunting = args.grunting if args.grunting is not None else ehr_grunting
    nasal_flaring = args.nasal_flaring if args.nasal_flaring is not None else ehr_nasal
    look_of_fear = args.look_of_fear if args.look_of_fear is not None else ehr_fear

    # Calculate RDOS
    result = calculate_rdos(
        heart_rate=heart_rate,
        respiratory_rate=respiratory_rate,
        restlessness=restlessness,
        paradoxical_breathing=paradoxical_breathing,
        accessory_muscle_use=accessory_muscle_use,
        grunting=grunting,
        nasal_flaring=nasal_flaring,
        look_of_fear=look_of_fear
    )

    # Add data source metadata
    result["data_sources"] = {
        "heart_rate": "EHR vital_signs" if heart_rate is not None else "Not available",
        "respiratory_rate": "EHR vital_signs" if respiratory_rate is not None else "Not available",
        "restlessness": "CLI override" if args.restlessness is not None else "EHR exam text",
        "paradoxical_breathing": "CLI override" if args.paradoxical_breathing is not None else "EHR exam text",
        "accessory_muscle_use": "CLI override" if args.accessory_muscle_use is not None else "EHR exam text",
        "grunting": "CLI override" if args.grunting is not None else "EHR exam text",
        "nasal_flaring": "CLI override" if args.nasal_flaring is not None else "EHR exam text",
        "look_of_fear": "CLI override" if args.look_of_fear is not None else "EHR exam text"
    }

    # Output results
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())