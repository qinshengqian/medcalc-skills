#!/usr/bin/env python3
"""
RADS (Radiologist's Score) for Smoke Inhalation Injury

Stratifies severity of inhalation injury on chest CT by scoring the worst
finding in each of 8 lung quadrants (4 per lung) on a representative slice.

Scoring per quadrant:
  Normal                        = 0
  Increased interstitial markings = 1
  Ground glass opacification (GGO) = 2
  Consolidation                  = 3

RADS <= 8: Lower risk of adverse outcomes
RADS >  8: Higher risk of pneumonia, ALI/ARDS, death
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def fetch_ct_report(patient_id: str) -> dict:
    """Query the EHR for the patient's chest CT examination report."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sql = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, summary_note
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND exam_type ILIKE '%CT%'
      AND (exam_item_name ILIKE '%chest%' OR exam_site ILIKE '%chest%')
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql},
    )

    await manager.cleanup()
    return result


def parse_ct_findings(ct_text: str) -> dict:
    """
    Parse chest CT report text to identify findings per lung quadrant.

    Returns a dict with keys for each quadrant and the finding severity.
    """
    text = ct_text.lower() if ct_text else ""

    # Detect key findings across both lungs
    has_ggo = bool(re.search(r'ground.?glass', text))
    has_consolidation = bool(re.search(r'consolidat', text))
    has_interstitial = bool(re.search(r'interstitial', text))

    # Determine laterality of consolidation
    right_consolidation = bool(re.search(r'right.{0,30}consolidat|consolidat.{0,30}right', text))
    left_consolidation = bool(re.search(r'left.{0,30}consolidat|consolidat.{0,30}left', text))

    # Determine laterality of GGO
    bilateral_ggo = bool(re.search(r'bilateral.{0,40}ground.?glass|ground.?glass.{0,40}bilateral', text))
    right_ggo = bool(re.search(r'right.{0,40}ground.?glass|ground.?glass.{0,40}right', text))
    left_ggo = bool(re.search(r'left.{0,40}ground.?glass|ground.?glass.{0,40}left', text))

    # Determine laterality of interstitial markings
    bilateral_interstitial = bool(re.search(r'bilateral.{0,40}interstitial|interstitial.{0,40}bilateral', text))

    # Default quadrant assignments based on parsed findings
    # Start with normal (0) for all quadrants
    left_quadrants = [0, 0, 0, 0]
    right_quadrants = [0, 0, 0, 0]

    # Apply findings - assign the WORST finding per quadrant
    # Interstitial markings (1) < GGO (2) < Consolidation (3)

    # If bilateral GGO is present, assign GGO to all quadrants unless
    # a higher-grade finding is identified in a specific quadrant
    if bilateral_ggo or (has_ggo and not left_ggo and not right_ggo):
        left_quadrants = [2, 2, 2, 2]
        right_quadrants = [2, 2, 2, 2]
    else:
        if left_ggo or (has_ggo and not right_ggo):
            left_quadrants = [2, 2, 2, 2]
        elif left_consolidation:
            left_quadrants = [3, 3, 3, 3]
        if right_ggo or (has_ggo and not left_ggo):
            right_quadrants = [2, 2, 2, 2]
        elif right_consolidation:
            right_quadrants = [3, 3, 3, 3]

    # Upgrade quadrants with consolidation
    if has_consolidation:
        if right_consolidation:
            # Focal consolidation - upgrade one right quadrant to 3
            right_quadrants[0] = max(right_quadrants[0], 3)
        elif not left_consolidation and not right_consolidation:
            # Consolidation present but laterality unspecified
            right_quadrants[0] = max(right_quadrants[0], 3)
        if left_consolidation:
            left_quadrants[0] = max(left_quadrants[0], 3)

    # If interstitial markings present but no GGO, assign score of 1
    if has_interstitial and not has_ggo and not has_consolidation:
        if bilateral_interstitial:
            left_quadrants = [1, 1, 1, 1]
            right_quadrants = [1, 1, 1, 1]

    return {
        "left_quadrants": left_quadrants,
        "right_quadrants": right_quadrants,
    }


