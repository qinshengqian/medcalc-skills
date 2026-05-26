#!/usr/bin/env python3
"""
Modified Fisher Grading Scale for Subarachnoid Hemorrhage (SAH)

Calculates the Modified Fisher Grade based on CT findings for a given patient.
Queries the EHR database for CT Head examination reports, parses SAH thickness
and IVH presence, and applies the Modified Fisher grading rules.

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


async def fetch_patient_exam_data(patient_id: str) -> list:
    """Fetch CT examination report data from the EHR database for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT
        e.report_id,
        e.exam_item_name,
        e.exam_method,
        e.exam_findings,
        e.exam_conclusion,
        e.intact_exam_report,
        e.summary_note
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
      AND (e.exam_type ILIKE '%Radiology%' OR e.exam_type ILIKE '%CT%' OR e.exam_item_name ILIKE '%CT%' OR e.exam_method ILIKE '%CT%' OR e.exam_item_name ILIKE '%head%' OR e.exam_item_name ILIKE '%brain%')
    ORDER BY e.report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the MCP result format: [{"sql_id": N, "result": [{...}, ...]}]
    rows = []
    if result:
        try:
            data = json.loads(result) if isinstance(result, str) else result
            if isinstance(data, list):
                for entry in data:
                    if isinstance(entry, dict) and "result" in entry:
                        for row in entry["result"]:
                            rows.append(row)
                    else:
                        rows.append(entry)
            elif isinstance(data, dict) and "result" in data:
                rows = data["result"]
        except (json.JSONDecodeError, TypeError):
            pass

    return rows


def parse_sah_thickness(text: str) -> str:
    """
    Parse SAH thickness from CT report text.
    Returns: 'thick', 'thin', or 'none'

    Thick SAH is >= 1mm depth; thin SAH is < 1mm depth.
    We look for keywords indicating thickness in the report.
    """
    if not text:
        return 'none'

    text_lower = text.lower()

    # Check for explicit "no SAH" or absence
    no_sah_patterns = [
        r'no\s+(subarachnoid\s+)?hemorrhage',
        r'no\s+sah',
        r'no\s+(subarachnoid\s+)?blood',
        r'without\s+(subarachnoid\s+)?hemorrhage',
    ]
    for pattern in no_sah_patterns:
        if re.search(pattern, text_lower):
            return 'none'

    # Check for thick SAH keywords
    thick_patterns = [
        r'thick\s+(subarachnoid\s+)?(blood|hemorrhage|sah)',
        r'(subarachnoid\s+)?(blood|hemorrhage|sah).*thick',
        r'diffuse\s+thick',
        r'thick.*sah',
        r'sah.*thick',
        r'(>=|≥)\s*1\s*mm',
        r'\d+\s*mm[^.<]*sah',  # e.g., "2mm SAH"
    ]
    for pattern in thick_patterns:
        if re.search(pattern, text_lower):
            return 'thick'

    # Check for thin SAH keywords
    thin_patterns = [
        r'thin\s+(subarachnoid\s+)?(blood|hemorrhage|sah)',
        r'(subarachnoid\s+)?(blood|hemorrhage|sah).*thin',
        r'focal\s+thin',
        r'thin.*sah',
        r'sah.*thin',
        r'<\s*1\s*mm',
    ]
    for pattern in thin_patterns:
        if re.search(pattern, text_lower):
            return 'thin'

    # If SAH is mentioned but thickness not specified, check for descriptive clues
    sah_present_patterns = [
        r'subarachnoid\s+(blood|hemorrhage|sah)',
        r'sah',
    ]
    for pattern in sah_present_patterns:
        if re.search(pattern, text_lower):
            # Default to 'thick' if diffuse or large distribution is mentioned
            if re.search(r'diffuse|extensive|large|filling|thick|dense', text_lower):
                return 'thick'
            # Default to 'thin' if focal or minimal is mentioned
            if re.search(r'focal|minimal|small|trace|thin', text_lower):
                return 'thin'
            # If SAH present but no thickness descriptor, cannot determine
            return 'thin'  # Conservative default

    return 'none'


