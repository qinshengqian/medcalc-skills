#!/usr/bin/env python3
"""
Timed Up and Go (TUG) Calculator

Retrieves TUG assessment data from the EHR database and classifies fall risk.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_tug_data(patient_id: str) -> dict:
    """Query the EHR database for TUG-related examination data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Search for TUG-related findings in examination_report
    query = """
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = %s
      AND (exam_findings ILIKE '%%timed%%'
           OR exam_findings ILIKE '%%rise%%walk%%turn%%'
           OR exam_findings ILIKE '%%TUG%%'
           OR exam_findings ILIKE '%%up and go%%'
           OR exam_item_name ILIKE '%%mobility%%'
           OR exam_item_name ILIKE '%%balance%%'
           OR exam_type ILIKE '%%rehabilitation%%')
    ORDER BY exam_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query.replace("%s", f"'{patient_id}'")}
    )

    await manager.cleanup()
    return result


def extract_tug_time(exam_findings: str) -> float | None:
    """Extract TUG time in seconds from examination findings text."""
    # Pattern for "Timed 3-meter rise/walk/turn/return/sit task: X seconds"
    # or "TUG: X seconds" or similar variations
    patterns = [
        r'[Tt]imed[^.]*?([\d.]+)\s*seconds?',
        r'TUG[^.]*?([\d.]+)\s*s(?:ec)?',
        r'[Uu]p.?[aA]nd.?[Gg]o[^.]*?([\d.]+)\s*seconds?',
        r'([\d.]+)\s*seconds?[^.]*?(?:rise|walk|turn|return|sit)',
    ]

    for pattern in patterns:
        match = re.search(pattern, exam_findings)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


def extract_assistive_device(exam_findings: str) -> str:
    """Check whether an assistive device was used during TUG."""
    findings_lower = exam_findings.lower()
    if 'no assistive device' in findings_lower or 'without assistive' in findings_lower:
        return 'None'
    if 'walker' in findings_lower:
        return 'Walker'
    if 'cane' in findings_lower:
        return 'Cane'
    if 'assistive device' in findings_lower or 'with device' in findings_lower:
        return 'Assistive device (type unspecified)'
    return 'Not specified'


def classify_fall_risk(tug_time: float, is_community_dwelling: bool = True) -> dict:
    """Classify fall risk based on TUG time using established cutoffs."""
    if tug_time < 10:
        return {
            "category": "Normal",
            "fall_risk": "Low",
            "clinical_implication": "Independent in basic transfer and gait activities; low fall risk."
        }
    elif tug_time < 14:
        return {
            "category": "Borderline",
            "fall_risk": "Intermediate",
            "clinical_implication": "Slight slowing; may indicate early decline; monitor closely."
        }
    elif tug_time <= 20:
        return {
            "category": "Increased Fall Risk",
            "fall_risk": "Increased",
            "clinical_implication": "Meaningful mobility impairment; increased risk of falls; intervention recommended."
        }
    else:
        return {
            "category": "High Fall Risk",
            "fall_risk": "High",
            "clinical_implication": "Severe mobility impairment; high fall risk; requires comprehensive intervention and possibly assistive device."
        }


async def main():
    parser = argparse.ArgumentParser(description="Timed Up and Go (TUG) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    patient_id = args.patient_id
    print(f"=== Timed Up and Go (TUG) Assessment ===")
    print(f"Patient ID: {patient_id}")
    print()

    # Retrieve TUG data from EHR
    result = await get_tug_data(patient_id)

    # Parse the SQL result
    tug_time = None
    assistive_device = "Not specified"
    exam_findings_full = ""

    rows = []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            parsed = None
    else:
        parsed = result

    if isinstance(parsed, list):
        # Result may be wrapped in [{'sql_id': 0, 'result': [rows]}]
        if len(parsed) > 0 and isinstance(parsed[0], dict):
            if 'result' in parsed[0]:
                rows = parsed[0]['result']
            else:
                rows = parsed
        else:
            rows = parsed
    elif isinstance(parsed, dict):
        if 'result' in parsed:
            rows = parsed['result']
        else:
            rows = [parsed]

    for row in rows:
        if isinstance(row, dict):
            findings = row.get("exam_findings", "") or ""
            exam_findings_full = findings
            extracted_time = extract_tug_time(findings)
            if extracted_time is not None:
                tug_time = extracted_time
                assistive_device = extract_assistive_device(findings)
                break

    if tug_time is None:
        print("WARNING: No TUG time found in examination reports for this patient.")
        print("The TUG test may not have been performed, or findings may use different terminology.")
        sys.exit(1)

    # Classify fall risk
    risk_info = classify_fall_risk(tug_time)

    # Output results
    print(f"TUG Time: {tug_time:.1f} seconds")
    print(f"Assistive Device: {assistive_device}")
    print(f"Risk Category: {risk_info['category']}")
    print(f"Fall Risk Level: {risk_info['fall_risk']}")
    print(f"Clinical Implication: {risk_info['clinical_implication']}")
    print()
    print("--- Interpretation Reference ---")
    print("< 10 seconds:  Normal mobility (Low fall risk)")
    print("10-14 seconds: Borderline (Intermediate fall risk)")
    print("14-20 seconds: Increased Fall Risk (Intervention recommended)")
    print("> 20 seconds:  High Fall Risk (Comprehensive intervention needed)")
    print()
    print("Reference: Shumway-Cook et al. (2000) - TUG >= 14 sec predicts falls in community-dwelling older adults (sensitivity 87%, specificity 87%).")


if __name__ == "__main__":
    asyncio.run(main())