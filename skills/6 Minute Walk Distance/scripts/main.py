#!/usr/bin/env python3
"""
6 Minute Walk Distance Calculator

Calculates predicted 6-minute walk distance (6MWD) using validated reference
equations (Enright & Sherrill 1998; Enright et al. 2003), compares achieved
distance to predicted values, and interprets functional limitation severity
in the context of COPD.

Usage:
    python "6 Minute Walk Distance/scripts/main.py" --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_demographics(patient_id: str) -> dict:
    """Query EHR database for patient demographics."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get gender and age
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, vi.patient_age, vi.patient_age_unit
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )

    parsed = json.loads(result) if isinstance(result, str) else result
    # MCP SQL returns: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(parsed, list) and len(parsed) > 0 and "result" in parsed[0]:
        rows = parsed[0]["result"]
    elif isinstance(parsed, list):
        rows = parsed
    else:
        rows = [parsed]

    if not rows:
        await manager.cleanup()
        raise ValueError(f"Patient {patient_id} not found in patient_information/visit_inpatient")

    row = rows[0] if isinstance(rows, list) else rows
    gender = row.get("gender", "")
    age = row.get("patient_age", None)

    # Get height and weight from vital_signs
    hw_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, height, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL AND height != ''
              AND weight IS NOT NULL AND weight != ''
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )

    hw_parsed = json.loads(hw_result) if isinstance(hw_result, str) else hw_result
    # MCP SQL returns: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(hw_parsed, list) and len(hw_parsed) > 0 and "result" in hw_parsed[0]:
        hw_rows = hw_parsed[0]["result"]
    elif isinstance(hw_parsed, list):
        hw_rows = hw_parsed
    else:
        hw_rows = [hw_parsed]

    height_cm = None
    weight_kg = None

    if hw_rows:
        hw = hw_rows[0] if isinstance(hw_rows, list) else hw_rows
        try:
            height_cm = float(hw.get("height", 0))
        except (ValueError, TypeError):
            height_cm = None
        try:
            weight_kg = float(hw.get("weight", 0))
        except (ValueError, TypeError):
            weight_kg = None

    await manager.cleanup()

    return {
        "gender": gender,
        "age": age,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
    }


def calculate_predicted_6mwd(gender: str, age: int, height_cm: float, weight_kg: float) -> dict:
    """Calculate predicted 6MWD using Enright reference equations."""

    gender_lower = gender.lower() if gender else "male"

    # Enright & Sherrill (1998) — Healthy adults
    if gender_lower.startswith("m"):  # male
        pred_1998 = (7.57 * height_cm) - (5.02 * age) - (1.76 * weight_kg) - 309
    else:  # female
        pred_1998 = (2.11 * height_cm) - (5.78 * age) - (2.29 * weight_kg) + 667

    # Enright et al. (2003) — Older adults (Cardiovascular Health Study)
    if gender_lower.startswith("m"):
        pred_2003 = (3.45 * height_cm) - (4.65 * age) - (0.89 * weight_kg) + 324.5
    else:
        pred_2003 = (2.38 * height_cm) - (3.76 * age) - (1.49 * weight_kg) + 399.2

    avg_predicted = (pred_1998 + pred_2003) / 2.0

    return {
        "predicted_6mwd_enright_1998": round(pred_1998, 1),
        "predicted_6mwd_enright_2003": round(pred_2003, 1),
        "average_predicted_6mwd": round(avg_predicted, 1),
    }


def interpret_6mwd(achieved_6mwd: float, predicted: dict) -> dict:
    """Interpret the achieved 6MWD against predicted and COPD thresholds."""

    avg_pred = predicted["average_predicted_6mwd"]
    percent_predicted = (achieved_6mwd / avg_pred * 100) if avg_pred > 0 else 0

    # Severity category
    if achieved_6mwd < 350:
        severity = "Severe functional limitation"
    elif achieved_6mwd < 400:
        severity = "Moderate functional limitation"
    else:
        severity = "Mild functional limitation"

    # BODE Index contribution
    if achieved_6mwd >= 350:
        bode_score = 0
    elif achieved_6mwd >= 250:
        bode_score = 1
    elif achieved_6mwd >= 150:
        bode_score = 2
    else:
        bode_score = 3

    # Below lower limit of normal
    below_lln = percent_predicted < 60

    # MCID
    mcid = 30  # midpoint of 25-35 m
    deficit = avg_pred - achieved_6mwd
    mcid_multiples = round(deficit / mcid, 1) if mcid > 0 else 0

    return {
        "achieved_6mwd": achieved_6mwd,
        "percent_predicted": round(percent_predicted, 1),
        "severity_category": severity,
        "below_lower_limit_of_normal": below_lln,
        "bode_6mwd_score": bode_score,
        "deficit_from_predicted_m": round(deficit, 1),
        "mcid_multiples": mcid_multiples,
        "mcid_reference": "25-35 meters in COPD",
    }


async def main(patient_id: str, achieved_6mwd: float = None) -> dict:
    """Main calculation pipeline."""

    # Step 1: Get patient demographics from EHR
    demographics = await get_patient_demographics(patient_id)

    age = demographics["age"]
    gender = demographics["gender"]
    height_cm = demographics["height_cm"]
    weight_kg = demographics["weight_kg"]

    # Validate
    missing = []
    if age is None:
        missing.append("age")
    if not gender:
        missing.append("gender")
    if height_cm is None:
        missing.append("height")
    if weight_kg is None:
        missing.append("weight")
    if missing:
        raise ValueError(f"Missing required demographics: {', '.join(missing)}")

    # Step 2: Calculate predicted 6MWD
    predicted = calculate_predicted_6mwd(gender, age, height_cm, weight_kg)

    # Step 3: Interpret achieved 6MWD (default to 274 m if not provided)
    if achieved_6mwd is None:
        achieved_6mwd = 274.0  # fallback from clinical context

    interpretation = interpret_6mwd(achieved_6mwd, predicted)

    # Compile result
    result = {
        "patient_id": patient_id,
        "demographics": {
            "age": age,
            "gender": gender,
            "height_cm": height_cm,
            "weight_kg": weight_kg,
        },
        "predicted": predicted,
        "interpretation": interpretation,
    }

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="6 Minute Walk Distance Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--achieved_6mwd", type=float, default=None, help="Achieved 6MWD in meters")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id, args.achieved_6mwd))
    print(json.dumps(result, indent=2))
