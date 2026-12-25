#!/usr/bin/env python3
"""
Pain Assessment in Advanced Dementia Scale (PAINAD) Calculator

Calculates PAINAD score based on clinical observations from EHR data.
PAINAD is used for patients with cognitive impairment who cannot self-report pain.

Scoring (0-2 per item, total 0-10):
  1. Breathing: 0=Normal, 1=Occasional labored, 2=Noisy labored
  2. Negative Vocalization: 0=None, 1=Occasional moan/groan, 2=Repeated troubled calling out
  3. Facial Expression: 0=Smiling/inexpressive, 1=Sad/frightened/frowning, 2=Facial grimacing
  4. Body Language: 0=Relaxed, 1=Tense/fidgeting, 2=Rigid/fists clenched/pulling away
  5. Consolability: 0=No need, 1=Distracted/reassured, 2=Unable to console
"""

import os
import sys
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


def parse_breathing_score(respiratory_rate, respiratory_findings):
    """Score the Breathing component (0-2)."""
    rr = None
    try:
        rr = float(respiratory_rate)
    except (ValueError, TypeError):
        # Try extracting numeric value from strings like '24 /min'
        import re
        if respiratory_rate:
            match = re.search(r'(\d+(?:\.\d+)?)', str(respiratory_rate))
            if match:
                rr = float(match.group(1))

    findings_lower = (respiratory_findings or "").lower()

    # Noisy labored breathing
    noisy_keywords = ["noisy labored", "noisy", "raspy", "wheezy", "stridor", "gurgling"]
    if any(kw in findings_lower for kw in noisy_keywords):
        return 2, "Noisy labored breathing"

    # Occasional labored breathing
    occasional_keywords = ["occasional labored", "intermittent", "episodic",
                           "shortness of breath", "sob", "dyspnea",
                           "irregular breathing", "tachypnea", "labored"]
    if any(kw in findings_lower for kw in occasional_keywords):
        return 1, "Occasional labored breathing"

    # Elevated RR without other findings (RR >= 24 with respiratory support qualifies)
    if rr is not None and rr >= 24:
        return 1, "Occasional labored breathing (elevated RR)"

    # Normal
    return 0, "Normal breathing"


def parse_negative_vocalization_score(clinical_text):
    """Score the Negative Vocalization component (0-2)."""
    text_lower = (clinical_text or "").lower()

    # Repeated troubled calling out / screaming / crying
    severe_keywords = ["screaming", "crying", "yelling", "shouting",
                       "repeated troubled calling", "loud moaning"]
    if any(kw in text_lower for kw in severe_keywords):
        return 2, "Repeated troubled calling out / loud crying/screaming"

    # Occasional moan or groan
    moderate_keywords = ["moan", "groan", "moaning", "groaning", "low-level moan",
                         "low level moan", "occasional moan", "vocalizing",
                         "murmuring"]
    if any(kw in text_lower for kw in moderate_keywords):
        return 1, "Occasional moan or groan"

    return 0, "No negative vocalization"


def parse_facial_expression_score(clinical_text):
    """Score the Facial Expression component (0-2)."""
    text_lower = (clinical_text or "").lower()

    # Facial grimacing
    grimace_keywords = ["grimac", "grimacing", "grimace", "tight squeezing of eyes",
                        "furrowed brow", "clenched jaw", "wincing"]
    if any(kw in text_lower for kw in grimace_keywords):
        return 2, "Facial grimacing"

    # Sad, frightened, frowning
    moderate_keywords = ["frown", "frowning", "furrow", "furrowing", "brow furrow",
                         "sad", "frightened", "worried look",
                         "tearful", "anxious expression", "distressed expression"]
    if any(kw in text_lower for kw in moderate_keywords):
        return 1, "Sad/frightened/frowning"

    # Smiling or inexpressive
    positive_keywords = ["smiling", "smile", "calm expression", "pleasant"]
    if any(kw in text_lower for kw in positive_keywords):
        return 0, "Smiling or inexpressive"

    return 0, "Smiling or inexpressive (no distress noted)"


