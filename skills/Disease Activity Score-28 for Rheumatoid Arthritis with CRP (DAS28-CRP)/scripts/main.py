#!/usr/bin/env python3
"""
Disease Activity Score-28 for Rheumatoid Arthritis with CRP (DAS28-CRP) Calculator

Calculates DAS28-CRP score using 28-joint counts, CRP, and patient global health.
Formula: DAS28-CRP = 0.56*sqrt(TJC28) + 0.28*sqrt(SJC28) + 0.36*ln(CRP+1) + 0.014*GH_mm + 0.96

Where:
  TJC28  = Tender Joint Count (28 joints)
  SJC28  = Swollen Joint Count (28 joints)
  CRP    = C-reactive protein in mg/L
  GH_mm  = Patient Global Health Assessment on 0-100 mm VAS
"""

import argparse
import math
import os
import re
import json
import asyncio
from mymcp.manager import MCPManager


def classify_das28_crp(score):
    """Classify disease activity based on DAS28-CRP score.

    Uses DAS28-CRP specific cut-offs (different from DAS28-ESR):
    - Remission: < 2.3
    - Low disease activity: 2.3 to < 2.7
    - Moderate disease activity: 2.7 to <= 4.1
    - High disease activity: > 4.1

    Reference: Fleischmann et al. RMD Open 2017;3:e000382
    """
    if score < 2.3:
        return "Remission"
    elif score < 2.7:
        return "Low disease activity"
    elif score <= 4.1:
        return "Moderate disease activity"
    else:
        return "High disease activity"


def calculate_das28_crp(tjc28, sjc28, crp_mg_l, gh_mm):
    """
    Calculate DAS28-CRP.

    Parameters:
        tjc28: Tender joint count (0-28)
        sjc28: Swollen joint count (0-28)
        crp_mg_l: C-reactive protein in mg/L
        gh_mm: Patient global health assessment on 0-100 mm VAS

    Returns:
        DAS28-CRP score (float)
    """
    score = (0.56 * math.sqrt(tjc28) +
             0.28 * math.sqrt(sjc28) +
             0.36 * math.log(crp_mg_l + 1) +
             0.014 * gh_mm +
             0.96)
    return score


def parse_sql_result(raw_result):
    """Parse SQL result from MCP, handling wrapper format."""
    data = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    # Handle the wrapper format: [{"sql_id": ..., "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        if isinstance(data[0], dict) and "result" in data[0]:
            inner = data[0]["result"]
            # If inner result is a string (e.g. "No results returned"), return empty list
            if isinstance(inner, str):
                return []
            return inner
        return data
    return data


