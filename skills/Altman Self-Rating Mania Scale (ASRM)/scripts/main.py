#!/usr/bin/env python3
"""
Altman Self-Rating Mania Scale (ASRM) Calculator

A 5-item self-report scale assessing core manic symptoms (sleep, mood, energy,
activity, speech) over the past week to screen for mania.

Each item is scored 1-5; total score range 5-25.
"""

import os
import sys
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


async def execute_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )
        # Parse the result
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result
        # Extract rows from the result
        if isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                rows = json.loads(inner)
            else:
                rows = inner
        else:
            rows = parsed
        if isinstance(rows, list) and len(rows) > 0 and isinstance(rows[0], dict) and "result" in rows[0]:
            data = rows[0]["result"]
            if isinstance(data, str):
                return json.loads(data)
            return data
        return rows
    finally:
        await manager.cleanup()


def score_sleep(clinical_text: str) -> int:
    """
    Score ASRM Item 1: Sleep
    1 = No change or sleeping more
    2 = Up to 1 hour less
    3 = Up to 2 hours less
    4 = Up to 3 hours less
    5 = Much less than usual (2-3 hours only)
    """
    import re
    text = clinical_text.lower()

    # Score 5: explicitly needing only very few hours of sleep
    # Check for patterns like "1-2 hours", "2-3 hours", "1–2 hours per night"
    sleep_hour_patterns = re.findall(r'(\d+)\s*[-–]\s*(\d+)\s*hours?', text)
    for lo, hi in sleep_hour_patterns:
        lo_val, hi_val = int(lo), int(hi)
        if hi_val <= 3:  # e.g., "1-2 hours" or "2-3 hours"
            return 5

    if any(p in text for p in ["2-3 hours", "2–3 hours", "2-3 hours/night", "2–3 hours/night",
                                 "only 2-3", "only 2–3", "needing only 2"]):
        return 5
    if "much less than usual" in text and ("sleep" in text or "hours" in text):
        return 5

    # Check for standalone low sleep hour mentions: "X hours per night" where X <= 3
    standalone_hours = re.findall(r'(?:sleep|slept|sleeping)?\s*(?:approximately|about|only|just)?\s*(\d+)\s*hours?\s*(?:per|a|each|every)\s*(?:night|day|evening)', text)
    for h in standalone_hours:
        if int(h) <= 3:
            return 5

    # Score 4: up to 3 hours less
    if any(p in text for p in ["up to 3 hours less", "3 hours less", "markedly reduced sleep",
                                 "severely reduced sleep"]):
        return 4
    # Score 3: up to 2 hours less
    if any(p in text for p in ["up to 2 hours less", "2 hours less", "moderately reduced sleep"]):
        return 3
    # Score 2: up to 1 hour less
    if any(p in text for p in ["up to 1 hour less", "1 hour less", "mildly reduced sleep",
                                 "slightly less sleep"]):
        return 2
    # Minimal sleep / very little sleep
    if any(p in text for p in ["minimal sleep", "little sleep", "very little sleep",
                                 "barely sleeping", "hardly sleeping",
                                 "no sleep", "sleep deprivation"]):
        return 5
    # General reduced need for sleep patterns
    if any(p in text for p in ["reduced need for sleep", "decreased sleep", "less sleep",
                                 "reduced sleep", "sleeping less", "barely sleep",
                                 "insomnia", "near-total insomnia", "total insomnia"]):
        # If also mentions no fatigue, score higher
        if any(p in text for p in ["without fatigue", "not tired", "no fatigue"]):
            return 5
        return 4
    # Check for sleep context near "without fatigue" or "not tired"
    if any(p in text for p in ["without fatigue", "not tired", "no fatigue"]) and \
       any(p in text for p in ["hours per night", "hours a night", "hours/night"]):
        return 5
    # Score 1: no change
    return 1