def parse_body_language_score(clinical_text):
    """Score the Body Language component (0-2)."""
    text_lower = (clinical_text or "").lower()

    # Rigid, fists clenched, pulling away
    severe_keywords = ["rigid", "fists clenched", "clenched fists", "pulling away",
                       "knees pulled up", "guarding", "stiff", "resisting"]
    if any(kw in text_lower for kw in severe_keywords):
        return 2, "Rigid/fists clenched/pulling away"

    # Tense, distressed pacing, fidgeting
    moderate_keywords = ["tense", "fidget", "fidgeting", "pacing", "restless",
                         "agitat", "squirming", "wringing hands", "cannot sit still"]
    if any(kw in text_lower for kw in moderate_keywords):
        return 1, "Tense/distressed pacing/fidgeting"

    # Relaxed
    relaxed_keywords = ["relaxed", "calm", "lying quietly", "comfortable"]
    if any(kw in text_lower for kw in relaxed_keywords):
        return 0, "Relaxed"

    return 0, "Relaxed (no distress noted)"


def parse_consolability_score(clinical_text):
    """Score the Consolability component (0-2)."""
    text_lower = (clinical_text or "").lower()

    # Unable to console
    unable_keywords = ["unable to console", "unable to comfort", "cannot be consoled",
                       "inconsolable", "unable to distract"]
    if any(kw in text_lower for kw in unable_keywords):
        return 2, "Unable to console/comfort/distract"

    # Distracted or reassured by voice or touch
    distracted_keywords = ["consolable", "reassured", "distracted", "settles with",
                           "settled with", "comforted", "calms with",
                           "improved after reassurance", "improved after analgesia",
                           "settles with reassurance", "settles somewhat",
                           "settles with voice", "settles with touch",
                           "settles when", "calm voice", "calmed by"]
    if any(kw in text_lower for kw in distracted_keywords):
        return 1, "Distracted or reassured by voice or touch"

    # No need to console
    no_need_keywords = ["no need to console", "content", "no agitation"]
    if any(kw in text_lower for kw in no_need_keywords):
        return 0, "No need to console"

    # Default: if agitated but consolable, score 1
    return 0, "No need to console (no agitation noted)"