def calculate_rads(left_quadrants: list, right_quadrants: list) -> dict:
    """
    Calculate RADS from quadrant scores.

    Returns dict with total score, per-quadrant breakdown, and risk level.
    """
    score_labels = {0: "Normal", 1: "Increased interstitial markings",
                    2: "Ground glass opacification", 3: "Consolidation"}

    all_quadrants = left_quadrants + right_quadrants
    rads_total = sum(all_quadrants)

    quadrant_details = []
    for i, score in enumerate(left_quadrants):
        quadrant_details.append({
            "quadrant": f"Left lung Q{i+1}",
            "score": score,
            "finding": score_labels.get(score, "Unknown")
        })
    for i, score in enumerate(right_quadrants):
        quadrant_details.append({
            "quadrant": f"Right lung Q{i+1}",
            "score": score,
            "finding": score_labels.get(score, "Unknown")
        })

    if rads_total > 8:
        risk_level = "High risk (>8)"
        risk_interpretation = ("High RADS score indicates severe parenchymal injury "
                              "and high risk for pneumonia, ALI/ARDS, or death.")
    else:
        risk_level = "Lower risk (<=8)"
        risk_interpretation = ("RADS score <=8 associated with lower risk of "
                              "composite endpoint including pneumonia, ALI/ARDS, and death.")

    return {
        "rads_score": rads_total,
        "risk_level": risk_level,
        "risk_interpretation": risk_interpretation,
        "quadrant_details": quadrant_details,
        "left_lung_subtotal": sum(left_quadrants),
        "right_lung_subtotal": sum(right_quadrants),
    }


async def main(patient_id: str):
    """Main function to compute RADS for a given patient."""
    # Fetch CT report from EHR
    ct_result = await fetch_ct_report(patient_id)

    # Parse the SQL result
    try:
        # The MCP result comes back as a JSON string with sql_id/result structure
        rows = ct_result
        if isinstance(ct_result, str):
            rows = json.loads(ct_result)

        # If it's a list with sql_id/result structure, unwrap
        if isinstance(rows, list) and len(rows) > 0:
            first = rows[0]
            if isinstance(first, dict) and "result" in first and "sql_id" in first:
                rows = first["result"]

        # If rows is still a string, parse it
        if isinstance(rows, str):
            rows = json.loads(rows)

        if not rows:
            print(f"No chest CT report found for patient {patient_id}.")
            return

        row = rows[0] if isinstance(rows, list) else rows

        if isinstance(row, dict):
            exam_findings = row.get("exam_findings", "") or ""
            intact_report = row.get("intact_exam_report", "") or ""
            summary = row.get("summary_note", "") or ""
            conclusion = row.get("exam_conclusion", "") or ""
        else:
            exam_findings = ""
            intact_report = ""
            summary = ""
            conclusion = ""
    except Exception as e:
        print(f"Error parsing CT report data: {e}")
        return

    # Combine all text fields for parsing
    combined_text = " ".join([exam_findings, intact_report, summary, conclusion])

    print(f"\nPatient ID: {patient_id}")
    print(f"\nCT Findings Text: {exam_findings[:300]}...")

    # Parse CT findings to quadrant scores
    quadrant_scores = parse_ct_findings(combined_text)
    print(f"\nParsed Quadrant Scores:")
    print(f"  Left lung:  {quadrant_scores['left_quadrants']}")
    print(f"  Right lung: {quadrant_scores['right_quadrants']}")

    # Calculate RADS
    result = calculate_rads(
        quadrant_scores["left_quadrants"],
        quadrant_scores["right_quadrants"],
    )

    print(f"\n{'='*60}")
    print(f"RADS (Radiologist's Score) for Smoke Inhalation Injury")
    print(f"{'='*60}")
    print(f"\nQuadrant Breakdown:")
    for q in result["quadrant_details"]:
        print(f"  {q['quadrant']:20s}: {q['score']} - {q['finding']}")
    print(f"\nLeft lung subtotal:  {result['left_lung_subtotal']}")
    print(f"Right lung subtotal: {result['right_lung_subtotal']}")
    print(f"\n{'='*60}")
    print(f"RADS Score: {result['rads_score']}")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Interpretation: {result['risk_interpretation']}")
    print(f"{'='*60}")

    # Output structured JSON
    output = {
        "patient_id": patient_id,
        "calculator": "RADS (Radiologist's Score) for Smoke Inhalation Injury",
        "rads_score": result["rads_score"],
        "risk_level": result["risk_level"],
        "risk_interpretation": result["risk_interpretation"],
        "left_lung_subtotal": result["left_lung_subtotal"],
        "right_lung_subtotal": result["right_lung_subtotal"],
        "quadrant_details": result["quadrant_details"],
    }
    print(f"\nStructured Output:\n{json.dumps(output, indent=2)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate RADS (Radiologist's Score) for Smoke Inhalation Injury"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
