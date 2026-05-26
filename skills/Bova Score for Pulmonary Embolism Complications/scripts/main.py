#!/usr/bin/env python3
"""
Bova Score for Pulmonary Embolism Complications

Predicts 30-day risk of PE-related complications in hemodynamically stable
patients with confirmed acute pulmonary embolism.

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


def parse_sql_result(raw_result) -> list:
    """Parse the MCP SQL result format into a list of data rows.
    
    The MCP run_read_only_sql tool returns results in the format:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    This function extracts the actual data rows.
    """
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    
    # If it's a list with sql_id/result structure
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    
    # If it's a dict with result key
    if isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"]
    
    # Already a list of rows
    if isinstance(parsed, list):
        return parsed
    
    return []


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all relevant clinical data from the EHR database."""

    # Query vital signs (systolic BP, heart rate)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure, heart_rate, pulse, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 5;
            """
        }
    )
    vitals = parse_sql_result(vitals_result)

    # Query troponin lab results
    troponin_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high,
                   abnormal_flag, reference_range
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (test_item_name ILIKE '%troponin%'
                   OR test_item_name ILIKE '%cTn%'
                   OR test_item_name ILIKE '%TnI%'
                   OR test_item_name ILIKE '%TnT%'
                   OR test_item_name ILIKE '%hs-troponin%')
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5;
            """
        }
    )
    troponin_labs = parse_sql_result(troponin_result)

    # Query imaging reports for RV dysfunction evidence
    imaging_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (exam_type ILIKE '%CT%'
                   OR exam_item_name ILIKE '%CTPA%'
                   OR exam_item_name ILIKE '%pulmonary%'
                   OR exam_item_name ILIKE '%angiogra%'
                   OR exam_item_name ILIKE '%echocardiogra%')
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5;
            """
        }
    )
    imaging_reports = parse_sql_result(imaging_result)

    return {
        "vitals": vitals,
        "troponin_labs": troponin_labs,
        "imaging_reports": imaging_reports,
    }


def assess_rv_dysfunction(exam_findings: str, exam_conclusion: str, exam_type: str) -> bool:
    """
    Determine if there is evidence of RV dysfunction on imaging.

    CT criteria: RV/LV ratio > 1 on short-axis diameter
    TTE criteria: RV/LV ratio > 0.9, sPAP > 30, RV dilation, or free wall hypokinesis
    """
    combined_text = (exam_findings or "") + " " + (exam_conclusion or "")
    combined_lower = combined_text.lower()

    # Check for explicit statement of NO RV dysfunction / NO right heart strain
    no_rv_patterns = [
        r"no\s+(right\s+)?ventricular\s+dilation",
        r"no\s+(ct\s+)?evidence\s+of\s+right\s+heart\s+strain",
        r"no\s+rv\s+dilation",
        r"no\s+rv\s+dysfunction",
        r"no\s+septal\s+bowing",
        r"rv/lv\s*(ratio)?\s*(approximately|approx\.?|~)?\s*0\.[0-9]",  # ratio < 1
    ]
    for pattern in no_rv_patterns:
        if re.search(pattern, combined_lower):
            # Additional check: if we find a ratio < 1, confirm no RV dysfunction
            ratio_match = re.search(r"rv/lv[^0-9]*([0-9]+\.?[0-9]*)", combined_lower)
            if ratio_match:
                ratio = float(ratio_match.group(1))
                if ratio <= 1.0:
                    return False
            else:
                return False

    # Check for POSITIVE evidence of RV dysfunction
    # CT: RV/LV ratio > 1
    ratio_match = re.search(r"rv/lv[^0-9]*([0-9]+\.?[0-9]*)", combined_lower)
    if ratio_match:
        ratio = float(ratio_match.group(1))
        if ratio > 1.0:
            return True

    # TTE or qualitative CT findings
    positive_patterns = [
        r"rv\s+dilation",
        r"right\s+ventricular\s+dilation",
        r"rv\s+dysfunction",
        r"right\s+ventricular\s+dysfunction",
        r"septal\s+bowing",
        r"right\s+heart\s+strain",
        r"rv\s+hypokinesis",
        r"free\s+wall\s+hypokinesis",
        r"spap\s*>\s*30",
    ]
    for pattern in positive_patterns:
        if re.search(pattern, combined_lower):
            # Make sure it's not negated
            # Check for "no" within ~30 chars before the match
            match = re.search(pattern, combined_lower)
            if match:
                start = max(0, match.start() - 30)
                prefix = combined_lower[start:match.start()]
                if "no " not in prefix and "without " not in prefix:
                    return True

    return False


def assess_troponin_elevation(troponin_labs: list) -> bool:
    """
    Determine if cardiac troponin is elevated above the lab-specific reference limit.
    """
    for lab in troponin_labs:
        if isinstance(lab, dict):
            abnormal_flag = lab.get("abnormal_flag", "")
            if abnormal_flag and abnormal_flag.upper() == "H":
                return True
            test_result = lab.get("test_result", "")
            normal_high = lab.get("normal_high")
            if test_result and normal_high is not None:
                try:
                    value = float(test_result)
                    if value > float(normal_high):
                        return True
                except (ValueError, TypeError):
                    pass
    return False


def calculate_bova_score(
    systolic_bp: int,
    heart_rate: int,
    troponin_elevated: bool,
    rv_dysfunction: bool,
) -> dict:
    """
    Calculate the Bova Score for PE complications.

    Scoring:
    - Systolic BP 90-100 mmHg: +2 points
    - Heart rate >= 110 bpm: +1 point
    - Elevated cardiac troponin: +2 points
    - RV dysfunction on imaging: +2 points
    """
    score = 0
    details = []

    # Systolic BP
    if systolic_bp < 90:
        return {
            "error": "Patient is hemodynamically unstable (sBP < 90 mmHg). Bova Score is not applicable."
        }
    elif 90 <= systolic_bp <= 100:
        score += 2
        details.append(f"Systolic BP {systolic_bp} mmHg (90-100): +2")
    else:
        details.append(f"Systolic BP {systolic_bp} mmHg (>100): +0")

    # Heart rate
    if heart_rate >= 110:
        score += 1
        details.append(f"Heart rate {heart_rate} bpm (>=110): +1")
    else:
        details.append(f"Heart rate {heart_rate} bpm (<110): +0")

    # Troponin
    if troponin_elevated:
        score += 2
        details.append("Elevated cardiac troponin: +2")
    else:
        details.append("Normal cardiac troponin: +0")

    # RV dysfunction
    if rv_dysfunction:
        score += 2
        details.append("RV dysfunction on imaging: +2")
    else:
        details.append("No RV dysfunction on imaging: +0")

    # Stage classification
    if score <= 2:
        stage = "Stage I"
        risk = "Low risk"
        complication_rate = "4.4%"
        mortality_rate = "3.1%"
    elif score <= 4:
        stage = "Stage II"
        risk = "Intermediate risk"
        complication_rate = "~10-15%"
        mortality_rate = "~5-7%"
    else:
        stage = "Stage III"
        risk = "High risk"
        complication_rate = "~20-25%"
        mortality_rate = "~10-15%"

    return {
        "bova_score": score,
        "bova_stage": stage,
        "risk_level": risk,
        "details": details,
        "pe_complication_rate_30d": complication_rate,
        "pe_mortality_rate_30d": mortality_rate,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Bova Score for Pulmonary Embolism Complications"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(args.patient_id, manager)

        # Extract vital signs
        vitals = data.get("vitals", [])
        if not vitals:
            print("ERROR: No vital signs found for this patient.")
            sys.exit(1)

        latest_vitals = vitals[0] if isinstance(vitals[0], dict) else vitals[0]

        def extract_number(val):
            """Extract the leading numeric value from a string that may include units."""
            if val is None:
                return 0
            val_str = str(val).strip()
            match = re.match(r'^([0-9]+(?:\.[0-9]+)?)', val_str)
            if match:
                return float(match.group(1))
            return 0

        systolic_bp = int(extract_number(latest_vitals.get("systolic_pressure", 0)))
        heart_rate = int(extract_number(latest_vitals.get("heart_rate", 0) or latest_vitals.get("pulse", 0)))

        # Assess troponin
        troponin_labs = data.get("troponin_labs", [])
        troponin_elevated = assess_troponin_elevation(troponin_labs)

        # Assess RV dysfunction
        imaging_reports = data.get("imaging_reports", [])
        rv_dysfunction = False
        for report in imaging_reports:
            if isinstance(report, dict):
                findings = report.get("exam_findings", "")
                conclusion = report.get("exam_conclusion", "")
                exam_type = report.get("exam_type", "")
                if assess_rv_dysfunction(findings, conclusion, exam_type):
                    rv_dysfunction = True
                    break

        # Calculate Bova Score
        result = calculate_bova_score(
            systolic_bp=systolic_bp,
            heart_rate=heart_rate,
            troponin_elevated=troponin_elevated,
            rv_dysfunction=rv_dysfunction,
        )

        if "error" in result:
            print(f"ERROR: {result['error']}")
            sys.exit(1)

        # Output results
        print(f"\nBova Score for Pulmonary Embolism Complications")
        print(f"=" * 50)
        print(f"Patient ID: {args.patient_id}")
        print(f"\nScoring Breakdown:")
        for detail in result["details"]:
            print(f"  - {detail}")
        print(f"\nBova Score: {result['bova_score']}")
        print(f"Stage: {result['bova_stage']} ({result['risk_level']})")
        print(f"30-day PE-related complications: {result['pe_complication_rate_30d']}")
        print(f"30-day PE-related mortality: {result['pe_mortality_rate_30d']}")

        if result["bova_stage"] == "Stage I":
            print(f"\nRecommendation: Standard treatment (anticoagulation alone) is appropriate.")
        elif result["bova_stage"] == "Stage II":
            print(f"\nRecommendation: Consider escalation of care; monitor in stepdown or higher level.")
        else:
            print(f"\nRecommendation: Monitor closely with rescue therapy plan; consider multidisciplinary discussion.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
