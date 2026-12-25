#!/usr/bin/env python3
"""
Swede Score Calculator

Colposcopically predicts high-grade lesions (HGL) in histology by scoring
five colposcopic features: acetowhitening, margins/surface, vessels,
lesion size, and iodine staining.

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
    """Fetch colposcopy examination data from EHR for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query colposcopy examination report
    sql = f"""
    SELECT exam_findings, exam_conclusion, exam_item_name, exam_type
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND exam_type ILIKE '%colposcop%'
      AND is_valid = TRUE
    ORDER BY exam_time DESC
    LIMIT 1;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()
    return result


def parse_exam_findings(exam_findings: str) -> dict:
    """Parse colposcopy exam findings text into structured components."""
    findings = {
        "acetowhitening": "",
        "margins_surface": "",
        "vessels": "",
        "lesion_size": "",
        "iodine_staining": ""
    }

    text = exam_findings.lower() if exam_findings else ""

    # Parse acetowhitening
    if "opaque" in text or "dense" in text and "acetowhite" in text:
        findings["acetowhitening"] = "distinct_opaque_white"
    elif "milky" in text or "shady" in text:
        findings["acetowhitening"] = "shady_milky"
    elif "transparent" in text or "none" in text:
        findings["acetowhitening"] = "none_transparent"
    elif "acetowhite" in text:
        findings["acetowhitening"] = "distinct_opaque_white"

    # Parse margins/surface
    if ("sharp" in text and "even" in text) or "cuffing" in text:
        findings["margins_surface"] = "sharp_even"
    elif "sharp" in text and ("irregular" in text or "jagged" in text or "geographical" in text):
        findings["margins_surface"] = "sharp_irregular"
    elif "diffuse" in text:
        findings["margins_surface"] = "diffuse"
    elif "sharp" in text and "margin" in text:
        findings["margins_surface"] = "sharp_even"

    # Parse vessels
    if "coarse" in text or "atypical" in text:
        findings["vessels"] = "coarse_atypical"
    elif "absent" in text and ("vessel" in text or "vascular" in text):
        findings["vessels"] = "absent"
    elif "fine" in text and "regular" in text:
        findings["vessels"] = "fine_regular"
    elif "atypical" in text or "coarse" in text:
        findings["vessels"] = "coarse_atypical"

    # Parse lesion size
    if ">15" in text or "> 15" in text or "3-4 quadrants" in text or "multiple quadrants" in text:
        findings["lesion_size"] = "greater_15mm"
    elif "5-15" in text or "5 mm" in text or "2 quadrants" in text:
        findings["lesion_size"] = "5_to_15mm"
    elif "<5" in text or "< 5" in text:
        findings["lesion_size"] = "less_5mm"
    elif "15 mm" in text or "multiple" in text:
        findings["lesion_size"] = "greater_15mm"

    # Parse iodine staining
    if "distinct yellow" in text or "distinct" in text and "yellow" in text and "non-stain" in text:
        findings["iodine_staining"] = "distinct_yellow"
    elif "faintly" in text or "patchy" in text:
        findings["iodine_staining"] = "faintly_patchy_yellow"
    elif "brown" in text and "yellow" not in text:
        findings["iodine_staining"] = "brown"
    elif "non-stain" in text or "iodine negative" in text:
        findings["iodine_staining"] = "distinct_yellow"

    return findings


def calculate_swede_score(findings: dict) -> dict:
    """
    Calculate the Swede Score based on parsed colposcopic findings.

    Each of five features is scored 0, 1, or 2.
    Total score ranges from 0 to 10.
    """
    scores = {}
    total = 0

    # Acetowhitening
    acetowhitening_scores = {
        "none_transparent": 0,
        "shady_milky": 1,
        "distinct_opaque_white": 2
    }
    scores["acetowhitening"] = acetowhitening_scores.get(
        findings.get("acetowhitening", ""), 0
    )

    # Margins/Surface
    margins_scores = {
        "diffuse": 0,
        "sharp_irregular": 1,
        "sharp_even": 2
    }
    scores["margins_surface"] = margins_scores.get(
        findings.get("margins_surface", ""), 0
    )

    # Vessels
    vessels_scores = {
        "fine_regular": 0,
        "absent": 1,
        "coarse_atypical": 2
    }
    scores["vessels"] = vessels_scores.get(
        findings.get("vessels", ""), 0
    )

    # Lesion Size
    size_scores = {
        "less_5mm": 0,
        "5_to_15mm": 1,
        "greater_15mm": 2
    }
    scores["lesion_size"] = size_scores.get(
        findings.get("lesion_size", ""), 0
    )

    # Iodine Staining
    iodine_scores = {
        "brown": 0,
        "faintly_patchy_yellow": 1,
        "distinct_yellow": 2
    }
    scores["iodine_staining"] = iodine_scores.get(
        findings.get("iodine_staining", ""), 0
    )

    total = sum(scores.values())

    return {"component_scores": scores, "total_score": total}


def interpret_score(score: int) -> str:
    """Provide clinical interpretation of the Swede Score."""
    if score >= 8:
        return (
            "Score >= 8: Very high likelihood of high-grade lesion or invasive cancer. "
            "Immediate excisional treatment during the diagnostic examination may be "
            "considered. Factor in previous smear results."
        )
    elif score >= 5:
        return (
            "Score 5-7: Intermediate-to-high suspicion for high-grade disease. "
            "Biopsy is recommended."
        )
    elif score >= 4:
        return (
            "Score 4: Borderline; biopsy recommended though cutoff support is tenuous. "
            "Some experts recommend biopsies regardless of score."
        )
    else:
        return (
            "Score < 4: Low suspicion for high-grade disease. "
            "Consider biopsy based on clinical suspicion and examination."
        )


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Swede Score from colposcopy findings"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    raw_result = await fetch_patient_data(patient_id)

    # Parse the SQL result
    try:
        if isinstance(raw_result, str):
            result_data = json.loads(raw_result)
        else:
            result_data = raw_result

        # The SQL result format is: [{"sql_id": N, "result": [{...rows...}]}]
        # Navigate the nested structure to get the actual rows
        rows = []
        if isinstance(result_data, list) and len(result_data) > 0:
            first_item = result_data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
            else:
                rows = result_data
        elif isinstance(result_data, dict) and "result" in result_data:
            rows = result_data["result"]

        if isinstance(rows, str):
            rows = json.loads(rows)

        if not rows:
            print(f"No colposcopy examination found for patient {patient_id}")
            sys.exit(1)

        # Get exam findings from the first row
        row = rows[0]
        if isinstance(row, dict):
            exam_findings = row.get("exam_findings", "")
        else:
            exam_findings = row[0] if row else ""

    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
        print(f"Error parsing patient data: {e}")
        print(f"Raw result: {raw_result}")
        sys.exit(1)

    # Parse colposcopic findings
    parsed_findings = parse_exam_findings(exam_findings)

    # Calculate Swede Score
    result = calculate_swede_score(parsed_findings)

    # Generate interpretation
    interpretation = interpret_score(result["total_score"])

    # Output results
    print("=" * 60)
    print("SWEDE SCORE - Colposcopic Assessment")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Colposcopic Findings (parsed):")
    for feature, value in parsed_findings.items():
        score = result["component_scores"][feature]
        print(f"  {feature:20s}: {value:30s} (Score: {score})")
    print()
    print(f"Total Swede Score: {result['total_score']} / 10")
    print()
    print(f"Interpretation: {interpretation}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())