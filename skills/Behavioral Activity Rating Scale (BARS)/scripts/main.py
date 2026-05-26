#!/usr/bin/env python3
"""
Behavioral Activity Rating Scale (BARS) Calculator

A validated single-item 7-point observational scale to assess agitation severity
in emergency and psychiatric settings based on observed patient behavior.

BARS Scoring:
  1 = Difficult or unable to rouse
  2 = Asleep but responds to verbal or physical contact
  3 = Drowsy, appears sedated
  4 = Quiet and awake (normal level of activity)
  5 = Signs of overt (physical or verbal) activity, calms down with instruction
  6 = Extremely or continuously active, not requiring restraint
  7 = Violent, requires restraint

Interpretation:
  BARS 1-3: Sedation range; additional medical workup may be needed.
  BARS 4: Normal behavioral activity; no intervention needed.
  BARS 5-6: Agitation range; verbal de-escalation or behavioral interventions indicated.
  BARS 7: Severe agitation/violence; likely requires pharmacologic intervention and/or restraints.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


# BARS score definitions with keywords for pattern matching
BARS_DEFINITIONS = {
    7: {
        "category": "Violent, requires restraint",
        "keywords": [
            "violent", "requires restraint", "restrained", "physical restraint",
            "4-point restraint", "leather restraint", "assaultive",
            "physically aggressive", "attacking", "throwing objects",
            "danger to self or others", "requiring restraint",
            "needs restraint", "in restraints"
        ]
    },
    6: {
        "category": "Extremely or continuously active, not requiring restraint",
        "keywords": [
            "extremely active", "continuously active", "extremely and continuously active",
            "pacing constantly", "constantly pacing", "unable to sit still",
            "not requiring restraint", "without need for restraints",
            "without requiring restraint", "marked psychomotor activation",
            "restless psychomotor activity", "markedly increased goal-directed activity",
            "hyperactive", "psychomotor agitation"
        ]
    },
    5: {
        "category": "Signs of overt (physical or verbal) activity, calms down with instruction",
        "keywords": [
            "overtly active", "calms with instruction", "calms down with instruction",
            "calmed with instruction", "calmed with verbal de-escalation",
            "verbal de-escalation", "de-escalation", "overt activity",
            "agitated but calms", "agitated but cooperative",
            "redirectable", "can be redirected"
        ]
    },
    4: {
        "category": "Quiet and awake (normal level of activity)",
        "keywords": [
            "quiet and awake", "quiet, awake", "quiet and cooperative",
            "quiet, awake, and cooperative", "normal level of activity",
            "cooperative for assessment", "cooperative for evaluation",
            "calm and cooperative"
        ]
    },
    3: {
        "category": "Drowsy, appears sedated",
        "keywords": [
            "drowsy", "appears sedated", "sedated", "somnolent",
            "lethargic", "difficulty staying awake"
        ]
    },
    2: {
        "category": "Asleep but responds to verbal or physical contact",
        "keywords": [
            "asleep but responds", "sleeping but arousable",
            "arousable to verbal", "arousable to physical",
            "responds to verbal contact", "responds to physical contact"
        ]
    },
    1: {
        "category": "Difficult or unable to arouse",
        "keywords": [
            "difficult to arouse", "unable to arouse", "unarousable",
            "unresponsive", "comatose", "obtunded", "stuporous",
            "cannot be aroused"
        ]
    }
}


def get_interpretation(bars_score: int) -> str:
    """Return clinical interpretation based on BARS score."""
    if bars_score <= 3:
        return (
            "Sedation range (BARS 1-3): Additional medical workup may be needed "
            "to identify causes of decreased responsiveness. "
            "Broaden differential to include possible medical causes. "
            "Patients with BARS 1 require close monitoring."
        )
    elif bars_score == 4:
        return (
            "Normal behavioral activity (BARS 4): No intervention needed. "
            "Patient is in a good place to proceed with full evaluation."
        )
    elif bars_score <= 6:
        return (
            "Agitation range (BARS 5-6): Attempt verbal de-escalation or other "
            "behavioral interventions before resorting to chemical or physical restraints. "
            "BARS 5 indicates overt activity that calms with instruction. "
            "BARS 6 indicates extreme/continuous activity without need for restraint."
        )
    else:
        return (
            "Severe agitation/violence (BARS 7): Patient likely requires pharmacologic "
            "intervention and/or physical restraints. May require additional medical workup. "
            "Broaden differential to include possible medical causes of agitation."
        )


def parse_sql_result(raw):
    """Parse SQL result from MCPManager which may return string or dict."""
    if raw is None:
        return []
    try:
        if isinstance(raw, dict) and "result" in raw:
            inner = raw["result"]
            data = json.loads(inner) if isinstance(inner, str) else inner
        elif isinstance(raw, str):
            data = json.loads(raw)
        else:
            return []
        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and "result" in data[0]:
                inner2 = data[0]["result"]
                return json.loads(inner2) if isinstance(inner2, str) else (inner2 if isinstance(inner2, list) else [])
            return data
        return []
    except (json.JSONDecodeError, TypeError):
        return []


def determine_bars_score(clinical_text: str) -> dict:
    """
    Determine the BARS score based on clinical text using keyword pattern matching.

    The function evaluates the clinical text against BARS definitions starting
    from the most severe (score 7) down to the least severe (score 1), and
    returns the highest matching score. For temporal changes (e.g., initially
    agitated, now calm), it prioritizes the most recent/current state.

    Args:
        clinical_text: Combined clinical text from EHR records

    Returns:
        Dictionary with bars_score, bars_category, and matching_evidence
    """
    text_lower = clinical_text.lower()

    # Track all matching scores and their evidence
    matches = []

    for score in [7, 6, 5, 4, 3, 2, 1]:
        definition = BARS_DEFINITIONS[score]
        matched_keywords = []
        for keyword in definition["keywords"]:
            if keyword.lower() in text_lower:
                matched_keywords.append(keyword)
        if matched_keywords:
            matches.append({
                "score": score,
                "category": definition["category"],
                "matched_keywords": matched_keywords
            })

    if not matches:
        return {
            "bars_score": None,
            "bars_category": "Unable to determine - insufficient behavioral data",
            "matching_evidence": [],
            "note": "Could not match clinical documentation to BARS criteria. Manual assessment required."
        }

    # For determining the CURRENT BARS score, we need to consider temporal context.
    # If the text describes a progression (e.g., "initially extremely active... after
    # de-escalation... quiet and cooperative"), the most recent state should be used.

    # Check for temporal progression indicators that suggest the patient has calmed
    temporal_calm_patterns = [
        r"after\s+de-?escalation[^.]*?(?:quiet|cooperative|calm)",
        r"(?:after|following|post)\s+(?:verbal\s+)?de-?escalation[^.]*?(?:quiet|cooperative|calm)",
        r"later\s+(?:quiet|cooperative|calm)",
        r"now\s+(?:quiet|cooperative|calm)",
        r"currently\s+(?:quiet|cooperative|calm)",
        r"(?:calmed|settled)\s+(?:down|with)"
    ]

    has_calm_progression = any(
        re.search(pattern, text_lower) for pattern in temporal_calm_patterns
    )

    # Check for temporal agitation indicators (current state is still agitated)
    temporal_agitated_patterns = [
        r"(?:currently|still|remains)\s+(?:extremely|continuously|highly)\s+active",
        r"(?:currently|still|remains)\s+agitated",
        r"(?:unable|cannot)\s+(?:to\s+)?(?:sit\s+still|calm)"
    ]

    has_agitated_current = any(
        re.search(pattern, text_lower) for pattern in temporal_agitated_patterns
    )

    # If there's evidence of calm progression, prefer lower scores (4-5 range)
    # If there's evidence of current agitation, prefer higher scores (5-6 range)
    # Otherwise, take the highest matching score as the most severe observed state

    if has_calm_progression and not has_agitated_current:
        # Patient has calmed; find the most recent/current (lowest score = calmest) state
        calm_matches = [m for m in matches if m["score"] in [4, 5]]
        if calm_matches:
            best_match = calm_matches[-1]  # Lowest score = most recent/current calm state
        else:
            best_match = matches[-1]
    elif has_agitated_current:
        # Patient is currently still agitated
        agitated_matches = [m for m in matches if m["score"] in [5, 6, 7]]
        if agitated_matches:
            best_match = agitated_matches[0]  # Highest score in agitated range
        else:
            best_match = matches[0]
    else:
        # No clear temporal indicators; use the highest matching score
        # as the most severe observed state
        best_match = matches[0]

    return {
        "bars_score": best_match["score"],
        "bars_category": best_match["category"],
        "matching_evidence": [m["matched_keywords"] for m in matches],
        "all_matches": matches,
        "note": f"Score {best_match['score']} determined from clinical documentation. "
                f"Keywords matched: {', '.join(best_match['matched_keywords'])}."
    }


async def calculate_bars(patient_id: str) -> dict:
    """
    Calculate BARS score for a given patient by querying EHR data.

    Args:
        patient_id: The patient identifier

    Returns:
        Dictionary containing BARS score, category, interpretation, and evidence
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission records for behavioral observations
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT chief_complaints, present_illness, physical_examination,
                           special_examination, document_content, accessory_examination,
                           intact_physical_examination
                    FROM admission_record
                    WHERE patient_id = '{patient_id}'
                    ORDER BY admission_time DESC
                    LIMIT 1
                """
            }
        )

        # Query examination reports for behavioral observations
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT exam_findings, exam_conclusion, summary_note,
                           intact_exam_report, medical_history
                    FROM examination_report
                    WHERE patient_id = '{patient_id}'
                    ORDER BY report_time DESC
                    LIMIT 1
                """
            }
        )

        # Query vital signs for tachycardia and other agitation correlates
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT heart_rate, systolic_pressure, diastolic_pressure,
                           temperature, breathe
                    FROM vital_signs
                    WHERE patient_id = '{patient_id}'
                    ORDER BY measure_time DESC
                    LIMIT 1
                """
            }
        )

        # Combine all clinical text for analysis
        clinical_texts = []

        admission_records = parse_sql_result(admission_result)
        if admission_records and len(admission_records) > 0:
            record = admission_records[0]
            for field in ["chief_complaints", "present_illness", "physical_examination",
                         "special_examination", "document_content", "accessory_examination",
                         "intact_physical_examination"]:
                if record.get(field):
                    clinical_texts.append(str(record[field]))

        exam_records = parse_sql_result(exam_result)
        if exam_records and len(exam_records) > 0:
            record = exam_records[0]
            for field in ["exam_findings", "exam_conclusion", "summary_note",
                         "intact_exam_report", "medical_history"]:
                if record.get(field):
                    clinical_texts.append(str(record[field]))

        combined_text = " | ".join(clinical_texts)

        if not combined_text.strip():
            return {
                "patient_id": patient_id,
                "bars_score": None,
                "bars_category": "Unable to determine",
                "interpretation": "No clinical documentation found for this patient.",
                "matching_evidence": []
            }

        # Determine BARS score from clinical text
        bars_result = determine_bars_score(combined_text)

        # Add interpretation
        bars_result["interpretation"] = (
            get_interpretation(bars_result["bars_score"])
            if bars_result["bars_score"]
            else "Unable to determine BARS score from available clinical data."
        )

        # Extract vital signs as supporting data
        vitals_records = parse_sql_result(vitals_result)
        vitals_info = vitals_records[0] if vitals_records else {}

        bars_result["patient_id"] = patient_id
        bars_result["supporting_vitals"] = vitals_info

        return bars_result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Behavioral Activity Rating Scale (BARS) score for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_bars(args.patient_id))

    # Format output
    print("=" * 60)
    print("BEHAVIORAL ACTIVITY RATING SCALE (BARS)")
    print("=" * 60)
    print(f"Patient ID: {result.get('patient_id', 'N/A')}")
    print(f"BARS Score: {result.get('bars_score', 'N/A')}")
    print(f"Category:   {result.get('bars_category', 'N/A')}")
    print("-" * 60)
    print(f"Interpretation: {result.get('interpretation', 'N/A')}")
    if result.get('note'):
        print(f"Note: {result.get('note')}")
    if result.get('all_matches'):
        print("\nAll matching BARS levels found in documentation:")
        for match in result['all_matches']:
            print(f"  Score {match['score']} ({match['category']}): {', '.join(match['matched_keywords'])}")
    if result.get('supporting_vitals'):
        vitals = result['supporting_vitals']
        print("\nSupporting Vitals:")
        if vitals.get('heart_rate'):
            print(f"  Heart Rate: {vitals['heart_rate']} bpm")
        if vitals.get('systolic_pressure') and vitals.get('diastolic_pressure'):
            print(f"  Blood Pressure: {vitals['systolic_pressure']}/{vitals['diastolic_pressure']} mmHg")
        if vitals.get('temperature'):
            print(f"  Temperature: {vitals['temperature']} C")
        if vitals.get('breathe'):
            print(f"  Respiratory Rate: {vitals['breathe']}/min")
    print("=" * 60)


if __name__ == "__main__":
    main()