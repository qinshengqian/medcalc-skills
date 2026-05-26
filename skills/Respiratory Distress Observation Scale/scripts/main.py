#!/usr/bin/env python3
"""
Respiratory Distress Observation Scale (RDOS) Calculator

Quantifies respiratory distress in patients unable to self-report symptoms.
Uses observable clinical signs: heart rate, respiratory rate, restlessness,
paradoxical breathing, accessory muscle use, grunting, nasal flaring, and look of fear.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


def compute_rdos(heart_rate, respiratory_rate, restlessness, paradoxical_breathing,
                 accessory_muscle_use, grunting, nasal_flaring, look_of_fear):
    """
    Compute the RDOS score based on clinical observations.
    
    Parameters (all should be integer scores as per RDOS criteria):
        heart_rate: <90=0, 90-109=1, >=110=2
        respiratory_rate: <=18=0, 19-30=1, >30=2
        restlessness: 0=None, 1=Occasional slight, 2=Frequent
        paradoxical_breathing: 0=None, 2=Present
        accessory_muscle_use: 0=None, 1=Slight rise, 2=Pronounced rise
        grunting: 0=None, 2=Present
        nasal_flaring: 0=None, 2=Present
        look_of_fear: 0=None, 2=Present
    
    Returns:
        dict with rdos_score and severity interpretation
    """
    # Score heart rate
    if heart_rate is not None:
        if heart_rate < 90:
            hr_score = 0
        elif 90 <= heart_rate <= 109:
            hr_score = 1
        else:
            hr_score = 2
    else:
        hr_score = 0

    # Score respiratory rate
    if respiratory_rate is not None:
        if respiratory_rate <= 18:
            rr_score = 0
        elif 19 <= respiratory_rate <= 30:
            rr_score = 1
        else:
            rr_score = 2
    else:
        rr_score = 0

    # Sum all component scores
    total_score = (
        hr_score +
        rr_score +
        (restlessness or 0) +
        (paradoxical_breathing or 0) +
        (accessory_muscle_use or 0) +
        (grunting or 0) +
        (nasal_flaring or 0) +
        (look_of_fear or 0)
    )

    # Interpret severity
    if total_score < 3:
        severity = "No significant respiratory distress"
    elif total_score >= 4:
        severity = "Severe respiratory distress - meets criteria for intervention (score >= 4)"
    else:
        severity = "Mild to moderate respiratory distress (score 3)"

    return {
        "rdos_score": total_score,
        "hr_score": hr_score,
        "rr_score": rr_score,
        "restlessness_score": restlessness or 0,
        "paradoxical_breathing_score": paradoxical_breathing or 0,
        "accessory_muscle_use_score": accessory_muscle_use or 0,
        "grunting_score": grunting or 0,
        "nasal_flaring_score": nasal_flaring or 0,
        "look_of_fear_score": look_of_fear or 0,
        "severity": severity
    }


def parse_vital_signs(vitals_data):
    """Extract heart rate and respiratory rate from vital signs data."""
    heart_rate = None
    respiratory_rate = None

    if vitals_data and len(vitals_data) > 0:
        # Use the most recent vital signs entry
        latest = vitals_data[0]
        try:
            heart_rate = int(latest.get("heart_rate", 0)) if latest.get("heart_rate") else None
        except (ValueError, TypeError):
            heart_rate = None
        try:
            respiratory_rate = int(latest.get("breathe", 0)) if latest.get("breathe") else None
        except (ValueError, TypeError):
            respiratory_rate = None

    return heart_rate, respiratory_rate


def parse_exam_findings(exams_data):
    """
    Parse examination reports to extract RDOS-relevant clinical observations.
    
    Searches exam_findings, exam_conclusion, summary_note, and medical_history
    for keywords related to RDOS components.
    """
    restlessness = 0
    paradoxical_breathing = 0
    accessory_muscle_use = 0
    grunting = 0
    nasal_flaring = 0
    look_of_fear = 0

    if not exams_data:
        return restlessness, paradoxical_breathing, accessory_muscle_use, grunting, nasal_flaring, look_of_fear

    # Combine all text fields for keyword searching
    all_text = ""
    for exam in exams_data:
        for field in ["exam_findings", "exam_conclusion", "summary_note", "medical_history",
                      "clinic_diag_name", "intact_exam_report"]:
            if exam.get(field):
                all_text += " " + exam[field].lower()

    # Parse paradoxical breathing (check for negation first)
    if "no paradoxical" in all_text or "without paradoxical" in all_text or "absent paradoxical" in all_text:
        paradoxical_breathing = 0
    elif "paradoxical" in all_text:
        paradoxical_breathing = 2

    # Parse accessory muscle use
    if "no accessory" in all_text or "without accessory" in all_text or "absent accessory" in all_text:
        accessory_muscle_use = 0
    elif "pronounced" in all_text and ("accessory" in all_text or "clavicle" in all_text or "muscle" in all_text):
        accessory_muscle_use = 2
    elif ("slight" in all_text or "mild" in all_text) and ("accessory" in all_text or "clavicle" in all_text or "muscle" in all_text):
        accessory_muscle_use = 1
    elif "accessory" in all_text or "clavicle" in all_text:
        accessory_muscle_use = 2  # default to pronounced if mentioned without qualifier

    # Parse grunting (check for negation first)
    if "no grunt" in all_text or "without grunt" in all_text or "absent grunt" in all_text:
        grunting = 0
    elif "grunt" in all_text:
        grunting = 2

    # Parse nasal flaring (check for negation first)
    if "no nasal" in all_text or "without nasal" in all_text or "no flar" in all_text or "absent flar" in all_text:
        nasal_flaring = 0
    elif "nasal flar" in all_text or "flaring" in all_text:
        nasal_flaring = 2

    # Parse restlessness (check for negation first)
    if "no restless" in all_text or "without restless" in all_text or "calm" in all_text:
        restlessness = 0
    elif "frequent" in all_text and ("restless" in all_text or "agitat" in all_text or "movement" in all_text):
        restlessness = 2
    elif "occasional" in all_text and ("restless" in all_text or "agitat" in all_text or "movement" in all_text):
        restlessness = 1
    elif "restless" in all_text or "agitat" in all_text:
        restlessness = 2  # default to frequent if mentioned without qualifier

    # Parse look of fear (check for negation first)
    if "no fear" in all_text or "without fear" in all_text or "no anxious" in all_text:
        look_of_fear = 0
    elif "fear" in all_text or "terrif" in all_text or "anxious" in all_text:
        look_of_fear = 2

    return restlessness, paradoxical_breathing, accessory_muscle_use, grunting, nasal_flaring, look_of_fear


async def main_async(patient_id):
    """Main async function to compute RDOS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT heart_rate, breathe, measure_time 
                           FROM vital_signs 
                           WHERE patient_id = '{patient_id}' 
                           ORDER BY measure_time DESC 
                           LIMIT 5"""
            }
        )

        # Query examination reports
        exams_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT exam_findings, exam_conclusion, summary_note, 
                           medical_history, clinic_diag_name, intact_exam_report,
                           report_time
                           FROM examination_report 
                           WHERE patient_id = '{patient_id}' 
                           ORDER BY report_time DESC 
                           LIMIT 10"""
            }
        )

        # Parse results
        vitals_data = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result
        exams_data = json.loads(exams_result) if isinstance(exams_result, str) else exams_result

        # Extract rows from query results
        vitals_rows = vitals_data[0].get("result", vitals_data) if isinstance(vitals_data, list) else []
        exams_rows = exams_data[0].get("result", exams_data) if isinstance(exams_data, list) else []

        # Parse vital signs
        heart_rate, respiratory_rate = parse_vital_signs(vitals_rows)

        # Parse exam findings for observational scores
        restlessness, paradoxical_breathing, accessory_muscle_use, grunting, nasal_flaring, look_of_fear = parse_exam_findings(exams_rows)

        # Compute RDOS
        result = compute_rdos(
            heart_rate=heart_rate,
            respiratory_rate=respiratory_rate,
            restlessness=restlessness,
            paradoxical_breathing=paradoxical_breathing,
            accessory_muscle_use=accessory_muscle_use,
            grunting=grunting,
            nasal_flaring=nasal_flaring,
            look_of_fear=look_of_fear
        )

        # Output results
        print(json.dumps({
            "patient_id": patient_id,
            "heart_rate": heart_rate,
            "respiratory_rate": respiratory_rate,
            "rdos_score": result["rdos_score"],
            "component_scores": {
                "heart_rate": result["hr_score"],
                "respiratory_rate": result["rr_score"],
                "restlessness": result["restlessness_score"],
                "paradoxical_breathing": result["paradoxical_breathing_score"],
                "accessory_muscle_use": result["accessory_muscle_use_score"],
                "grunting": result["grunting_score"],
                "nasal_flaring": result["nasal_flaring_score"],
                "look_of_fear": result["look_of_fear_score"]
            },
            "severity": result["severity"]
        }, indent=2))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate RDOS for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()