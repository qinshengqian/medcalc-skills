#!/usr/bin/env python3
"""
Pain Assessment in Advanced Dementia Scale (PAINAD) Calculator

Observational pain assessment tool for patients with advanced dementia
who cannot self-report pain. Evaluates 5 behavioral indicators:
1. Breathing
2. Negative Vocalization
3. Facial Expression
4. Body Language
5. Consolability

Each item scored 0-2; total range 0-10.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import os
import re
import sys

import psycopg2
import psycopg2.extras


def get_db_connection():
    """Establish a database connection using the configured DSN."""
    dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(dsn)
    conn.set_session(autocommit=True, readonly=True)
    return conn


def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for data needed for PAINAD scoring."""
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Query admission records for clinical context
        cur.execute("""
            SELECT patient_id, patient_name, chief_complaints, present_illness,
                   physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = %s AND is_valid = true
            ORDER BY admission_time DESC LIMIT 3
        """, (patient_id,))
        admission_records = [dict(row) for row in cur.fetchall()]

        # Query vital signs for breathing data
        cur.execute("""
            SELECT patient_id, measure_time, breathe, pulse, heart_rate,
                   temperature, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = %s AND is_valid = true
            ORDER BY measure_time DESC LIMIT 10
        """, (patient_id,))
        vital_signs = [dict(row) for row in cur.fetchall()]

        # Query examination reports for behavioral observations
        cur.execute("""
            SELECT patient_id, exam_type, exam_item_name, exam_findings,
                   exam_conclusion, medical_history, report_time
            FROM examination_report
            WHERE patient_id = %s AND is_valid = true
            ORDER BY report_time DESC LIMIT 10
        """, (patient_id,))
        exam_reports = [dict(row) for row in cur.fetchall()]

        return {
            "admission": admission_records,
            "vitals": vital_signs,
            "exams": exam_reports
        }
    finally:
        conn.close()


def score_breathing(clinical_text: str, respiratory_rate: str = None) -> dict:
    """
    Score the Breathing item (0-2).
    0: Normal breathing
    1: Occasional labored breathing OR short period of hyperventilation
    2: Noisy labored breathing OR long period of hyperventilation OR Cheyne-Stokes
    """
    text_lower = clinical_text.lower()

    # Check for severe breathing indicators first
    severe_patterns = [
        r'noisy labored breathing', r'cheyne.?stokes',
        r'long period of hyperventilation', r'labored breathing.*persistent',
        r'stridorous', r'wheezing.*severe'
    ]
    for pattern in severe_patterns:
        if re.search(pattern, text_lower):
            return {"score": 2, "evidence": f"Matched severe breathing pattern: {pattern}",
                    "item": "Breathing", "description": "Noisy labored breathing / long hyperventilation / Cheyne-Stokes"}

    # Check for moderate breathing indicators
    moderate_patterns = [
        r'occasional labored breathing', r'short period of hyperventilation',
        r'labored breathing', r'hyperventilat', r'tachypn', r'dyspne',
        r'shortness of breath', r'wheezing', r'rapid breathing'
    ]
    for pattern in moderate_patterns:
        if re.search(pattern, text_lower):
            return {"score": 1, "evidence": f"Matched moderate breathing pattern: {pattern}",
                    "item": "Breathing", "description": "Occasional labored breathing / short hyperventilation"}

    # Check respiratory rate if available
    if respiratory_rate:
        try:
            rr = float(respiratory_rate)
            if rr >= 28:
                return {"score": 2, "evidence": f"Respiratory rate {rr} >= 28 indicates severe hyperventilation",
                        "item": "Breathing", "description": "Noisy labored breathing / long hyperventilation / Cheyne-Stokes"}
            elif rr >= 22:
                return {"score": 1, "evidence": f"Respiratory rate {rr} >= 22 suggests mild hyperventilation",
                        "item": "Breathing", "description": "Occasional labored breathing / short hyperventilation"}
        except (ValueError, TypeError):
            pass

    # Check for normal breathing indicators
    normal_patterns = [r'clear bilaterally', r'normal breathing', r'regular breathing',
                       r'breathing.*normal', r'lungs.*clear', r'unlabored']
    for pattern in normal_patterns:
        if re.search(pattern, text_lower):
            return {"score": 0, "evidence": f"Normal breathing indicated: matched '{pattern}'",
                    "item": "Breathing", "description": "Normal breathing"}

    # Default: if no abnormal breathing indicators found, assume normal
    return {"score": 0, "evidence": "No abnormal breathing patterns identified; defaulting to normal",
            "item": "Breathing", "description": "Normal breathing"}