def parse_ivh_present(text: str) -> bool:
    """
    Parse whether intraventricular hemorrhage (IVH) is present from CT report text.
    Returns: True if IVH is present, False otherwise.
    """
    if not text:
        return False

    text_lower = text.lower()

    # Check for IVH presence
    ivh_present_patterns = [
        r'intraventricular\s+hemorrhage',
        r'intraventricular\s+blood',
        r'ivh\s+(is\s+)?present',
        r'blood\s+in\s+the\s+ventric',
        r'blood\s+within\s+the\s+ventric',
        r'hemorrhage\s+in\s+the\s+ventric',
        r'hemorrhage\s+within\s+the\s+ventric',
        r'intraventricular\s+extension',
        r'ventricular\s+hemorrhage',
        r'\bivh\b',
    ]
    for pattern in ivh_present_patterns:
        if re.search(pattern, text_lower):
            # Make sure it's not negated
            # Check for negation words within a few words before the match
            match = re.search(pattern, text_lower)
            if match:
                start = max(0, match.start() - 30)
                preceding_text = text_lower[start:match.start()]
                negation_words = re.search(
                    r'\b(no|without|absent|negative\s+for|not)\b',
                    preceding_text
                )
                if negation_words:
                    continue  # This pattern is negated, try next
            return True

    return False


def calculate_modified_fisher_grade(sah_thickness: str, ivh_present: bool) -> int:
    """
    Calculate the Modified Fisher Grade.

    Grade 0: No SAH, no IVH
    Grade 1: Thin SAH, no IVH
    Grade 2: Thin SAH, IVH present
    Grade 3: Thick SAH, no IVH
    Grade 4: Thick SAH, IVH present
    """
    if sah_thickness == 'none':
        return 0
    elif sah_thickness == 'thin':
        return 2 if ivh_present else 1
    elif sah_thickness == 'thick':
        return 4 if ivh_present else 3
    else:
        return 0


def get_vasospasm_risk(grade: int) -> str:
    """Return vasospasm risk description for a given Modified Fisher Grade."""
    risk_map = {
        0: "Negligible",
        1: "Low (~6%)",
        2: "Moderate (~15%)",
        3: "Moderate-to-High (~26%)",
        4: "High (~40%)",
    }
    return risk_map.get(grade, "Unknown")


async def main(patient_id: str):
    """Main function to compute Modified Fisher Grade for a patient."""

    # Step 1: Fetch CT examination data from EHR
    exam_data = await fetch_patient_exam_data(patient_id)

    # Step 2: Parse findings from reports
    # Combine all relevant text fields for parsing
    combined_text = ""
    if exam_data:
        for row in exam_data:
            if isinstance(row, dict):
                for field in ['exam_findings', 'exam_conclusion', 'intact_exam_report', 'summary_note']:
                    val = row.get(field, '')
                    if val:
                        combined_text += " " + str(val)

    # Step 3: Determine SAH thickness and IVH presence
    sah_thickness = parse_sah_thickness(combined_text)
    ivh_present = parse_ivh_present(combined_text)

    # Step 4: Calculate Modified Fisher Grade
    grade = calculate_modified_fisher_grade(sah_thickness, ivh_present)
    risk = get_vasospasm_risk(grade)

    # Step 5: Output results
    result = {
        "patient_id": patient_id,
        "sah_thickness": sah_thickness,
        "ivh_present": ivh_present,
        "modified_fisher_grade": grade,
        "vasospasm_risk": risk,
        "interpretation": {
            0: "No SAH on CT",
            1: "Thin SAH without IVH",
            2: "Thin SAH with IVH",
            3: "Thick SAH without IVH",
            4: "Thick SAH with IVH",
        }.get(grade, "Unknown")
    }

    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Modified Fisher Grading Scale for SAH"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for whom to calculate the Modified Fisher Grade"
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
