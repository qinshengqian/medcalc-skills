#!/usr/bin/env python3
"""
BASDAI (Bath Ankylosing Spondylitis Disease Activity Index) Calculator

Calculates the BASDAI score for patients with ankylosing spondylitis
or axial spondyloarthritis using patient-reported symptom measures.

Formula:
    BASDAI = 0.2 * [Q1 + Q2 + Q3 + Q4 + (Q5 + Q6) / 2]

Where:
    Q1 = Fatigue (0-10 NRS)
    Q2 = Spinal/hip pain (0-10 NRS)
    Q3 = Peripheral joint pain/swelling (0-10 NRS)
    Q4 = Tender areas / enthesitis (0-10 NRS)
    Q5 = Morning stiffness severity (0-10 NRS)
    Q6 = Morning stiffness duration (0-10 NRS; 0=none, 10=2+ hours)
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def _parse_sql_result(result) -> list:
    """Parse SQL result from MCP executor into a list of row dicts."""
    if not result:
        return []
    try:
        data = json.loads(result) if isinstance(result, str) else result
    except (json.JSONDecodeError, ValueError):
        return []
    # MCP SQL results are typically: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, str):
                try:
                    rows = json.loads(rows)
                except (json.JSONDecodeError, ValueError):
                    return []
            return rows if isinstance(rows, list) else []
        return data
    if isinstance(data, dict) and "result" in data:
        rows = data["result"]
        if isinstance(rows, str):
            try:
                rows = json.loads(rows)
            except (json.JSONDecodeError, ValueError):
                return []
        return rows if isinstance(rows, list) else []
    return []


def parse_structured_ratings(text: str) -> dict:
    """Parse explicit structured BASDAI symptom ratings from clinical text.
    Looks for patterns like: 'Symptom ratings (0-10): fatigue 5, neck/back/hip pain 7, ...'
    Returns a dict with any found scores, or empty dict if no structured ratings found.
    """
    text_lower = text.lower()
    ratings = {}

    # Check for structured symptom ratings block
    if 'symptom ratings' not in text_lower and 'symptom rating' not in text_lower:
        return ratings

    # Fatigue
    match = re.search(r'fatigue\s+(\d+\.?\d*)', text_lower)
    if match:
        val = float(match.group(1))
        if 0 <= val <= 10:
            ratings['fatigue'] = val

    # Neck/back/hip pain (spinal pain)
    match = re.search(r'(?:neck/?back/?hip|spinal.*?hip|back.*?hip)\s*pain\s+(\d+\.?\d*)', text_lower)
    if match:
        val = float(match.group(1))
        if 0 <= val <= 10:
            ratings['spinal_pain'] = val
    else:
        # Try alternative pattern
        match = re.search(r'(?:neck|back|hip).*?pain\s+(\d+\.?\d*)', text_lower)
        if match:
            val = float(match.group(1))
            if 0 <= val <= 10:
                ratings['spinal_pain'] = val

    # Peripheral joint pain/swelling
    match = re.search(r'peripheral\s*joint\s*pain(?:/?swelling)?\s+(\d+\.?\d*)', text_lower)
    if match:
        val = float(match.group(1))
        if 0 <= val <= 10:
            ratings['peripheral_pain'] = val

    # Areas tender to pressure / tender areas
    match = re.search(r'(?:areas?\s*tender\s*to\s*(?:touch|pressure)|tender\s*areas?)\s+(\d+\.?\d*)', text_lower)
    if match:
        val = float(match.group(1))
        if 0 <= val <= 10:
            ratings['tender_areas'] = val

    # Morning stiffness severity
    match = re.search(r'morning\s*stiffness\s*severity\s+(\d+\.?\d*)', text_lower)
    if match:
        val = float(match.group(1))
        if 0 <= val <= 10:
            ratings['stiffness_severity'] = val

    # Morning stiffness duration
    match = re.search(r'morning\s*stiffness\s*duration\s+(\d+\.?\d*)', text_lower)
    if match:
        val = float(match.group(1))
        if 0 <= val <= 10:
            ratings['stiffness_duration'] = val

    return ratings


def parse_fatigue(text: str) -> float:
    """Parse fatigue score (0-10 NRS) from clinical text."""
    text_lower = text.lower()

    # Look for explicit fatigue score (e.g., "fatigue 6/10")
    match = re.search(r'fatigue[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for "fatigue" followed by a number
    match = re.search(r'fatigue[^.]*?(\d+\.?\d*)(?:\s|$)', text_lower)
    if match:
        val = float(match.group(1))
        if 0 <= val <= 10:
            return min(val, 10.0)

    # Estimate from descriptors
    if any(w in text_lower for w in ['severe fatigue', 'profound fatigue', 'exhausted']):
        return 8.0
    elif any(w in text_lower for w in ['significant fatigue', 'moderate to severe fatigue']):
        return 7.0
    elif any(w in text_lower for w in ['moderate fatigue']):
        return 5.0
    elif any(w in text_lower for w in ['mild fatigue']):
        return 3.0

    return 5.0


def parse_spinal_pain(text: str) -> float:
    """Parse spinal/hip pain score (0-10 NRS) from clinical text."""
    text_lower = text.lower()

    # Look for explicit spinal/hip/back pain score
    match = re.search(r'(?:spinal|hip|back|neck)\s*(?:/\s*(?:hip))?\s*pain[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for "spinal/hip pain" score pattern
    match = re.search(r'spinal.*?hip.*?pain[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for back pain score
    match = re.search(r'back pain[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for pain score with decimal support
    match = re.search(r'pain[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Estimate from descriptors
    if any(w in text_lower for w in ['severe pain', 'incapacitating', 'excruciating']):
        return 8.0
    elif any(w in text_lower for w in ['significant pain', 'moderate to severe']):
        return 7.0
    elif any(w in text_lower for w in ['moderate pain']):
        return 5.0
    elif any(w in text_lower for w in ['mild pain']):
        return 3.0

    return 5.0


def parse_peripheral_pain(text: str) -> float:
    """Parse peripheral joint pain/swelling score (0-10 NRS) from clinical text."""
    text_lower = text.lower()

    # Look for explicit peripheral joint pain score
    match = re.search(r'peripheral[^.]*?(?:pain|swelling)[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    match = re.search(r'peripheral[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    match = re.search(r'joint pain[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Estimate from clinical descriptors
    if any(w in text_lower for w in ['no peripheral', 'no synovitis', 'no dactylitis', 'no joint swelling']):
        return 1.0
    elif any(w in text_lower for w in ['peripheral arthritis', 'synovitis']):
        return 5.0
    elif any(w in text_lower for w in ['enthesitis', 'achilles', 'tender']):
        return 3.0
    elif any(w in text_lower for w in ['peripheral', 'joint pain', 'joint swelling']):
        return 3.0

    return 2.0


def parse_tender_areas(text: str) -> float:
    """Parse tender areas / enthesitis score (0-10 NRS) from clinical text."""
    text_lower = text.lower()

    # Look for explicit tender areas score
    match = re.search(r'(?:tender|tenderness|enthesitis)[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for "tender areas" score
    match = re.search(r'tender areas[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Estimate from clinical descriptors
    if any(w in text_lower for w in ['no tenderness', 'no tender', 'no enthesitis']):
        return 0.0
    elif any(w in text_lower for w in ['multiple tender', 'several tender', 'multiple enthesitis']):
        return 6.0
    elif any(w in text_lower for w in ['tender', 'enthesitis', 'achilles']):
        return 4.0

    return 2.0


def parse_morning_stiffness_severity(text: str) -> float:
    """Parse morning stiffness severity score (0-10 NRS) from clinical text."""
    text_lower = text.lower()

    # Look for explicit stiffness severity score
    match = re.search(r'(?:morning stiffness|stiffness)[^.]*?severity[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for morning stiffness with score
    match = re.search(r'morning stiffness[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for stiffness severity descriptor
    if any(w in text_lower for w in ['severe stiffness', 'severe morning stiffness']):
        return 8.0
    elif any(w in text_lower for w in ['significant stiffness', 'prolonged stiffness']):
        return 7.0
    elif any(w in text_lower for w in ['moderate stiffness']):
        return 5.0
    elif any(w in text_lower for w in ['mild stiffness']):
        return 3.0

    return 5.0


def parse_morning_stiffness_duration(text: str) -> float:
    """Parse morning stiffness duration as 0-10 NRS.
    Mapping: 0 = none, 10 = 2 or more hours.
    Duration is linearly mapped: 0 min -> 0, 120+ min -> 10."""
    text_lower = text.lower()

    # Look for explicit duration score
    match = re.search(r'stiffness duration[^.]*?(\d+\.?\d*)\s*/\s*10', text_lower)
    if match:
        return min(float(match.group(1)), 10.0)

    # Look for duration >1 hour or >2 hours
    if any(w in text_lower for w in ['>2 hour', 'more than 2 hour', '2+ hour', 'over 2 hour']):
        return 10.0
    if any(w in text_lower for w in ['>1 hour', 'more than 1 hour', '1+ hour', 'over 1 hour', 'well over an hour', 'well over 1 hour']):
        return 9.0

    # Look for explicit duration in hours
    match = re.search(r'(?:stiffness|duration)[^.]*?(\d+\.?\d*)\s*hour', text_lower)
    if match:
        hours = float(match.group(1))
        minutes = hours * 60
        return min(round(minutes / 12.0, 1), 10.0)

    # Look for explicit duration in minutes
    match = re.search(r'(?:stiffness|duration)[^.]*?(\d+)\s*min', text_lower)
    if match:
        minutes = float(match.group(1))
        return min(round(minutes / 12.0, 1), 10.0)

    # Estimate from descriptors
    if any(w in text_lower for w in ['severe stiffness', 'prolonged stiffness']):
        return 8.0
    elif any(w in text_lower for w in ['morning stiffness']):
        return 5.0

    return 5.0


def classify_disease_activity(basdai: float) -> str:
    """Classify disease activity based on BASDAI score."""
    if basdai < 3:
        return "Inactive / low disease activity"
    elif basdai < 4:
        return "Moderate disease activity"
    elif basdai < 6:
        return "Active / high disease activity"
    else:
        return "Severe disease activity"


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate BASDAI for a patient with ankylosing spondylitis"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ===== Step 1: Retrieve examination reports (primary source for PRO data) =====
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history, exam_item_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (exam_findings ILIKE '%fatigue%' OR exam_findings ILIKE '%pain%'
           OR exam_findings ILIKE '%stiffness%' OR exam_findings ILIKE '%tender%'
           OR exam_item_name ILIKE '%Musculoskeletal%'
           OR exam_item_name ILIKE '%symptom%'
           OR exam_item_name ILIKE '%patient-reported%')
    ORDER BY exam_time DESC;
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    exam_rows = _parse_sql_result(exam_result)

    exam_text = " ".join([
        f"{r.get('exam_findings', '')} {r.get('exam_conclusion', '')} {r.get('medical_history', '')}"
        for r in exam_rows
    ])

    # ===== Step 2: Retrieve clinical context from admission records =====
    clinical_query = f"""
    SELECT present_illness, physical_examination, chief_complaints
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1;
    """

    clinical_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": clinical_query}
    )

    clinical_rows = _parse_sql_result(clinical_result)

    present_illness = clinical_rows[0].get("present_illness", "") if clinical_rows else ""
    physical_exam = clinical_rows[0].get("physical_examination", "") if clinical_rows else ""
    chief_complaints = clinical_rows[0].get("chief_complaints", "") if clinical_rows else ""

    # Combine all clinical text for parsing
    all_text = f"{exam_text} {present_illness} {physical_exam} {chief_complaints}"

    # ===== Step 3: Parse BASDAI component scores =====
    # First try structured ratings (explicit patient-reported scores)
    structured = parse_structured_ratings(all_text)

    q1_fatigue = structured.get('fatigue', parse_fatigue(all_text))
    q2_spinal_pain = structured.get('spinal_pain', parse_spinal_pain(all_text))
    q3_peripheral_pain = structured.get('peripheral_pain', parse_peripheral_pain(all_text))
    q4_tender_areas = structured.get('tender_areas', parse_tender_areas(all_text))
    q5_stiffness_severity = structured.get('stiffness_severity', parse_morning_stiffness_severity(all_text))
    q6_stiffness_duration = structured.get('stiffness_duration', parse_morning_stiffness_duration(all_text))

    # ===== Step 4: Calculate BASDAI =====
    stiffness_average = (q5_stiffness_severity + q6_stiffness_duration) / 2
    basdai = 0.2 * (q1_fatigue + q2_spinal_pain + q3_peripheral_pain + q4_tender_areas + stiffness_average)

    # ===== Step 5: Classify disease activity =====
    category = classify_disease_activity(basdai)

    # ===== Output =====
    print("=" * 60)
    print("BASDAI Calculation Result")
    print("=" * 60)
    print(f"Patient ID:                       {patient_id}")
    print("-")
    print("Patient-Reported Scores (0-10 NRS):")
    print(f"  Q1 - Fatigue:                    {q1_fatigue}")
    print(f"  Q2 - Spinal/Hip Pain:            {q2_spinal_pain}")
    print(f"  Q3 - Peripheral Joint Pain:      {q3_peripheral_pain}")
    print(f"  Q4 - Tender Areas (Enthesitis):  {q4_tender_areas}")
    print(f"  Q5 - Morning Stiffness Severity: {q5_stiffness_severity}")
    print(f"  Q6 - Morning Stiffness Duration: {q6_stiffness_duration}")
    print("-")
    print("Formula:")
    print(f"  BASDAI = 0.2 × [Q1 + Q2 + Q3 + Q4 + (Q5 + Q6)/2]")
    print(f"  = 0.2 × [{q1_fatigue} + {q2_spinal_pain} + {q3_peripheral_pain} + {q4_tender_areas} + ({q5_stiffness_severity} + {q6_stiffness_duration})/2]")
    print(f"  = 0.2 × [{q1_fatigue} + {q2_spinal_pain} + {q3_peripheral_pain} + {q4_tender_areas} + {stiffness_average}]")
    print(f"  = 0.2 × {q1_fatigue + q2_spinal_pain + q3_peripheral_pain + q4_tender_areas + stiffness_average:.1f}")
    print(f"  = {basdai:.2f}")
    print("-")
    print(f"BASDAI Score:                     {basdai:.2f}")
    print(f"Disease Activity Category:        {category}")
    print("-")
    print("Reference Ranges:")
    print("  < 3:           Inactive / low disease activity")
    print("  3 to < 4:      Moderate disease activity")
    print("  4 to < 6:      Active / high disease activity")
    print("  ≥ 6:           Severe disease activity")
    print("-")
    print("Clinical Threshold:")
    print("  BASDAI ≥ 4: Commonly used threshold for biologic therapy")
    print("=" * 60)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