def score_negative_vocalization(clinical_text: str) -> dict:
    """
    Score the Negative Vocalization item (0-2).
    0: None
    1: Occasional moan or groan OR low-level speech with negative quality
    2: Repeated troubled calling out OR loud moaning/groaning OR crying
    """
    text_lower = clinical_text.lower()

    # Check for severe vocalization first
    severe_patterns = [
        r'loud moan', r'loud groan', r'crying', r'screaming',
        r'repeated.*calling out', r'shouting', r'yelling',
        r'persistent.*moan', r'continuous.*groan'
    ]
    for pattern in severe_patterns:
        if re.search(pattern, text_lower):
            return {"score": 2, "evidence": f"Matched severe vocalization: {pattern}",
                    "item": "Negative Vocalization", "description": "Repeated troubled calling out / loud moaning or groaning / crying"}

    # Check for moderate vocalization
    moderate_patterns = [
        r'occasional moan', r'occasional groan', r'low-level moan',
        r'low.?level groan', r'moan', r'groan', r'grunting',
        r'negative.*speech', r'complaining', r'murmur'
    ]
    for pattern in moderate_patterns:
        if re.search(pattern, text_lower):
            return {"score": 1, "evidence": f"Matched moderate vocalization: {pattern}",
                    "item": "Negative Vocalization", "description": "Occasional moan or groan / low-level negative speech"}

    return {"score": 0, "evidence": "No negative vocalization patterns identified",
            "item": "Negative Vocalization", "description": "None"}


def score_facial_expression(clinical_text: str) -> dict:
    """
    Score the Facial Expression item (0-2).
    0: Smiling or inexpressive
    1: Sad, frightened, or frowning
    2: Facial grimacing, wrinkled forehead, furrowed brow
    """
    text_lower = clinical_text.lower()

    # Check for severe facial expression first
    severe_patterns = [
        r'facial grimac', r'grimac', r'wrinkled forehead',
        r'furrowed brow', r'wincing', r'squinting.*pain',
        r'teeth clenched', r'jaw clenched'
    ]
    for pattern in severe_patterns:
        if re.search(pattern, text_lower):
            return {"score": 2, "evidence": f"Matched severe facial expression: {pattern}",
                    "item": "Facial Expression", "description": "Facial grimacing / wrinkled forehead / furrowed brow"}

    # Check for moderate facial expression
    moderate_patterns = [
        r'sad.*face', r'frightened', r'frown', r'worried.*expression',
        r'anxious.*face', r'tearful', r'distressed.*expression',
        r'painful.*expression'
    ]
    for pattern in moderate_patterns:
        if re.search(pattern, text_lower):
            return {"score": 1, "evidence": f"Matched moderate facial expression: {pattern}",
                    "item": "Facial Expression", "description": "Sad / frightened / frowning"}

    # Check for normal/inexpressive
    normal_patterns = [r'smiling', r'inexpressive', r'flat affect', r'calm.*face']
    for pattern in normal_patterns:
        if re.search(pattern, text_lower):
            return {"score": 0, "evidence": f"Normal/inexpressive facial expression: {pattern}",
                    "item": "Facial Expression", "description": "Smiling or inexpressive"}

    return {"score": 0, "evidence": "No abnormal facial expression patterns identified; defaulting to inexpressive",
            "item": "Facial Expression", "description": "Smiling or inexpressive"}


