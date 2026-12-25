#!/usr/bin/env python3
"""
FIBSER Revised Scale Calculator

Frequency, Intensity and Burden of Side Effects Rating Scale (FIBSER) Revised
A 3-item scale assessing medication side effects over the past week.

Items:
  1. Frequency: How much of the time side effects were experienced (0-3)
  2. Intensity: How severe the side effects were (0-3)
  3. Burden: How much side effects interfered with daily activities (0-3)

Total Score = Sum of items (0-9)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from EHR for FIBSER assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for clinical descriptions of side effects
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name, summary_note
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    # Query diagnoses for documented side effect conditions
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query vital signs for supporting clinical context
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT heart_rate, temperature, systolic_pressure, diastolic_pressure,
                   defecate_frequency, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 3
            """
        }
    )

    await manager.cleanup()

    # Parse results - MCP SQL executor returns [{"sql_id": N, "result": [...rows...]}]
    def parse_sql_result(raw):
        if isinstance(raw, str):
            raw = json.loads(raw)
        if isinstance(raw, list) and len(raw) > 0:
            first = raw[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
        return raw if isinstance(raw, list) else []

    exams = parse_sql_result(exam_result)
    diags = parse_sql_result(diag_result)
    vitals = parse_sql_result(vitals_result)

    return {
        "exams": exams,
        "diagnoses": diags,
        "vitals": vitals
    }


def estimate_fibser_scores(data: dict) -> dict:
    """
    Estimate FIBSER scores from clinical documentation.

    When patient self-report is unavailable, scores are estimated from:
    - Symptom persistence and pattern -> Frequency
    - Documented severity descriptors -> Intensity
    - Impact on daily functioning and distress -> Burden

    Scoring:
    Frequency: 0=None of the time, 1=A little of the time, 2=Most of the time, 3=All of the time
    Intensity: 0=None, 1=Mild, 2=Moderate, 3=Severe
    Burden: 0=Not at all, 1=A little, 2=Quite a bit, 3=Very much
    """

    # Extract clinical text from examination reports
    clinical_text = ""
    exam_rows = data.get("exams", [])
    if isinstance(exam_rows, list) and len(exam_rows) > 0:
        for row in exam_rows:
            if isinstance(row, dict):
                for field in ["exam_findings", "exam_conclusion", "medical_history", "clinic_diag_name", "summary_note"]:
                    val = row.get(field, "")
                    if val:
                        clinical_text += " " + str(val).lower()

    # Extract diagnosis names
    diag_names = []
    diag_rows = data.get("diagnoses", [])
    if isinstance(diag_rows, list):
        for row in diag_rows:
            if isinstance(row, dict):
                dn = row.get("diagnosis_name", "")
                if dn:
                    diag_names.append(dn.lower())
                    clinical_text += " " + dn.lower()

    diag_text = " ".join(diag_names)

    # --- Estimate Frequency ---
    # Based on persistence of symptoms and clinician documentation
    frequency = 0

    # Check for indicators of persistent/ongoing side effects
    persistent_indicators = [
        "restlessness", "abnormal movements", "akathisia", "rash", "constipation",
        "pruritic", "distress"
    ]
    persistent_count = sum(1 for ind in persistent_indicators if ind.lower() in clinical_text)

    # Drug-induced conditions with multiple side effects suggest ongoing exposure
    drug_induced_count = sum(1 for dn in diag_names if "drug-induced" in dn or "drug" in dn)

    if persistent_count >= 3 and drug_induced_count >= 1:
        frequency = 2  # Most of the time
    elif persistent_count >= 2:
        frequency = 1  # A little of the time
    elif persistent_count >= 1:
        frequency = 1  # A little of the time
    else:
        frequency = 0  # None of the time

    # --- Estimate Intensity ---
    # Based on documented severity descriptors
    intensity = 0

    if any(term in clinical_text for term in ["severe", "significant", "marked"]):
        intensity = 3  # Severe
    elif any(term in clinical_text for term in ["moderate", "moderate distress"]):
        intensity = 2  # Moderate
    elif any(term in clinical_text for term in ["mild", "minimal", "slight"]):
        intensity = 1  # Mild
    elif persistent_count >= 2:
        # Multiple side effects without severity descriptor default to moderate
        intensity = 2
    elif persistent_count >= 1:
        intensity = 1
    else:
        intensity = 0

    # --- Estimate Burden ---
    # Based on interference with daily life and functional impact
    burden = 0

    if any(term in clinical_text for term in ["very much", "extremely", "unable to", "incapacitating"]):
        burden = 3  # Very much
    elif any(term in clinical_text for term in ["quite a bit", "considerable", "distress"]):
        burden = 2  # Quite a bit
    elif any(term in clinical_text for term in ["somewhat", "some", "a little", "interferes"]):
        burden = 1  # A little
    elif intensity >= 2 and persistent_count >= 2:
        # Moderate intensity with multiple side effects suggests notable burden
        burden = 2
    elif intensity >= 1 and persistent_count >= 1:
        burden = 1
    else:
        burden = 0

    total_score = frequency + intensity + burden

    return {
        "frequency_score": frequency,
        "intensity_score": intensity,
        "burden_score": burden,
        "total_score": total_score,
        "estimation_note": (
            "Scores estimated from clinical documentation. "
            "Direct patient self-report is preferred for FIBSER assessment."
        )
    }


def interpret_fibser(total_score: int) -> str:
    """Provide clinical interpretation based on total FIBSER score."""
    if total_score == 0:
        return "No side effect burden"
    elif total_score <= 3:
        return "Mild side effect burden — monitor and consider supportive measures"
    elif total_score <= 6:
        return "Moderate side effect burden — medication review and dose adjustment likely needed"
    else:
        return "Severe side effect burden — urgent medication modification warranted; consider discontinuation or significant dose reduction"


async def main_async(patient_id: str):
    """Main async entry point."""
    data = await fetch_patient_data(patient_id)
    results = estimate_fibser_scores(data)
    interpretation = interpret_fibser(results["total_score"])

    output = {
        "patient_id": patient_id,
        "scale": "Frequency, Intensity and Burden of Side Effects Rating Scale (FIBSER) Revised",
        "frequency_score": results["frequency_score"],
        "frequency_label": [
            "None of the time", "A little of the time",
            "Most of the time", "All of the time"
        ][results["frequency_score"]],
        "intensity_score": results["intensity_score"],
        "intensity_label": [
            "None", "Mild", "Moderate", "Severe"
        ][results["intensity_score"]],
        "burden_score": results["burden_score"],
        "burden_label": [
            "Not at all", "A little", "Quite a bit", "Very much"
        ][results["burden_score"]],
        "total_score": results["total_score"],
        "interpretation": interpretation,
        "estimation_note": results["estimation_note"]
    }

    print(json.dumps(output, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="FIBSER Revised Scale Calculator"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID for FIBSER assessment"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
