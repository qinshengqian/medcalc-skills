#!/usr/bin/env python3
"""
DASH Prediction Score for Recurrent VTE Calculator

Predicts the likelihood of recurrent VTE after discontinuing anticoagulation
in patients with a first unprovoked VTE.

Components:
  D - D-dimer abnormal (+2)
  A - Age ≤50 years (+1)
  S - Sex (Male = +1)
  H - Hormone use at VTE onset, if female (-2)

Usage:
  python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os

from mymcp.manager import MCPManager


def unwrap_sql_result(raw):
    """Unwrap MCP SQL result format to get actual row dictionaries.

    The MCP executor returns results in format:
    [{"sql_id": 0, "result": [<actual rows>]}]
    
    This function extracts the actual rows from that wrapper.
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(raw, list):
        # Check if it's the wrapped format [{"sql_id": ..., "result": [...]}]
        if len(raw) > 0 and isinstance(raw[0], dict) and "result" in raw[0]:
            return raw[0]["result"]
        # Already a flat list of rows
        return raw
    if isinstance(raw, dict) and "result" in raw:
        return raw["result"]
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    patient_rows = unwrap_sql_result(patient_result)

    # Fetch D-dimer results (look for post-treatment/follow-up D-dimer)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_high, abnormal_flag,
                   report_time, test_report_name, comment
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name ILIKE '%d-dimer%'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time DESC
            """
        },
    )
    labs_rows = unwrap_sql_result(labs_result)

    # Fetch examination reports for age and medical history
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, gender, medical_history, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time DESC
            LIMIT 5
            """
        },
    )
    exams_rows = unwrap_sql_result(exams_result)

    await manager.cleanup()

    return {
        "patient": patient_rows,
        "labs": labs_rows,
        "exams": exams_rows,
    }


def parse_data(raw_data: dict) -> dict:
    """Parse raw query results into structured data for DASH calculation."""
    parsed = {
        "sex": None,
        "age": None,
        "d_dimer_result": None,
        "d_dimer_reference_high": None,
        "hormone_use_at_onset": False,
    }

    # Extract sex from patient information
    patient_rows = raw_data.get("patient", [])
    if patient_rows and isinstance(patient_rows, list):
        first_row = patient_rows[0]
        if isinstance(first_row, dict):
            parsed["sex"] = first_row.get("gender", None)

    # Extract age and sex from examination reports (most reliable source for age)
    exam_rows = raw_data.get("exams", [])
    if exam_rows and isinstance(exam_rows, list):
        for row in exam_rows:
            if isinstance(row, dict) and row.get("patient_age") is not None:
                try:
                    parsed["age"] = int(row["patient_age"])
                except (ValueError, TypeError):
                    pass
                # Override sex if available from exams
                if row.get("gender"):
                    parsed["sex"] = row["gender"]
                break

    # Extract D-dimer results
    # Prefer post-treatment/follow-up D-dimer; fall back to most recent
    lab_rows = raw_data.get("labs", [])
    if lab_rows and isinstance(lab_rows, list):
        follow_up_ddimer = None
        latest_ddimer = None

        for row in lab_rows:
            if not isinstance(row, dict):
                continue
            item_name = (row.get("test_item_name", "") or "").lower()
            report_name = (row.get("test_report_name", "") or "").lower()
            comment = (row.get("comment", "") or "").lower()

            if "d-dimer" in item_name or "d dimer" in item_name or "ddimer" in item_name:
                try:
                    result_val = float(row.get("test_result", 0))
                    ref_high = row.get("normal_high")
                    ref_high_val = float(ref_high) if ref_high is not None else None
                except (ValueError, TypeError):
                    continue

                if latest_ddimer is None:
                    latest_ddimer = {"result": result_val, "reference_high": ref_high_val}

                # Check if this is a follow-up/post-treatment D-dimer
                if "follow" in report_name or "post" in comment or "follow" in comment or "treatment" in comment:
                    follow_up_ddimer = {"result": result_val, "reference_high": ref_high_val}

        # Use follow-up D-dimer if available, otherwise latest
        ddimer = follow_up_ddimer if follow_up_ddimer else latest_ddimer
        if ddimer:
            parsed["d_dimer_result"] = ddimer["result"]
            parsed["d_dimer_reference_high"] = ddimer["reference_high"]

    # Determine hormone use at VTE onset from medical history
    # Default to False (no hormone use) unless evidence found
    if exam_rows and isinstance(exam_rows, list):
        for row in exam_rows:
            if isinstance(row, dict):
                history = (row.get("medical_history", "") or "").lower()
                hormone_keywords = ["hormone", "estrogen", "hrt", "oral contraceptive", "ocp"]
                has_hormone_mention = any(kw in history for kw in hormone_keywords)
                if has_hormone_mention:
                    # Check for negation - common patterns indicating NO hormone use
                    negation_patterns = ["no hormone", "not on hormone", "not using hormone",
                                         "no estrogen", "not on estrogen", "not using estrogen",
                                         "not on hrt", "not using hrt", "no ocp", "not on ocp",
                                         "no oral contraceptive", "not using oral contraceptive"]
                    has_negation = any(pat in history for pat in negation_patterns)
                    if not has_negation:
                        parsed["hormone_use_at_onset"] = True

    return parsed


