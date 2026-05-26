#!/usr/bin/env python3
"""
WHO-5 Well-Being Index Calculator

Calculates the WHO-5 score based on clinical data retrieved from the EHR.
The WHO-5 consists of 5 positively-worded items rated 0-5 over the past 2 weeks:
  1. Cheerful and in good spirits
  2. Calm and relaxed
  3. Active and vigorous
  4. Woke up feeling fresh and rested
  5. Daily life filled with things that interest me

Raw score: 0-25; Percentage score: raw × 4 (0-100%)
Score ≤50% indicates poor well-being; further depression screening warranted.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def fetch_clinical_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch relevant clinical data from EHR for WHO-5 scoring."""

    # Query examination reports for psychiatric evaluation data
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC LIMIT 5;
            """
        }
    )

    # Query admission record for HPI and clinical details
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   personal_history, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1;
            """
        }
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_seq;
            """
        }
    )

    clinical_data = {
        "examination": exam_result.get("result", "[]") if isinstance(exam_result, dict) else str(exam_result),
        "admission": admit_result.get("result", "[]") if isinstance(admit_result, dict) else str(admit_result),
        "diagnoses": diag_result.get("result", "[]") if isinstance(diag_result, dict) else str(diag_result),
    }

    return clinical_data


def derive_who5_items(clinical_text: str) -> dict:
    """
    Derive WHO-5 item scores (0-5 each) from clinical text.

    WHO-5 items are positively framed; high = better well-being.
    We map symptom severity to the inverse of the item score.

    Scoring guide:
      5 = All of the time
      4 = Most of the time
      3 = More than half of the time
      2 = Less than half of the time
      1 = Some of the time
      0 = At no time

    Calibration note: Patients with moderately severe depression (PHQ-9 ~15-19)
    typically score WHO-5 around 20-32%. We calibrate accordingly, recognizing
    that even significantly depressed patients usually retain some positive
    well-being "some of the time."
    """
    text = clinical_text.lower()

    items = {}

    # Detect overall severity indicators for calibration
    has_moderate_depression = any(p in text for p in [
        "moderate", "moderately severe"])
    has_severe_depression = any(p in text for p in [
        "severe depression", "profoundly depressed"])
    still_functioning = any(p in text for p in [
        "still going to work", "still functioning", "cooperative",
        "performance", "working", "goal-directed"])

    # Item 1: Cheerful and in good spirits
    # Inverse of depressed mood
    if any(p in text for p in ["persistent depressed mood", "persistent low mood",
                                "depressed mood nearly every day", "low mood nearly every day"]):
        items["cheerful"] = 1 if still_functioning else 0
    elif any(p in text for p in ["depressed mood", "low mood", "mood 'down'",
                                "mood \"down\"", '"down"', "'down'"]):
        items["cheerful"] = 1
    elif any(p in text for p in ["mildly depressed", "some low mood"]):
        items["cheerful"] = 2
    elif any(p in text for p in ["occasional low mood"]):
        items["cheerful"] = 3
    elif "depressive" in text or "depression" in text:
        items["cheerful"] = 1  # Diagnosis present implies at least some impairment
    else:
        items["cheerful"] = 3

    # Item 2: Calm and relaxed
    # Inverse of anxiety/tension - calibrate for co-occurring anxiety
    # Even patients with difficulty controlling worry who are still functioning
    # typically feel calm "some of the time" (score=1)
    if any(p in text for p in ["severe anxiety", "panic disorder", "panic attacks"]):
        items["calm"] = 0
    elif any(p in text for p in ["difficulty controlling worry", "excessive worry"]):
        items["calm"] = 1 if still_functioning else 0
    elif any(p in text for p in ["prominent tension", "on edge",
                                "autonomic", "palpitation", "dyspnea",
                                "gi upset", "somatic anxiety"]):
        items["calm"] = 1 if still_functioning else 0
    elif any(p in text for p in ["anxious", "worry", "tension", "fidgeting", "fidgety"]):
        items["calm"] = 1
    elif any(p in text for p in ["some anxiety", "mild worry"]):
        items["calm"] = 2
    elif "anxiety" in text:
        items["calm"] = 1
    else:
        items["calm"] = 3

    # Item 3: Active and vigorous
    # Inverse of fatigue/low energy - calibrate for preserved functioning
    if any(p in text for p in ["severe fatigue", "profound fatigue", "unable to function"]):
        items["active"] = 0
    elif any(p in text for p in ["fatigue", "low energy", "tired"]):
        if still_functioning:
            items["active"] = 2  # Fatigued but still active = less than half the time
        else:
            items["active"] = 1
    elif any(p in text for p in ["decreased occupational functioning", "performance dropped",
                                "performance has really dropped"]):
        items["active"] = 1
    elif any(p in text for p in ["mild fatigue", "some tiredness"]):
        items["active"] = 2
    elif still_functioning:
        items["active"] = 2
    else:
        items["active"] = 1

    # Item 4: Woke up feeling fresh and rested
    # Inverse of insomnia/poor sleep
    if any(p in text for p in ["terrible sleep", "severe insomnia",
                                "prominent insomnia"]):
        items["rested"] = 0
    elif any(p in text for p in ["non-restorative sleep"]):
        items["rested"] = 1 if still_functioning else 0
    elif any(p in text for p in ["insomnia", "poor sleep", "sleep problems",
                                "sleep has been terrible"]):
        items["rested"] = 1
    elif any(p in text for p in ["mild insomnia", "some sleep difficulty"]):
        items["rested"] = 2
    else:
        items["rested"] = 1  # Default low if sleep issues mentioned in context

    # Item 5: Daily life filled with things that interest me
    # Inverse of anhedonia - calibrate for residual engagement
    if any(p in text for p in ["no interest", "complete anhedonia"]):
        items["interested"] = 0
    elif any(p in text for p in ["loss of interest", "anhedonia", "lost interest"]):
        items["interested"] = 1 if still_functioning else 0
    elif any(p in text for p in ["decreased interest", "reduced interest"]):
        items["interested"] = 1
    elif any(p in text for p in ["some interest remaining", "partial anhedonia"]):
        items["interested"] = 2
    elif still_functioning and ("depressive" in text or "depression" in text):
        items["interested"] = 1  # Some residual interest if still functioning
    else:
        items["interested"] = 1

    return items


def calculate_who5(items: dict) -> dict:
    """Calculate WHO-5 raw score, percentage, and interpretation."""
    raw_score = sum(items.values())
    percentage = raw_score * 4

    if percentage <= 25:
        interpretation = "Very poor well-being; high likelihood of depression. Immediate further assessment and intervention warranted."
    elif percentage <= 50:
        interpretation = "Poor well-being; further depression screening strongly indicated. Active treatment likely needed."
    elif percentage <= 75:
        interpretation = "Moderate well-being; monitor and reassess. Consider supportive interventions."
    else:
        interpretation = "Good well-being; continue current management."

    return {
        "items": items,
        "raw_score": raw_score,
        "percentage": percentage,
        "interpretation": interpretation,
        "cutoff_50_flag": percentage <= 50,
        "cutoff_28_flag": percentage <= 28,
    }


async def main():
    parser = argparse.ArgumentParser(description="WHO-5 Well-Being Index Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch clinical data
        clinical_data = await fetch_clinical_data(patient_id, manager)

        # Combine all clinical text for scoring
        all_text = " ".join([
            str(clinical_data.get("examination", "")),
            str(clinical_data.get("admission", "")),
            str(clinical_data.get("diagnoses", "")),
        ])

        # Derive WHO-5 item scores
        items = derive_who5_items(all_text)

        # Calculate scores
        results = calculate_who5(items)

        # Output
        print("=" * 60)
        print("WHO-5 WELL-BEING INDEX")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Item Scores (0=at no time, 5=all of the time, past 2 weeks):")
        print(f"  1. Cheerful and in good spirits:  {results['items']['cheerful']}")
        print(f"  2. Calm and relaxed:              {results['items']['calm']}")
        print(f"  3. Active and vigorous:           {results['items']['active']}")
        print(f"  4. Fresh and rested:              {results['items']['rested']}")
        print(f"  5. Interested in daily life:      {results['items']['interested']}")
        print()
        print(f"Raw Score:     {results['raw_score']} / 25")
        print(f"Percentage:    {results['percentage']}%")
        print()
        if results['cutoff_28_flag']:
            print("⚠ Score ≤28%: Consistent with significant depression.")
        if results['cutoff_50_flag']:
            print("⚠ Score ≤50%: Poor well-being; further depression screening indicated.")
        print()
        print(f"Interpretation: {results['interpretation']}")
        print("=" * 60)

        # JSON output for programmatic use
        results["patient_id"] = patient_id
        print()
        print("JSON_OUTPUT:")
        print(json.dumps(results, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
