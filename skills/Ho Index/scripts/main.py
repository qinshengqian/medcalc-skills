#!/usr/bin/env python3
"""
Ho Index Calculator
Predicts outcome of medical therapy (IV steroids) in acute severe ulcerative colitis.

Uses day 3 stool frequency, colonic dilatation status, and albumin level
to stratify patients into low, intermediate, or high risk of medical therapy failure.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch required data from EHR database for Ho Index calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs for stool frequency (day 3)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT defecate_frequency, measure_time, days_in_hospital
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND defecate_frequency IS NOT NULL
              AND is_valid = TRUE
            ORDER BY measure_time DESC
            """
        }
    )

    # Query examination reports for colonic dilatation
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_findings, exam_conclusion, summary_note, 
                   intact_exam_report, exam_type
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
              AND (exam_type ILIKE '%radi%'
                   OR exam_item_name ILIKE '%abdom%'
                   OR exam_item_name ILIKE '%x-ray%'
                   OR exam_item_name ILIKE '%radiograph%')
            ORDER BY report_time DESC
            """
        }
    )

    # Query laboratory results for albumin
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
              AND test_item_name ILIKE '%albumin%'
            ORDER BY report_time DESC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    # Helper to extract rows from MCP response
    def extract_rows(raw_result):
        """Extract SQL result rows from MCP manager response."""
        data = raw_result
        # If string, parse as JSON
        if isinstance(data, str):
            data = json.loads(data)
        # Handle nested result key
        if isinstance(data, dict) and "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                inner = json.loads(inner)
            data = inner
        # Data may be a list of {sql_id, result: [...]} dicts
        if isinstance(data, list):
            # Check if it's a list of query result wrappers
            if len(data) > 0 and isinstance(data[0], dict) and "result" in data[0]:
                rows = data[0]["result"]
                if isinstance(rows, str):
                    rows = json.loads(rows)
                return rows if isinstance(rows, list) else []
            # Already a list of row dicts
            return data
        return []

    vitals_data = extract_rows(vitals_result)
    exam_data = extract_rows(exam_result)
    lab_data = extract_rows(lab_result)

    return {
        "vitals": vitals_data,
        "exams": exam_data,
        "labs": lab_data
    }


def parse_stool_frequency(vitals_data: list) -> tuple:
    """Parse stool frequency from vital signs data, preferring day 3 values."""
    if not vitals_data:
        return None, "No stool frequency data found"

    # Try to find day 3 data first
    for row in vitals_data:
        days_in = row.get("days_in_hospital", 0)
        if days_in is not None and days_in >= 2:  # Day 3 = days_in_hospital = 2
            freq_str = row.get("defecate_frequency", "")
            match = re.search(r'(\d+(?:\.\d+)?)', str(freq_str))
            if match:
                return float(match.group(1)), f"Day 3 stool frequency: {freq_str}"

    # Fall back to most recent value
    for row in vitals_data:
        freq_str = row.get("defecate_frequency", "")
        match = re.search(r'(\d+(?:\.\d+)?)', str(freq_str))
        if match:
            return float(match.group(1)), f"Most recent stool frequency: {freq_str}"

    return None, "Could not parse stool frequency"


def assess_colonic_dilatation(exam_data: list) -> tuple:
    """Assess presence of colonic dilatation from imaging reports."""
    if not exam_data:
        return False, "No abdominal imaging found — assuming no dilatation (default)"

    dilatation_keywords = ["dilat", "dilatation", "dilated", "megacolon", "toxic megacolon", ">6 cm"]
    no_dilatation_keywords = ["no dilat", "no colonic dilat", "non-dilated", "no evidence of dilat",
                              "no megacolon", "no features of toxic"]

    for row in exam_data:
        text_fields = [
            str(row.get("exam_findings", "") or ""),
            str(row.get("exam_conclusion", "") or ""),
            str(row.get("summary_note", "") or ""),
            str(row.get("intact_exam_report", "") or "")
        ]
        combined_text = " ".join(text_fields).lower()

        # Check for explicit negation of dilatation
        has_no_dilatation = any(kw in combined_text for kw in no_dilatation_keywords)
        # Check for presence of dilatation
        has_dilatation = any(kw in combined_text for kw in dilatation_keywords)

        if has_no_dilatation and not has_dilatation:
            return False, f"No colonic dilatation per {row.get('exam_item_name', 'imaging')}"
        elif has_dilatation and not has_no_dilatation:
            return True, f"Colonic dilatation present per {row.get('exam_item_name', 'imaging')}"

    return False, "No mention of dilatation — assuming absent (default)"


def parse_albumin(lab_data: list) -> tuple:
    """Parse albumin value from laboratory results."""
    if not lab_data:
        return None, "No albumin data found"

    for row in lab_data:
        test_result = row.get("test_result", "")
        try:
            albumin_val = float(test_result)
            unit = row.get("unit", "")
            return albumin_val, f"Albumin: {albumin_val} {unit}"
        except (ValueError, TypeError):
            continue

    return None, "Could not parse albumin value"


def calculate_ho_index(stool_frequency: float, colonic_dilatation: bool, albumin: float) -> dict:
    """Calculate the Ho Index score and risk category."""
    score = 0
    details = []

    # Stool frequency scoring
    if stool_frequency <= 4:
        freq_points = 0
    elif stool_frequency <= 6:
        freq_points = 1
    elif stool_frequency <= 9:
        freq_points = 2
    else:
        freq_points = 4
    score += freq_points
    details.append(f"Stool frequency: {stool_frequency}/day → +{freq_points} points")

    # Colonic dilatation scoring
    dil_points = 4 if colonic_dilatation else 0
    score += dil_points
    status = "Present" if colonic_dilatation else "Absent"
    details.append(f"Colonic dilatation: {status} → +{dil_points} points")

    # Hypoalbuminemia scoring
    hypoalbuminemia = albumin is not None and albumin <= 3.0
    alb_points = 1 if hypoalbuminemia else 0
    score += alb_points
    if albumin is not None:
        alb_status = f"{albumin} g/dL (≤3.0 = Yes)" if hypoalbuminemia else f"{albumin} g/dL (>3.0 = No)"
    else:
        alb_status = "Not available"
    details.append(f"Hypoalbuminemia: {alb_status} → +{alb_points} points")

    # Risk category
    if score >= 4:
        risk_category = "High risk of medical therapy failure"
    elif score >= 2:
        risk_category = "Intermediate risk of medical therapy failure"
    else:
        risk_category = "Low risk of medical therapy failure"

    return {
        "score": score,
        "risk_category": risk_category,
        "details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="Ho Index Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    print(f"=" * 60)
    print(f"Ho Index Calculator")
    print(f"Patient ID: {args.patient_id}")
    print(f"=" * 60)

    # Fetch data from EHR
    data = await fetch_patient_data(args.patient_id)

    # Parse stool frequency
    vitals_rows = data.get("vitals", [])
    stool_freq, freq_note = parse_stool_frequency(vitals_rows)
    print(f"\n[Stool Frequency]")
    print(f"  {freq_note}")

    # Parse colonic dilatation
    exam_rows = data.get("exams", [])
    colonic_dil, dil_note = assess_colonic_dilatation(exam_rows)
    print(f"\n[Colonic Dilatation]")
    print(f"  {dil_note}")

    # Parse albumin
    lab_rows = data.get("labs", [])
    albumin, alb_note = parse_albumin(lab_rows)
    print(f"\n[Albumin]")
    print(f"  {alb_note}")

    # Handle missing data
    if stool_freq is None:
        print("\nERROR: Cannot calculate Ho Index — stool frequency data unavailable.")
        sys.exit(1)
    if albumin is None:
        print("\nERROR: Cannot calculate Ho Index — albumin data unavailable.")
        sys.exit(1)

    # Calculate Ho Index
    result = calculate_ho_index(stool_freq, colonic_dil, albumin)

    print(f"\n{'=' * 60}")
    print(f"HO INDEX RESULT")
    print(f"{'=' * 60}")
    for detail in result["details"]:
        print(f"  {detail}")
    print(f"\n  Total Score: {result['score']}")
    print(f"  Risk Category: {result['risk_category']}")

    # Clinical guidance
    if result["score"] >= 4:
        print(f"\n  Clinical Guidance: Consider early escalation to rescue therapy")
        print(f"  (infliximab, cyclosporine) or surgical consultation.")
    elif result["score"] >= 2:
        print(f"\n  Clinical Guidance: Intermediate risk — continue IV steroids with")
        print(f"  close monitoring. Discuss potential need for rescue therapy.")
    else:
        print(f"\n  Clinical Guidance: Low risk — continue IV steroids with standard monitoring.")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    asyncio.run(main())