def calculate_dash_score(age, sex, d_dimer_result, d_dimer_reference_high, hormone_use_at_onset):
    """
    Calculate the DASH Prediction Score for Recurrent VTE.

    Scoring:
      D-dimer abnormal: +2
      Age ≤50 years: +1
      Male sex: +1
      Hormone use at VTE onset (female only): -2
    """
    score = 0
    details = []

    # D-dimer abnormal
    if d_dimer_result is not None and d_dimer_reference_high is not None:
        if d_dimer_result > d_dimer_reference_high:
            score += 2
            details.append(f"D-dimer abnormal ({d_dimer_result} > {d_dimer_reference_high}): +2")
        else:
            details.append(f"D-dimer normal ({d_dimer_result} ≤ {d_dimer_reference_high}): +0")
    else:
        details.append("D-dimer result or reference range not available: cannot score accurately")

    # Age ≤50
    if age is not None:
        if age <= 50:
            score += 1
            details.append(f"Age ≤50 ({age}): +1")
        else:
            details.append(f"Age >50 ({age}): +0")
    else:
        details.append("Age not available: cannot score accurately")

    # Male sex
    if sex is not None:
        if sex.lower() in ["male", "m"]:
            score += 1
            details.append("Male: +1")
        else:
            details.append("Female: +0")
    else:
        details.append("Sex not available: cannot score accurately")

    # Hormone use at VTE onset (female only)
    if sex is not None and sex.lower() in ["female", "f"]:
        if hormone_use_at_onset:
            score -= 2
            details.append("Hormone use at VTE onset (female): -2")
        else:
            details.append("No hormone use at VTE onset (female): +0")
    else:
        details.append("Not applicable (male or sex unknown): +0")

    # Interpretation
    if score <= 1:
        risk_category = "Low"
        if score == 0:
            annual_risk = "~2.4%"
        else:
            annual_risk = "~3.1%"
        recommendation = "Consider discontinuing anticoagulation"
    else:
        risk_category = "High"
        annual_risk = "~9.3%"
        recommendation = "Consider continuing anticoagulation"

    return {
        "score": score,
        "details": details,
        "risk_category": risk_category,
        "annual_recurrence_risk": annual_risk,
        "recommendation": recommendation,
    }


async def main():
    parser = argparse.ArgumentParser(description="DASH Prediction Score for Recurrent VTE")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch data
    raw_data = await fetch_patient_data(patient_id)

    # Parse data
    parsed = parse_data(raw_data)

    print("=" * 60)
    print("DASH Prediction Score for Recurrent VTE")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)
    print()
    print("Patient Data Extracted:")
    print(f"  Age: {parsed['age']}")
    print(f"  Sex: {parsed['sex']}")
    print(f"  D-dimer result: {parsed['d_dimer_result']} ng/mL FEU")
    print(f"  D-dimer reference high: {parsed['d_dimer_reference_high']} ng/mL FEU")
    print(f"  Hormone use at VTE onset: {parsed['hormone_use_at_onset']}")
    print()

    # Validate required data
    missing = []
    if parsed['age'] is None:
        missing.append("age")
    if parsed['sex'] is None:
        missing.append("sex")
    if parsed['d_dimer_result'] is None:
        missing.append("D-dimer result")
    if parsed['d_dimer_reference_high'] is None:
        missing.append("D-dimer reference range")

    if missing:
        print(f"WARNING: Missing required data: {', '.join(missing)}")
        print("Score calculation may be unreliable.\n")

    # Calculate score
    result = calculate_dash_score(
        age=parsed['age'],
        sex=parsed['sex'],
        d_dimer_result=parsed['d_dimer_result'],
        d_dimer_reference_high=parsed['d_dimer_reference_high'],
        hormone_use_at_onset=parsed['hormone_use_at_onset'],
    )

    print("Scoring Breakdown:")
    for detail in result['details']:
        print(f"  - {detail}")
    print()
    print(f"DASH Score: {result['score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Annual Recurrence Risk: {result['annual_recurrence_risk']}")
    print(f"Recommendation: {result['recommendation']}")
    print()
    print("Note: D-dimer should be measured ~1 month after stopping anticoagulation.")
    print("      Do NOT use in patients with active hemorrhage or signs/symptoms of VTE.")


if __name__ == "__main__":
    asyncio.run(main())