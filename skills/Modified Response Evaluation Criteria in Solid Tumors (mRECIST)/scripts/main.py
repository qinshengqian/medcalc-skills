#!/usr/bin/env python3
"""
Modified Response Evaluation Criteria in Solid Tumors (mRECIST) Calculator for HCC

Evaluates tumor response based on changes in viable (arterially enhancing)
tumor tissue on contrast-enhanced imaging.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def normalize_to_mm(value: float, unit: str) -> float:
    """Convert a measurement to mm. If unit is 'cm', multiply by 10."""
    if unit.lower() == 'cm':
        return value * 10
    return value


def extract_from_to_references(text: str) -> set:
    """
    Identify values that appear in 'from X to Y' patterns.
    These are baseline references in a follow-up report, not current measurements.
    Returns the set of 'from' values (converted to mm) that should be excluded.
    """
    from_values = set()
    # Pattern: 'from X mm/cm to Y mm/cm'
    pattern = r'from\s+(\d+(?:\.\d+)?)\s*(mm|cm)\s+to\s+(\d+(?:\.\d+)?)\s*(mm|cm)'
    for m in re.finditer(pattern, text, re.IGNORECASE):
        from_val = float(m.group(1))
        from_unit = m.group(2)
        from_val_mm = normalize_to_mm(from_val, from_unit)
        from_values.add(from_val_mm)
    return from_values


def extract_viable_diameters(text: str) -> list:
    """
    Extract viable (arterially enhancing) tumor diameter measurements (in mm)
    from imaging report text.

    Handles both mm and cm measurements (converts cm to mm).
    Excludes values that are part of 'from X to Y' patterns (baseline references).

    Returns measurements in mm.
    """
    # First, identify "from X to Y" pattern values to exclude the "from" value
    from_to_values = extract_from_to_references(text)

    diameters = []
    seen = set()

    # Helper to add value if valid and not already seen or a from-to reference
    def try_add(val_mm):
        if 1 <= val_mm <= 300 and val_mm not in seen and val_mm not in from_to_values:
            diameters.append(val_mm)
            seen.add(val_mm)

    # Pattern 1: 'measuring/measures X cm'
    pattern_measuring_cm = r'(?:measuring|measures?)\s+(\d+(?:\.\d+)?)\s*cm'
    for m in re.finditer(pattern_measuring_cm, text, re.IGNORECASE):
        val_mm = float(m.group(1)) * 10
        try_add(val_mm)

    # Pattern 2: 'measuring/measures X mm'
    pattern_measuring_mm = r'(?:measuring|measures?)\s+(\d+(?:\.\d+)?)\s*mm'
    for m in re.finditer(pattern_measuring_mm, text, re.IGNORECASE):
        val = float(m.group(1))
        try_add(val)

    # Pattern 3: 'X cm lesion/tumor/nodule/mass'
    pattern_lesion_cm = r'(\d+(?:\.\d+)?)\s*cm\s+(?:lesion|tumor|nodule|mass)'
    for m in re.finditer(pattern_lesion_cm, text, re.IGNORECASE):
        val_mm = float(m.group(1)) * 10
        try_add(val_mm)

    # Pattern 4: 'X mm lesion/tumor/nodule/mass'
    pattern_lesion_mm = r'(\d+(?:\.\d+)?)\s*mm\s+(?:lesion|tumor|nodule|mass)'
    for m in re.finditer(pattern_lesion_mm, text, re.IGNORECASE):
        val = float(m.group(1))
        try_add(val)

    # Pattern 5: 'lesion/tumor/nodule/mass of X mm/cm'
    pattern_lesion_mm2 = r'(?:lesion|tumor|nodule|mass)\s+(?:measuring\s+)?(?:of\s+)?(\d+(?:\.\d+)?)\s*mm'
    for m in re.finditer(pattern_lesion_mm2, text, re.IGNORECASE):
        val = float(m.group(1))
        try_add(val)

    pattern_lesion_cm2 = r'(?:lesion|tumor|nodule|mass)\s+(?:measuring\s+)?(?:of\s+)?(\d+(?:\.\d+)?)\s*cm'
    for m in re.finditer(pattern_lesion_cm2, text, re.IGNORECASE):
        val_mm = float(m.group(1)) * 10
        try_add(val_mm)

    # Pattern 6: Enhancing/viable tissue with measurement nearby in same sentence
    sentences = re.split(r'[.!?]', text)
    for sentence in sentences:
        if re.search(r'(?:enhancing|enhancement|viable|arterial)', sentence, re.IGNORECASE):
            # Find mm measurements in this sentence
            for m in re.finditer(r'(\d+(?:\.\d+)?)\s*mm', sentence, re.IGNORECASE):
                val = float(m.group(1))
                try_add(val)
            # Find cm measurements in this sentence
            for m in re.finditer(r'(\d+(?:\.\d+)?)\s*cm', sentence, re.IGNORECASE):
                val_mm = float(m.group(1)) * 10
                try_add(val_mm)

    return diameters


def extract_baseline_reference_from_followup(text: str) -> list:
    """
    Extract baseline diameter references from a follow-up report.
    Looks for patterns like 'from 35 mm to 12 mm' or 'reduction from 3.5 cm to 12 mm'.
    Returns the 'from' values (as baseline reference) in mm.
    """
    baseline_refs = []
    # Pattern: 'from X mm/cm to Y mm/cm'
    pattern = r'from\s+(\d+(?:\.\d+)?)\s*(mm|cm)\s+to\s+(\d+(?:\.\d+)?)\s*(mm|cm)'
    for m in re.finditer(pattern, text, re.IGNORECASE):
        from_val = float(m.group(1))
        from_unit = m.group(2)
        from_val_mm = normalize_to_mm(from_val, from_unit)
        baseline_refs.append(from_val_mm)
    return baseline_refs


def detect_new_lesions(text: str) -> bool:
    """Check if the report mentions new lesions."""
    new_lesion_patterns = [
        r'new\s+(?:lesion|nodule|mass|enhancement)',
        r'newly\s+(?:seen|identified|visible|noted|appeared)',
        r'(?:appearance|development)\s+of\s+new',
    ]
    no_new_lesion_patterns = [
        r'no\s+new\s+(?:lesion|nodule|mass|enhancement)',
        r'without\s+new\s+(?:lesion|nodule|mass)',
    ]

    # First check for explicit 'no new lesions'
    for pattern in no_new_lesion_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return False

    # Then check for new lesions
    for pattern in new_lesion_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True

    return False


def detect_complete_response(text: str) -> bool:
    """Check if the report indicates complete disappearance of arterial enhancement."""
    cr_patterns = [
        r'no\s+(?:residual|remaining|evidence\s+of)\s+(?:arterial\s+)?enhancement',
        r'complete\s+(?:resolution|response|necrosis)',
        r'disappearance\s+of\s+(?:all\s+)?(?:arterial\s+)?enhancement',
        r'no\s+(?:viable|enhancing)\s+(?:tumor|tissue|lesion)',
    ]
    return any(re.search(p, text, re.IGNORECASE) for p in cr_patterns)


def classify_target_response(percent_change: float, baseline_sum: float, followup_sum: float) -> str:
    """
    Classify target lesion response based on mRECIST criteria.

    - CR: Disappearance of all intratumoral arterial enhancement (follow-up sum = 0)
    - PR: >=30% decrease in sum of diameters of viable enhancement
    - SD: Neither PR nor PD criteria met
    - PD: >=20% increase in sum AND absolute increase >=5 mm
    """
    if followup_sum == 0:
        return "CR"

    if percent_change <= -30:
        return "PR"

    if percent_change >= 20 and (followup_sum - baseline_sum) >= 5:
        return "PD"

    return "SD"


def determine_overall_response(
    target_response: str,
    new_lesions: bool,
    non_target_cr: bool = True,
    non_target_pd: bool = False
) -> str:
    """
    Determine overall mRECIST response combining all components.

    Overall response is the worst response across categories.
    """
    # New lesions automatically mean PD
    if new_lesions:
        return "PD"

    # Non-target progression means PD
    if non_target_pd:
        return "PD"

    # If target is PD, overall is PD
    if target_response == "PD":
        return "PD"

    # If target is SD, overall cannot be better than SD
    if target_response == "SD":
        return "SD"

    # If target is PR, overall is PR (unless non-target not CR)
    if target_response == "PR":
        if not non_target_cr:
            return "PR"  # PR + non-CR/non-PD = PR
        return "PR"

    # If target is CR
    if target_response == "CR":
        if not non_target_cr:
            return "PR" if not non_target_pd else "PD"  # CR + non-CR = PR (inadequate)
        return "CR"

    return "SD"


def interpret_response(response: str) -> str:
    """Provide clinical interpretation of the mRECIST response."""
    interpretations = {
        "CR": "Complete Response - Disappearance of all intratumoral arterial enhancement. Excellent result; consistent with complete tumor necrosis. Transplant eligibility maintained.",
        "PR": "Partial Response - At least 30% decrease in sum of viable target lesion diameters. Significant tumor burden reduction; treatment effective. Continue current bridging strategy and maintain transplant listing.",
        "SD": "Stable Disease - Neither sufficient shrinkage for PR nor sufficient increase for PD. Tumor controlled but not regressing; consider additional treatment if on transplant waitlist.",
        "PD": "Progressive Disease - At least 20% increase in sum of viable diameters (with >=5mm absolute increase) or new lesions. Treatment inadequate; transplant listing may be jeopardized. Requires urgent change in treatment strategy."
    }
    return interpretations.get(response, "Unknown response category")


async def query_exam_reports(patient_id: str, manager: MCPManager) -> list:
    """Query examination reports for liver imaging (CT/MRI) for this patient."""
    sql = """
    SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion,
           exam_time, enhance_scan_flag
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%MRI%'
           OR exam_item_name ILIKE '%liver%' OR exam_item_name ILIKE '%abdomen%'
           OR exam_item_name ILIKE '%腹部%' OR exam_item_name ILIKE '%肝%')
    ORDER BY exam_time ASC
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    rows = []
    try:
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result

        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    rows = json.loads(inner)
                elif isinstance(inner, list):
                    rows = inner
                else:
                    rows = []
            else:
                rows = parsed
        else:
            rows = []
    except (json.JSONDecodeError, KeyError, IndexError, TypeError):
        rows = []

    return rows


