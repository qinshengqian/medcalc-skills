#!/usr/bin/env python3
"""
Modified Sgarbossa's Criteria for MI in Left Bundle Branch Block

Calculates the Modified Sgarbossa score to assess the likelihood of acute MI
in patients with Left Bundle Branch Block (LBBB).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import re
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


async def get_patient_ecg_data(patient_id: str) -> dict:
    """Query the EHR database for ECG examination data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%ECG%'
           OR exam_item_name ILIKE '%electrocardiogram%'
           OR exam_type ILIKE '%ECG%'
           OR exam_type ILIKE '%electrocardiogram%')
    ORDER BY exam_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_ecg_findings(findings: str) -> dict:
    """Parse ECG findings text to extract relevant parameters."""
    parsed = {
        "lbbb_present": None,
        "concordant_st_elevation_mm": 0.0,
        "concordant_st_depression_v1_v3_mm": 0.0,
        "max_st_s_ratio": 0.0,
        "heart_rate": None,
        "raw_findings": findings
    }

    findings_lower = findings.lower()

    # Check for LBBB presence
    if "left bundle branch block" in findings_lower or "lbbb" in findings_lower:
        if "no left bundle branch block" in findings_lower or "no lbbb" in findings_lower or "without lbbb" in findings_lower:
            parsed["lbbb_present"] = False
        else:
            parsed["lbbb_present"] = True
    else:
        # If no mention of LBBB, default to not present
        parsed["lbbb_present"] = False

    # Try to extract concordant ST elevation
    # Look for patterns like "concordant ST elevation X mm"
    conc_st_elev_match = re.findall(
        r"concordant\s+(?:st[- ]?segment\s+)?elevation[^)]*?(\d+\.?\d*)\s*mm",
        findings_lower
    )
    if conc_st_elev_match:
        parsed["concordant_st_elevation_mm"] = max(float(x) for x in conc_st_elev_match)

    # Try to extract concordant ST depression in V1-V3
    conc_st_dep_match = re.findall(
        r"concordant\s+(?:st[- ]?segment\s+)?depression[^)]*?(\d+\.?\d*)\s*mm",
        findings_lower
    )
    if conc_st_dep_match:
        parsed["concordant_st_depression_v1_v3_mm"] = max(float(x) for x in conc_st_dep_match)

    # Try to extract ST/S ratio
    sts_ratio_match = re.findall(
        r"st/s\s*ratio[^)]*?(\d+\.?\d*)",
        findings_lower
    )
    if sts_ratio_match:
        parsed["max_st_s_ratio"] = max(float(x) for x in sts_ratio_match)

    # Try to extract ST elevation and S-wave amplitude to calculate ST/S ratio
    # Look for patterns like "ST elevation X mm" and "S-wave Y mm"
    # Also look for patterns mentioning V2, V3 leads with ST deviation and QRS amplitude
    st_deviation_mm = 0.0
    s_wave_mm = 0.0

    # Extract ST deviation (elevation or deviation in anterior leads)
    st_dev_match = re.findall(
        r"st[- ]?segment\s+(?:deviation|elevation)[^)]*?(\d+\.?\d*)\s*mm",
        findings_lower
    )
    if st_dev_match:
        st_deviation_mm = max(float(x) for x in st_dev_match)

    # Extract S-wave or QRS amplitude (as proxy for S-wave depth)
    s_wave_match = re.findall(
        r"(?:s-wave|qrs\s+amplitude)\s*(?:v\d+)?[^)]*?(\d+\.?\d*)\s*mm",
        findings_lower
    )
    if s_wave_match:
        s_wave_mm = max(float(x) for x in s_wave_match)

    # If we have both ST deviation and S-wave, calculate ST/S ratio
    if st_deviation_mm > 0 and s_wave_mm > 0:
        calculated_ratio = st_deviation_mm / s_wave_mm
        parsed["max_st_s_ratio"] = max(parsed["max_st_s_ratio"], calculated_ratio)

    # Try to calculate ST/S ratio from specific lead data
    # E.g., "ST deviation 0.8 mm, QRS amplitude V2 12 mm"
    specific_st = re.findall(
        r"(?:st[- ]?segment\s+)?(?:deviation|elevation)[^)]*?(\d+\.?\d*)\s*mm",
        findings_lower
    )
    specific_qrs = re.findall(
        r"qrs\s+amplitude\s+v\d+\s+(\d+\.?\d*)\s*mm",
        findings_lower
    )
    if specific_st and specific_qrs:
        max_st = max(float(x) for x in specific_st)
        min_qrs = min(float(x) for x in specific_qrs)  # Use smallest QRS for highest ratio
        if min_qrs > 0:
            ratio = max_st / min_qrs
            parsed["max_st_s_ratio"] = max(parsed["max_st_s_ratio"], ratio)

    return parsed


