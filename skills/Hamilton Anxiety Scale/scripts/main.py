#!/usr/bin/env python3
"""
Hamilton Anxiety Rating Scale (HAM-A) Calculator

Clinician-rated scale measuring severity of anxiety symptoms across 14 items
(psychic and somatic), used to guide treatment planning.

Each item is scored 0-4:
  0 = Not present
  1 = Mild
  2 = Moderate
  3 = Severe
  4 = Very severe / Incapacitating
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient clinical data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for clinical narrative
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, chief_complaints, present_illness, past_medical_history,
                   personal_history, physical_examination, admission_diagnosis, discharge_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC LIMIT 5
            """
        }
    )

    # Query examination reports for clinician observations
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 5
            """
        }
    )

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT measure_time, systolic_pressure, diastolic_pressure,
                   heart_rate, pulse, temperature, breathe
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 5
            """
        }
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC LIMIT 10
            """
        }
    )

    await manager.cleanup()

    # Parse results - MCP returns [{"sql_id": 0, "result": [...records...]}]
    def extract_records(raw_result):
        if not raw_result:
            return []
        parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
        return parsed

    data = {
        "admission": extract_records(admission_result),
        "examination": extract_records(exam_result),
        "vitals": extract_records(vitals_result),
        "diagnoses": extract_records(diag_result),
    }

    return data


def score_ham_a(data: dict) -> dict:
    """
    Score the Hamilton Anxiety Rating Scale based on clinical data.

    HAM-A Items:
    Psychic Anxiety (1-6):
      1. Anxious mood
      2. Tension
      3. Fears
      4. Insomnia
      5. Cognitive
      6. Depressed mood

    Somatic Anxiety (7-14):
      7. Muscular
      8. Sensory
      9. Cardiovascular
      10. Respiratory
      11. Gastrointestinal
      12. Genitourinary
      13. Autonomic
      14. Behavior at interview
    """
    # Combine all clinical text for analysis
    clinical_text = ""
    exam_findings = ""

    if data.get("admission"):
        for rec in data["admission"]:
            if isinstance(rec, dict):
                clinical_text += " " + (rec.get("chief_complaints") or "")
                clinical_text += " " + (rec.get("present_illness") or "")
                clinical_text += " " + (rec.get("physical_examination") or "")

    if data.get("examination"):
        for rec in data["examination"]:
            if isinstance(rec, dict):
                exam_findings += " " + (rec.get("exam_findings") or "")
                clinical_text += " " + (rec.get("exam_findings") or "")

    clinical_text = clinical_text.lower()
    exam_findings_lower = exam_findings.lower()

    # Extract vital signs
    heart_rate = None
    if data.get("vitals"):
        for rec in data["vitals"]:
            if isinstance(rec, dict):
                hr = rec.get("heart_rate")
                if hr:
                    try:
                        heart_rate = float(hr)
                    except (ValueError, TypeError):
                        pass
                    break

    # ---- Score each HAM-A item based on clinical data ----

    # Item 1: Anxious mood
    # Keywords: worry, nervousness, anxious, anticipation, fearful, irritability
    item1 = 0
    if "anxious mood" in exam_findings_lower and "moderate" in exam_findings_lower.split("anxious mood")[0].split(";")[-1]:
        item1 = 2
    elif any(kw in clinical_text for kw in ["anxious mood", "nervousness", "anxious"]):
        if "near-daily" in clinical_text or "nearly every day" in clinical_text:
            item1 = 2  # moderate frequency
        elif "daily" in clinical_text or "constant" in clinical_text:
            item1 = 3
    if item1 == 0:
        if any(kw in clinical_text for kw in ["worry", "nervous", "fearful"]):
            item1 = 2  # moderate if frequent worry
    # Refine based on explicit clinician observation
    if "anxious mood and tension moderate" in exam_findings_lower:
        item1 = 2

    # Item 2: Tension
    # Keywords: tension, restlessness, unable to relax, fatigability, startle, trembling
    item2 = 0
    if "inner tension marked" in exam_findings_lower or "tension marked" in exam_findings_lower:
        item2 = 3
    elif "tension moderate" in exam_findings_lower:
        item2 = 2
    elif "tension mild" in exam_findings_lower:
        item2 = 1
    elif any(kw in clinical_text for kw in ["tension", "restlessness", "trouble relaxing", "unable to relax"]):
        # Check for 'marked' specifically in tension-related context, not from unrelated items
        tension_context_words = ["tension", "restlessness", "restless", "unable to relax", "trouble relaxing"]
        has_marked_tension = any(tw + " marked" in clinical_text or "marked " + tw in clinical_text for tw in tension_context_words)
        if has_marked_tension or "marked tension" in clinical_text:
            item2 = 3
        elif any(kw in clinical_text for kw in ["moderate", "trouble relaxing", "restlessness"]):
            item2 = 2
        else:
            item2 = 1

    # Item 3: Fears
    # Keywords: fear of dark, strangers, being alone, animals, crowds, anticipatory fear
    item3 = 0
    if "fears mild" in exam_findings_lower:
        item3 = 1
    elif "fears moderate" in exam_findings_lower:
        item3 = 2
    elif "fears severe" in exam_findings_lower:
        item3 = 3
    elif any(kw in clinical_text for kw in ["something bad might happen", "something bad may happen",
                                                 "sense that something bad", "impending doom",
                                                 "fearful anticipation"]):
        item3 = 1  # mild - sense of impending doom but not specific phobias

    # Item 4: Insomnia
    # Keywords: difficulty falling asleep, broken sleep, unsatisfying sleep, nightmares
    item4 = 0
    if "sleep disturbance moderate" in exam_findings_lower or "marked sleep reduction" in exam_findings_lower:
        item4 = 3
    elif "sleep disturbance mild" in exam_findings_lower:
        item4 = 1
    elif any(kw in clinical_text for kw in ["insomnia", "poor sleep", "sleep difficulty", "difficulty falling asleep",
                                               "difficulty in falling asleep", "takes", "broken sleep",
                                               "wakes at least once", "wake up during the night"]):
        # Check for both onset and maintenance insomnia
        has_onset = any(kw in clinical_text for kw in ["difficulty falling asleep", "difficulty in falling asleep",
                                                         "sleep-onset", "takes", "minutes to fall asleep",
                                                         "difficulty initiating", "initiating and"])
        has_maintenance = any(kw in clinical_text for kw in ["broken sleep", "wakes at least once",
                                                               "wake up during the night", "waking up",
                                                               "maintenance", "maintaining sleep",
                                                               "and maintaining"])
        if has_onset and has_maintenance:
            item4 = 2  # both onset and maintenance = moderate (conservative; upgrade to 3 if severely disruptive)
        elif has_onset or has_maintenance:
            item4 = 2  # one type = moderate
        elif "poor sleep" in clinical_text or "insomnia" in clinical_text:
            item4 = 2
        else:
            item4 = 1

    # Item 5: Cognitive
    # Keywords: concentration difficulty, poor memory
    item5 = 0
    if "cognitive symptoms" in exam_findings_lower and "moderate" in exam_findings_lower:
        item5 = 2
    if "marked concentration difficulty" in exam_findings_lower or ("concentration difficulty" in exam_findings_lower and "marked" in exam_findings_lower):
        item5 = 3
    elif "concentration" in clinical_text or "cognitive" in clinical_text or "memory" in clinical_text or "attention" in clinical_text:
        # Check severity only in concentration/cognitive context (narrow window)
        cog_context = ""
        for kw in ["concentration", "cognitive", "memory", "attention"]:
            idx = clinical_text.find(kw)
            if idx >= 0:
                cog_context = clinical_text[max(0, idx - 30):idx + 40]
                break
        # Only match marked/severe if directly modifying cognitive terms
        if ("marked concentration" in cog_context or "severe concentration" in cog_context or
            "marked cognitive" in cog_context):
            item5 = 3
        elif "mildly" in cog_context or "mild " in cog_context:
            item5 = 1
        elif "difficulty" in cog_context or "difficulties" in cog_context or "moderate" in cog_context or "diminished" in cog_context or "impaired" in cog_context:
            item5 = 2
        else:
            item5 = 1

    # Item 6: Depressed mood
    # Keywords: loss of interest, anhedonia, depression, early waking
    item6 = 0
    if "depressed mood moderate" in exam_findings_lower:
        item6 = 2
    elif "depressed mood severe" in exam_findings_lower or "marked sadness" in exam_findings_lower:
        item6 = 3
    elif "depressed mood mild" in exam_findings_lower:
        item6 = 1
    elif any(kw in clinical_text for kw in ["depressed mood", "anhedonia", "loss of interest",
                                               "reduced interest", "feeling down", "low mood"]):
        # Search ALL occurrences of mood-related keywords and check severity in narrow context
        best_severity = 0
        for kw in ["depressed mood", "anhedonia", "loss of interest", "reduced interest",
                    "feeling down", "low mood", "low energy"]:
            start = 0
            while True:
                idx = clinical_text.find(kw, start)
                if idx < 0:
                    break
                # Narrow context to avoid picking up 'marked functional impairment'
                mood_context = clinical_text[max(0, idx - 30):idx + 40]
                # Only match marked/severe if directly modifying mood terms
                if ("marked depression" in mood_context or "marked sadness" in mood_context or
                    "severe depression" in mood_context or "severe depressed" in mood_context):
                    best_severity = max(best_severity, 3)
                elif "moderate" in mood_context or "most days" in mood_context or "more than half" in mood_context:
                    best_severity = max(best_severity, 2)
                elif "mild" in mood_context:
                    best_severity = max(best_severity, 1)
                else:
                    best_severity = max(best_severity, 1)
                start = idx + len(kw)
        item6 = best_severity if best_severity > 0 else 1
    if "marked sadness" in exam_findings_lower:
        item6 = 3

    # Item 7: Muscular
    # Keywords: pains, aches, twitching, stiffness, grinding teeth, tremor, restlessness
    item7 = 0
    if "muscular" in exam_findings_lower and "mild" in exam_findings_lower:
        item7 = 1
    elif "muscular moderate" in exam_findings_lower or "muscular symptoms moderate" in exam_findings_lower:
        item7 = 2
    elif "muscular severe" in exam_findings_lower:
        item7 = 3
    elif any(kw in clinical_text for kw in ["muscle tension", "tremor", "twitching", "stiffness"]):
        item7 = 1
    elif "restlessness" in clinical_text:
        # Mild restlessness indicates mild muscular tension
        if "marked restlessness" in clinical_text or "severe restlessness" in clinical_text:
            item7 = 2
        else:
            item7 = 1

    # Item 8: Sensory
    # Keywords: tinnitus, blurring vision, hot/cold flushes, weakness, pricking
    item8 = 0
    if "sensory" in exam_findings_lower and "mild" in exam_findings_lower:
        item8 = 1
    elif "sensory moderate" in exam_findings_lower:
        item8 = 2
    elif any(kw in clinical_text for kw in ["tinnitus", "blurring", "hot flushes", "cold flushes"]):
        item8 = 1

    # Item 9: Cardiovascular
    # Keywords: tachycardia, palpitations, chest pain, fainting
    item9 = 0
    if heart_rate and heart_rate > 100:
        item9 = 2
    elif heart_rate and heart_rate > 90:
        item9 = 1
    if "cardiovascular" in exam_findings_lower and "mild" in exam_findings_lower:
        item9 = max(item9, 1)
    elif "cardiovascular moderate" in exam_findings_lower:
        item9 = max(item9, 2)
    elif any(kw in clinical_text for kw in ["palpitation", "tachycardia", "chest pain"]):
        item9 = max(item9, 1)

    # Item 10: Respiratory
    # Keywords: chest constriction, choking, sighing, dyspnea
    item10 = 0
    if "respiratory" in exam_findings_lower and "mild" in exam_findings_lower:
        item10 = 1
    elif "respiratory moderate" in exam_findings_lower:
        item10 = 2
    elif any(kw in clinical_text for kw in ["dyspnea", "shortness of breath", "chest constriction"]):
        item10 = 1

    # Item 11: Gastrointestinal
    # Keywords: dysphagia, abdominal pain, nausea, constipation, diarrhea
    item11 = 0
    if "gastrointestinal" in exam_findings_lower and "mild" in exam_findings_lower:
        item11 = 1
    elif "gastrointestinal moderate" in exam_findings_lower:
        item11 = 2
    elif any(kw in clinical_text for kw in ["nausea", "abdominal pain", "appetite"]):
        if "appetite reduction" in clinical_text or "decrease in appetite" in clinical_text:
            item11 = 1  # mild GI involvement
        else:
            item11 = 1

    # Item 12: Genitourinary
    # Keywords: frequency, urgency, amenorrhea, loss of libido, impotence
    item12 = 0
    if "genitourinary" in exam_findings_lower and "mild" in exam_findings_lower:
        item12 = 1
    elif any(kw in clinical_text for kw in ["urinary frequency", "urgency", "libido"]):
        item12 = 1
    # Default: no genitourinary symptoms reported

    # Item 13: Autonomic
    # Keywords: dry mouth, flushing, pallor, sweating, giddiness, tension headache, irritability
    item13 = 0
    if "autonomic" in exam_findings_lower and "moderate" in exam_findings_lower:
        item13 = 2
    elif "autonomic" in exam_findings_lower and "mild" in exam_findings_lower:
        item13 = 1
    elif any(kw in clinical_text for kw in ["dry mouth", "sweating", "flushing", "pallor", "headache"]):
        item13 = 2 if sum(1 for kw in ["dry mouth", "sweating", "flushing", "pallor", "headache"] if kw in clinical_text) >= 2 else 1
    elif "irritability" in clinical_text or "irritable" in clinical_text:
        # Irritability can be an autonomic manifestation of anxiety
        item13 = 1

    # Item 14: Behavior at interview
    # Keywords: fidgeting, restlessness, tremor of hands, furrowed brow, strained face
    item14 = 0
    if "behavior" in exam_findings_lower and "moderate" in exam_findings_lower:
        item14 = 2
    elif "behavior" in exam_findings_lower and "severe" in exam_findings_lower:
        item14 = 3
    elif "constricted" in exam_findings_lower and "congruent" in exam_findings_lower:
        # Constricted affect with anxiety suggests mild observable behavior
        item14 = 1
    elif any(kw in clinical_text for kw in ["fidgeting", "restless", "tremor of hands"]):
        # Check for severity modifiers near the behavior keywords
        behavior_context = ""
        for kw in ["fidgeting", "restless", "restlessness", "tremor"]:
            idx = clinical_text.find(kw)
            if idx >= 0:
                behavior_context = clinical_text[max(0, idx - 40):idx + 40]
                break
        if "severe" in behavior_context or "marked" in behavior_context:
            item14 = 3
        elif "moderate" in behavior_context:
            item14 = 2
        elif "mild" in behavior_context:
            item14 = 1
        else:
            item14 = 2

    # Calculate subscale and total scores
    psychic_anxiety_score = item1 + item2 + item3 + item4 + item5 + item6
    somatic_anxiety_score = item7 + item8 + item9 + item10 + item11 + item12 + item13 + item14
    total_score = psychic_anxiety_score + somatic_anxiety_score

    # Determine severity
    if total_score <= 17:
        severity = "Mild anxiety"
    elif total_score <= 24:
        severity = "Mild-to-moderate anxiety"
    elif total_score <= 30:
        severity = "Moderate-to-severe anxiety"
    else:
        severity = "Severe anxiety"

    clinically_significant = total_score >= 14

    return {
        "items": {
            "1_anxious_mood": item1,
            "2_tension": item2,
            "3_fears": item3,
            "4_insomnia": item4,
            "5_cognitive": item5,
            "6_depressed_mood": item6,
            "7_muscular": item7,
            "8_sensory": item8,
            "9_cardiovascular": item9,
            "10_respiratory": item10,
            "11_gastrointestinal": item11,
            "12_genitourinary": item12,
            "13_autonomic": item13,
            "14_behavior_at_interview": item14,
        },
        "psychic_anxiety_score": psychic_anxiety_score,
        "somatic_anxiety_score": somatic_anxiety_score,
        "total_score": total_score,
        "severity": severity,
        "clinically_significant": clinically_significant,
        "threshold_note": "A total score ≥ 14 indicates clinically significant anxiety requiring treatment.",
    }


def format_results(result: dict) -> str:
    """Format the HAM-A results for display."""
    lines = []
    lines.append("=" * 60)
    lines.append("Hamilton Anxiety Rating Scale (HAM-A) Results")
    lines.append("=" * 60)
    lines.append("")
    lines.append("Item Scores:")
    lines.append("-" * 40)
    lines.append("PSYCHIC ANXIETY (Items 1-6):")
    items = result["items"]
    lines.append(f"  1. Anxious mood:          {items['1_anxious_mood']}/4")
    lines.append(f"  2. Tension:               {items['2_tension']}/4")
    lines.append(f"  3. Fears:                 {items['3_fears']}/4")
    lines.append(f"  4. Insomnia:              {items['4_insomnia']}/4")
    lines.append(f"  5. Cognitive:             {items['5_cognitive']}/4")
    lines.append(f"  6. Depressed mood:        {items['6_depressed_mood']}/4")
    lines.append(f"  Psychic subscale total:   {result['psychic_anxiety_score']}/24")
    lines.append("")
    lines.append("SOMATIC ANXIETY (Items 7-14):")
    lines.append(f"  7. Muscular:              {items['7_muscular']}/4")
    lines.append(f"  8. Sensory:               {items['8_sensory']}/4")
    lines.append(f"  9. Cardiovascular:        {items['9_cardiovascular']}/4")
    lines.append(f"  10. Respiratory:          {items['10_respiratory']}/4")
    lines.append(f"  11. Gastrointestinal:     {items['11_gastrointestinal']}/4")
    lines.append(f"  12. Genitourinary:        {items['12_genitourinary']}/4")
    lines.append(f"  13. Autonomic:            {items['13_autonomic']}/4")
    lines.append(f"  14. Behavior at interview:{items['14_behavior_at_interview']}/4")
    lines.append(f"  Somatic subscale total:   {result['somatic_anxiety_score']}/32")
    lines.append("")
    lines.append("=" * 60)
    lines.append(f"TOTAL HAM-A SCORE: {result['total_score']}/56")
    lines.append(f"SEVERITY: {result['severity']}")
    lines.append(f"CLINICALLY SIGNIFICANT (≥14): {'Yes' if result['clinically_significant'] else 'No'}")
    lines.append("=" * 60)
    lines.append("")
    lines.append("Interpretation Guide:")
    lines.append("  0-17:   Mild anxiety")
    lines.append("  18-24:  Mild-to-moderate anxiety")
    lines.append("  25-30:  Moderate-to-severe anxiety")
    lines.append("  31-56:  Severe anxiety")
    lines.append("")
    lines.append(result["threshold_note"])

    return "\n".join(lines)


async def main(patient_id: str):
    """Main function to calculate HAM-A for a given patient."""
    data = await get_patient_data(patient_id)
    result = score_ham_a(data)
    output = format_results(result)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hamilton Anxiety Rating Scale (HAM-A) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
