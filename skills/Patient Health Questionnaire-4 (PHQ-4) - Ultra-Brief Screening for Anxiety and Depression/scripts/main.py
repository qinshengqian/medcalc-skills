#!/usr/bin/env python3
"""
Patient Health Questionnaire-4 (PHQ-4) Calculator
Ultra-Brief Screening for Anxiety and Depression

The PHQ-4 combines the PHQ-2 (depression) and GAD-2 (anxiety) subscales
into a single 4-item screening instrument.

Items (over the last 2 weeks, how often bothered by):
  Item 1 (GAD-2): Feeling nervous, anxious, or on edge
  Item 2 (GAD-2): Not being able to stop or control worrying
  Item 3 (PHQ-2): Feeling down, depressed, or hopeless
  Item 4 (PHQ-2): Little interest or pleasure in doing things

Each item scored 0-3:
  0 = Not at all
  1 = Several days
  2 = More than half the days
  3 = Nearly every day
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


# ---------------------------------------------------------------------------
# Frequency mapping helpers
# ---------------------------------------------------------------------------
FREQUENCY_MAP = {
    "nearly every day": 3,
    "nearly daily": 3,
    "near-daily": 3,
    "near daily": 3,
    "almost every day": 3,
    "daily": 3,
    "every day": 3,
    "more than half the days": 2,
    "more than half of days": 2,
    "more than half": 2,
    "most days": 2,
    "frequently": 2,
    "several days": 1,
    "some days": 1,
    "occasionally": 1,
    "at times": 1,
    "not at all": 0,
    "denies": 0,
    "no": 0,
    "absent": 0,
}


def extract_frequency_score(text: str, context_window: int = 120) -> int:
    """Extract the most appropriate frequency score from clinical text.
    
    Searches for frequency phrases in the text and returns the highest
    matching score, as clinical documentation tends to describe the
    predominant pattern.
    """
    text_lower = text.lower()
    best_score = 0
    for phrase, score in FREQUENCY_MAP.items():
        if phrase in text_lower:
            best_score = max(best_score, score)
    return best_score


def score_item_from_context(text: str, keywords_pos: list, keywords_neg: list = None) -> int:
    """Score a single PHQ-4 item based on keyword context in clinical text.
    
    Args:
        text: Clinical text to analyze
        keywords_pos: Keywords suggesting the symptom is present
        keywords_neg: Keywords suggesting the symptom is absent
    
    Returns:
        Score 0-3 for the item
    """
    if keywords_neg is None:
        keywords_neg = []

    text_lower = text.lower()

    # Check for explicit denial first
    for kw in keywords_pos:
        for neg in ["denies ", "no ", "denied ", "absent "]:
            if neg + kw in text_lower:
                return 0

    # Check if any positive keyword is mentioned
    symptom_mentioned = any(kw in text_lower for kw in keywords_pos)

    if not symptom_mentioned:
        return 0

    # If symptom is mentioned, determine frequency
    return extract_frequency_score(text)


# ---------------------------------------------------------------------------
# PHQ-4 Item Definitions
# ---------------------------------------------------------------------------
PHQ4_ITEMS = {
    "item1_nervous_anxious_on_edge": {
        "subscale": "GAD-2",
        "description": "Feeling nervous, anxious, or on edge",
        "keywords_pos": [
            "nervous",
            "anxious",
            "on edge",
            "tension",
            "inner tension",
            "restless",
            "restlessness",
            "nervousness",
        ],
        "keywords_neg": ["no anxiety", "denies anxiety", "not anxious"],
    },
    "item2_cannot_stop_worrying": {
        "subscale": "GAD-2",
        "description": "Not being able to stop or control worrying",
        "keywords_pos": [
            "cannot stop worrying",
            "can't stop worrying",
            "control worry",
            "controlling worry",
            "difficulty controlling worry",
            "unable to control worry",
            "persistent worry",
            "worry about multiple",
            "excessive worry",
            "generalized worry",
            "worry on more than half",
        ],
        "keywords_neg": ["denies worry", "no worry"],
    },
    "item3_down_depressed_hopeless": {
        "subscale": "PHQ-2",
        "description": "Feeling down, depressed, or hopeless",
        "keywords_pos": [
            "depressed",
            "depression",
            "down",
            "hopeless",
            "low mood",
            "depressed mood",
            "sadness",
            "feeling down",
        ],
        "keywords_neg": ["denies depression", "not depressed", "no depression"],
    },
    "item4_little_interest_pleasure": {
        "subscale": "PHQ-2",
        "description": "Little interest or pleasure in doing things",
        "keywords_pos": [
            "anhedonia",
            "loss of interest",
            "little interest",
            "no interest",
            "diminished interest",
            "decreased interest",
            "loss of pleasure",
            "little pleasure",
        ],
        "keywords_neg": ["denies anhedonia", "interest intact"],
    },
}


def compute_phq4(item_scores: dict) -> dict:
    """Compute PHQ-4 subscale scores, total score, and interpretations."""
    phq2 = item_scores.get("item3_down_depressed_hopeless", 0) + item_scores.get("item4_little_interest_pleasure", 0)
    gad2 = item_scores.get("item1_nervous_anxious_on_edge", 0) + item_scores.get("item2_cannot_stop_worrying", 0)
    total = phq2 + gad2

    # Subscale screening
    depression_screen = "Positive" if phq2 >= 3 else "Negative"
    anxiety_screen = "Positive" if gad2 >= 3 else "Negative"

    # Overall distress severity
    if total <= 2:
        distress_level = "Normal (no significant distress)"
    elif total <= 5:
        distress_level = "Mild distress"
    elif total <= 8:
        distress_level = "Moderate distress"
    else:
        distress_level = "Severe distress"

    return {
        "item_scores": item_scores,
        "GAD-2_score": gad2,
        "PHQ-2_score": phq2,
        "PHQ-4_total": total,
        "anxiety_screen": anxiety_screen,
        "depression_screen": depression_screen,
        "distress_level": distress_level,
    }


# ---------------------------------------------------------------------------
# EHR Data Retrieval via MCP
# ---------------------------------------------------------------------------
async def get_clinical_text(patient_id: str) -> str:
    """Retrieve all relevant clinical text for PHQ-4 scoring from the EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    combined_text = ""

    # 1. Get admission record data (chief complaints, present illness, etc.)
    query_admission = f"""
        SELECT chief_complaints, present_illness, past_medical_history, personal_history
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY admission_time DESC LIMIT 1;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query_admission},
    )
    if result:
        rows = json.loads(result) if isinstance(result, str) else result
        if isinstance(rows, dict) and "result" in rows:
            rows = json.loads(rows["result"]) if isinstance(rows["result"], str) else rows["result"]
        if isinstance(rows, list) and len(rows) > 0:
            for v in rows[0].values():
                if v:
                    combined_text += str(v) + " "

    # 2. Get examination report data
    query_exam = f"""
        SELECT exam_findings, exam_conclusion, medical_history
        FROM examination_report
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY report_time DESC LIMIT 1;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query_exam},
    )
    if result:
        rows = json.loads(result) if isinstance(result, str) else result
        if isinstance(rows, dict) and "result" in rows:
            rows = json.loads(rows["result"]) if isinstance(rows["result"], str) else rows["result"]
        if isinstance(rows, list) and len(rows) > 0:
            for v in rows[0].values():
                if v:
                    combined_text += str(v) + " "

    # 3. Get diagnostic records for additional context
    query_diag = f"""
        SELECT diagnosis_name, diagnosis_class_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY diagnosis_time DESC LIMIT 5;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query_diag},
    )
    if result:
        rows = json.loads(result) if isinstance(result, str) else result
        if isinstance(rows, dict) and "result" in rows:
            rows = json.loads(rows["result"]) if isinstance(rows["result"], str) else rows["result"]
        if isinstance(rows, list):
            for row in rows:
                for v in row.values():
                    if v:
                        combined_text += str(v) + " "

    await manager.cleanup()
    return combined_text.strip()


# ---------------------------------------------------------------------------
# Main scoring function
# ---------------------------------------------------------------------------
async def score_phq4(patient_id: str) -> dict:
    """Main function: retrieve clinical data and compute PHQ-4 scores."""
    clinical_text = await get_clinical_text(patient_id)

    if not clinical_text:
        return {
            "error": f"No clinical data found for patient {patient_id}",
            "patient_id": patient_id,
        }

    # Score each item
    item_scores = {}
    for item_key, item_def in PHQ4_ITEMS.items():
        score = score_item_from_context(
            clinical_text,
            item_def["keywords_pos"],
            item_def.get("keywords_neg", []),
        )
        item_scores[item_key] = score

    # Compute aggregate scores and interpretations
    results = compute_phq4(item_scores)
    results["patient_id"] = patient_id
    results["clinical_text_source"] = "EHR admission_record + examination_report + diagnostic_record"

    return results


def main():
    parser = argparse.ArgumentParser(
        description="PHQ-4 Ultra-Brief Screening for Anxiety and Depression"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(score_phq4(args.patient_id))

    # Pretty-print results
    print("=" * 65)
    print("  PHQ-4: Ultra-Brief Screening for Anxiety and Depression")
    print("=" * 65)
    print(f"  Patient ID: {result.get('patient_id', 'N/A')}")
    print("-" * 65)
    print("  Item Scores (0=Not at all, 1=Several days, 2=>Half days, 3=Nearly every day):")
    print("-" * 65)

    item_scores = result.get("item_scores", {})
    for item_key, score in item_scores.items():
        desc = PHQ4_ITEMS[item_key]["description"]
        subscale = PHQ4_ITEMS[item_key]["subscale"]
        print(f"  [{subscale}] {desc}: {score}")

    print("-" * 65)
    print(f"  GAD-2 Score (Anxiety):  {result.get('GAD-2_score', 'N/A')} / 6")
    print(f"  PHQ-2 Score (Depression): {result.get('PHQ-2_score', 'N/A')} / 6")
    print(f"  PHQ-4 Total Score:      {result.get('PHQ-4_total', 'N/A')} / 12")
    print("-" * 65)
    print(f"  Anxiety Screen (GAD-2 ≥ 3):   {result.get('anxiety_screen', 'N/A')}")
    print(f"  Depression Screen (PHQ-2 ≥ 3): {result.get('depression_screen', 'N/A')}")
    print(f"  Overall Distress Level:        {result.get('distress_level', 'N/A')}")
    print("=" * 65)

    # Clinical recommendations
    print("\n  Clinical Recommendations:")
    if result.get('depression_screen') == 'Positive':
        print("  ⚠ Positive depression screen → Administer full PHQ-9 for severity assessment")
    if result.get('anxiety_screen') == 'Positive':
        print("  ⚠ Positive anxiety screen → Administer full GAD-7 for severity assessment")
    total = result.get('PHQ-4_total', 0)
    if total >= 6:
        print("  ⚠ Moderate-to-severe psychological distress → Further clinical evaluation warranted")
    print("  ℹ Always assess suicidal ideation separately regardless of PHQ-4 score")
    print("=" * 65)


if __name__ == "__main__":
    main()