def score_body_language(clinical_text: str) -> dict:
    """
    Score the Body Language item (0-2).
    0: Relaxed
    1: Tense, distressed pacing, or fidgeting
    2: Rigid, fists clenched, knees pulled up, pulling/pushing away, striking out
    """
    text_lower = clinical_text.lower()

    # Check for severe body language first
    severe_patterns = [
        r'rigid', r'fists clenched', r'clenched fists',
        r'knees pulled up', r'pulling away', r'pushing away',
        r'striking out', r'hitting', r'combative', r'resistive',
        r'guarding'
    ]
    for pattern in severe_patterns:
        if re.search(pattern, text_lower):
            return {"score": 2, "evidence": f"Matched severe body language: {pattern}",
                    "item": "Body Language", "description": "Rigid / fists clenched / knees pulled up / pulling or pushing away / striking out"}

    # Check for moderate body language
    moderate_patterns = [
        r'tense', r'fidgeting', r'pacing', r'restless',
        r'agitat', r'squirmy', r'wriggly', r'shifting',
        r'rocking', r'pulling.*tubes?', r'grabbing'
    ]
    for pattern in moderate_patterns:
        if re.search(pattern, text_lower):
            return {"score": 1, "evidence": f"Matched moderate body language: {pattern}",
                    "item": "Body Language", "description": "Tense / distressed pacing / fidgeting"}

    # Check for relaxed
    relaxed_patterns = [r'relaxed', r'calm', r'lying still', r'comfortable']
    for pattern in relaxed_patterns:
        if re.search(pattern, text_lower):
            return {"score": 0, "evidence": f"Relaxed body language: {pattern}",
                    "item": "Body Language", "description": "Relaxed"}

    return {"score": 0, "evidence": "No abnormal body language patterns identified; defaulting to relaxed",
            "item": "Body Language", "description": "Relaxed"}


def score_consolability(clinical_text: str) -> dict:
    """
    Score the Consolability item (0-2).
    0: No need to console
    1: Distracted or reassured by voice or touch
    2: Unable to console or distract
    """
    text_lower = clinical_text.lower()

    # Check for unable to console first
    severe_patterns = [
        r'unable to console', r'unable to distract', r'cannot be consoled',
        r'inconsolable', r'not consolable', r'unable to calm',
        r'refuses.*comfort', r'not reassured'
    ]
    for pattern in severe_patterns:
        if re.search(pattern, text_lower):
            return {"score": 2, "evidence": f"Matched unable to console: {pattern}",
                    "item": "Consolability", "description": "Unable to console or distract"}

    # Check for distractible/consolable
    moderate_patterns = [
        r'consolable', r'distracted', r'reassured', r'consoled',
        r'settles? with', r'calm.*with.*voice', r'calm.*with.*touch',
        r'improved.*reassur', r'soothed', r'comfort.*with'
    ]
    for pattern in moderate_patterns:
        if re.search(pattern, text_lower):
            return {"score": 1, "evidence": f"Matched consolable/distractable: {pattern}",
                    "item": "Consolability", "description": "Distracted or reassured by voice or touch"}

    # Check for no need to console
    no_need_patterns = [r'no need to console', r'content', r'at ease', r'peaceful']
    for pattern in no_need_patterns:
        if re.search(pattern, text_lower):
            return {"score": 0, "evidence": f"No need to console: {pattern}",
                    "item": "Consolability", "description": "No need to console"}

    # If agitation mentioned but consolability not specified, infer moderate
    if re.search(r'agitat', text_lower):
        return {"score": 1, "evidence": "Agitation present; consolability inferred as partially consolable",
                "item": "Consolability", "description": "Distracted or reassured by voice or touch"}

    return {"score": 0, "evidence": "No distress indicators; defaulting to no need to console",
            "item": "Consolability", "description": "No need to console"}


