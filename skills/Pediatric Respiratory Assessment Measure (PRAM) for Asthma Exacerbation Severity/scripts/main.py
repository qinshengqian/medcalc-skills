#!/usr/bin/env python3
"""
Pediatric Respiratory Assessment Measure (PRAM) Calculator

Assesses severity of acute asthma exacerbation in children aged 3-17 years based on:
- Oxygen Saturation (SpO2) on room air (0-2)
- Suprasternal retractions (0 or 2)
- Scalene muscle contraction (0 or 2)
- Air entry (0-3)
- Wheezing (0-3)

Total score range: 0-12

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


def parse_mcp_result(result):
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
        "after bronchodilator", "after steroid", "improved to",
        "resolved", "recheck", "follow-up assessment",
    ]
    lower_text = text.lower()
    for kw in reassessment_keywords:
        idx = lower_text.find(kw)
        if idx >= 0:
            # Walk back to the start of the sentence
            sentence_start = 0
            for i in range(idx - 1, -1, -1):
                if text[i] in '.;!\n':
                    sentence_start = i + 1
                    break
            return text[:sentence_start], text[sentence_start:], True
    return text, "", False


def extract_spo2(text):
    """
    Extract SpO2 value from clinical text.
    Looks for patterns like 'oxygen saturation 93%', 'SpO2 93%', 'sat 93%', etc.
    Returns the first (initial) SpO2 value found, or None.
    """
    if not text:
        return None

    # Split at reassessment to get initial value
    initial_text, _, _ = split_at_reassessment(text)

    # Patterns for SpO2
    patterns = [
        r'(?:oxygen\s+sat(?:uration)?|spo2|sao2|o2\s+sat)\s*(?:of|is|=|:)?\s*(\d{1,3})%?',
        r'(\d{1,3})%\s*(?:oxygen\s+sat|spo2|on\s+room\s+air)',
        r'(?:room\s+air\s+)?(?:oxygen\s+sat(?:uration)?|spo2)\s*(\d{1,3})',
        r'sat(?:uration)?\s*(?:of|is|=|:)?\s*(\d{1,3})',
    ]

    for pattern in patterns:
        match = re.search(pattern, initial_text.lower())
        if match:
            value = int(match.group(1))
            if 50 <= value <= 100:  # Reasonable SpO2 range
                return value

    return None


def score_spo2(spo2_value):
    """
    Score SpO2 on room air.

    0 = ≥95%
    1 = 92-94%
    2 = <92%
    """
    if spo2_value is None:
        return {"score": None, "reason": "SpO2 not available - cannot score"}
    if spo2_value >= 95:
        return {"score": 0, "reason": f"SpO2 {spo2_value}% (≥95%): no hypoxemia"}
    elif spo2_value >= 92:
        return {"score": 1, "reason": f"SpO2 {spo2_value}% (92-94%): mild hypoxemia"}
    else:
        return {"score": 2, "reason": f"SpO2 {spo2_value}% (<92%): severe hypoxemia"}


def score_suprasternal_retractions(text):
    """
    Score suprasternal retractions.

    0 = Absent
    2 = Present
    """
    if not text:
        return {"score": None, "reason": "Clinical findings not available"}

    lower_text = text.lower()

    # Check for explicit absence
    if "no suprasternal" in lower_text or "without suprasternal" in lower_text:
        return {"score": 0, "reason": "Suprasternal retractions absent"}

    # Check for presence
    if "suprasternal" in lower_text:
        # Check if context indicates it's part of reassessment showing improvement
        # Look for suprasternal in initial findings portion
        initial_text, reassessment_text, has_reassessment = split_at_reassessment(text)
        if has_reassessment and "suprasternal" not in initial_text.lower():
            return {"score": 0, "reason": "Suprasternal retractions not present initially"}
        return {"score": 2, "reason": "Suprasternal retractions present"}

    return {"score": 0, "reason": "Suprasternal retractions absent (not documented)"}


def score_scalene_contraction(text):
    """
    Score scalene muscle contraction.

    0 = Absent
    2 = Present
    """
    if not text:
        return {"score": None, "reason": "Clinical findings not available"}

    lower_text = text.lower()

    # Check for explicit absence
    if "no scalene" in lower_text or "without scalene" in lower_text or \
       "scalene" in lower_text and ("not " in lower_text or "no " in lower_text or "absent" in lower_text or "without" in lower_text):
        # More precise: check for negation near scalene
        if re.search(r'(?:no|without|absent|negative)\s+(?:scalene|use of scalene)', lower_text):
            return {"score": 0, "reason": "Scalene muscle contraction absent"}
        if re.search(r'scalene[^.]*?(?:not used|absent|none|no)', lower_text):
            return {"score": 0, "reason": "Scalene muscle contraction absent"}
        if re.search(r'(?:not|no)\s+scalene', lower_text):
            return {"score": 0, "reason": "Scalene muscle contraction absent"}

    # Check for presence
    if "scalene" in lower_text:
        initial_text, _, _ = split_at_reassessment(text)
        if "scalene" in initial_text.lower():
            # Check for explicit negation
            scalene_context = re.search(r'scalene[^.]*', initial_text.lower())
            if scalene_context:
                context = scalene_context.group()
                if "no " in context or "not " in context or "absent" in context or "without" in context:
                    return {"score": 0, "reason": "Scalene muscle contraction absent"}
            return {"score": 2, "reason": "Scalene muscle contraction present"}

    return {"score": 0, "reason": "Scalene muscle contraction absent (not documented)"}


def score_air_entry(text):
    """
    Score air entry (breath sounds).

    0 = Normal
    1 = Decreased at bases
    2 = Decreased at bases and apices
    3 = Minimal or absent
    """
    if not text:
        return {"score": None, "reason": "Clinical findings not available"}

    lower_text = text.lower()

    # Use initial findings for scoring
    initial_text, _, _ = split_at_reassessment(text)
    scoring_text = initial_text if initial_text.strip() else text
    scoring_lower = scoring_text.lower()

    # Check for minimal or absent breath sounds
    if ("minimal" in scoring_lower or "absent" in scoring_lower) and ("air entry" in scoring_lower or "breath sound" in scoring_lower):
        return {"score": 3, "reason": "Minimal or absent air entry/breath sounds"}

    if "silent chest" in scoring_lower or "no air entry" in scoring_lower:
        return {"score": 3, "reason": "No air entry (silent chest)"}

    # Check for decreased at both bases and apices
    has_decreased = "decreased" in scoring_lower or "diminished" in scoring_lower or "reduced" in scoring_lower
    has_bases = "base" in scoring_lower or "bases" in scoring_lower or "bibasilar" in scoring_lower
    has_apices = "apex" in scoring_lower or "apices" in scoring_lower or "apical" in scoring_lower

    if has_decreased and has_bases and has_apices:
        return {"score": 2, "reason": "Decreased air entry at both bases and apices"}

    # Check for decreased bilaterally throughout
    if has_decreased and ("bilateral" in scoring_lower or "diffuse" in scoring_lower or "throughout" in scoring_lower or "globally" in scoring_lower):
        return {"score": 2, "reason": "Decreased air entry bilaterally/diffusely"}

    # Check for decreased at bases only
    if has_decreased and has_bases and not has_apices:
        return {"score": 1, "reason": "Decreased air entry at bases"}

    # Check for any decreased air entry without specific location
    if has_decreased and ("air entry" in scoring_lower or "breath sound" in scoring_lower):
        return {"score": 1, "reason": "Decreased air entry"}

    # Check for normal
    if "normal" in scoring_lower and ("air entry" in scoring_lower or "breath sound" in scoring_lower):
        return {"score": 0, "reason": "Normal air entry"}

    # Check for good/fair air entry
    if "good air entry" in scoring_lower or "fair air entry" in scoring_lower:
        return {"score": 0, "reason": "Good/fair air entry"}

    return {"score": 0, "reason": "Air entry assumed normal (no abnormality documented)"}


def score_wheezing(text):
    """
    Score wheezing.

    0 = None
    1 = Expiratory only
    2 = Inspiratory (± expiratory)
    3 = Audible without stethoscope or silent chest (minimal or no air entry)
    """
    if not text:
        return {"score": None, "reason": "Clinical findings not available"}

    # Use initial findings for scoring
    initial_text, _, _ = split_at_reassessment(text)
    scoring_text = initial_text if initial_text.strip() else text
    scoring_lower = scoring_text.lower()

    # Check for audible without stethoscope or silent chest (minimal or no air entry)
    if "audible" in scoring_lower and ("without stethoscope" in scoring_lower or "without a stethoscope" in scoring_lower):
        return {"score": 3, "reason": "Wheezing audible without stethoscope"}

    if "silent chest" in scoring_lower:
        return {"score": 3, "reason": "Silent chest (minimal or no air entry)"}

    # Check for absent wheeze due to poor air movement (silent chest)
    if ("absent" in scoring_lower or "no wheez" in scoring_lower) and \
       ("poor air" in scoring_lower or "minimal air" in scoring_lower or "silent chest" in scoring_lower):
        return {"score": 3, "reason": "Absent wheezing due to poor air movement (silent chest)"}

    # Check for inspiratory AND expiratory wheezing
    has_inspiratory = "inspiratory" in scoring_lower or "inspir" in scoring_lower
    has_expiratory = "expiratory" in scoring_lower or "expir" in scoring_lower

    if has_inspiratory and has_expiratory and "wheez" in scoring_lower:
        return {"score": 2, "reason": "Inspiratory and expiratory wheezing"}

    # Check for inspiratory wheezing (with or without expiratory)
    if has_inspiratory and "wheez" in scoring_lower:
        return {"score": 2, "reason": "Inspiratory wheezing (± expiratory)"}

    # Check for biphasic wheezing
    if "biphasic" in scoring_lower and "wheez" in scoring_lower:
        return {"score": 2, "reason": "Biphasic (inspiratory + expiratory) wheezing"}

    # Check for expiratory wheezing only
    if has_expiratory and "wheez" in scoring_lower and not has_inspiratory:
        return {"score": 1, "reason": "Expiratory wheezing"}

    # Check for end-expiratory wheeze only
    if ("end-expiratory" in scoring_lower or "end expiratory" in scoring_lower) and "wheez" in scoring_lower:
        return {"score": 1, "reason": "End-expiratory wheezing"}

    # Check for diffuse wheezing without specified phase - typically includes both
    if "diffuse" in scoring_lower and "wheez" in scoring_lower:
        if not has_expiratory and not has_inspiratory:
            return {"score": 2, "reason": "Diffuse wheezing (likely inspiratory ± expiratory)"}

    # Check for any wheezing mentioned
    if "wheez" in scoring_lower:
        return {"score": 1, "reason": "Wheezing present (phase not specified)"}

    # No wheezing
    return {"score": 0, "reason": "No wheezing"}


def classify_severity(pram_score):
    """Classify severity based on total PRAM score."""
    if pram_score is None:
        return "Unable to calculate (missing data)"
    if pram_score <= 3:
        return "Mild (standard therapy; consider discharge with outpatient follow-up)"
    elif pram_score <= 7:
        return "Moderate (aggressive bronchodilator therapy + systemic corticosteroids; consider admission)"
    else:
        return "Severe (high risk for deterioration; strongly consider admission/ICU; continuous bronchodilator therapy)"


async def main(patient_id: str):
    """Main function to calculate PRAM for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query 1: Examination report for SpO2 data (pulse oximetry)
        spo2_query = """
        SELECT exam_findings, intact_exam_report, report_id
        FROM examination_report
        WHERE patient_id = '{}'
          AND (is_valid IS NULL OR is_valid = true)
          AND (exam_item_name ILIKE '%oximetry%' OR exam_item_name ILIKE '%oxygen%' OR exam_item_name ILIKE '%pulse ox%')
        ORDER BY report_id
        """.format(patient_id)

        spo2_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": spo2_query}
        )
        spo2_rows = parse_mcp_result(spo2_result)

        # Extract SpO2 from exam findings
        spo2_text = ""
        for row in spo2_rows:
            if isinstance(row, dict):
                spo2_text += " " + (row.get("exam_findings") or "")
                if row.get("intact_exam_report"):
                    spo2_text += " " + row["intact_exam_report"]

        spo2_value = extract_spo2(spo2_text)

        # Query 2: Admission record for physical examination findings
        exam_query = """
        SELECT physical_examination, intact_physical_examination, present_illness, chief_complaints, report_id
        FROM admission_record
        WHERE patient_id = '{}'
          AND (is_valid IS NULL OR is_valid = true)
        ORDER BY report_id
        """.format(patient_id)

        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": exam_query}
        )
        exam_rows = parse_mcp_result(exam_result)

        # Collect physical examination findings
        exam_findings_text = ""
        for row in exam_rows:
            if isinstance(row, dict):
                exam_findings_text += " " + (row.get("physical_examination") or "")
                if row.get("intact_physical_examination"):
                    exam_findings_text += " " + row["intact_physical_examination"]
                if row.get("present_illness"):
                    exam_findings_text += " " + row["present_illness"]

        # Query 3: Also check examination_report for pulmonary/respiratory findings
        pulm_query = """
        SELECT exam_findings, intact_exam_report, exam_conclusion, report_id
        FROM examination_report
        WHERE patient_id = '{}'
          AND (is_valid IS NULL OR is_valid = true)
        ORDER BY report_id
        """.format(patient_id)

        pulm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": pulm_query}
        )
        pulm_rows = parse_mcp_result(pulm_result)

        # Append pulmonary exam findings (excluding pulse oximetry already captured)
        pulm_findings_text = ""
        for row in pulm_rows:
            if isinstance(row, dict):
                item = row.get("exam_item_name", "") or ""
                if "oximetry" not in item.lower() and "oxygen" not in item.lower():
                    pulm_findings_text += " " + (row.get("exam_findings") or "")
                    if row.get("intact_exam_report"):
                        pulm_findings_text += " " + row["intact_exam_report"]

        # Combine all findings text for PRAM component scoring
        # Priority: admission_record physical_examination (most comprehensive)
        # then exam_report findings as supplement
        combined_findings = exam_findings_text + " " + pulm_findings_text

        # Fallback: try to extract SpO2 from combined findings if not found in oximetry query
        if spo2_value is None and combined_findings.strip():
            spo2_value = extract_spo2(combined_findings)

        if not combined_findings.strip() and spo2_value is None:
            print(f"No clinical findings found for patient {patient_id}")
            sys.exit(1)

        # Score each PRAM component
        spo2_scoring = score_spo2(spo2_value)
        suprasternal_scoring = score_suprasternal_retractions(combined_findings)
        scalene_scoring = score_scalene_contraction(combined_findings)
        air_entry_scoring = score_air_entry(combined_findings)
        wheezing_scoring = score_wheezing(combined_findings)

        # Calculate total PRAM score
        scores = [spo2_scoring["score"], suprasternal_scoring["score"],
                  scalene_scoring["score"], air_entry_scoring["score"],
                  wheezing_scoring["score"]]

        if None in scores:
            total_score = None
        else:
            total_score = sum(scores)

        severity = classify_severity(total_score)

        # Output results
        print("=" * 70)
        print("PEDIATRIC RESPIRATORY ASSESSMENT MEASURE (PRAM)")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print("Assessment Phase: Initial Presentation")
        print("-" * 70)
        print(f"SpO2 (Room Air):            {spo2_scoring['score']}/2  ({spo2_scoring['reason']})")
        print(f"Suprasternal Retractions:   {suprasternal_scoring['score']}/2  ({suprasternal_scoring['reason']})")
        print(f"Scalene Contraction:        {scalene_scoring['score']}/2  ({scalene_scoring['reason']})")
        print(f"Air Entry:                  {air_entry_scoring['score']}/3  ({air_entry_scoring['reason']})")
        print(f"Wheezing:                   {wheezing_scoring['score']}/3  ({wheezing_scoring['reason']})")
        print("-" * 70)
        print(f"TOTAL PRAM SCORE:           {total_score if total_score is not None else 'N/A'}/12")
        print(f"SEVERITY CLASSIFICATION:     {severity}")
        print("=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Pediatric Respiratory Assessment Measure (PRAM) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient identifier (e.g., P000883_42ba860d)"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))