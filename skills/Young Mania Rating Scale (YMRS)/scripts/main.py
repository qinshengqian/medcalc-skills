#!/usr/bin/env python3
"""
Young Mania Rating Scale (YMRS) Calculator

11-item clinician-rated scale for mania severity in bipolar disorder.
Items 1-7 scored 0-4; Items 8-11 (double-weighted) scored 0-8.
Total score range: 0-60.

Scoring is derived from EHR clinical documentation using keyword-based
mapping to the standard YMRS anchor points.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ---------------------------------------------------------------------------
# YMRS anchor definitions (abbreviated)
# ---------------------------------------------------------------------------

# Items 1-7: scored 0-4
# Item 1: Elevated Mood
ELEVATED_MOOD_RULES = [
    (4, ["extreme euphoria", "ecstasy", "overwhelming euphoria", "exultant", "intense euphoria"]),
    (3, ["elated", "euphoric", "exalted", "elevated mood with expansive affect", "expansive, labile affect", "expansive affect", "mood elevation", "escalating mood elevation", "severe elevation"]),
    (2, ["mildly elevated", "cheerful", "subjective elevation", "upbeat", "elevated mood"]),
    (1, ["slightly elevated", "possibly elevated mood"]),
    (0, []),
]

# Item 2: Increased Motor Activity / Energy
MOTOR_ACTIVITY_RULES = [
    (4, ["motor excitement", "continuous pacing", "cannot sit still", "frenzied", "excessive motor activity", "continuously active"]),
    (3, ["energetic", "excessive energy", "hyperactive", "markedly increased activity", "markedly restless", "severe restlessness"]),
    (2, ["increased motor activity", "mildly increased energy", "fidgety", "restless", "pacing"]),
    (1, ["subjectively increased energy", "slightly more active", "slightly restless"]),
    (0, []),
]

# Item 3: Sexual Interest
SEXUAL_INTEREST_RULES = [
    (4, ["hypersexual", "indiscriminate sexual behavior", "overt sexual advances"]),
    (3, ["markedly increased sexual interest", "sexually preoccupied"]),
    (2, ["increased sexual interest", "heightened libido"]),
    (1, ["mildly increased sexual interest", "slight increase in libido"]),
    (0, []),
]

# Item 4: Sleep
SLEEP_RULES = [
    (4, ["no sleep", "total insomnia", "sleepless", "denies sleep"]),
    (3, ["2-3 hours", "2 hours", "3 hours", "minimal sleep", "markedly decreased sleep"]),
    (2, ["4-5 hours", "decreased need for sleep", "reduced sleep"]),
    (1, ["6 hours", "mildly decreased sleep", "slightly reduced sleep"]),
    (0, []),
]

# Item 5: Content (delusional/pathologic content)
CONTENT_RULES = [
    (4, ["systematized delusions", "firmly held paranoid delusions", "bizarre delusions", "fixed grandiose delusions"]),
    (3, ["grandiose delusions", "paranoid delusions", "delusional ideas", "paranoid beliefs", "grandiose beliefs"]),
    (2, ["suspicious", "mildly paranoid", "overvalued ideas"]),
    (1, ["possible paranoid ideas", "somewhat suspicious"]),
    (0, []),
]

# Item 6: Appearance
APPEARANCE_RULES = [
    (4, ["completely disheveled", "bizarre dress", "flamboyant dress", "grossly inappropriate attire"]),
    (3, ["poorly groomed", "inappropriately dressed", "disorganized appearance"]),
    (2, ["minimally groomed", "somewhat unkempt", "slightly disheveled"]),
    (1, ["fair grooming", "adequate grooming", "slightly unusual dress"]),
    (0, []),
]

# Item 7: Insight
INSIGHT_RULES = [
    (4, ["no insight", "denies any illness", "completely lacks insight"]),
    (3, ["poor insight", "markedly impaired insight", "minimally acknowledges problem"]),
    (2, ["limited insight", "partial awareness", "some awareness but dismissive"]),
    (1, ["fair insight", "moderately impaired insight", "acknowledges some difficulty"]),
    (0, []),
]

# Items 8-11: scored 0-8 (double-weighted)
# Item 8: Irritability
IRRITABILITY_RULES = [
    (8, ["hostile", "assaultive", "threatening", "furious", "extremely irritable and uncooperative", "uncooperative"]),
    (6, ["markedly irritable", "very irritable", "angry outbursts", "frequently irritable"]),
    (4, ["irritable", "short-tempered", "testy", "elevated and irritable"]),
    (2, ["mildly irritable", "subjective irritability", "slightly snappy"]),
    (0, []),
]

# Item 9: Speech (Rate and Amount)
SPEECH_RULES = [
    (8, ["pressured speech", "flight of ideas", "cannot interrupt", "continuous rapid speech", "speech a mile a minute"]),
    (6, ["rapid speech", "talkative", "increased rate and amount", "loud and rapid"]),
    (4, ["increased speech", "greater than normal speech", "verbose"]),
    (2, ["mildly increased speech", "slightly talkative"]),
    (0, []),
]

# Item 10: Language-Thought Disorder
THOUGHT_DISORDER_RULES = [
    (8, ["incoherent", "severe flight of ideas", "word salad", "clang associations", "loosening of associations"]),
    (6, ["flight of ideas", "tangential thought process", "markedly tangential", "racing thoughts with loose connections", "tangential"]),
    (4, ["circumstantial", "mildly tangential", "occasional loose associations", "distractible speech", "loose associations"]),
    (2, ["slightly circumstantial", "mild racing thoughts"]),
    (0, []),
]

# Item 11: Disruptive-Aggressive Behavior
DISRUPTIVE_RULES = [
    (8, ["assaultive", "requiring restraints", "seclusion required", "physically aggressive"]),
    (6, ["threatening", "menacing", "very disruptive", "destructive"]),
    (4, ["intrusive", "demanding", "disruptive", "cannot redirect", "pacing and intrusive"]),
    (2, ["mildly intrusive", "pushy", "slightly demanding"]),
    (0, []),
]


def score_item(text: str, rules: list, context_text: str = "") -> int:
    """
    Score a single YMRS item by matching keyword rules against the clinical text.
    Returns the highest matching score; if no keywords match, returns 0.
    """
    combined = (text + " " + context_text).lower()
    for score, keywords in rules:
        for kw in keywords:
            if kw.lower() in combined:
                return score
    return 0


def score_sleep_detail(text: str) -> int:
    """
    Specialized sleep scoring that handles numeric hour extraction.
    """
    combined = text.lower()

    # Check for explicit hour mentions
    hour_patterns = [
        (r'(\d+)\s*-\s*(\d+)\s*hours?', None),  # range like "2-3 hours"
        (r'(\d+)\s*hours?', None),                   # single like "3 hours"
    ]

    for pattern, _ in hour_patterns:
        matches = re.findall(pattern, combined)
        for m in matches:
            if isinstance(m, tuple):
                # Range - take average
                try:
                    avg = sum(int(x) for x in m) / len(m)
                    if avg <= 3:
                        return 3
                    elif avg <= 5:
                        return 2
                    elif avg < 7:
                        return 1
                except ValueError:
                    continue
            else:
                try:
                    h = int(m)
                    if h <= 3:
                        return 3
                    elif h <= 5:
                        return 2
                    elif h < 7:
                        return 1
                except ValueError:
                    continue

    # Fall back to keyword matching
    return score_item(text, SLEEP_RULES)


async def main():
    parser = argparse.ArgumentParser(description="YMRS Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ---- Step 1: Fetch admission record ----
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, physical_examination,
                   admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 5
            """
        },
    )
    adm_parsed = json.loads(adm_result) if isinstance(adm_result, str) else adm_result
    adm_rows = adm_parsed[0]["result"] if adm_parsed and isinstance(adm_parsed, list) and "result" in adm_parsed[0] else adm_parsed
    adm = adm_rows[0] if adm_rows else {}

    chief_complaints = adm.get("chief_complaints", "")
    present_illness = adm.get("present_illness", "")
    physical_exam = adm.get("physical_examination", "")
    admission_dx = adm.get("admission_diagnosis", "")

    # ---- Step 2: Fetch examination report (psychiatric assessment) ----
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 5
            """
        },
    )
    exam_parsed = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    exam_rows = exam_parsed[0]["result"] if exam_parsed and isinstance(exam_parsed, list) and "result" in exam_parsed[0] else exam_parsed
    exam = exam_rows[0] if exam_rows else {}

    exam_findings = exam.get("exam_findings", "")
    exam_conclusion = exam.get("exam_conclusion", "")
    med_history = exam.get("medical_history", "")

    # ---- Step 3: Fetch vital signs ----
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pulse, heart_rate, systolic_pressure, diastolic_pressure,
                   temperature, breathe
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 1
            """
        },
    )
    vs_parsed = json.loads(vs_result) if isinstance(vs_result, str) else vs_result
    vs_rows = vs_parsed[0]["result"] if vs_parsed and isinstance(vs_parsed, list) and "result" in vs_parsed[0] else vs_parsed
    vs = vs_rows[0] if vs_rows else {}

    # ---- Step 4: Assemble clinical narrative ----
    clinical_text = " ".join([
        chief_complaints,
        present_illness,
        physical_exam,
        admission_dx,
        exam_findings,
        exam_conclusion,
        med_history,
    ])

    # ---- Step 5: Score each YMRS item ----
    item_scores = {}

    # Item 1: Elevated Mood (0-4)
    item_scores["1_elevated_mood"] = score_item(clinical_text, ELEVATED_MOOD_RULES)

    # Item 2: Increased Motor Activity / Energy (0-4)
    item_scores["2_motor_activity_energy"] = score_item(clinical_text, MOTOR_ACTIVITY_RULES)

    # Item 3: Sexual Interest (0-4)
    item_scores["3_sexual_interest"] = score_item(clinical_text, SEXUAL_INTEREST_RULES)

    # Item 4: Sleep (0-4)
    item_scores["4_sleep"] = score_sleep_detail(clinical_text)

    # Item 5: Content (0-4)
    item_scores["5_content"] = score_item(clinical_text, CONTENT_RULES)

    # Item 6: Appearance (0-4)
    item_scores["6_appearance"] = score_item(clinical_text, APPEARANCE_RULES)

    # Item 7: Insight (0-4)
    item_scores["7_insight"] = score_item(clinical_text, INSIGHT_RULES)

    # Item 8: Irritability (0-8)
    item_scores["8_irritability"] = score_item(clinical_text, IRRITABILITY_RULES)

    # Item 9: Speech - Rate and Amount (0-8)
    item_scores["9_speech"] = score_item(clinical_text, SPEECH_RULES)

    # Item 10: Language-Thought Disorder (0-8)
    item_scores["10_language_thought_disorder"] = score_item(clinical_text, THOUGHT_DISORDER_RULES)

    # Item 11: Disruptive-Aggressive Behavior (0-8)
    item_scores["11_disruptive_aggressive_behavior"] = score_item(clinical_text, DISRUPTIVE_RULES)

    # ---- Step 6: Calculate total and severity ----
    total_score = sum(item_scores.values())

    if total_score <= 7:
        severity = "Normal / Remission"
    elif total_score <= 14:
        severity = "Minimal / Mild mania"
    elif total_score <= 25:
        severity = "Moderate mania"
    elif total_score <= 37:
        severity = "Marked / Severe mania"
    else:
        severity = "Extremely severe mania"

    # ---- Step 7: Output ----
    result = {
        "patient_id": patient_id,
        "scale": "Young Mania Rating Scale (YMRS)",
        "item_scores": item_scores,
        "total_score": total_score,
        "max_possible_score": 60,
        "severity_category": severity,
        "scoring_notes": {
            "items_1_to_7": "Scored 0-4 each",
            "items_8_to_11": "Double-weighted, scored 0-8 each",
            "interpretation": {
                "0-7": "Normal/Remission",
                "8-14": "Minimal/Mild mania",
                "15-25": "Moderate mania",
                "26-37": "Marked/Severe mania",
                "38-60": "Extremely severe mania",
            },
        },
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