def score_mood(clinical_text: str) -> int:
    """
    Score ASRM Item 2: Mood
    1 = No change or less cheerful
    2 = Mildly more cheerful
    3 = Moderately more cheerful
    4 = Very cheerful / happier than ever
    5 = Extremely cheerful / high / elated
    """
    text = clinical_text.lower()
    # Score 5: extremely elevated
    if any(p in text for p in ["extremely high", "elated", "euphori", "extremely cheerful",
                                 "expansive and labile", "expansive"]):
        return 5
    # Score 4: very cheerful
    if any(p in text for p in ["very cheerful", "happier than ever", "markedly elevated",
                                 "high mood", "elevated mood"]):
        return 4
    # Score 3: moderately more cheerful
    if any(p in text for p in ["moderately more cheerful", "moderately elevated"]):
        return 3
    # Score 2: mildly more cheerful
    if any(p in text for p in ["mildly more cheerful", "mildly elevated", "slightly elevated"]):
        return 2
    # If euphoric and irritable combined - still very elevated
    if "irritable" in text and ("euphori" in text or "cheerful" in text or "high" in text):
        return 5
    if "irritable" in text:
        return 3
    # Score 1: no change
    return 1


def score_energy(clinical_text: str) -> int:
    """
    Score ASRM Item 3: Energy
    1 = No change or less energetic
    2 = Mildly more energetic
    3 = Moderately more energetic
    4 = Very energetic / more energetic than ever
    5 = Full of energy, never tired, always on the go
    """
    text = clinical_text.lower()
    # Score 5: full of energy, never tired
    if any(p in text for p in ["never tired", "always on the go", "full of energy",
                                 "without fatigue", "no fatigue"]):
        return 5
    # Score 4: very energetic
    if any(p in text for p in ["very energetic", "more energetic than ever",
                                 "markedly increased energy", "greatly increased energy"]):
        return 4
    # Score 3: moderately more energetic
    if any(p in text for p in ["moderately more energetic", "moderately increased energy"]):
        return 3
    # Score 2: mildly more energetic
    if any(p in text for p in ["mildly more energetic", "mildly increased energy",
                                 "slightly more energy"]):
        return 2
    # Restlessness and hyperactivity indicating high energy
    if any(p in text for p in ["markedly restless", "extremely restless", "very restless",
                                 "cannot sit still", "constantly moving", "on the go",
                                 "restless", "hyperactive", "hyperarousal"]):
        return 5
    # General increased energy patterns
    if any(p in text for p in ["increased energy", "more energy"]):
        # If combined with not sleeping and not tired, score higher
        if any(p in text for p in ["without fatigue", "not tired", "no fatigue"]):
            return 5
        return 4
    # Score 1: no change
    return 1


def score_activity(clinical_text: str) -> int:
    """
    Score ASRM Item 4: Activity
    1 = No change or less active
    2 = Mildly more active
    3 = Moderately more active
    4 = Very active / more active than ever
    5 = Extremely active, cannot sit still, constantly moving
    """
    text = clinical_text.lower()
    # Score 5: extremely active
    if any(p in text for p in ["cannot sit still", "constantly moving", "extremely active",
                                 "extremely and continuously active", "continuously active",
                                 "markedly increased psychomotor activity",
                                 "psychomotor agitation"]):
        return 5
    # Score 4: very active
    if any(p in text for p in ["very active", "more active than ever", "markedly more active",
                                 "greatly increased activity"]):
        return 4
    # Score 3: moderately more active
    if any(p in text for p in ["moderately more active", "moderately increased activity"]):
        return 3
    # Score 2: mildly more active
    if any(p in text for p in ["mildly more active", "mildly increased activity",
                                 "slightly more active"]):
        return 2
    # General increased activity patterns
    if any(p in text for p in ["increased activity", "more active", "hyperactive"]):
        return 4
    if any(p in text for p in ["intrusive", "pacing"]):
        return 4
    # Score 1: no change
    return 1


