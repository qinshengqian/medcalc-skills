#!/usr/bin/env python3
"""
Glasgow-Blatchford Bleeding Score (GBS) Calculator

Calculates the GBS for a patient based on EHR data to risk-stratify
patients with acute upper gastrointestinal bleeding.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_sql_result(result_str):
    """Parse the SQL result string from MCP executor.

    The result format is a JSON list: [{"sql_id": 0, "result": [...]}]
    Returns the list of row dicts, or empty list on failure.
    """
    if not result_str:
        return []
    try:
        data = json.loads(result_str)
    except (json.JSONDecodeError, TypeError):
        return []
    # Handle list format: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and data and "result" in data[0]:
        return data[0]["result"]
    # Handle dict format: {"result": [...]}
    if isinstance(data, dict) and "result" in data:
        return data["result"]
    return []


def is_negated(text, keyword):
    """Check if a keyword is negated in the text (preceded by negation words)."""
    idx = text.find(keyword)
    if idx == -1:
        return False
    # Look at the characters before the keyword for negation
    prefix = text[max(0, idx - 30):idx]
    negation_words = [
        "NO ", "NOT ", "WITHOUT ", "NEGATIVE ",
        "DENIES ", "DENIED ", "NO HISTORY OF ", "FREE OF ",
    ]
    for neg in negation_words:
        if neg in prefix:
            return True
    return False


async def query_lab_results(manager: MCPManager, patient_id: str) -> dict:
    """Query laboratory results for BUN, hemoglobin, and creatinine."""
    sql = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%urea%'
           OR test_item_name ILIKE '%BUN%'
           OR test_item_name ILIKE '%hemoglobin%'
           OR test_item_name ILIKE '%Hb%'
           OR test_item_name ILIKE '%HGB%'
           OR test_item_name ILIKE '%creatinine%')
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    labs = {}
    rows = parse_sql_result(result)
    for row in rows:
        item_name = row.get("test_item_name", "").strip().upper()
        test_result = row.get("test_result")
        if test_result is None:
            continue
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if "HEMOGLOBIN" in item_name or item_name == "HB" or item_name == "HGB":
            if "hemoglobin" not in labs:
                labs["hemoglobin"] = value
        elif "BUN" in item_name or "UREA" in item_name:
            if "bun" not in labs:
                labs["bun"] = value
        elif "CREATININE" in item_name:
            if "creatinine" not in labs:
                labs["creatinine"] = value

    return labs


async def query_vital_signs(manager: MCPManager, patient_id: str) -> dict:
    """Query vital signs for systolic blood pressure and heart rate."""
    sql = f"""
    SELECT systolic_pressure, heart_rate, pulse
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    import re

    def extract_numeric(val):
        """Extract the first numeric value from a string like '105 mmHg' or '110 /min'."""
        if val is None:
            return None
        match = re.search(r'[\d.]+', str(val))
        return float(match.group()) if match else None

    vitals = {}
    rows = parse_sql_result(result)
    for row in rows:
        if "systolic_bp" not in vitals and row.get("systolic_pressure"):
            val = extract_numeric(row["systolic_pressure"])
            if val is not None:
                vitals["systolic_bp"] = val
        if "heart_rate" not in vitals:
            hr_raw = row.get("heart_rate") or row.get("pulse")
            if hr_raw:
                val = extract_numeric(hr_raw)
                if val is not None:
                    vitals["heart_rate"] = val
        if "systolic_bp" in vitals and "heart_rate" in vitals:
            break

    return vitals


async def query_clinical_history(manager: MCPManager, patient_id: str) -> dict:
    """Query admission records and diagnostic records for clinical conditions."""
    sql = f"""
    SELECT chief_complaints, present_illness, past_medical_history
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC
    LIMIT 3
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    clinical = {
        "melena": False,
        "syncope": False,
        "hepatic_disease": False,
        "cardiac_failure": False,
    }

    rows = parse_sql_result(result)
    combined_text = ""
    for row in rows:
        for field in ["chief_complaints", "present_illness", "past_medical_history"]:
            val = row.get(field, "") or ""
            combined_text += " " + val.upper()

    # Check for melena (positive finding, not typically negated in this context)
    if "MELENA" in combined_text:
        clinical["melena"] = True

    # Check for syncope with negation awareness
    if "SYNCOPE" in combined_text and not is_negated(combined_text, "SYNCOPE"):
        clinical["syncope"] = True

    # Check for hepatic disease with negation awareness
    hepatic_keywords = ["CIRRHOSIS", "HEPATIC ENCEPHALOPATHY", "CHRONIC LIVER DISEASE", "LIVER CIRRHOSIS"]
    for kw in hepatic_keywords:
        if kw in combined_text and not is_negated(combined_text, kw):
            clinical["hepatic_disease"] = True
            break

    # Check for cardiac failure with negation awareness
    cardiac_keywords = ["CARDIAC FAILURE", "HEART FAILURE", "CONGESTIVE HEART FAILURE", "CHF"]
    for kw in cardiac_keywords:
        if kw in combined_text and not is_negated(combined_text, kw):
            clinical["cardiac_failure"] = True
            break

    # Also check diagnostic records (diagnoses are affirmative by nature, no negation needed)
    sql2 = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC
    LIMIT 20
    """

    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql2}
    )

    rows2 = parse_sql_result(result2)
    diag_text = " ".join([row.get("diagnosis_name", "").upper() for row in rows2])

    if "MELENA" in diag_text:
        clinical["melena"] = True
    if "SYNCOPE" in diag_text:
        clinical["syncope"] = True
    hepatic_keywords = ["CIRRHOSIS", "HEPATIC ENCEPHALOPATHY", "CHRONIC LIVER DISEASE"]
    for kw in hepatic_keywords:
        if kw in diag_text:
            clinical["hepatic_disease"] = True
            break
    cardiac_keywords = ["CARDIAC FAILURE", "HEART FAILURE", "CONGESTIVE HEART FAILURE"]
    for kw in cardiac_keywords:
        if kw in diag_text:
            clinical["cardiac_failure"] = True
            break

    return clinical


