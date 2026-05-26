#!/usr/bin/env python3
"""
Urticaria Activity Score (UAS) Calculator

Calculates the daily Urticaria Activity Score based on wheal count
and pruritus severity extracted from the EHR.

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


# UAS scoring tables
WHEAL_SCORES = {
    "none": 0,
    "mild": 1,        # <20 wheals/24 hrs
    "moderate": 2,     # 20-50 wheals/24 hrs
    "intense": 3,      # >50 wheals/24 hrs or large confluent areas
}

PRURITUS_SCORES = {
    "none": 0,
    "mild": 1,        # present but not annoying or troublesome
    "moderate": 2,     # troublesome but does not interfere with daily activity or sleep
    "intense": 3,      # severe, interferes with normal daily activity or sleep
}


def parse_sql_result(raw_result) -> list:
    """
    Parse the nested MCP SQL result format.

    The MCP returns results like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}, ...]}]
    or it might be a string representation of such.
    """
    if raw_result is None:
        return []

    # If it's already a list, use it directly
    if isinstance(raw_result, list):
        # Check if it's the wrapped format [{"sql_id": ..., "result": ...}]
        if len(raw_result) > 0 and isinstance(raw_result[0], dict) and "result" in raw_result[0]:
            all_rows = []
            for wrapper in raw_result:
                rows = wrapper.get("result", [])
                if isinstance(rows, list):
                    all_rows.extend(rows)
            return all_rows
        else:
            return raw_result

    # If it's a dict with a result key
    if isinstance(raw_result, dict):
        if "result" in raw_result:
            inner = raw_result["result"]
            return parse_sql_result(inner)
        # Might be a single row
        return [raw_result]

    # If it's a string, try to parse as JSON
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            return parse_sql_result(parsed)
        except json.JSONDecodeError:
            return []

    return []


def extract_wheal_category(text: str) -> str:
    """
    Extract wheal count category from clinical text.
    """
    text_lower = text.lower()

    # Check for explicit wheal count numbers with context
    # Pattern: "X to Y wheals" or "X-Y wheals" or "X to Y hives"
    wheal_range_pattern = r'(\d+)\s*(?:to|[-])\s*(\d+)\s*(?:wheals?|hives)'
    matches = re.findall(wheal_range_pattern, text_lower)
    for match in matches:
        low, high = int(match[0]), int(match[1])
        if high == 0:
            return "none"
        elif high < 20:
            return "mild"
        elif high <= 50:
            return "moderate"
        else:
            return "intense"

    # Pattern: specific number of wheals/hives
    wheal_count_pattern = r'(\d+)\s*(?:wheals?|hives)'
    matches = re.findall(wheal_count_pattern, text_lower)
    for match in matches:
        count = int(match)
        if count == 0:
            return "none"
        elif count < 20:
            return "mild"
        elif count <= 50:
            return "moderate"
        else:
            return "intense"

    # Check for absence
    if any(kw in text_lower for kw in ['no wheals', 'no hives', 'wheal-free', 'absent wheals']):
        return "none"

    # Check for descriptive keywords specific to wheals (not just general eruption)
    if any(kw in text_lower for kw in [
        'confluent areas of wheals', 'confluent wheals',
        '>50 wheals', '> 50 wheals', 'more than 50 wheals',
        'extensive wheals', 'numerous wheals', 'widespread wheals'
    ]):
        return "intense"
    elif any(kw in text_lower for kw in [
        'moderate', '20-50', '20 to 50',
        '20-50 wheals', '20 to 50 wheals', '20 to 50 hives'
    ]):
        return "moderate"
    elif any(kw in text_lower for kw in ['mild', 'few wheals', 'scattered wheals', 'occasional wheal']):
        return "mild"

    # For general descriptors like 'intense' or 'severe', check if they specifically
    # modify wheals/hives rather than the overall eruption
    for kw in ['intense', 'severe']:
        if kw in text_lower:
            idx = text_lower.find(kw)
            window = text_lower[max(0, idx-50):min(len(text_lower), idx+50)]
            if any(w in window for w in ['wheal', 'hive', 'urticar']):
                return "intense"

    # Default: if wheals are mentioned at all without severity, assume moderate
    if any(kw in text_lower for kw in ['wheal', 'hive', 'urticar']):
        return "moderate"

    return "none"


def extract_pruritus_category(text: str) -> str:
    """
    Extract pruritus severity category from clinical text.
    """
    text_lower = text.lower()

    # Highest priority: explicit severity classification in the text
    # e.g., "pruritus described as moderate", "pruritus described as severe"
    explicit_severity_pattern = r'pruritus\s+(?:described as|rated as|graded as|classified as|reported as)\s+(none|mild|moderate|severe|intense)'
    explicit_match = re.search(explicit_severity_pattern, text_lower)
    if explicit_match:
        severity = explicit_match.group(1)
        if severity in ('severe', 'intense'):
            return "intense"
        elif severity == 'moderate':
            return "moderate"
        elif severity == 'mild':
            return "mild"
        elif severity == 'none':
            return "none"

    # Check for negation patterns that would downgrade intensity
    has_negation_interference = any(kw in text_lower for kw in [
        'not interfering with',
        'not interfere with',
        'does not interfere',
        'not disrupting sleep',
        'not disrupting',
        'without interfering',
        'without disrupting'
    ])

    # Check for explicit pruritus interference descriptors (intense) - ONLY if no negation
    if not has_negation_interference:
        if any(kw in text_lower for kw in [
            'interferes with normal daily activity',
            'interferes with sleep',
            'interfering with sleep',
            'interfering with normal daily activity',
            'intense pruritus',
            'severe pruritus',
            'severe itch',
            'intense itch',
            'disrupting sleep',
            'sleep disruption',
            'unable to sleep',
            'incapacitating itch'
        ]):
            return "intense"

    # Check for severe/intense DIRECTLY modifying pruritus/itch (proximity-based)
    # Only match if the severity word appears within 25 chars of a pruritus/itch word
    # AND no negation of interference is present
    if not has_negation_interference:
        for severity_kw in ['severe', 'intense', 'unbearable', 'excruciating']:
            for match in re.finditer(severity_kw, text_lower):
                start = max(0, match.start() - 25)
                end = min(len(text_lower), match.end() + 25)
                context = text_lower[start:end]
                if any(w in context for w in ['pruritus', 'pruritic', 'itch', 'itchy', 'scratching']):
                    return "intense"

    # If negation of interference is present alongside pruritus, classify as moderate
    if has_negation_interference:
        if any(kw in text_lower for kw in ['prurit', 'itch', 'scratch', 'wheal', 'hive', 'urticar']):
            return "moderate"

    # Check for moderate descriptors
    if any(kw in text_lower for kw in [
        'troublesome',
        'moderate pruritus',
        'moderate itch',
        'annoying',
        'bothersome but',
        'not interfering with sleep',
        'not interfering with daily',
        'does not interfere',
        'uncomfortable due to pruritus',
        'uncomfortable due to itch'
    ]):
        return "moderate"

    # Check for uncomfortable + pruritus/itch context
    if any(kw in text_lower for kw in ['uncomfortable', 'bothersome']):
        if any(kw in text_lower for kw in ['prurit', 'itch', 'scratch']):
            return "moderate"
        # Even without explicit itch, uncomfortable in dermatology context suggests moderate
        if any(kw in text_lower for kw in ['wheal', 'hive', 'urticar', 'rash', 'eruption', 'dermat']):
            return "moderate"

    # Check for mild descriptors
    if any(kw in text_lower for kw in [
        'mild pruritus',
        'mild itch',
        'slight itch',
        'minimal itch',
        'present but not annoying',
        'present but not troublesome'
    ]):
        return "mild"

    # Check for absence
    if any(kw in text_lower for kw in ['no pruritus', 'no itch', 'absent pruritus', 'pruritus-free', 'without itch']):
        return "none"

    # If pruritus is mentioned without severity qualifier, default to mild
    if any(kw in text_lower for kw in ['pruritus', 'pruritic', 'itch', 'itchy']):
        return "mild"

    return "none"


def calculate_uas(wheal_category: str, pruritus_category: str) -> dict:
    """
    Calculate the daily Urticaria Activity Score.
    """
    wheal_score = WHEAL_SCORES.get(wheal_category.lower(), 0)
    pruritus_score = PRURITUS_SCORES.get(pruritus_category.lower(), 0)
    daily_uas = wheal_score + pruritus_score

    return {
        "wheal_category": wheal_category,
        "wheal_score": wheal_score,
        "pruritus_category": pruritus_category,
        "pruritus_score": pruritus_score,
        "daily_uas": daily_uas,
        "severity": interpret_uas(daily_uas)
    }


def interpret_uas(score: int) -> str:
    """Interpret the daily UAS score."""
    if score == 0:
        return "Urticaria free"
    elif score <= 2:
        return "Mild urticaria"
    elif score <= 4:
        return "Moderate urticaria"
    else:
        return "Severe/intense urticaria"


async def fetch_clinical_text(manager: MCPManager, patient_id: str) -> str:
    """Fetch and combine all relevant clinical text from EHR tables."""
    clinical_text = ""

    # Query 1: Examination reports
    exam_query = f"""
        SELECT exam_findings, intact_exam_report, medical_history, clinic_diag_name
        FROM examination_report
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY exam_time DESC NULLS LAST
    """
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )
    exam_rows = parse_sql_result(exam_result)
    for row in exam_rows:
        if isinstance(row, dict):
            for key in ["exam_findings", "intact_exam_report", "medical_history", "clinic_diag_name"]:
                val = row.get(key)
                if val:
                    clinical_text += " " + str(val)

    # Query 2: Admission record
    admit_query = f"""
        SELECT chief_complaints, present_illness, past_medical_history, physical_examination,
               intact_physical_examination, admission_diagnosis
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY admission_time DESC NULLS LAST
    """
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )
    admit_rows = parse_sql_result(admit_result)
    for row in admit_rows:
        if isinstance(row, dict):
            for key in ["chief_complaints", "present_illness", "past_medical_history",
                         "physical_examination", "intact_physical_examination", "admission_diagnosis"]:
                val = row.get(key)
                if val:
                    clinical_text += " " + str(val)

    # Query 3: Diagnostic records
    diag_query = f"""
        SELECT diagnosis_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )
    diag_rows = parse_sql_result(diag_result)
    for row in diag_rows:
        if isinstance(row, dict):
            val = row.get("diagnosis_name")
            if val:
                clinical_text += " " + str(val)

    return clinical_text


