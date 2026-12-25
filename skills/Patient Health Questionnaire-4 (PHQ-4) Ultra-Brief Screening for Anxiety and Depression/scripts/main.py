#!/usr/bin/env python3
"""
Patient Health Questionnaire-4 (PHQ-4): Ultra-Brief Screening for Anxiety and Depression

Derives PHQ-4 scores from clinical documentation in the EHR.
The PHQ-4 combines PHQ-2 (depression) and GAD-2 (anxiety) subscales.

Items (over the last 2 weeks, scored 0-3):
  GAD-2 (Anxiety):
    1. Feeling nervous, anxious, or on edge
    2. Not being able to stop or control worrying
  PHQ-2 (Depression):
    3. Feeling down, depressed, or hopeless
    4. Little interest or pleasure in doing things

Response options: 0=Not at all, 1=Several days, 2=More than half the days, 3=Nearly every day
"""

import argparse
import asyncio
import json
import os
import re
import sys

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
        # MCP returns a JSON string like: [{"sql_id": 0, "result": [...data...]}]
        if isinstance(result, str):
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                first = parsed[0]
                if isinstance(first, dict) and "result" in first:
                    return first["result"]
                return parsed
            if isinstance(parsed, dict) and "result" in parsed:
                return parsed["result"]
            return parsed if isinstance(parsed, list) else []
        if isinstance(result, list) and len(result) > 0:
            first = result[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
            return result
        if isinstance(result, dict) and "result" in result:
            return result["result"]
        return []
    finally:
        await manager.cleanup()


def score_frequency(text: str, symptom_keywords: list, context: str = "") -> int:
    """
    Derive a 0-3 frequency score based on clinical text descriptions.
    
    Scoring logic:
      3 = Nearly every day / constant / daily / marked
      2 = More than half the days / frequent / moderate
      1 = Several days / occasional / mild
      0 = Not at all / absent / denied
    
    Uses a proximity-based approach: finds the closest frequency descriptor
    to each symptom keyword within a window of nearby text.
    """
    combined_text = (text + " " + context).lower()
    
    # Check if any symptom keyword is present
    keyword_found = any(kw in combined_text for kw in symptom_keywords)
    if not keyword_found:
        return 0
    
    # Check for explicit denial/absence of this specific symptom
    denial_found = False
    for kw in symptom_keywords:
        if kw not in combined_text:
            continue
        denial_patterns = [
            r"den(ies|ied|y)\s+(any\s+)?" + re.escape(kw),
            r"no\s+" + re.escape(kw),
            r"absent\s+" + re.escape(kw),
            r"without\s+" + re.escape(kw),
        ]
        for pattern in denial_patterns:
            if re.search(pattern, combined_text):
                denial_found = True
                break
        if denial_found:
            break
    
    if denial_found:
        return 0
    
    # Proximity-based scoring: find frequency descriptors closest to symptom keywords
    # Define frequency patterns and their scores
    freq_patterns = [
        (3, r"nearly\s+every\s+day"),
        (3, r"every\s+day"),
        (3, r"near-daily"),
        (3, r"near\s+daily"),
        (3, r"almost\s+daily"),
        (3, r"constantly"),
        (3, r"most\s+days"),
        (3, r"continuous"),
        (2, r"more\s+than\s+half"),
        (2, r"majority\s+of\s+days"),
        (2, r"frequent"),
        (2, r"often"),
        (1, r"several\s+days"),
        (1, r"some\s+days"),
        (1, r"occasional"),
        (1, r"sometimes"),
        (1, r"intermittent"),
    ]
    
    # For each symptom keyword, find the closest frequency pattern
    best_score = 0
    best_distance = float('inf')
    
    for kw in symptom_keywords:
        if kw not in combined_text:
            continue
        # Find all positions of this keyword
        for match in re.finditer(re.escape(kw), combined_text):
            kw_pos = match.start()
            # Look for frequency patterns near this keyword (within 120 chars)
            window_start = max(0, kw_pos - 80)
            window_end = min(len(combined_text), kw_pos + len(kw) + 80)
            window_text = combined_text[window_start:window_end]
            
            for score, pattern in freq_patterns:
                freq_match = re.search(pattern, window_text)
                if freq_match:
                    freq_pos = window_start + freq_match.start()
                    distance = abs(freq_pos - kw_pos)
                    if distance < best_distance or (distance == best_distance and score > best_score):
                        best_score = score
                        best_distance = distance
    
    if best_score > 0:
        return best_score
    
    # Fallback: look at sentences containing symptom keywords for severity descriptors
    relevant_segments = []
    sentences = re.split(r'[.;!?]', combined_text)
    for sent in sentences:
        if any(kw in sent for kw in symptom_keywords):
            relevant_segments.append(sent)
    
    if not relevant_segments:
        relevant_segments = [combined_text]
    
    segment_text = " ".join(relevant_segments)
    
    # Check severity descriptors as fallback
    severity_patterns = [
        (3, r"marked"),
        (3, r"severe"),
        (2, r"moderate"),
        (1, r"mild"),
    ]
    for score, pattern in severity_patterns:
        if re.search(pattern, segment_text):
            return score
    
    # Default if symptom is mentioned but frequency/severity unclear
    return 1


async def calculate_phq4(patient_id: str) -> dict:
    """Calculate PHQ-4 scores for a given patient based on EHR data."""
    
    # Query admission records for clinical history
    admission_query = f"""
    SELECT chief_complaints, present_illness, past_medical_history, personal_history,
           admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 1;
    """
    admission_data = await execute_sql(admission_query)
    
    # Query examination reports for detailed clinical findings
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 1;
    """
    exam_data = await execute_sql(exam_query)
    
    # Combine all clinical text for analysis
    clinical_text = ""
    if admission_data and isinstance(admission_data, list) and len(admission_data) > 0:
        rec = admission_data[0]
        clinical_text += " " + (rec.get("chief_complaints") or "")
        clinical_text += " " + (rec.get("present_illness") or "")
        clinical_text += " " + (rec.get("past_medical_history") or "")
        clinical_text += " " + (rec.get("personal_history") or "")
    if exam_data and isinstance(exam_data, list) and len(exam_data) > 0:
        rec = exam_data[0]
        clinical_text += " " + (rec.get("exam_findings") or "")
        clinical_text += " " + (rec.get("exam_conclusion") or "")
        clinical_text += " " + (rec.get("medical_history") or "")
    
    # Derive individual PHQ-4 item scores from clinical documentation
    
    # GAD-2 Item 1: Feeling nervous, anxious, or on edge
    item1_keywords = ["nervous", "anxious", "on edge", "anxiety", "tension",
                      "restless", "restlessness", "nervousness"]
    item1_score = score_frequency(clinical_text, item1_keywords)
    
    # GAD-2 Item 2: Not being able to stop or control worrying
    item2_keywords = ["worry", "worrying", "control.*worry", "cannot stop",
                      "unable to stop", "difficulty controlling", "trouble relaxing"]
    item2_score = score_frequency(clinical_text, item2_keywords)
    
    # PHQ-2 Item 3: Feeling down, depressed, or hopeless
    item3_keywords = ["depress", "down", "hopeless", "sad", "low mood",
                      "unhappy", "blue", "somber"]
    item3_score = score_frequency(clinical_text, item3_keywords)
    
    # PHQ-2 Item 4: Little interest or pleasure in doing things
    item4_keywords = ["anhedonia", "little interest", "loss of interest",
                      "no interest", "pleasure", "cannot enjoy", "loss of pleasure"]
    item4_score = score_frequency(clinical_text, item4_keywords)
    
    # Calculate subscale and total scores
    gad2_score = item1_score + item2_score
    phq2_score = item3_score + item4_score
    phq4_total = gad2_score + phq2_score
    
    # Determine screening results
    depression_screen = "Positive (PHQ-2 ≥ 3)" if phq2_score >= 3 else "Negative (PHQ-2 < 3)"
    anxiety_screen = "Positive (GAD-2 ≥ 3)" if gad2_score >= 3 else "Negative (GAD-2 < 3)"
    
    # Overall distress level
    if phq4_total >= 9:
        overall_screen = "Severe psychological distress"
    elif phq4_total >= 6:
        overall_screen = "Moderate psychological distress"
    elif phq4_total >= 3:
        overall_screen = "Mild psychological distress"
    else:
        overall_screen = "No significant psychological distress"
    
    # Build follow-up recommendations
    follow_up = []
    if phq2_score >= 3:
        follow_up.append("Administer full PHQ-9 to assess depression severity")
    if gad2_score >= 3:
        follow_up.append("Administer full GAD-7 to assess anxiety severity")
    if phq4_total >= 6:
        follow_up.append("Consider comprehensive psychiatric evaluation")
    if not follow_up:
        follow_up.append("No further screening required at this time")
    
    result = {
        "patient_id": patient_id,
        "phq4_items": {
            "item1_nervous_anxious_on_edge": item1_score,
            "item2_cannot_stop_controlling_worry": item2_score,
            "item3_feeling_down_depressed_hopeless": item3_score,
            "item4_little_interest_or_pleasure": item4_score,
        },
        "gad2_anxiety_subscale": gad2_score,
        "phq2_depression_subscale": phq2_score,
        "phq4_total": phq4_total,
        "depression_screen": depression_screen,
        "anxiety_screen": anxiety_screen,
        "overall_distress": overall_screen,
        "follow_up_recommendations": follow_up,
        "interpretation": {
            "gad2_range": "0-6 (0=none, 3=mild, 6=severe anxiety symptoms)",
            "phq2_range": "0-6 (0=none, 3=mild, 6=severe depression symptoms)",
            "phq4_range": "0-12 (0-2=none, 3-5=mild, 6-8=moderate, 9-12=severe distress)",
            "positive_screen_threshold": "PHQ-2 ≥ 3 or GAD-2 ≥ 3 warrants full assessment"
        }
    }
    
    return result


async def main():
    parser = argparse.ArgumentParser(
        description="PHQ-4: Ultra-Brief Screening for Anxiety and Depression"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    
    result = await calculate_phq4(args.patient_id)
    
    # Pretty print the result
    print("=" * 60)
    print("PHQ-4: Ultra-Brief Screening for Anxiety and Depression")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print()
    print("Item Scores (0=Not at all, 1=Several days, 2=More than half the days, 3=Nearly every day):")
    print(f"  1. Feeling nervous, anxious, or on edge:           {result['phq4_items']['item1_nervous_anxious_on_edge']}")
    print(f"  2. Not being able to stop or control worrying:     {result['phq4_items']['item2_cannot_stop_controlling_worry']}")
    print(f"  3. Feeling down, depressed, or hopeless:           {result['phq4_items']['item3_feeling_down_depressed_hopeless']}")
    print(f"  4. Little interest or pleasure in doing things:    {result['phq4_items']['item4_little_interest_or_pleasure']}")
    print()
    print("Subscale Scores:")
    print(f"  GAD-2 (Anxiety subscale):  {result['gad2_anxiety_subscale']} / 6")
    print(f"  PHQ-2 (Depression subscale): {result['phq2_depression_subscale']} / 6")
    print(f"  PHQ-4 (Total score):       {result['phq4_total']} / 12")
    print()
    print("Screening Results:")
    print(f"  Depression screen: {result['depression_screen']}")
    print(f"  Anxiety screen:    {result['anxiety_screen']}")
    print(f"  Overall distress:  {result['overall_distress']}")
    print()
    print("Follow-up Recommendations:")
    for i, rec in enumerate(result['follow_up_recommendations'], 1):
        print(f"  {i}. {rec}")
    print()
    print("Reference Ranges:")
    for key, val in result['interpretation'].items():
        print(f"  {key}: {val}")
    print("=" * 60)
    
    # Also output as JSON for programmatic use
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
