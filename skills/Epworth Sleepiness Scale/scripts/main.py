#!/usr/bin/env python3
"""
Epworth Sleepiness Scale (ESS) Calculator

Queries the EHR database for sleep evaluation data for a given patient,
extracts dozing tendency for each of the 8 ESS situations from the
examination report, and calculates the total ESS score.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# Define the 8 ESS situations and their search patterns
ESS_SITUATIONS = [
    {
        "name": "Sitting and reading",
        "keywords": ["reading"],
    },
    {
        "name": "Watching TV",
        "keywords": ["watching tv", "watching television"],
    },
    {
        "name": "Sitting inactive in a public place",
        "keywords": ["sitting inactive in public", "sitting inactive in a public"],
    },
    {
        "name": "Passenger in a car for an hour",
        "keywords": ["passenger in a car", "passenger in car"],
    },
    {
        "name": "Lying down to rest in the afternoon",
        "keywords": ["lying down to rest", "lying down in the afternoon"],
    },
    {
        "name": "Sitting and talking to someone",
        "keywords": ["sitting and talking", "talking to someone"],
    },
    {
        "name": "Sitting quietly after lunch without alcohol",
        "keywords": ["after lunch", "sitting quietly after lunch"],
    },
    {
        "name": "In a car stopped in traffic",
        "keywords": ["stopped in traffic", "car stopped"],
    },
]


def score_dozing_tendency(tendency_text):
    """Convert a textual dozing tendency description to an ESS score (0-3)."""
    tendency_text = tendency_text.lower().strip()
    if tendency_text in ("none", "no chance", "would never doze", "0"):
        return 0
    elif tendency_text in ("slight", "slight chance", "1"):
        return 1
    elif tendency_text in ("moderate", "moderate chance", "2"):
        return 2
    elif tendency_text in ("high", "high chance", "sure would", "3"):
        return 3
    # Try partial matching
    if "none" in tendency_text or "no chance" in tendency_text or "would never" in tendency_text:
        return 0
    elif "slight" in tendency_text:
        return 1
    elif "moderate" in tendency_text:
        return 2
    elif "high" in tendency_text or "sure" in tendency_text:
        return 3
    return None


def parse_ess_from_text(text):
    """
    Parse ESS situation scores from the examination report text.

    Looks for patterns like 'reading (slight)' or 'watching TV (moderate)'
    in the dozing tendency section of the report.
    """
    text_lower = text.lower()
    scores = {}

    for situation in ESS_SITUATIONS:
        name = situation["name"]
        found_score = None

        for keyword in situation["keywords"]:
            # Look for pattern: keyword followed by optional text then (tendency)
            # e.g., "reading (slight)", "watching tv (moderate)"
            pattern = re.escape(keyword) + r'[^()]*\(([^)]+)\)'
            match = re.search(pattern, text_lower)
            if match:
                tendency = match.group(1).strip()
                found_score = score_dozing_tendency(tendency)
                if found_score is not None:
                    break

            # Also try pattern: keyword followed by colon or dash then tendency word
            # e.g., "reading - slight", "watching TV: moderate"
            pattern2 = re.escape(keyword) + r'[:\-\u2013\u2014]\s*(none|slight|moderate|high)'
            match2 = re.search(pattern2, text_lower)
            if match2:
                tendency = match2.group(1).strip()
                found_score = score_dozing_tendency(tendency)
                if found_score is not None:
                    break

        if found_score is not None:
            scores[name] = found_score
        else:
            scores[name] = None

    return scores


def extract_rows_from_mcp_result(result):
    """
    Extract data rows from the MCP SQL result format.
    
    MCP result format: [{"sql_id": 0, "result": [{"col": "val", ...}]}]
    """
    if isinstance(result, str):
        try:
            result_data = json.loads(result)
        except json.JSONDecodeError:
            result_data = result
    else:
        result_data = result

    rows = []

    if isinstance(result_data, list):
        for item in result_data:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, str):
                    try:
                        rows.extend(json.loads(inner))
                    except json.JSONDecodeError:
                        pass
            elif isinstance(item, dict):
                rows.append(item)
    elif isinstance(result_data, dict) and "result" in result_data:
        inner = result_data["result"]
        if isinstance(inner, list):
            rows = inner
        elif isinstance(inner, str):
            try:
                rows = json.loads(inner)
            except json.JSONDecodeError:
                rows = []

    return rows


async def calculate_ess(patient_id: str) -> dict:
    """Calculate the Epworth Sleepiness Scale for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query examination report for sleep evaluation data
        sql = f"""
        SELECT exam_findings, exam_conclusion, intact_exam_report
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
        """
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )

        # Extract rows from the MCP result
        rows = extract_rows_from_mcp_result(result)

        # Combine all text fields for parsing
        combined_text = ""
        for row in rows:
            if isinstance(row, dict):
                combined_text += " " + (row.get("exam_findings") or "")
                combined_text += " " + (row.get("intact_exam_report") or "")
                combined_text += " " + (row.get("exam_conclusion") or "")

        if not combined_text.strip():
            return {
                "patient_id": patient_id,
                "error": "No examination report data found for this patient",
                "total_score": None,
                "individual_scores": {},
            }

        # Parse ESS scores from the text
        individual_scores = parse_ess_from_text(combined_text)

        # Calculate total score
        scored_values = [v for v in individual_scores.values() if v is not None]
        total_score = sum(scored_values) if scored_values else None

        # Interpret the score
        interpretation = ""
        if total_score is not None:
            if total_score <= 7:
                interpretation = "Normal daytime sleepiness"
            elif total_score <= 9:
                interpretation = "Borderline sleepiness"
            elif total_score <= 15:
                interpretation = "Mild-to-moderate excessive daytime sleepiness"
            else:
                interpretation = "Severe excessive daytime sleepiness"

        return {
            "patient_id": patient_id,
            "individual_scores": individual_scores,
            "total_score": total_score,
            "interpretation": interpretation,
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Epworth Sleepiness Scale for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate ESS for",
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_ess(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
