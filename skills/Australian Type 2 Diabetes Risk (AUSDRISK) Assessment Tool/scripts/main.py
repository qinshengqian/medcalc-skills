#!/usr/bin/env python3
"""
Australian Type 2 Diabetes Risk (AUSDRISK) Assessment Tool

Estimates the 5-year risk of developing type 2 diabetes based on
non-laboratory risk factors.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def _extract_rows(raw_result) -> list:
    """Extract row dicts from MCP SQL query result.

    The MCP run_read_only_sql tool returns data in the format:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    This function extracts the inner list of row dicts.
    """
    if isinstance(raw_result, str):
        try:
            raw_result = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(raw_result, list) and len(raw_result) > 0:
        first = raw_result[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        # Already a list of row dicts
        return raw_result

    if isinstance(raw_result, dict) and "result" in raw_result:
        return raw_result["result"]

    return []


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR tables."""

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date, ethnicity, nationality
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    demographics = _extract_rows(demo_result)

    # Query vital signs (height, weight, waist from examination)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, height, weight, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        },
    )
    vitals = _extract_rows(vitals_result)

    # Query examination report for waist circumference and medical history
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, medical_history, exam_findings, exam_conclusion,
                   intact_exam_report, patient_age
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 1
            """
        },
    )
    exams = _extract_rows(exam_result)

    # Query laboratory results for glucose history
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, abnormal_flag, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        },
    )
    labs = _extract_rows(labs_result)

    # Query diagnostic records for hypertension/diabetes diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    diagnoses = _extract_rows(diag_result)

    # Query admission records for family history and medication details
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, family_history, past_medical_history, personal_history
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        },
    )
    admission = _extract_rows(admit_result)

    return {
        "demographics": demographics,
        "vitals": vitals,
        "exams": exams,
        "labs": labs,
        "diagnoses": diagnoses,
        "admission": admission,
    }


def _parse_rows(data_item) -> list:
    """Parse SQL query result into a list of row dicts."""
    def _unwrap(obj):
        """Recursively unwrap SQL result wrappers like {"sql_id": 0, "result": [...]}"""
        if isinstance(obj, list):
            # Check if it's a wrapper list like [{"sql_id": 0, "result": [...]}]
            if len(obj) == 1 and isinstance(obj[0], dict) and "result" in obj[0]:
                inner = obj[0]["result"]
                if isinstance(inner, list):
                    return inner
                return [inner] if inner else []
            # It's already a list of rows
            return obj
        if isinstance(obj, dict):
            # Could be a wrapper dict like {"sql_id": 0, "result": [...]}
            if "result" in obj:
                inner = obj["result"]
                if isinstance(inner, list):
                    return inner
                return [inner] if inner else []
            # Could be a single row
            return [obj]
        if isinstance(obj, str):
            try:
                parsed = json.loads(obj)
                return _unwrap(parsed)
            except (json.JSONDecodeError, TypeError):
                return []
        return []

    return _unwrap(data_item)


def _first_row(data_item) -> dict:
    """Get the first row from a query result, or empty dict."""
    rows = _parse_rows(data_item)
    return rows[0] if rows else {}


def extract_risk_factors(data: dict, patient_id: str) -> dict:
    """Extract AUSDRISK risk factors from the queried EHR data."""

    import re

    risk_factors = {}

    # --- Demographics ---
    d = _first_row(data.get("demographics", []))

    # Gender
    gender = d.get("gender", "")
    risk_factors["sex"] = gender

    # Ethnicity
    ethnicity = d.get("ethnicity", "") or ""
    risk_factors["ethnicity"] = ethnicity

    # Age - try from exam first, then calculate from birth_date
    age = None

    # Check examination report for patient_age
    exam_rows = _parse_rows(data.get("exams", []))
    e = exam_rows[0] if exam_rows else {}
    if e.get("patient_age"):
        try:
            age = int(e["patient_age"])
        except (ValueError, TypeError):
            age = None

    if age is None and d.get("birth_date"):
        birth = d["birth_date"]
        if isinstance(birth, str):
            birth_dt = datetime.strptime(birth, "%Y-%m-%d")
            age = (datetime.now() - birth_dt).days // 365

    risk_factors["age"] = age

    # --- Vital Signs ---
    vs = _first_row(data.get("vitals", []))
    height_cm = None
    weight_kg = None
    try:
        height_cm = float(vs.get("height", 0))
    except (ValueError, TypeError):
        height_cm = None
    try:
        weight_kg = float(vs.get("weight", 0))
    except (ValueError, TypeError):
        weight_kg = None

    risk_factors["height_cm"] = height_cm
    risk_factors["weight_kg"] = weight_kg

    # --- Waist Circumference from exam findings ---
    waist_cm = None
    medical_history_text = ""
    exam_findings_text = ""

    exam_findings_text = (e.get("exam_findings", "") or "").lower()
    medical_history_text = (e.get("medical_history", "") or "").lower()

    # Try to extract waist circumference from exam findings
    waist_match = re.search(r'waist\s+circumference\s+(\d+(\.\d+)?)\s*in', exam_findings_text)
    if waist_match:
        waist_inches = float(waist_match.group(1))
        waist_cm = waist_inches * 2.54
    else:
        waist_match_cm = re.search(r'waist\s+circumference\s+(\d+(\.\d+)?)\s*cm', exam_findings_text)
        if waist_match_cm:
            waist_cm = float(waist_match_cm.group(1))
        else:
            # Also try pattern like "Waist 45 in"
            waist_match2 = re.search(r'waist[^\d]*(\d+(\.\d+)?)\s*in', exam_findings_text)
            if waist_match2:
                waist_cm = float(waist_match2.group(1)) * 2.54

    risk_factors["waist_cm"] = waist_cm

    # --- Family History of Diabetes ---
    # Check from exam medical_history and admission family_history
    family_history_text = medical_history_text
    admit_rows = _parse_rows(data.get("admission", []))
    a = admit_rows[0] if admit_rows else {}
    family_history_text += " " + (a.get("family_history", "") or "").lower()

    parental_diabetes = any(
        kw in family_history_text
        for kw in ["parental history of diabetes", "parent.*diabetes", "family history.*diabetes", "parents.*diabetes"]
    )
    # Simple keyword check
    if not parental_diabetes:
        parental_diabetes = "diabetes" in family_history_text and (
            "parent" in family_history_text or "family" in family_history_text
        )
    risk_factors["parental_diabetes"] = parental_diabetes

    # --- History of High Blood Glucose ---
    high_glucose_history = False
    # Check medical history text
    if any(kw in medical_history_text for kw in ["elevated blood glucose", "high blood glucose", "elevated glucose"]):
        high_glucose_history = True

    # Check lab results for elevated fasting glucose
    lab_rows = _parse_rows(data.get("labs", []))
    for lab_row in lab_rows:
        test_name = (lab_row.get("test_item_name", "") or "").lower()
        abn_flag = (lab_row.get("abnormal_flag", "") or "").upper()
        if "glucose" in test_name and abn_flag in ["H", "HH"]:
            high_glucose_history = True
            break

    risk_factors["high_glucose_history"] = high_glucose_history

    # --- Antihypertensive Use ---
    antihypertensive_use = any(
        kw in medical_history_text
        for kw in ["antihypertensive", "blood pressure medication", "bp med"]
    )
    # Also check admission past medical history
    pmh = (a.get("past_medical_history", "") or "").lower()
    if any(kw in pmh for kw in ["antihypertensive", "hypertension"]):
        antihypertensive_use = True

    # Also check diagnostic records for hypertension
    diag_rows = _parse_rows(data.get("diagnoses", []))
    for diag_row in diag_rows:
        dx_name = (diag_row.get("diagnosis_name", "") or "").lower()
        if "hypertension" in dx_name:
            antihypertensive_use = True
            break

    risk_factors["antihypertensive_use"] = antihypertensive_use

    # --- Smoking Status ---
    smoker = False
    # Check exam findings and medical history for smoking
    all_text = medical_history_text + " " + exam_findings_text
    all_text += " " + (a.get("personal_history", "") or "").lower()

    if "smoker" in all_text or "smoking" in all_text:
        if "non-smoker" in all_text or "non smoker" in all_text or "ex-smoker" in all_text:
            smoker = False
        else:
            smoker = True

    risk_factors["smoker"] = smoker

    # --- Physical Inactivity ---
    # Physical inactivity = less than 150 min/week of moderate/vigorous activity
    physical_inactivity = False
    if any(kw in all_text for kw in ["light exercise", "sedentary", "inactive", "no exercise"]):
        physical_inactivity = True
    elif "exercise" not in all_text and "active" not in all_text:
        physical_inactivity = True  # Default to inactive if no exercise info

    risk_factors["physical_inactivity"] = physical_inactivity

    return risk_factors


def calculate_ausdrisk(rf: dict) -> dict:
    """Calculate AUSDRISK score from extracted risk factors."""

    score = 0
    details = {}

    # 1. Age
    age = rf.get("age")
    if age is not None:
        if 25 <= age <= 34:
            age_pts = 0
        elif 35 <= age <= 44:
            age_pts = 2
        elif 45 <= age <= 54:
            age_pts = 4
        elif 55 <= age <= 64:
            age_pts = 6
        elif age >= 65:
            age_pts = 8
        else:
            age_pts = 0
        score += age_pts
        details["age"] = {"value": age, "points": age_pts}

    # 2. Sex
    sex = rf.get("sex", "").lower()
    if sex in ["male", "m"]:
        sex_pts = 3
    else:
        sex_pts = 0
    score += sex_pts
    details["sex"] = {"value": rf.get("sex", ""), "points": sex_pts}

    # 3. Ethnicity
    ethnicity = rf.get("ethnicity", "") or ""
    high_risk_ethnicities = [
        "aboriginal", "torres strait islander", "pacific islander",
        "southern asian", "middle eastern"
    ]
    ethnicity_lower = ethnicity.lower()
    if any(hre in ethnicity_lower for hre in high_risk_ethnicities):
        eth_pts = 1
    else:
        eth_pts = 0
    score += eth_pts
    details["ethnicity"] = {"value": ethnicity, "points": eth_pts}

    # 4. Parental history of diabetes
    parental_dm = rf.get("parental_diabetes", False)
    par_pts = 3 if parental_dm else 0
    score += par_pts
    details["parental_diabetes"] = {"value": parental_dm, "points": par_pts}

    # 5. History of high blood glucose
    high_glc = rf.get("high_glucose_history", False)
    glc_pts = 6 if high_glc else 0
    score += glc_pts
    details["high_glucose_history"] = {"value": high_glc, "points": glc_pts}

    # 6. Use of antihypertensive medications
    anti_htn = rf.get("antihypertensive_use", False)
    ahtn_pts = 2 if anti_htn else 0
    score += ahtn_pts
    details["antihypertensive_use"] = {"value": anti_htn, "points": ahtn_pts}

    # 7. Current smoker
    smoker = rf.get("smoker", False)
    smoke_pts = 2 if smoker else 0
    score += smoke_pts
    details["smoker"] = {"value": smoker, "points": smoke_pts}

    # 8. Physical inactivity
    inactive = rf.get("physical_inactivity", False)
    inact_pts = 2 if inactive else 0
    score += inact_pts
    details["physical_inactivity"] = {"value": inactive, "points": inact_pts}

    # 9. Waist circumference
    waist_cm = rf.get("waist_cm")
    if waist_cm is not None:
        if sex in ["male", "m"]:
            if waist_cm < 94:
                waist_pts = 0
            elif 94 <= waist_cm <= 102:
                waist_pts = 4
            else:
                waist_pts = 7
        else:
            if waist_cm < 80:
                waist_pts = 0
            elif 80 <= waist_cm <= 88:
                waist_pts = 4
            else:
                waist_pts = 7
        score += waist_pts
        details["waist_cm"] = {"value": round(waist_cm, 1), "points": waist_pts}
    else:
        details["waist_cm"] = {"value": None, "points": 0, "note": "Waist circumference not available"}

    # Risk category
    if score < 6:
        risk_category = "Low risk"
        risk_description = "Approximately 1 in 100 will develop diabetes in 5 years"
    elif 6 <= score <= 8:
        risk_category = "Intermediate risk"
        risk_description = "Approximately 1 in 50 will develop diabetes in 5 years"
    elif 9 <= score <= 11:
        risk_category = "Intermediate risk"
        risk_description = "Approximately 1 in 30 will develop diabetes in 5 years"
    elif 12 <= score <= 15:
        risk_category = "High risk"
        risk_description = "Approximately 1 in 14 will develop diabetes in 5 years"
    elif 16 <= score <= 19:
        risk_category = "High risk"
        risk_description = "Approximately 1 in 7 will develop diabetes in 5 years"
    else:
        risk_category = "Very high risk"
        risk_description = "Approximately 1 in 3 will develop diabetes in 5 years"

    return {
        "ausdrisk_score": score,
        "risk_category": risk_category,
        "risk_description": risk_description,
        "details": details,
        "clinical_action": (
            "Investigate for possible diabetes and offer lifestyle advice (diet, weight control, exercise)"
            if score >= 12
            else "Continue routine monitoring; encourage healthy lifestyle"
        ),
    }


async def main(patient_id: str):
    """Main function to compute AUSDRISK for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(manager, patient_id)

        # Extract risk factors
        risk_factors = extract_risk_factors(data, patient_id)

        # Calculate AUSDRISK
        result = calculate_ausdrisk(risk_factors)

        # Output
        print(f"\n{'='*60}")
        print(f"AUSDRISK Assessment for Patient: {patient_id}")
        print(f"{'='*60}")
        print(f"\nRisk Factors:")
        for factor, info in result["details"].items():
            val = info.get('value', 'N/A')
            pts = info.get('points', 0)
            note = info.get('note', '')
            line = f"  {factor}: {val} -> {pts} points"
            if note:
                line += f" ({note})"
            print(line)
        print(f"\nTotal AUSDRISK Score: {result['ausdrisk_score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Risk Description: {result['risk_description']}")
        print(f"Clinical Action: {result['clinical_action']}")
        print(f"{'='*60}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Australian Type 2 Diabetes Risk (AUSDRISK) Assessment Tool"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