async def main():
    parser = argparse.ArgumentParser(description="Urticaria Activity Score (UAS) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP Manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch all relevant clinical text
        clinical_text = await fetch_clinical_text(manager, patient_id)

        # Extract UAS components
        wheal_category = extract_wheal_category(clinical_text)
        pruritus_category = extract_pruritus_category(clinical_text)

        # Calculate UAS
        result = calculate_uas(wheal_category, pruritus_category)

        # Output results
        print("=" * 60)
        print("URTICARIA ACTIVITY SCORE (UAS)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print(f"Wheal Category: {result['wheal_category']}")
        print(f"  Wheal Score: {result['wheal_score']}")
        print(f"Pruritus Category: {result['pruritus_category']}")
        print(f"  Pruritus Score: {result['pruritus_score']}")
        print()
        print(f"Daily UAS: {result['daily_uas']} / 6")
        print(f"Severity: {result['severity']}")
        print()
        print("Reference:")
        print("  UAS 0: Urticaria free")
        print("  UAS 1-2: Mild urticaria")
        print("  UAS 3-4: Moderate urticaria")
        print("  UAS 5-6: Severe/intense urticaria")
        print()
        print("Note: UAS7 (7-day sum) requires daily diary data over 7 consecutive days.")
        print("      Without longitudinal diary data, only single-day UAS is reported.")
        print("=" * 60)

        return result

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())