async def query_gender(manager: MCPManager, patient_id: str) -> str:
    """Query patient gender for hemoglobin scoring."""
    sql = f"""
    SELECT gender FROM patient_information WHERE patient_id = '{patient_id}'
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    gender = "male"
    rows = parse_sql_result(result)
    if rows:
        g = rows[0].get("gender", "").strip().upper()
        if "F" in g:
            gender = "female"

    return gender


def calculate_gbs(labs: dict, vitals: dict, clinical: dict, gender: str) -> dict:
    """
    Calculate the Glasgow-Blatchford Bleeding Score.

    Returns a dict with score breakdown, total, risk level, and recommendation.
    """
    components = {}

    # BUN scoring (mg/dL)
    bun = labs.get("bun", 0)
    if bun < 18.2:
        bun_score = 0
    elif bun < 22.4:
        bun_score = 2
    elif bun < 28:
        bun_score = 3
    elif bun < 70:
        bun_score = 4
    else:
        bun_score = 6
    components["BUN"] = {"value": bun, "score": bun_score}

    # Hemoglobin scoring (g/dL) - gender dependent
    hb = labs.get("hemoglobin", 0)
    if gender.lower() == "male":
        if hb >= 13.0:
            hb_score = 0
        elif hb >= 12.0:
            hb_score = 1
        elif hb >= 10.0:
            hb_score = 3
        else:
            hb_score = 6
    else:  # female
        if hb >= 12.0:
            hb_score = 0
        elif hb >= 10.0:
            hb_score = 1
        else:
            hb_score = 6
    components["Hemoglobin"] = {"value": hb, "score": hb_score, "gender": gender}

    # Systolic BP scoring (mmHg)
    sbp = vitals.get("systolic_bp", 120)
    if sbp >= 110:
        sbp_score = 0
    elif sbp >= 100:
        sbp_score = 1
    elif sbp >= 90:
        sbp_score = 2
    else:
        sbp_score = 3
    components["Systolic BP"] = {"value": sbp, "score": sbp_score}

    # Heart rate scoring
    hr = vitals.get("heart_rate", 80)
    if hr >= 100:
        hr_score = 1
    else:
        hr_score = 0
    components["Heart Rate"] = {"value": hr, "score": hr_score}

    # Melena
    melena = clinical.get("melena", False)
    melena_score = 1 if melena else 0
    components["Melena"] = {"value": melena, "score": melena_score}

    # Syncope
    syncope = clinical.get("syncope", False)
    syncope_score = 2 if syncope else 0
    components["Syncope"] = {"value": syncope, "score": syncope_score}

    # Hepatic disease
    hepatic = clinical.get("hepatic_disease", False)
    hepatic_score = 2 if hepatic else 0
    components["Hepatic Disease"] = {"value": hepatic, "score": hepatic_score}

    # Cardiac failure
    cardiac = clinical.get("cardiac_failure", False)
    cardiac_score = 2 if cardiac else 0
    components["Cardiac Failure"] = {"value": cardiac, "score": cardiac_score}

    total_score = sum(c["score"] for c in components.values())

    # Risk level and recommendation
    if total_score == 0:
        risk_level = "Low"
        recommendation = "Outpatient management with close follow-up may be considered."
    elif total_score <= 3:
        risk_level = "Moderate"
        recommendation = "Admission for observation recommended; early endoscopy may be needed."
    elif total_score <= 6:
        risk_level = "High"
        recommendation = "Admission and early endoscopy recommended."
    else:
        risk_level = "Very High"
        recommendation = "Urgent admission, aggressive resuscitation, and emergent endoscopy required."

    return {
        "components": components,
        "total_score": total_score,
        "risk_level": risk_level,
        "recommendation": recommendation,
    }


async def main():
    parser = argparse.ArgumentParser(description="Glasgow-Blatchford Bleeding Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Gather all data
        labs = await query_lab_results(manager, patient_id)
        vitals = await query_vital_signs(manager, patient_id)
        clinical = await query_clinical_history(manager, patient_id)
        gender = await query_gender(manager, patient_id)

        # Calculate GBS
        result = calculate_gbs(labs, vitals, clinical, gender)

        # Output
        print("=" * 60)
        print("GLASGOW-BLATCHFORD BLEEDING SCORE (GBS)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Gender: {gender}")
        print("-" * 60)
        print("Component Breakdown:")
        for comp_name, comp_data in result["components"].items():
            val = comp_data["value"]
            score = comp_data["score"]
            if isinstance(val, bool):
                val_str = "Present" if val else "Absent"
            else:
                val_str = str(val)
            extra = f" ({comp_data.get('gender', '')})" if "gender" in comp_data else ""
            print(f"  {comp_name}{extra}: {val_str} -> {score} points")
        print("-" * 60)
        print(f"TOTAL GBS SCORE: {result['total_score']}/23")
        print(f"Risk Level: {result['risk_level']}")
        print(f"Recommendation: {result['recommendation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