def interpret_painad(total):
    """Interpret the total PAINAD score."""
    if total <= 3:
        return "Mild pain", "Consider non-pharmacologic interventions; reassess regularly"
    elif total <= 6:
        return "Moderate pain", "Pharmacologic intervention likely needed; reassess after intervention"
    else:
        return "Severe pain", "Urgent pharmacologic intervention; reassess frequently"


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate PAINAD score for a patient"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--observation_text", required=False, default="",
        help="Bedside behavioral observations not captured in EHR (e.g., 'moaning, brow furrowing, fidgety')"
    )
    args = parser.parse_args()
    patient_id = args.patient_id
    observation_text = args.observation_text or ""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Step 1: Query admission record for clinical observations
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, chief_complaints, present_illness,
                   past_medical_history, physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC LIMIT 1
            """
        }
    )

    admission_data = json.loads(admission_result) if isinstance(admission_result, str) else admission_result
    if isinstance(admission_data, list):
        # MCP returns [{"sql_id": 0, "result": [actual_rows]}]
        if len(admission_data) > 0 and isinstance(admission_data[0], dict) and "result" in admission_data[0]:
            admission_rows = admission_data[0]["result"]
        else:
            admission_rows = admission_data
    elif isinstance(admission_data, dict):
        admission_rows = admission_data.get("result", [])
    else:
        admission_rows = []
    if isinstance(admission_rows, str):
        try:
            admission_rows = json.loads(admission_rows)
        except (json.JSONDecodeError, ValueError):
            admission_rows = []

    if not admission_rows:
        print(f"No admission record found for patient {patient_id}")
        await manager.cleanup()
        return

    admission = admission_rows[0]

    # Step 2: Query vital signs for respiratory data
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, measure_time, breathe, pulse,
                   heart_rate, temperature, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 1
            """
        }
    )

    vitals_data = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result
    if isinstance(vitals_data, list):
        # MCP returns [{"sql_id": 0, "result": [actual_rows]}]
        if len(vitals_data) > 0 and isinstance(vitals_data[0], dict) and "result" in vitals_data[0]:
            vitals_rows = vitals_data[0]["result"]
        else:
            vitals_rows = vitals_data
    elif isinstance(vitals_data, dict):
        vitals_rows = vitals_data.get("result", [])
    else:
        vitals_rows = []
    if isinstance(vitals_rows, str):
        try:
            vitals_rows = json.loads(vitals_rows)
        except (json.JSONDecodeError, ValueError):
            vitals_rows = []

    respiratory_rate = None
    respiratory_findings = ""
    if vitals_rows:
        vitals = vitals_rows[0]
        respiratory_rate = vitals.get("breathe", None)

    # Step 2.5: Query examination reports for nursing observations
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_type, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 5
            """
        }
    )

    exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    if isinstance(exam_data, list):
        if len(exam_data) > 0 and isinstance(exam_data[0], dict) and "result" in exam_data[0]:
            exam_rows = exam_data[0]["result"]
        else:
            exam_rows = exam_data
    elif isinstance(exam_data, dict):
        exam_rows = exam_data.get("result", [])
    else:
        exam_rows = []
    if isinstance(exam_rows, str):
        try:
            exam_rows = json.loads(exam_rows)
        except (json.JSONDecodeError, ValueError):
            exam_rows = []

    # Combine exam findings text
    exam_text_parts = []
    for exam_row in exam_rows:
        for field in ["exam_findings", "exam_conclusion"]:
            val = exam_row.get(field, "") or ""
            if val:
                exam_text_parts.append(val)
    exam_text = " ".join(exam_text_parts)

    # Combine all clinical text for keyword searching
    clinical_text_parts = []
    for field in ["chief_complaints", "present_illness", "past_medical_history",
                  "physical_examination", "admission_diagnosis"]:
        val = admission.get(field, "") or ""
        clinical_text_parts.append(val)
    clinical_text_parts.append(exam_text)
    clinical_text_parts.append(observation_text)
    clinical_text = " ".join(clinical_text_parts)

    # Also extract respiratory findings from physical examination and exam reports
    physical_exam = (admission.get("physical_examination", "") or "") + " " + exam_text

    # Step 3: Calculate PAINAD components
    breathing_score, breathing_desc = parse_breathing_score(respiratory_rate, clinical_text)
    vocalization_score, vocalization_desc = parse_negative_vocalization_score(clinical_text)
    facial_score, facial_desc = parse_facial_expression_score(clinical_text)
    body_score, body_desc = parse_body_language_score(clinical_text)
    consolability_score, consolability_desc = parse_consolability_score(clinical_text)

    total = breathing_score + vocalization_score + facial_score + body_score + consolability_score
    severity, recommendation = interpret_painad(total)

    # Step 4: Output results
    result = {
        "patient_id": patient_id,
        "assessment": "Pain Assessment in Advanced Dementia Scale (PAINAD)",
        "components": {
            "breathing": {
                "score": breathing_score,
                "description": breathing_desc
            },
            "negative_vocalization": {
                "score": vocalization_score,
                "description": vocalization_desc
            },
            "facial_expression": {
                "score": facial_score,
                "description": facial_desc
            },
            "body_language": {
                "score": body_score,
                "description": body_desc
            },
            "consolability": {
                "score": consolability_score,
                "description": consolability_desc
            }
        },
        "painad_total": total,
        "pain_severity": severity,
        "recommendation": recommendation
    }

    print(json.dumps(result, indent=2))
    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())