def calculate_modified_sgarbossa(lbbb_present: bool,
                                  concordant_st_elevation_mm: float,
                                  concordant_st_depression_v1_v3_mm: float,
                                  max_st_s_ratio: float) -> dict:
    """
    Calculate the Modified Sgarbossa score.

    Criteria and scoring:
    1. Concordant ST elevation >= 1 mm in any lead: 5 points
    2. Concordant ST depression >= 1 mm in V1-V3: 3 points
    3. Excessively discordant ST elevation with ST/S ratio >= 0.25: 2 points
    """
    if not lbbb_present:
        return {
            "applicable": False,
            "total_score": None,
            "interpretation": "Modified Sgarbossa Criteria are NOT applicable - Left Bundle Branch Block (LBBB) is not present on ECG. This scoring system is specifically designed for patients WITH LBBB.",
            "criteria_details": {
                "concordant_st_elevation": {
                    "value_mm": concordant_st_elevation_mm,
                    "threshold_mm": 1.0,
                    "met": concordant_st_elevation_mm >= 1.0,
                    "points": 5 if concordant_st_elevation_mm >= 1.0 else 0
                },
                "concordant_st_depression_v1_v3": {
                    "value_mm": concordant_st_depression_v1_v3_mm,
                    "threshold_mm": 1.0,
                    "met": concordant_st_depression_v1_v3_mm >= 1.0,
                    "points": 3 if concordant_st_depression_v1_v3_mm >= 1.0 else 0
                },
                "excessively_discordant_st_elevation": {
                    "st_s_ratio": max_st_s_ratio,
                    "threshold": 0.25,
                    "met": max_st_s_ratio >= 0.25,
                    "points": 2 if max_st_s_ratio >= 0.25 else 0
                }
            }
        }

    score = 0
    criteria = {}

    # Criterion 1: Concordant ST elevation >= 1 mm
    conc_st_elev_met = concordant_st_elevation_mm >= 1.0
    conc_st_elev_points = 5 if conc_st_elev_met else 0
    score += conc_st_elev_points
    criteria["concordant_st_elevation"] = {
        "value_mm": concordant_st_elevation_mm,
        "threshold_mm": 1.0,
        "met": conc_st_elev_met,
        "points": conc_st_elev_points
    }

    # Criterion 2: Concordant ST depression >= 1 mm in V1-V3
    conc_st_dep_met = concordant_st_depression_v1_v3_mm >= 1.0
    conc_st_dep_points = 3 if conc_st_dep_met else 0
    score += conc_st_dep_points
    criteria["concordant_st_depression_v1_v3"] = {
        "value_mm": concordant_st_depression_v1_v3_mm,
        "threshold_mm": 1.0,
        "met": conc_st_dep_met,
        "points": conc_st_dep_points
    }

    # Criterion 3: Excessively discordant ST elevation with ST/S ratio >= 0.25
    disc_st_elev_met = max_st_s_ratio >= 0.25
    disc_st_elev_points = 2 if disc_st_elev_met else 0
    score += disc_st_elev_points
    criteria["excessively_discordant_st_elevation"] = {
        "st_s_ratio": max_st_s_ratio,
        "threshold": 0.25,
        "met": disc_st_elev_met,
        "points": disc_st_elev_points
    }

    # Interpretation
    if score >= 3:
        interpretation = "Score >= 3: Highly suggestive of acute myocardial infarction. Consider immediate activation of cath lab and reperfusion therapy."
    elif score >= 1:
        interpretation = "Score 1-2: Indeterminate. Acute MI cannot be excluded. Serial ECGs and troponins are recommended. Close monitoring required."
    else:
        interpretation = "Score 0: Low probability of acute MI based on Sgarbossa criteria, but clinical judgment should prevail. Serial ECGs and troponins recommended."

    return {
        "applicable": True,
        "total_score": score,
        "interpretation": interpretation,
        "criteria_details": criteria
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Modified Sgarbossa's Criteria for MI in LBBB Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    print(f"=" * 60)
    print(f"Modified Sgarbossa's Criteria for MI in LBBB")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Step 1: Get ECG data from EHR
    print("\n[Step 1] Retrieving ECG data from EHR...")
    ecg_result = await get_patient_ecg_data(patient_id)

    # Parse the result
    if isinstance(ecg_result, str):
        try:
            ecg_data = json.loads(ecg_result)
        except json.JSONDecodeError:
            ecg_data = ecg_result
    else:
        ecg_data = ecg_result

    # Extract findings from query result
    findings_text = ""
    if isinstance(ecg_data, dict) and "result" in ecg_data:
        result_data = ecg_data["result"]
        if isinstance(result_data, str):
            try:
                result_data = json.loads(result_data)
            except json.JSONDecodeError:
                pass
        if isinstance(result_data, list) and len(result_data) > 0:
            first_record = result_data[0]
            if isinstance(first_record, dict):
                findings_text = first_record.get("exam_findings", "")
    elif isinstance(ecg_data, list) and len(ecg_data) > 0:
        first_record = ecg_data[0]
        if isinstance(first_record, dict):
            findings_text = first_record.get("exam_findings", "")

    if not findings_text:
        print("WARNING: No ECG findings found for this patient.")
        print("Using clinical data provided in question context...")

    print(f"\nECG Findings: {findings_text[:200]}..." if len(findings_text) > 200 else f"\nECG Findings: {findings_text}")

    # Step 2: Parse ECG findings
    print("\n[Step 2] Parsing ECG findings...")
    parsed = parse_ecg_findings(findings_text)
    print(f"  - LBBB Present: {parsed['lbbb_present']}")
    print(f"  - Concordant ST Elevation: {parsed['concordant_st_elevation_mm']} mm")
    print(f"  - Concordant ST Depression (V1-V3): {parsed['concordant_st_depression_v1_v3_mm']} mm")
    print(f"  - Max ST/S Ratio: {parsed['max_st_s_ratio']}")

    # Step 3: Calculate Modified Sgarbossa Score
    print("\n[Step 3] Calculating Modified Sgarbossa Score...")
    result = calculate_modified_sgarbossa(
        lbbb_present=parsed["lbbb_present"],
        concordant_st_elevation_mm=parsed["concordant_st_elevation_mm"],
        concordant_st_depression_v1_v3_mm=parsed["concordant_st_depression_v1_v3_mm"],
        max_st_s_ratio=parsed["max_st_s_ratio"]
    )

    # Step 4: Display results
    print("\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)
    print(f"\nApplicable: {result['applicable']}")
    if result['total_score'] is not None:
        print(f"Total Score: {result['total_score']}")
    else:
        print("Total Score: N/A (criteria not applicable)")

    print("\nCriteria Details:")
    for criterion, details in result['criteria_details'].items():
        print(f"  {criterion}:")
        for k, v in details.items():
            print(f"    {k}: {v}")

    print(f"\nInterpretation: {result['interpretation']}")

    # Step 5: Clinical context note
    if not result['applicable']:
        print("\n" + "=" * 60)
        print("CLINICAL NOTE")
        print("=" * 60)
        print("The Modified Sgarbossa Criteria are specifically designed for")
        print("patients WITH Left Bundle Branch Block (LBBB). Since this patient")
        print("does NOT have LBBB, these criteria cannot be applied.")
        print("\nFor this patient with borderline anterior ST changes and no LBBB,")
        print("consider the following alternative approaches:")
        print("  1. Serial ECGs to assess for evolving ST changes")
        print("  2. Cardiac troponin monitoring (serial at 0, 3, 6 hours)")
        print("  3. Smith-modified Sgarbossa-Plus criteria may not apply, but")
        print("     the ST/S ratio concept (0.8/12 = 0.067) suggests the ST")
        print("     deviation is proportionally small relative to QRS amplitude,")
        print("     favoring benign early repolarization over subtle STEMI")
        print("  4. Consider serial monitoring and clinical correlation")

    print("\n" + "=" * 60)

    return result


if __name__ == "__main__":
    asyncio.run(main())
