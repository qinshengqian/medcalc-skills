#!/usr/bin/env python3
"""
Webster Rating Scale for Parkinson's Disease Calculator

Quantifies degree of disability in Parkinson's disease across 10 clinical domains,
each scored 0-3, with total scores ranging from 0 (no disability) to 30 (maximum disability).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from EHR for Webster Rating Scale calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination report for clinical findings
    sql_exam = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """
    result_exam = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_exam}
    )

    # Query admission record for comprehensive clinical data
    sql_admit = f"""
    SELECT document_content, physical_examination, chief_complaints, present_illness
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC NULLS LAST
    LIMIT 1
    """
    result_admit = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admit}
    )

    # Query diagnostic record for functional status
    sql_diag = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_seq ASC
    """
    result_diag = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_diag}
    )

    await manager.cleanup()
    return {"exam": result_exam, "admit": result_admit, "diag": result_diag}


def _extract_text_from_result(raw_data, keys) -> str:
    """Helper to extract text from a single query result using priority keys."""
    if isinstance(raw_data, str):
        try:
            data = json.loads(raw_data)
        except json.JSONDecodeError:
            return raw_data
    else:
        data = raw_data

    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict):
            for key in keys:
                if key in first and first[key]:
                    return str(first[key])
        return str(first)
    return ""


def _extract_list_texts(raw_data, key) -> str:
    """Extract all values for a given key from a list of dicts, joined together."""
    if isinstance(raw_data, str):
        try:
            data = json.loads(raw_data)
        except json.JSONDecodeError:
            return raw_data
    else:
        data = raw_data

    if isinstance(data, list):
        texts = []
        for item in data:
            if isinstance(item, dict) and key in item and item[key]:
                texts.append(str(item[key]))
        return " ".join(texts)
    return ""


def parse_exam_findings(raw_data) -> str:
    """Extract and combine clinical findings text from multiple EHR sources."""
    combined_parts = []

    # Handle both old format (single result) and new format (dict with exam/admit/diag)
    if isinstance(raw_data, dict) and ("exam" in raw_data or "admit" in raw_data or "diag" in raw_data):
        # New format: combined data from multiple queries
        if "exam" in raw_data:
            exam_text = _extract_text_from_result(
                raw_data["exam"],
                ["exam_findings", "intact_exam_report", "exam_conclusion"]
            )
            if exam_text:
                combined_parts.append(exam_text)

        if "admit" in raw_data:
            admit_text = _extract_text_from_result(
                raw_data["admit"],
                ["document_content", "physical_examination", "present_illness", "chief_complaints"]
            )
            if admit_text:
                combined_parts.append(admit_text)

        if "diag" in raw_data:
            diag_text = _extract_list_texts(raw_data["diag"], "diagnosis_name")
            if diag_text:
                combined_parts.append(diag_text)
    else:
        # Old format: single examination result
        text = _extract_text_from_result(
            raw_data,
            ["exam_findings", "intact_exam_report", "exam_conclusion"]
        )
        if text:
            combined_parts.append(text)

    return " ".join(combined_parts) if combined_parts else ""


def score_bradykinesia_hands(text: str) -> int:
    """Score bradykinesia of hands (0-3)."""
    t = text.lower()
    if any(p in t for p in ["unable to write", "marked difficulty with utensils", "severe slowing of supination"]):
        return 3
    if any(p in t for p in ["moderate bradykinesia", "moderate slowing", "micrographia"]):
        return 2
    if any(p in t for p in ["detectable slowing", "beginning difficulty in hand dexterity", "mild bradykinesia"]):
        return 1
    return 0


def score_rigidity(text: str) -> int:
    """Score rigidity (0-3)."""
    t = text.lower()
    if any(p in t for p in ["severe rigidity", "resting rigidity cannot be reversed"]):
        return 3
    if any(p in t for p in ["moderate rigidity"]):
        return 2
    if any(p in t for p in ["detectable rigidity", "activation phenomenon", "mild rigidity", "cogwheeling"]):
        return 1
    return 0


def score_posture(text: str) -> int:
    """Score posture (0-3)."""
    t = text.lower()
    if any(p in t for p in ["simian posture", "hands sharply flexed", "hands elevated above waist"]):
        return 3
    if any(p in t for p in ["beginning arm flexion", "arm flexion"]):
        return 2
    if any(p in t for p in ["stooped", "poker spine", "forward head", "forward flexion", "head flexed forward",
                             "early flexion", "flexed posture", "head-forward", "head forward", "flexed posture"]):
        return 1
    return 0


def score_upper_extremity_swing(text: str) -> int:
    """Score upper extremity swing (0-3)."""
    t = text.lower()
    if any(p in t for p in ["both arms fail to swing", "no arm swing", "both arms fail"]):
        return 3
    if any(p in t for p in ["one arm fails to swing", "one arm no swing"]):
        return 2
    if any(p in t for p in ["arm swing decreased", "arm swing reduced", "decreased arm swing", "reduction in arm swing",
                             "reduced arm swing", "decreased swing", "less arm swing"]):
        return 1
    return 0


def score_gait(text: str) -> int:
    """Score gait (0-3)."""
    t = text.lower()
    if any(p in t for p in ["shuffling gait", "shuffling", "stuttering", "blocking gait", "walks on toes", "steps <3"]):
        return 3
    if any(p in t for p in ["moderately shortened stride", "both heels starting to strike", "moderately shortened"]):
        return 2
    if any(p in t for p in ["shortened step", "shortened stride", "gait shortened", "gait slowed", "turns mildly en bloc", "slow turns"]):
        return 1
    return 0


def score_tremor(text: str) -> int:
    """Score tremor (0-3)."""
    t = text.lower()
    if any(p in t for p in ["constant severe tremor", "tremor envelope >4", "writing, feeding self impossible"]):
        return 3
    if any(p in t for p in ["severe but not constant tremor", "tremor fails to exceed 4"]):
        return 2
    if any(p in t for p in ["resting tremor", "intermittent tremor", "low-amplitude tremor", "low amplitude tremor", "mild tremor"]):
        return 1
    return 0


def score_facies(text: str) -> int:
    """Score facies (0-3)."""
    t = text.lower()
    if any(p in t for p in ["frozen facies", "mouth opens", "severe drooling"]):
        return 3
    # Check for mild/moderate qualifiers first before generic 'masked facies'
    if any(p in t for p in ["moderate immobility", "moderate hypomimia", "moderate masked facies"]):
        return 2
    if any(p in t for p in ["mild masked facies", "mild masked", "mild hypomimia",
                             "detectable immobility", "mildly reduced facial",
                             "mildly reduced expression", "reduced facial expression",
                             "facial expression mildly reduced"]):
        return 1
    # Generic 'masked facies' without qualifier defaults to moderate (2)
    if any(p in t for p in ["masked facies", "hypomimia"]):
        return 2
    if any(p in t for p in ["reduced facial", "reduced expression"]):
        return 1
    return 0


def score_seborrhea(text: str) -> int:
    """Score seborrhea (0-3)."""
    t = text.lower()
    if any(p in t for p in ["marked seborrhea", "entire face and head covered", "thick secretions"]):
        return 3
    if any(p in t for p in ["obvious oiliness", "much thicker secretion"]):
        return 2
    if any(p in t for p in ["seborrheic changes", "seborrhea", "diaphoresis", "increased perspiration",
                             "oily skin", "oily secretion", "mild seborrhea"]):
        return 1
    return 0


def score_speech(text: str) -> int:
    """Score speech (0-3)."""
    t = text.lower()
    if any(p in t for p in ["marked harshness", "very difficult to hear", "very difficult to understand"]):
        return 3
    if any(p in t for p in ["moderate hoarseness", "difficult to understand", "dysarthria", "stuttering speech"]):
        return 2
    if any(p in t for p in ["hypophonic", "monotone", "loss of inflection", "beginning hoarseness", "mildly hypophonic"]):
        return 1
    return 0


def score_self_care(text: str) -> int:
    """Score self-care (0-3)."""
    t = text.lower()
    if any(p in t for p in ["continuously disabled", "unable to dress", "unable to feed", "walk alone"]):
        return 3
    if any(p in t for p in ["requires help", "very slow in performing"]):
        return 2
    if any(p in t for p in ["rate of dressing definitely impeded", "3-4 times longer", "3-4x longer",
                             "three or four times longer", "substantially longer",
                             "dressing slowed", "dressing slower", "takes longer",
                             "impeded", "independence approximately 70%",
                             "70% independence", "functional limitation in activities",
                             "functional slowing", "slower performance of daily",
                             "slower daily activities"]):
        return 1
    return 0


def classify_severity(total_score: int) -> str:
    """Classify disease severity based on total Webster score."""
    if total_score <= 10:
        return "Mild disability (1-10): Early illness, generally independent with minor slowing"
    elif total_score <= 20:
        return "Moderate disability (11-20): Significant functional impairment, may require assistance with some activities"
    else:
        return "Severe disability (21-30): Marked functional dependence, requires significant help with daily activities"


def calculate_webster_score(exam_text: str) -> dict:
    """Calculate the Webster Rating Scale score from clinical examination text."""
    scores = {
        "bradykinesia_hands": score_bradykinesia_hands(exam_text),
        "rigidity": score_rigidity(exam_text),
        "posture": score_posture(exam_text),
        "upper_extremity_swing": score_upper_extremity_swing(exam_text),
        "gait": score_gait(exam_text),
        "tremor": score_tremor(exam_text),
        "facies": score_facies(exam_text),
        "seborrhea": score_seborrhea(exam_text),
        "speech": score_speech(exam_text),
        "self_care": score_self_care(exam_text),
    }
    total = sum(scores.values())
    scores["total_score"] = total
    scores["severity_classification"] = classify_severity(total)
    return scores


def format_results(scores: dict, patient_id: str) -> str:
    """Format the Webster Rating Scale results for display."""
    domain_labels = {
        "bradykinesia_hands": "Bradykinesia of Hands",
        "rigidity": "Rigidity",
        "posture": "Posture",
        "upper_extremity_swing": "Upper Extremity Swing",
        "gait": "Gait",
        "tremor": "Tremor",
        "facies": "Facies",
        "seborrhea": "Seborrhea",
        "speech": "Speech",
        "self_care": "Self-Care",
    }

    lines = []
    lines.append("=" * 60)
    lines.append("Webster Rating Scale for Parkinson's Disease")
    lines.append(f"Patient ID: {patient_id}")
    lines.append("=" * 60)
    lines.append("")
    lines.append("Domain Scores (0-3 each):")
    lines.append("-" * 40)
    for key, label in domain_labels.items():
        lines.append(f"  {label:<30s}: {scores[key]}")
    lines.append("-" * 40)
    lines.append(f"  {'TOTAL SCORE':<30s}: {scores['total_score']} / 30")
    lines.append("")
    lines.append(f"Severity: {scores['severity_classification']}")
    lines.append("=" * 60)
    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Webster Rating Scale for Parkinson's Disease"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    raw_data = await fetch_patient_data(args.patient_id)

    # Parse examination findings
    exam_text = parse_exam_findings(raw_data)

    if not exam_text or exam_text == "None":
        print(f"ERROR: No examination findings found for patient {args.patient_id}")
        sys.exit(1)

    # Calculate Webster scores
    scores = calculate_webster_score(exam_text)

    # Format and display results
    result = format_results(scores, args.patient_id)
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