def extract_tjc28(text):
    """Extract tender joint count (28) from text."""
    if not text:
        return None
    # Pattern: "Tender joint count (28): 14" or "TJC28: 14"
    match = re.search(r'Tender joint count\s*\(?28\)?\s*[:\-]?\s*(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r'TJC28\s*[:\-]?\s*(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Pattern: "TJC 14" (without 28 suffix)
    match = re.search(r'\bTJC\s+(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Pattern: "Tender joints: 14"
    match = re.search(r'Tender joints\s*[:\-]?\s*(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Natural language: "1 tender ... joint" or "1 tender small hand joint"
    match = re.search(r'(\d+)\s+tender\s+(?:small\s+)?(?:hand\s+)?joint', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Natural language: "1 tender and 1 swollen"
    match = re.search(r'(\d+)\s+tender\s+and\s+\d+\s+swollen', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def extract_sjc28(text):
    """Extract swollen joint count (28) from text."""
    if not text:
        return None
    # Pattern: "Swollen joint count (28): 10" or "SJC28: 10"
    match = re.search(r'Swollen joint count\s*\(?28\)?\s*[:\-]?\s*(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r'SJC28\s*[:\-]?\s*(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Pattern: "SJC 10" (without 28 suffix)
    match = re.search(r'\bSJC\s+(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Pattern: "Swollen joints: 10"
    match = re.search(r'Swollen joints\s*[:\-]?\s*(\d+)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Natural language: "1 swollen ... joint" or "1 swollen small hand joint"
    match = re.search(r'(\d+)\s+swollen\s+(?:small\s+)?(?:hand\s+)?joint', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Natural language: "1 tender and 1 swollen"
    match = re.search(r'\d+\s+tender\s+and\s+(\d+)\s+swollen', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def extract_patient_global_health(text):
    """Extract patient global health from text, returning value on 0-100 mm VAS scale.

    Handles formats like:
    - 'patient global 6/10' (0-10 scale, converts to 60 mm)
    - 'Patient global health: 60 mm' (already 0-100 mm)
    - 'GH: 6' (assumes 0-10 scale if <=10)
    """
    if not text:
        return None
    t = text.lower()

    # Pattern: 'patient global 6/10' or 'patient global 6 / 10'
    match = re.search(r'patient\s+global\s+([\d.]+)\s*/\s*10', t)
    if match:
        return float(match.group(1)) * 10  # Convert 0-10 to 0-100 mm

    # Pattern: PGA on 0-100 scale with mm or /100
    pga_patterns_100 = [
        r'patient\s+global\s*(?:health|assessment)?\s*[:\-/]?\s*([\d.]+)\s*(?:mm|/\s*100)',
        r'pga\s*[:\-/]?\s*([\d.]+)\s*(?:mm|/\s*100)',
    ]
    for pattern in pga_patterns_100:
        match = re.search(pattern, t)
        if match:
            return float(match.group(1))

    # Pattern: PGA on 0-10 scale with /10
    pga_patterns_10 = [
        r'patient\s+global\s*(?:health|assessment)?\s*[:\-/]?\s*([\d.]+)\s*/\s*10',
        r'overall\s+health\s*[:\-/]?\s*([\d.]+)\s*/\s*10',
        r'health\s+(?:assessment|rating|score)?\s*[:\-/]?\s*([\d.]+)\s*/\s*10',
    ]
    for pattern in pga_patterns_10:
        match = re.search(pattern, t)
        if match:
            return float(match.group(1)) * 10  # Convert 0-10 to 0-100 mm

    # Generic patterns
    generic_patterns = [
        r'patient\s+global\s*(?:health|assessment)?\s*[:\-/]?\s*([\d.]+)',
        r'pga\s*[:\-/]?\s*([\d.]+)',
        r'\bgh\s*[:\-]?\s*([\d.]+)',
    ]
    for pattern in generic_patterns:
        match = re.search(pattern, t)
        if match:
            val = float(match.group(1))
            # Heuristic: if <=10, assume 0-10 scale; if >10, assume 0-100 mm
            if val <= 10:
                return val * 10  # Convert 0-10 to 0-100 mm
            else:
                return val
    return None


async def main_async(patient_id):
    """Main async function to query EHR and compute DAS28-CRP."""
    print(f"=" * 70)
    print(f"DAS28-CRP Calculator for Patient: {patient_id}")
    print(f"=" * 70)
    print()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission record for patient global health and joint counts
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT chief_complaints, present_illness, physical_examination,
                           intact_physical_examination
                    FROM admission_record
                    WHERE patient_id = '{patient_id}'
                    ORDER BY admission_time DESC NULLS LAST
                    LIMIT 1
                """
            }
        )

        admission_rows = parse_sql_result(admission_result)
        admission_text = ""
        if admission_rows and isinstance(admission_rows, list) and len(admission_rows) > 0 and isinstance(admission_rows[0], dict):
            row = admission_rows[0]
            admission_text = " ".join([
                row.get("chief_complaints", "") or "",
                row.get("present_illness", "") or "",
                row.get("physical_examination", "") or "",
                row.get("intact_physical_examination", "") or ""
            ])

        # Query examination report for TJC28, SJC28
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT exam_findings, intact_exam_report
                    FROM examination_report
                    WHERE patient_id = '{patient_id}'
                    AND (exam_findings ILIKE '%tender%' OR exam_findings ILIKE '%swollen%'
                         OR exam_findings ILIKE '%joint%' OR exam_item_name ILIKE '%Musculoskeletal%')
                    ORDER BY report_time DESC NULLS LAST
                    LIMIT 1
                """
            }
        )

        exam_rows = parse_sql_result(exam_result)
        exam_findings = ""
        intact_report = ""
        if exam_rows and isinstance(exam_rows, list) and len(exam_rows) > 0 and isinstance(exam_rows[0], dict):
            exam_row = exam_rows[0]
            exam_findings = exam_row.get("exam_findings", "") or ""
            intact_report = exam_row.get("intact_exam_report", "") or ""

        # Combine all clinical text for extraction
        combined_text = f"{admission_text} {exam_findings} {intact_report}"

        # Extract joint counts from combined text
        tjc28 = extract_tjc28(combined_text)
        sjc28 = extract_sjc28(combined_text)

        # Extract patient global health from combined text (returns 0-100 mm)
        gh_mm = extract_patient_global_health(combined_text)

        if tjc28 is None:
            print(f"ERROR: Could not extract TJC28 from clinical records for patient {patient_id}")
            return None, None
        if sjc28 is None:
            print(f"ERROR: Could not extract SJC28 from clinical records for patient {patient_id}")
            return None, None
        if gh_mm is None:
            print(f"ERROR: Could not extract patient global health from clinical records for patient {patient_id}")
            return None, None

        # Query laboratory result for CRP
        crp_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT test_result, unit
                    FROM laboratory_result
                    WHERE patient_id = '{patient_id}'
                    AND (test_item_name ILIKE '%C-reactive protein%'
                         OR test_item_name ILIKE '%CRP%'
                         OR test_item_name ILIKE '%c-reactive%')
                    ORDER BY report_time DESC NULLS LAST
                    LIMIT 1
                """
            }
        )

        crp_rows = parse_sql_result(crp_result)
        if not crp_rows or not isinstance(crp_rows, list) or len(crp_rows) == 0 or not isinstance(crp_rows[0], dict):
            print(f"ERROR: No CRP result found for patient {patient_id}")
            return None, None

        crp = float(crp_rows[0]["test_result"])

        # Compute DAS28-CRP
        das28_crp = calculate_das28_crp(tjc28, sjc28, crp, gh_mm)
        category = classify_das28_crp(das28_crp)

        # Output results
        gh_cm = gh_mm / 10  # Convert to 0-10 cm for display
        print(f"--- Input Parameters ---")
        print(f"Tender Joint Count (28): {tjc28}")
        print(f"Swollen Joint Count (28): {sjc28}")
        print(f"CRP: {crp} mg/L")
        print(f"Patient Global Health: {gh_cm}/10 cm ({gh_mm} mm)")
        print()

        # Show calculation breakdown
        print(f"--- Calculation Breakdown ---")
        print(f"0.56 x sqrt({tjc28}) = 0.56 x {math.sqrt(tjc28):.4f} = {0.56 * math.sqrt(tjc28):.4f}")
        print(f"0.28 x sqrt({sjc28}) = 0.28 x {math.sqrt(sjc28):.4f} = {0.28 * math.sqrt(sjc28):.4f}")
        print(f"0.36 x ln({crp}+1) = 0.36 x {math.log(crp + 1):.4f} = {0.36 * math.log(crp + 1):.4f}")
        print(f"0.014 x {gh_mm} = {0.014 * gh_mm:.4f}")
        print(f"Intercept = 0.96")
        print(f"---")
        print(f"DAS28-CRP = {das28_crp:.4f}")
        print()

        print(f"--- Interpretation ---")
        print(f"DAS28-CRP Score: {das28_crp:.2f}")
        print(f"Disease Activity Category: {category}")
        print()
        print(f"Reference Ranges (DAS28-CRP specific):")
        print(f"  < 2.3            = Remission")
        print(f"  2.3 to < 2.7     = Low disease activity")
        print(f"  2.7 to <= 4.1    = Moderate disease activity")
        print(f"  > 4.1            = High disease activity")
        print()
        print(f"=" * 70)

        return das28_crp, category

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate DAS28-CRP for RA")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
