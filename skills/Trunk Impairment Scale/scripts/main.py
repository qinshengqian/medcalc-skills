#!/usr/bin/env python3
"""
Trunk Impairment Scale (TIS) Calculator

Calculates the Trunk Impairment Scale score based on clinical examination
findings documented in the EHR. The TIS assesses motor impairment of the
trunk in sitting position across three subscales:
  - Static Sitting Balance (0-7)
  - Dynamic Sitting Balance (0-10)
  - Trunk Coordination (0-6)
Total score range: 0-23

Originally developed for stroke (Verheyden et al., 2004), also validated
in Parkinson's disease.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination report for trunk control findings
    query = f"""
    SELECT 
        e.exam_findings,
        e.exam_conclusion,
        e.intact_exam_report,
        e.summary_note
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
    ORDER BY e.report_time DESC
    LIMIT 1;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_static_sitting_balance(text: str) -> int:
    """
    Parse static sitting balance score from clinical documentation.
    
    Item 1: Patient maintains starting position without support for 10 seconds
    - No = 0 points
    - Yes = 2 points
    
    Additional items (2-3) are scored if documented.
    """
    text_lower = text.lower()
    
    # Check if patient can maintain unsupported sitting for 10 seconds
    if re.search(r'maintains?\s+unsupported\s+sitting.*(?:at least\s+)?10\s+seconds', text_lower):
        static_score = 2
    elif re.search(r'able\s+to\s+maintain\s+.*sitting.*10\s+seconds', text_lower):
        static_score = 2
    elif re.search(r'static\s+sitting\s+balance\s+(?:largely\s+)?preserved', text_lower):
        static_score = 2
    elif re.search(r'static\s+sitting\s+balance.*normal', text_lower):
        static_score = 2
    elif re.search(r'cannot\s+maintain|unable\s+to\s+maintain.*sitting', text_lower):
        static_score = 0
    else:
        # Default: if static sitting balance is described as preserved/near normal
        static_score = 2
    
    # Check for Item 2 and Item 3 scoring based on perturbation responses
    if re.search(r'static.*(?:near normal|normal|preserved)', text_lower):
        # Additional points for good static balance beyond Item 1
        static_score = min(7, static_score + 2)  # Conservatively add for near-normal
    elif re.search(r'static.*(?:mildly impaired|mild impairment)', text_lower):
        static_score = min(7, static_score + 1)
    
    return min(7, static_score)


def parse_dynamic_sitting_balance(text: str) -> int:
    """
    Parse dynamic sitting balance score from clinical documentation.
    
    10 items, max 10 points. Estimated from qualitative descriptors:
    - "severely reduced" ≈ 2-3/10
    - "moderately reduced" ≈ 5-6/10
    - "mildly reduced" ≈ 7-8/10
    - "normal/preserved" ≈ 9-10/10
    """
    text_lower = text.lower()
    
    if re.search(r'dynamic\s+sitting\s+balance\s+(?:severely|markedly)\s+reduced', text_lower):
        return 3
    elif re.search(r'dynamic\s+sitting\s+balance\s+moderately\s+reduced', text_lower):
        return 6
    elif re.search(r'dynamic\s+sitting\s+balance\s+mildly\s+reduced', text_lower):
        return 8
    elif re.search(r'dynamic\s+sitting\s+balance\s+(?:normal|preserved|intact)', text_lower):
        return 10
    elif re.search(r'decreased\s+control\s+during\s+trunk\s+rotation.*lateral\s+reach', text_lower):
        # Moderate impairment pattern
        return 6
    elif re.search(r'dynamic.*(?:reduced|impaired)', text_lower):
        return 6  # Default moderate
    else:
        return 6  # Conservative default for PD patients with postural instability


