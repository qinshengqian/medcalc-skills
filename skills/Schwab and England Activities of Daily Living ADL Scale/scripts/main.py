#!/usr/bin/env python3
"""
Schwab and England Activities of Daily Living (ADL) Scale Calculator

Rates the level of independence in activities of daily living for
Parkinson's disease patients on a percentage scale from 0% to 100%.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


# Schwab and England ADL Scale definitions
SE_SCALE = {
    100: "Completely independent. Able to do all chores without slowness, difficulty, or impairment.",
    90: "Completely independent. Able to do all chores with some slowness, difficulty, or impairment, but no assistance needed.",
    80: "Independent in most chores. Takes twice as long to complete chores. Conscious of difficulty and slowness.",
    70: "Not completely independent. More difficulty with some chores. Takes three to four times as long for some chores. Must spend a large part of the day on chores.",
    60: "Some dependency. Can do most chores, but exceedingly slowly and with much effort and some errors; only occasionally independent.",
    50: "More dependent. Help with half of chores; slower; etc.",
    40: "Very dependent. Can assist with all chores but rarely does any alone.",
    30: "With effort, now and then does a few chores alone or begins alone, but quite dependent.",
    20: "Nothing alone. Can do some slight help with some chores; quite dependent.",
    10: "Totally dependent, helpless.",
    0: "Vegetative functions such as swallowing, bladder, and bowel are not functioning; bedridden.",
}


def interpret_score(score):
    """Provide clinical interpretation based on score range."""
    if score >= 90:
        return "High independence with minimal or no functional limitation."
    elif score >= 70:
        return "Moderate independence with noticeable slowing and difficulty in daily activities."
    elif score >= 50:
        return "Partial dependency requiring assistance with many activities."
    elif score >= 30:
        return "Significant dependency; can assist but rarely independent."
    else:
        return "Severe dependency to completely helpless/bedridden."


def extract_result_rows(data):
    """
    Extract result rows from MCP run_read_only_sql output.
    Handles formats:
    - [{"sql_id": 0, "result": [...rows...]}]
    - {"result": [...rows...]}
    - [...rows...]
    """
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    if isinstance(data, list):
        # Could be [{"sql_id": 0, "result": [...]}]
        if len(data) > 0 and isinstance(data[0], dict):
            if "result" in data[0]:
                return data[0]["result"]
            elif "sql_id" in data[0] and "result" not in data[0]:
                # No results returned
                return []
            else:
                # Already a list of row dicts
                return data
        return data
    elif isinstance(data, dict):
        if "result" in data:
            return data["result"]
    return []


def assess_schwab_england_score(findings_text, medical_history=""):
    """
    Assess Schwab and England ADL score based on clinical findings text.

    Key clinical indicators used for scoring:
    - 100%: Completely independent, no slowness or difficulty
    - 90%: Completely independent, some slowness/difficulty, no assistance needed
    - 80%: Independent in most, takes twice as long
    - 70%: Not completely independent, 3-4x as long for some chores, more difficulty
    - 60%: Some dependency, can do most but exceedingly slowly, occasionally independent
    - 50%: More dependent, help with half of chores
    - 40%: Very dependent, can assist but rarely does any alone
    - 30%: With effort, now and then does a few chores alone
    - 20%: Nothing alone, can provide some slight help
    - 10%: Totally dependent, helpless
    - 0%: Vegetative, bedridden
    """
    combined_text = (findings_text + " " + medical_history).lower()

    # Check for key phrases that map to specific score levels
    # Order matters: check from lowest to highest specificity

    # Vegetative / bedridden
    if any(kw in combined_text for kw in ["bedridden", "vegetative"]):
        return 0

    # Totally dependent
    if any(kw in combined_text for kw in ["totally dependent", "helpless"]):
        return 10

    # Nothing alone, slight help
    if any(kw in combined_text for kw in ["nothing alone", "can do some slight help"]):
        return 20

    # With effort, now and then does a few chores alone
    if any(kw in combined_text for kw in ["with effort, now and then", "rarely does any alone"]):
        if "rarely does any alone" in combined_text:
            return 40
        return 30

    # Very dependent
    if any(kw in combined_text for kw in ["very dependent"]):
        return 40

    # Help with half of chores
    if any(kw in combined_text for kw in ["help with half", "more dependent"]):
        return 50

    # Some dependency - exceedingly slowly, occasionally independent
    if any(kw in combined_text for kw in ["some dependency", "exceedingly slowly", "only occasionally independent"]):
        return 60

    # Not completely independent / substantially longer / 3-4 times as long
    not_completely_independent = any(kw in combined_text for kw in [
        "not completely independent",
        "not completely; greater difficulty",
        "independent overall but not completely",
        "independent but not completely",
        "not completely",
    ])
    three_to_four_times = any(kw in combined_text for kw in [
        "three to four times", "3-4 times", "3–4 times", "3 or 4 times",
        "3 to 4 times", "3×4 times", "three-four times",
    ])
    substantially_longer = any(kw in combined_text for kw in [
        "substantially longer", "much longer", "several times longer",
        "several times as long", "takes three", "takes 3",
    ])
    greater_difficulty = any(kw in combined_text for kw in [
        "more difficulty", "greater difficulty", "considerable difficulty",
    ])

    if not_completely_independent or three_to_four_times or substantially_longer:
        return 70
    if "takes" in combined_text and ("twice as long" in combined_text or "2x" in combined_text):
        # Check if there are indicators pushing toward 70 vs 80
        if greater_difficulty:
            return 70
        return 80

    # Independent in most chores, takes twice as long
    if any(kw in combined_text for kw in ["twice as long", "conscious of difficulty"]):
        return 80

    # Completely independent with some slowness
    if "completely independent" in combined_text:
        if any(kw in combined_text for kw in ["some slowness", "some difficulty", "slowness", "difficulty"]):
            return 90
        return 100

    # Heuristic-based assessment from clinical descriptors
    # Check for degree of independence vs dependency
    has_independence = any(kw in combined_text for kw in ["independent", "independently"])
    has_slowing = any(kw in combined_text for kw in ["slowed", "slowness", "bradykinesia", "slower", "slowing of daily", "slowing of", "functional decline", "slower self-care"])
    has_difficulty = any(kw in combined_text for kw in ["difficulty", "trouble", "hard time", "impairment"])
    # Check for assistance need, but exclude negations like "without assistance"
    has_assistance_need = False
    for kw in ["requires assistance", "needs assistance", "help with", "requires help", "aide", "caregiver"]:
        if kw in combined_text:
            has_assistance_need = True
            break
    # Check "assistance" only if NOT preceded by "without"
    if not has_assistance_need and "assistance" in combined_text:
        import re
        # Find all occurrences of "assistance" and check if any are NOT preceded by "without"
        for m in re.finditer(r"assistance", combined_text):
            start = m.start()
            if start >= 8 and combined_text[start-8:start].endswith("without "):
                continue
            elif start >= 9 and combined_text[start-9:start].endswith("without "):
                continue
            else:
                has_assistance_need = True
                break
    has_substantially_longer = any(kw in combined_text for kw in [
        "substantially longer", "much longer", "3–4 times", "3-4 times",
        "several times longer", "3 to 4 times", "three to four",
        "increased time to complete", "longer to complete",
        "4 times", "four times", "three times", "3 times",
    ])
    has_not_completely = any(kw in combined_text for kw in [
        "not completely", "not entirely", "not fully independent",
    ])
    has_greater_difficulty = any(kw in combined_text for kw in [
        "more difficulty", "greater difficulty", "considerable difficulty",
    ])
    has_takes_longer = any(kw in combined_text for kw in ["takes longer", "more time", "longer time"])

    # Assess based on combination of findings
    if has_independence and not has_assistance_need:
        if has_substantially_longer or has_not_completely or (has_slowing and has_difficulty and has_greater_difficulty):
            return 70
        elif has_slowing and has_difficulty:
            return 80
        elif has_slowing or has_difficulty:
            return 90
        else:
            return 100
    elif has_assistance_need:
        if has_independence:
            return 60
        else:
            return 50

    # Default fallback
    return 80


async def main():
    parser = argparse.ArgumentParser(
        description="Schwab and England ADL Scale Calculator"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient information
        patient_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        patient_rows = extract_result_rows(patient_result)
        if not patient_rows:
            print(f"No patient found with ID: {patient_id}")
            await manager.cleanup()
            return

        # Query diagnostic records for Parkinson's disease confirmation
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT diagnosis_name, main_flag FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY diagnosis_time DESC"
            }
        )
        diag_rows = extract_result_rows(diag_result)

        # Query examination reports for clinical findings
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT exam_findings, medical_history, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY exam_time DESC LIMIT 5"
            }
        )
        exam_rows = extract_result_rows(exam_result)

        # Parse examination findings
        findings_text = ""
        medical_history = ""
        for row in exam_rows:
            if isinstance(row, dict):
                if row.get("exam_findings"):
                    findings_text += " " + row["exam_findings"]
                if row.get("medical_history"):
                    medical_history += " " + row["medical_history"]
                if row.get("exam_conclusion"):
                    findings_text += " " + row["exam_conclusion"]

        # Calculate Schwab and England score
        score = assess_schwab_england_score(findings_text, medical_history)
        description = SE_SCALE.get(score, "Unknown score")
        interpretation = interpret_score(score)

        # Output results
        result = {
            "patient_id": patient_id,
            "calculator": "Schwab and England Activities of Daily Living (ADL) Scale",
            "score_percent": score,
            "score_description": description,
            "interpretation": interpretation,
        }

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
