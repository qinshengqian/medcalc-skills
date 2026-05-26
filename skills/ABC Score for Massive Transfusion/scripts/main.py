#!/usr/bin/env python3
"""
ABC Score for Massive Transfusion Calculator

Calculates the Assessment of Blood Consumption (ABC) Score to predict
the need for massive transfusion in trauma patients.

Components:
1. Systolic BP <= 90 mmHg (1 point)
2. Heart Rate >= 120 bpm (1 point)
3. Positive FAST exam (1 point)
4. Penetrating mechanism of injury (1 point)

Score >= 2 indicates high risk for massive transfusion.
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse MCP SQL query result and extract the list of records."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result
    # MCP returns [{"sql_id": 0, "result": [...records...]}]
    if isinstance(data, list) and len(data) > 0:
        first_item = data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            return first_item["result"]
    return data if isinstance(data, list) else []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs for SBP and heart rate
    vital_signs_sql = f"""
    SELECT systolic_pressure, heart_rate, pulse, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 1
    """
    vital_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vital_signs_sql}
    )
    vital_data = parse_mcp_result(vital_result)

    # Query examination reports for FAST results
    exam_sql = f"""
    SELECT exam_item_name, exam_findings, exam_conclusion, intact_exam_report, exam_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY exam_time DESC
    LIMIT 5
    """
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_sql}
    )
    exam_data = parse_mcp_result(exam_result)

    # Query admission record for mechanism of injury
    admit_sql = f"""
    SELECT chief_complaints, present_illness, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    LIMIT 1
    """
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_sql}
    )
    admit_data = parse_mcp_result(admit_result)

    await manager.cleanup()

    return {
        "vital_signs": vital_data,
        "examination_reports": exam_data,
        "admission_record": admit_data
    }


def extract_sbp(vital_signs: list) -> int:
    """Extract the most recent systolic blood pressure."""
    if not vital_signs:
        return None
    record = vital_signs[0]
    sbp = record.get("systolic_pressure")
    if sbp is not None:
        match = re.search(r'(\d+)', str(sbp))
        if match:
            return int(match.group(1))
    return None


def extract_heart_rate(vital_signs: list) -> int:
    """Extract the most recent heart rate."""
    if not vital_signs:
        return None
    record = vital_signs[0]
    hr = record.get("heart_rate") or record.get("pulse")
    if hr is not None:
        match = re.search(r'(\d+)', str(hr))
        if match:
            return int(match.group(1))
    return None


def extract_fast_positive(examination_reports: list) -> bool:
    """Determine if FAST exam is positive from examination reports."""
    if not examination_reports:
        return None

    for report in examination_reports:
        exam_name = (report.get("exam_item_name") or "").lower()
        findings = (report.get("exam_findings") or "").lower()
        conclusion = (report.get("exam_conclusion") or "").lower()
        intact = (report.get("intact_exam_report") or "").lower()

        # Check if this is a FAST exam
        if "fast" in exam_name or "focused assessment" in exam_name:
            # Check for positive indicators
            combined_text = f"{findings} {conclusion} {intact}"
            if "positive" in combined_text or "free fluid" in combined_text or "hemoperitoneum" in combined_text:
                return True
            elif "negative" in combined_text:
                return False

    return None


def extract_penetrating_mechanism(admission_record: list) -> bool:
    """Determine if the mechanism of injury is penetrating from admission records."""
    if not admission_record:
        return None

    record = admission_record[0]
    combined_text = " ".join([
        record.get("chief_complaints", ""),
        record.get("present_illness", ""),
        record.get("admission_diagnosis", ""),
        record.get("initial_diagnosis", "")
    ]).lower()

    penetrating_keywords = ["penetrating", "gunshot", "stab", "laceration", "knife", "gsw"]
    blunt_keywords = ["blunt", "mvc", "motor vehicle", "fall", "mva", "collision"]

    has_penetrating = any(kw in combined_text for kw in penetrating_keywords)
    has_blunt = any(kw in combined_text for kw in blunt_keywords)

    if has_penetrating and not has_blunt:
        return True
    elif has_blunt:
        return False

    return None


def calculate_abc_score(sbp: int, heart_rate: int, fast_positive: bool, penetrating_mechanism: bool) -> dict:
    """Calculate the ABC Score for Massive Transfusion."""
    score = 0
    details = []

    # Criterion 1: SBP <= 90 mmHg
    sbp_criterion = sbp is not None and sbp <= 90
    if sbp_criterion:
        score += 1
        details.append(f"SBP {sbp} mmHg ≤ 90 → +1 point")
    else:
        details.append(f"SBP {sbp} mmHg > 90 → 0 points" if sbp is not None else "SBP: data unavailable → 0 points")

    # Criterion 2: Heart Rate >= 120 bpm
    hr_criterion = heart_rate is not None and heart_rate >= 120
    if hr_criterion:
        score += 1
        details.append(f"Heart Rate {heart_rate} bpm ≥ 120 → +1 point")
    else:
        details.append(f"Heart Rate {heart_rate} bpm < 120 → 0 points" if heart_rate is not None else "Heart Rate: data unavailable → 0 points")

    # Criterion 3: Positive FAST
    fast_criterion = fast_positive is True
    if fast_criterion:
        score += 1
        details.append("FAST Exam Positive → +1 point")
    else:
        details.append("FAST Exam Negative → 0 points" if fast_positive is False else "FAST Exam: data unavailable → 0 points")

    # Criterion 4: Penetrating mechanism
    penetrating_criterion = penetrating_mechanism is True
    if penetrating_criterion:
        score += 1
        details.append("Penetrating Mechanism → +1 point")
    else:
        details.append("Blunt Mechanism → 0 points" if penetrating_mechanism is False else "Mechanism: data unavailable → 0 points")

    risk_level = "High" if score >= 2 else "Low"

    return {
        "abc_score": score,
        "risk_level": risk_level,
        "criteria_details": details,
        "components": {
            "systolic_bp": sbp,
            "systolic_bp_criterion": sbp_criterion if sbp is not None else None,
            "heart_rate": heart_rate,
            "heart_rate_criterion": hr_criterion if heart_rate is not None else None,
            "fast_positive": fast_positive,
            "fast_criterion": fast_criterion if fast_positive is not None else None,
            "penetrating_mechanism": penetrating_mechanism,
            "penetrating_criterion": penetrating_criterion if penetrating_mechanism is not None else None
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="ABC Score for Massive Transfusion Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    print(f"=" * 60)
    print(f"ABC Score for Massive Transfusion")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Retrieve patient data
    data = await get_patient_data(patient_id)

    # Extract individual parameters
    sbp = extract_sbp(data["vital_signs"])
    heart_rate = extract_heart_rate(data["vital_signs"])
    fast_positive = extract_fast_positive(data["examination_reports"])
    penetrating_mechanism = extract_penetrating_mechanism(data["admission_record"])

    print(f"\n--- Extracted Parameters ---")
    print(f"Systolic BP: {sbp} mmHg")
    print(f"Heart Rate: {heart_rate} bpm")
    print(f"FAST Positive: {fast_positive}")
    print(f"Penetrating Mechanism: {penetrating_mechanism}")

    # Calculate ABC Score
    result = calculate_abc_score(sbp, heart_rate, fast_positive, penetrating_mechanism)

    print(f"\n--- ABC Score Calculation ---")
    for detail in result["criteria_details"]:
        print(f"  {detail}")

    print(f"\n--- Result ---")
    print(f"ABC Score: {result['abc_score']} / 4")
    print(f"Risk Level: {result['risk_level']}")

    if result['risk_level'] == "High":
        print(f"\n⚠️  HIGH RISK: Score ≥ 2 suggests activation of Massive Transfusion Protocol.")
    else:
        print(f"\n✅  LOW RISK: Score < 2 suggests standard transfusion approach may be sufficient.")

    print(f"\n" + json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())