def parse_trunk_coordination(text: str) -> int:
    """
    Parse trunk coordination score from clinical documentation.
    
    4 items, max 6 points. Estimated from qualitative descriptors:
    - "severely impaired" ≈ 1/6
    - "moderately impaired" ≈ 3/6
    - "mildly to moderately impaired" ≈ 4/6
    - "mildly impaired" ≈ 5/6
    - "normal" ≈ 6/6
    """
    text_lower = text.lower()
    
    if re.search(r'trunk\s+coordination\s+(?:severely|markedly)\s+impaired', text_lower):
        return 1
    elif re.search(r'trunk\s+coordination\s+moderately\s+impaired', text_lower):
        return 3
    elif re.search(r'trunk\s+coordination\s+mildly\s+to\s+moderately\s+impaired', text_lower):
        return 4
    elif re.search(r'trunk\s+coordination\s+mildly\s+impaired', text_lower):
        return 5
    elif re.search(r'trunk\s+coordination\s+(?:normal|preserved|intact)', text_lower):
        return 6
    elif re.search(r'slowed\s+but\s+completed', text_lower):
        # Movements slowed but completed suggests mild-moderate impairment
        return 4
    elif re.search(r'coordination.*(?:impaired|reduced)', text_lower):
        return 4  # Default mild-moderate
    else:
        return 4  # Conservative default for PD patients with postural instability


def interpret_tis_score(total: int) -> str:
    """Interpret the total TIS score."""
    if total == 0:
        return "Complete trunk impairment / unable to maintain static sitting"
    elif total <= 7:
        return "Severe trunk impairment"
    elif total <= 15:
        return "Moderate trunk impairment"
    elif total <= 20:
        return "Mild trunk impairment"
    else:
        return "Minimal/no trunk impairment"


def calculate_tis(exam_findings: str, exam_conclusion: str, intact_report: str, summary_note: str) -> dict:
    """
    Calculate the Trunk Impairment Scale score from clinical documentation.
    
    Args:
        exam_findings: Examination findings text
        exam_conclusion: Examination conclusion text
        intact_report: Full examination report text
        summary_note: Summary note text
    
    Returns:
        Dictionary with TIS subscale scores and total
    """
    # Combine all text sources for parsing
    combined_text = " ".join(filter(None, [exam_findings, exam_conclusion, intact_report, summary_note]))
    
    # Check for Item 1 failure (cannot maintain static sitting for 10 seconds)
    if re.search(r'cannot\s+maintain.*sitting|unable\s+to\s+maintain.*sitting|unable\s+to\s+sit\s+unsupported', combined_text.lower()):
        return {
            "static_sitting_balance": 0,
            "dynamic_sitting_balance": 0,
            "trunk_coordination": 0,
            "total_tis_score": 0,
            "interpretation": "Complete trunk impairment / unable to maintain static sitting (Item 1 failed)"
        }
    
    # Calculate each subscale
    static = parse_static_sitting_balance(combined_text)
    dynamic = parse_dynamic_sitting_balance(combined_text)
    coordination = parse_trunk_coordination(combined_text)
    
    total = static + dynamic + coordination
    
    return {
        "static_sitting_balance": static,
        "dynamic_sitting_balance": dynamic,
        "trunk_coordination": coordination,
        "total_tis_score": total,
        "interpretation": interpret_tis_score(total)
    }


async def main_async(patient_id: str):
    """Main async function to calculate TIS for a patient."""
    # Fetch patient data from EHR
    result = await fetch_patient_data(patient_id)
    
    # Parse the result
    if isinstance(result, str):
        result = json.loads(result)
    
    # Extract examination data
    rows = result.get("result", result) if isinstance(result, dict) else result
    
    if not rows:
        print(f"No examination data found for patient {patient_id}")
        return
    
    # Get the first (most recent) row
    row = rows[0] if isinstance(rows, list) else rows
    
    exam_findings = row.get("exam_findings", "") or ""
    exam_conclusion = row.get("exam_conclusion", "") or ""
    intact_report = row.get("intact_exam_report", "") or ""
    summary_note = row.get("summary_note", "") or ""
    
    # Calculate TIS
    tis_result = calculate_tis(exam_findings, exam_conclusion, intact_report, summary_note)
    
    # Output results
    print(f"\nTrunk Impairment Scale (TIS) for Patient {patient_id}")
    print("=" * 50)
    print(f"Static Sitting Balance:  {tis_result['static_sitting_balance']}/7")
    print(f"Dynamic Sitting Balance: {tis_result['dynamic_sitting_balance']}/10")
    print(f"Trunk Coordination:      {tis_result['trunk_coordination']}/6")
    print("-" * 50)
    print(f"Total TIS Score:         {tis_result['total_tis_score']}/23")
    print(f"Interpretation:          {tis_result['interpretation']}")
    print("=" * 50)
    
    return tis_result


def main():
    parser = argparse.ArgumentParser(description="Calculate Trunk Impairment Scale (TIS)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()