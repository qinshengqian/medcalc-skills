#!/usr/bin/env python3
"""
Pediatric Asthma Severity Score (PASS) Calculator

Determines severity of pediatric asthma exacerbation based on physical exam findings:
- Wheezing (0-2)
- Work of Breathing / Accessory muscle use / Retractions (0-2)
- Prolongation of Expiration (0-2)

Total score range: 0-6

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def score_wheezing(findings_text: str) -> dict:
    """
    Score wheezing based on clinical findings text.

    0 = None or mild wheezing
    1 = Moderate wheezing
    2 = Severe wheezing or absent due to poor air movement
    """
    text = findings_text.lower()

    # Check for severe or absent (absent due to poor air movement)
    if ("audible without" in text and "stethoscope" in text) or \
       ("severe wheezing" in text) or \
       ("absent" in text and ("poor air" in text or "minimal air" in text)):
        return {"score": 2, "reason": "Severe wheezing or absent due to poor air movement"}

    # Check for moderate
    if "moderate" in text and "wheez" in text:
        return {"score": 1, "reason": "Moderate wheezing"}

    # Check for any wheezing mention (mild)
    if "wheez" in text:
        # If diffuse and expiratory but not severe, could be moderate
        if "diffuse" in text or "bilateral" in text:
            return {"score": 1, "reason": "Moderate wheezing (diffuse/bilateral)"}
        # End-expiratory wheeze only is mild
        if "end-expiratory" in text or "end expiratory" in text:
            return {"score": 0, "reason": "Mild wheezing (end-expiratory only)"}
        return {"score": 0, "reason": "None or mild wheezing"}

    # No wheezing mentioned
    return {"score": 0, "reason": "None or mild wheezing"}


def score_work_of_breathing(findings_text: str) -> dict:
    """
    Score work of breathing based on clinical findings text.

    0 = Normal or mildly diminished use of accessory muscles/retractions
    1 = Moderate use of accessory muscles/retractions
    2 = Severe use of accessory muscles/retractions
    """
    text = findings_text.lower()

    # First check for explicit descriptors of normal/minimal/mild work of breathing
    if "no retractions" in text or "without retractions" in text:
        return {"score": 0, "reason": "Normal work of breathing (no retractions)"}

    # Check for minimal/mild descriptors
    if ("minimal" in text and ("retraction" in text or "work of breathing" in text)) or \
       ("mild" in text and ("retraction" in text or "work of breathing" in text or "accessory" in text)) or \
       ("normal to mildly" in text and "work of breathing" in text) or \
       ("normal" in text and "mildly" in text and ("increased" in text or "work of breathing" in text)):
        return {"score": 0, "reason": "Normal or mildly increased work of breathing"}

    # Count retraction sites and accessory muscle involvement
    retraction_sites = []
    for site in ["suprasternal", "intercostal", "substernal", "subcostal"]:
        if site in text:
            retraction_sites.append(site)

    accessory_muscles = []
    for muscle in ["scalene", "sternocleidomastoid", "abdominal", "tripoding"]:
        if muscle in text:
            accessory_muscles.append(muscle)

    total_signs = len(retraction_sites) + len(accessory_muscles)

    # Severe: multiple retraction sites + accessory muscle use
    if total_signs >= 4 or (len(accessory_muscles) >= 1 and len(retraction_sites) >= 3):
        return {"score": 2, "reason": f"Severe work of breathing (retractions: {retraction_sites}, accessory muscles: {accessory_muscles})"}

    # Moderate: multiple retraction sites or some accessory muscle use
    if total_signs >= 2:
        return {"score": 1, "reason": f"Moderate work of breathing (retractions: {retraction_sites}, accessory muscles: {accessory_muscles})"}

    # Check for explicit severity descriptions
    if "severe" in text and ("retraction" in text or "work of breathing" in text or "accessory" in text):
        return {"score": 2, "reason": "Severe work of breathing (described as severe)"}

    if "moderate" in text and ("retraction" in text or "work of breathing" in text or "accessory" in text):
        return {"score": 1, "reason": "Moderate work of breathing (described as moderate)"}

    # Mild or normal - single retraction site
    if retraction_sites or accessory_muscles:
        return {"score": 1, "reason": f"Mild-moderate work of breathing (retractions: {retraction_sites}, accessory muscles: {accessory_muscles})"}

    return {"score": 0, "reason": "Normal or mildly diminished"}


def score_prolongation_of_expiration(findings_text: str) -> dict:
    """
    Score prolongation of expiration based on clinical findings text.

    0 = Normal or mildly prolonged expiration
    1 = Moderately prolonged expiration
    2 = Severely prolonged expiration
    """
    text = findings_text.lower()

    # Check for explicitly NOT prolonged / normal
    if "not more than mildly prolonged" in text or "not prolonged" in text:
        return {"score": 0, "reason": "Not more than mildly prolonged expiration"}

    # Check for mild prolongation
    if "mildly prolonged" in text or ("mild" in text and "prolong" in text):
        return {"score": 0, "reason": "Mildly prolonged expiration"}

    # Check for severe prolongation
    if "severely prolonged" in text or ("severe" in text and "prolong" in text):
        return {"score": 2, "reason": "Severely prolonged expiration"}

    # Check for moderate prolongation
    if "moderately prolonged" in text or ("moderate" in text and "prolong" in text):
        return {"score": 1, "reason": "Moderately prolonged expiration"}

    # Check for any prolongation mention
    if "prolong" in text:
        return {"score": 1, "reason": "Prolonged expiration"}

    # Check for I:E ratio mentions
    if "i:e" in text or "expiration to inspiration" in text:
        return {"score": 1, "reason": "Expiration prolonged (I:E ratio altered)"}

    return {"score": 0, "reason": "Normal or mildly prolonged expiration"}


def classify_severity(pass_score: int) -> str:
    """Classify severity based on total PASS score."""
    if pass_score == 0:
        return "Mild (treatable as outpatient; consider discharge)"
    elif pass_score <= 2:
        return "Mild-to-moderate (continued observation; may be dischargeable with improvement)"
    elif pass_score <= 4:
        return "Moderate (likely requires continued ED treatment; consider admission)"
    else:
        return "Severe (high risk for deterioration; strongly consider admission or escalation)"


def parse_mcp_result(result) -> list:
    """
    Parse MCP execution result into a list of row dicts.

    Expected format: JSON string of [{'sql_id': N, 'result': [row1, row2, ...]}]
    """
    if isinstance(result, list):
        if result and isinstance(result[0], dict) and 'result' in result[0]:
            return result[0]['result']
        return result

    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                first = parsed[0]
                if isinstance(first, dict) and 'result' in first:
                    return first['result']
            return parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError:
            return []

    if isinstance(result, dict):
        if 'result' in result:
            inner = result['result']
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        return parsed
                except json.JSONDecodeError:
                    pass
        return [result]

    return []


def split_at_reassessment(text):
    """
    Split text at reassessment/time-shift markers.
    Returns (initial_text, reassessment_text, found_reassessment).
    """
    if not text:
        return "", "", False
    reassessment_keywords = [
        "reassessment", "re-assessment", "after treatment", "post-treatment",
        "post treatment", "after therapy", "post-bronchodilator",
        "following therapy", "after initial therapy",
        "after bronchodilator", "after steroid",
    ]
    lower_text = text.lower()
    for kw in reassessment_keywords:
        idx = lower_text.find(kw)
        if idx >= 0:
            # Walk back to the start of the sentence
            sentence_start = 0
            for i in range(idx - 1, -1, -1):
                if text[i] in '.!\n':
                    sentence_start = i + 1
                    break
            return text[:sentence_start], text[sentence_start:], True
    return text, "", False


async def main(patient_id: str):
    """Main function to calculate PASS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query examination_report for all findings for this patient
        sql_query = """
        SELECT exam_findings, intact_exam_report, exam_conclusion, report_id
        FROM examination_report
        WHERE patient_id = '{}'
          AND (is_valid IS NULL OR is_valid = true)
        ORDER BY report_id
        """.format(patient_id)

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_query}
        )

        # Parse the SQL result
        rows = parse_mcp_result(result)

        # Collect exam_findings separately from intact_exam_report and exam_conclusion.
        # CRITICAL: We must keep them separate because intact_exam_report and
        # exam_conclusion often re-describe arrival findings, which contaminates
        # reassessment scoring if concatenated before the time-point split.
        exam_findings_text = ""
        for row in rows:
            if isinstance(row, dict):
                exam_findings_text += " " + (row.get("exam_findings") or "")
            elif isinstance(row, str):
                exam_findings_text += " " + row

        if not exam_findings_text.strip():
            print(f"No examination findings found for patient {patient_id}")
            sys.exit(1)

        # Split exam_findings (primary source) at reassessment marker
        initial_findings, reassessment_findings, has_reassessment = split_at_reassessment(exam_findings_text)

        # Build scoring text
        # For reassessment: use ONLY the post-reassessment portion of exam_findings.
        # Do NOT concatenate intact_exam_report or exam_conclusion because they
        # re-describe arrival findings which would contaminate current-state scoring.
        if has_reassessment and reassessment_findings.strip():
            scoring_text = reassessment_findings
            phase_label = "Post-Treatment Reassessment"
        else:
            scoring_text = exam_findings_text
            phase_label = "Initial Presentation"

        # Score each component
        wheezing_result = score_wheezing(scoring_text)
        wob_result = score_work_of_breathing(scoring_text)
        expiration_result = score_prolongation_of_expiration(scoring_text)

        # Calculate total PASS score
        total_score = wheezing_result["score"] + wob_result["score"] + expiration_result["score"]
        severity = classify_severity(total_score)

        # Output results
        print("=" * 70)
        print("PEDIATRIC ASTHMA SEVERITY SCORE (PASS)")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print(f"Assessment Phase: {phase_label}")
        print("-" * 70)
        print(f"Wheezing:                    {wheezing_result['score']}/2  ({wheezing_result['reason']})")
        print(f"Work of Breathing:           {wob_result['score']}/2  ({wob_result['reason']})")
        print(f"Prolongation of Expiration:  {expiration_result['score']}/2  ({expiration_result['reason']})")
        print("-" * 70)
        print(f"TOTAL PASS SCORE:            {total_score}/6")
        print(f"SEVERITY CLASSIFICATION:     {severity}")
        print("=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Pediatric Asthma Severity Score (PASS) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient identifier (e.g., P000885_67061e05)"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