def score_speech(clinical_text: str) -> int:
    """
    Score ASRM Item 5: Speech
    1 = No change or less talkative
    2 = Mildly more talkative
    3 = Moderately more talkative
    4 = Very talkative / talking more than ever
    5 = Pressured speech, talking constantly, cannot be interrupted
    """
    text = clinical_text.lower()
    # Score 5: pressured speech (handle punctuation/words between 'pressured' and 'speech')
    import re
    if re.search(r'pressured.{0,20}speech', text):
        return 5
    if any(p in text for p in ["pressured speech", "cannot be interrupted", "difficult to interrupt",
                                 "talking constantly", "talking a mile a minute",
                                 "speech pressured"]):
        return 5
    # Score 4: very talkative
    if any(p in text for p in ["very talkative", "talking more than ever", "rapid speech",
                                 "increased rate of speech"]):
        return 4
    # Score 3: moderately more talkative
    if any(p in text for p in ["moderately more talkative", "moderately increased speech"]):
        return 3
    # Score 2: mildly more talkative
    if any(p in text for p in ["mildly more talkative", "slightly more talkative",
                                 "mildly increased speech"]):
        return 2
    # General talkative patterns
    if any(p in text for p in ["more talkative", "increased speech", "loud"]):
        return 3
    # Score 1: no change
    return 1


def interpret_total(total_score: int) -> str:
    """Provide clinical interpretation of the ASRM total score."""
    if total_score == 5:
        return "No manic symptoms"
    elif 6 <= total_score <= 10:
        return "Mild manic features; suggests possible hypomania; further evaluation recommended"
    elif 11 <= total_score <= 15:
        return "Moderate manic features; consistent with hypomania or mild mania; clinical evaluation warranted"
    elif 16 <= total_score <= 20:
        return "Marked manic features; strongly suggestive of mania; urgent clinical assessment needed"
    elif 21 <= total_score <= 25:
        return "Severe manic features; consistent with severe mania; immediate clinical intervention likely needed"
    else:
        return "Invalid score"


async def calculate_asrm(patient_id: str) -> dict:
    """Calculate ASRM for a given patient."""

    # Query examination reports for clinical documentation
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY exam_time DESC
    """
    exam_results = await execute_sql(exam_query)

    # Combine all relevant clinical text
    clinical_text = ""
    if exam_results:
        for row in exam_results:
            if isinstance(row, dict):
                clinical_text += " " + (row.get("exam_findings") or "")
                clinical_text += " " + (row.get("exam_conclusion") or "")
                clinical_text += " " + (row.get("medical_history") or "")
                clinical_text += " " + (row.get("clinic_diag_name") or "")

    # Query vital signs for supporting evidence
    vitals_query = f"""
    SELECT heart_rate, pulse, systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC
    LIMIT 5
    """
    vitals_results = await execute_sql(vitals_query)

    # Also check diagnostic records for context
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC
    """
    diag_results = await execute_sql(diag_query)

    # Add diagnostic context to clinical text
    if diag_results:
        for row in diag_results:
            if isinstance(row, dict):
                clinical_text += " " + (row.get("diagnosis_name") or "")

    # Score each ASRM item
    sleep = score_sleep(clinical_text)
    mood = score_mood(clinical_text)
    energy = score_energy(clinical_text)
    activity = score_activity(clinical_text)
    speech = score_speech(clinical_text)

    total = sleep + mood + energy + activity + speech
    interpretation = interpret_total(total)

    result = {
        "patient_id": patient_id,
        "asrm_items": {
            "sleep": sleep,
            "mood": mood,
            "energy": energy,
            "activity": activity,
            "speech": speech
        },
        "total_score": total,
        "interpretation": interpretation,
        "clinical_evidence": clinical_text.strip()[:500] + "..." if len(clinical_text.strip()) > 500 else clinical_text.strip(),
        "scoring_rationale": {
            "sleep": f"Score {sleep}: Based on documented sleep patterns",
            "mood": f"Score {mood}: Based on documented mood/affect description",
            "energy": f"Score {energy}: Based on documented energy level",
            "activity": f"Score {activity}: Based on documented activity/psychomotor level",
            "speech": f"Score {speech}: Based on documented speech characteristics"
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Altman Self-Rating Mania Scale (ASRM) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for calculation")
    args = parser.parse_args()

    result = asyncio.run(calculate_asrm(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