def interpret_painad(total_score: int) -> str:
    """Interpret the total PAINAD score."""
    if total_score <= 3:
        return "Mild pain — consider non-pharmacologic interventions; reassess regularly"
    elif total_score <= 6:
        return "Moderate pain — pharmacologic and non-pharmacologic interventions recommended; reassess after intervention"
    else:
        return "Severe pain — urgent pharmacologic intervention; frequent reassessment; consider pain consultation"


def calculate_painad(patient_id: str) -> dict:
    """Main calculation function for PAINAD score."""
    data = query_patient_data(patient_id)

    # Combine all clinical text for analysis
    clinical_texts = []

    for adm in data.get("admission", []):
        for field in ["chief_complaints", "present_illness", "physical_examination", "admission_diagnosis"]:
            val = adm.get(field, "")
            if val:
                clinical_texts.append(str(val))

    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = exam.get(field, "")
            if val:
                clinical_texts.append(str(val))

    combined_text = " ".join(clinical_texts)

    if not combined_text.strip():
        return {
            "error": f"No clinical text data found for patient {patient_id}",
            "patient_id": patient_id
        }

    # Get most recent respiratory rate
    respiratory_rate = None
    for vs in data.get("vitals", []):
        rr = vs.get("breathe")
        if rr:
            respiratory_rate = str(rr)
            break

    # Score each PAINAD item
    breathing = score_breathing(combined_text, respiratory_rate)
    vocalization = score_negative_vocalization(combined_text)
    facial = score_facial_expression(combined_text)
    body = score_body_language(combined_text)
    consolability = score_consolability(combined_text)

    # Calculate total
    total = (breathing["score"] + vocalization["score"] +
             facial["score"] + body["score"] + consolability["score"])

    # Interpret
    interpretation = interpret_painad(total)

    result = {
        "patient_id": patient_id,
        "assessment_tool": "Pain Assessment in Advanced Dementia Scale (PAINAD)",
        "items": [breathing, vocalization, facial, body, consolability],
        "breathing_score": breathing["score"],
        "negative_vocalization_score": vocalization["score"],
        "facial_expression_score": facial["score"],
        "body_language_score": body["score"],
        "consolability_score": consolability["score"],
        "painad_total": total,
        "pain_severity": interpretation.split(" — ")[0] if " — " in interpretation else interpretation,
        "interpretation": interpretation,
        "clinical_evidence_summary": {
            "respiratory_rate": respiratory_rate,
            "combined_text_length": len(combined_text),
            "data_sources_used": {
                "admission_records": len(data.get("admission", [])),
                "vital_signs": len(data.get("vitals", [])),
                "examination_reports": len(data.get("exams", []))
            }
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate PAINAD score for a patient with advanced dementia"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()

    result = calculate_painad(args.patient_id)

    # Pretty print the result
    print("\n" + "=" * 60)
    print("PAIN ASSESSMENT IN ADVANCED DEMENTIA SCALE (PAINAD)")
    print("=" * 60)
    print(f"Patient ID: {result.get('patient_id', 'N/A')}")
    print("-" * 60)

    if "error" in result:
        print(f"ERROR: {result['error']}")
        return

    items = result.get("items", [])
    for item in items:
        print(f"\n{item['item']}: {item['score']} — {item['description']}")
        print(f"  Evidence: {item['evidence']}")

    print("\n" + "-" * 60)
    total = result.get("painad_total", 0)
    print(f"TOTAL PAINAD SCORE: {total} / 10")
    print(f"Pain Severity: {result.get('pain_severity', 'N/A')}")
    print(f"Interpretation: {result.get('interpretation', 'N/A')}")
    print("=" * 60)

    # Also output raw JSON
    print("\nRAW JSON OUTPUT:")
    json_output = {k: v for k, v in result.items() if k != "items"}
    print(json.dumps(json_output, indent=2, default=str))


if __name__ == "__main__":
    main()