async def calculate_mrecist(patient_id: str) -> dict:
    """Main calculation function for mRECIST."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query examination reports
        reports = await query_exam_reports(patient_id, manager)

        if not reports:
            return {
                "error": f"No imaging reports found for patient {patient_id}",
                "patient_id": patient_id
            }

        # Classify reports as baseline or follow-up
        baseline_reports = []
        followup_reports = []

        for report in reports:
            findings = report.get("exam_findings", "") or ""
            conclusion = report.get("exam_conclusion", "") or ""
            item_name = report.get("exam_item_name", "") or ""
            combined_text = f"{findings} {conclusion} {item_name}"

            # Classify as follow-up if it mentions post-treatment terms
            if re.search(r'follow.?up|post|treated|after|bridging|tace|emboliz|response to therapy|interval', combined_text, re.IGNORECASE):
                followup_reports.append(report)
            else:
                baseline_reports.append(report)

        # If no baseline found, use earliest report by exam_time or by position
        if not baseline_reports and not followup_reports:
            baseline_reports = [reports[0]]
        elif not baseline_reports and len(followup_reports) > 1:
            # All classified as follow-up; take the earliest as baseline
            # Sort by exam_time if available, otherwise by position
            followup_reports.sort(key=lambda r: r.get("exam_time", "") or "")
            baseline_reports = [followup_reports.pop(0)]
        elif not followup_reports and len(baseline_reports) > 1:
            # All classified as baseline; take the latest as follow-up
            baseline_reports.sort(key=lambda r: r.get("exam_time", "") or "")
            followup_reports = [baseline_reports.pop()]

        # If we still don't have both, try sorting by exam_time
        if not baseline_reports or not followup_reports:
            if len(reports) >= 2:
                reports_sorted = sorted(reports, key=lambda r: r.get("exam_time", "") or "")
                baseline_reports = [reports_sorted[0]]
                followup_reports = [reports_sorted[-1]]

        if not baseline_reports or not followup_reports:
            # Single report: try to extract both baseline and follow-up from text
            if len(reports) == 1:
                report = reports[0]
                findings = report.get("exam_findings", "") or ""
                conclusion = report.get("exam_conclusion", "") or ""
                combined_text = f"{findings} {conclusion}"

                baseline_from_single = extract_baseline_reference_from_followup(combined_text)
                followup_from_single = extract_viable_diameters(combined_text)

                if baseline_from_single and followup_from_single:
                    baseline_diameters = baseline_from_single
                    followup_diameters = followup_from_single
                    followup_text = combined_text

                    baseline_sum = sum(baseline_diameters)
                    followup_sum = sum(followup_diameters)

                    if baseline_sum > 0:
                        percent_change = ((followup_sum - baseline_sum) / baseline_sum) * 100
                    else:
                        percent_change = 0.0

                    new_lesions = detect_new_lesions(followup_text)
                    target_cr = (followup_sum == 0) or detect_complete_response(followup_text)
                    if target_cr and followup_sum > 0:
                        target_cr = False

                    if target_cr:
                        target_response = "CR"
                    else:
                        target_response = classify_target_response(percent_change, baseline_sum, followup_sum)

                    overall_response = determine_overall_response(
                        target_response=target_response,
                        new_lesions=new_lesions,
                        non_target_cr=True,
                        non_target_pd=False
                    )

                    result = {
                        "patient_id": patient_id,
                        "baseline_scan": {
                            "report_id": report.get("report_id"),
                            "exam_time": str(report.get("exam_time", "")),
                            "note": "Baseline measurement extracted from follow-up report text",
                            "viable_diameters_mm": baseline_diameters,
                            "sum_of_diameters_mm": baseline_sum
                        },
                        "followup_scan": {
                            "report_id": report.get("report_id"),
                            "exam_time": str(report.get("exam_time", "")),
                            "note": "Current measurement from this report",
                            "viable_diameters_mm": followup_diameters,
                            "sum_of_diameters_mm": followup_sum
                        },
                        "percent_change": round(percent_change, 1),
                        "new_lesions": new_lesions,
                        "target_lesion_response": target_response,
                        "overall_response": overall_response,
                        "interpretation": interpret_response(overall_response)
                    }

                    return result

            return {
                "error": "Could not identify both baseline and follow-up imaging reports",
                "patient_id": patient_id,
                "total_reports_found": len(reports)
            }

        # Extract measurements from baseline
        baseline_diameters = []
        baseline_text = ""
        for report in baseline_reports:
            findings = report.get("exam_findings", "") or ""
            conclusion = report.get("exam_conclusion", "") or ""
            text = f"{findings} {conclusion}"
            baseline_text += text + " "
            baseline_diameters.extend(extract_viable_diameters(text))

        # Extract measurements from follow-up
        followup_diameters = []
        followup_text = ""
        for report in followup_reports:
            findings = report.get("exam_findings", "") or ""
            conclusion = report.get("exam_conclusion", "") or ""
            text = f"{findings} {conclusion}"
            followup_text += text + " "
            followup_diameters.extend(extract_viable_diameters(text))

        # Fallback: if no diameters from baseline, try general size patterns (including cm)
        if not baseline_diameters:
            for report in baseline_reports:
                findings = report.get("exam_findings", "") or ""
                conclusion = report.get("exam_conclusion", "") or ""
                text = f"{findings} {conclusion}"
                # Find cm measurements
                for m in re.finditer(r'(\d+(?:\.\d+)?)\s*cm', text, re.IGNORECASE):
                    val_mm = float(m.group(1)) * 10
                    if 5 <= val_mm <= 300:
                        baseline_diameters.append(val_mm)
                # Find mm measurements
                for m in re.finditer(r'(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE):
                    val = float(m.group(1))
                    if 5 <= val <= 300:
                        baseline_diameters.append(val)

        # Fallback: if no diameters from follow-up
        if not followup_diameters:
            if detect_complete_response(followup_text):
                followup_diameters = [0.0]
            else:
                for report in followup_reports:
                    findings = report.get("exam_findings", "") or ""
                    conclusion = report.get("exam_conclusion", "") or ""
                    text = f"{findings} {conclusion}"
                    # Find cm measurements
                    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*cm', text, re.IGNORECASE):
                        val_mm = float(m.group(1)) * 10
                        if 5 <= val_mm <= 300:
                            followup_diameters.append(val_mm)
                    # Find mm measurements
                    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE):
                        val = float(m.group(1))
                        if 5 <= val <= 300:
                            followup_diameters.append(val)

        # Also check if follow-up report contains baseline reference in 'from X to Y' pattern
        # This can supplement the baseline if baseline extraction failed
        if not baseline_diameters:
            baseline_from_followup = extract_baseline_reference_from_followup(followup_text)
            if baseline_from_followup:
                baseline_diameters = baseline_from_followup

        # Calculate sums
        baseline_sum = sum(baseline_diameters)
        followup_sum = sum(followup_diameters)

        # Calculate percentage change
        if baseline_sum > 0:
            percent_change = ((followup_sum - baseline_sum) / baseline_sum) * 100
        else:
            percent_change = 0.0

        # Check for new lesions
        new_lesions = detect_new_lesions(followup_text)

        # Check for complete response of target lesions
        target_cr = (followup_sum == 0) or detect_complete_response(followup_text)
        if target_cr and followup_sum > 0:
            target_cr = False  # Override if there are still measurable diameters

        # Classify target lesion response
        if target_cr:
            target_response = "CR"
        else:
            target_response = classify_target_response(percent_change, baseline_sum, followup_sum)

        # Determine overall response
        overall_response = determine_overall_response(
            target_response=target_response,
            new_lesions=new_lesions,
            non_target_cr=True,
            non_target_pd=False
        )

        result = {
            "patient_id": patient_id,
            "baseline_scan": {
                "report_id": baseline_reports[0].get("report_id"),
                "exam_time": str(baseline_reports[0].get("exam_time", "")),
                "viable_diameters_mm": baseline_diameters,
                "sum_of_diameters_mm": baseline_sum
            },
            "followup_scan": {
                "report_id": followup_reports[0].get("report_id"),
                "exam_time": str(followup_reports[0].get("exam_time", "")),
                "viable_diameters_mm": followup_diameters,
                "sum_of_diameters_mm": followup_sum
            },
            "percent_change": round(percent_change, 1),
            "new_lesions": new_lesions,
            "target_lesion_response": target_response,
            "overall_response": overall_response,
            "interpretation": interpret_response(overall_response)
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="mRECIST Calculator for Hepatocellular Carcinoma"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for calculation"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_mrecist(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()