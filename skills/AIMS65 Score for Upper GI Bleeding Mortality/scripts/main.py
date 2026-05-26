#!/usr/bin/env python3
"""
AIMS65 Score Calculator for Upper GI Bleeding Mortality

Calculates the AIMS65 score based on:
A - Albumin < 3.0 g/dL
I - INR > 1.5
M - Altered Mental Status (not alert and oriented)
S - Systolic BP <= 90 mmHg
65 - Age > 65
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_result(result):
    """Parse the MCP SQL query result into a list of row dicts."""
    if isinstance(result, str):
        result = json.loads(result)
    if isinstance(result, list) and len(result) > 0:
        item = result[0]
        if isinstance(item, dict) and "result" in item:
            return item["result"]
    if isinstance(result, dict) and "result" in result:
        return result["result"]
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient data needed for AIMS65 calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "albumin": None,
        "inr": None,
        "altered_mental_status": None,
        "systolic_bp": None,
        "age": None,
    }

    # Query 1: Patient demographics (birth_date for age)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, birth_date, gender FROM patient_information WHERE patient_id = '{patient_id}'"
        },
    )
    rows = parse_result(result)
    if rows:
        birth_date = rows[0].get("birth_date")
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            today = datetime.now().date()
            age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            data["age"] = age

    # Fallback: Extract age from admission_record if birth_date is unavailable
    if data["age"] is None:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT document_content, present_illness FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
            },
        )
        rows = parse_result(result)
        if rows:
            text_fields = [
                rows[0].get("document_content", "") or "",
                rows[0].get("present_illness", "") or "",
            ]
            for text in text_fields:
                # Match patterns like '68-year-old', '68 year old', '68 yo', '68yo'
                match = re.search(r'(\d+)\s*-?\s*year\s*-?\s*old|(\d+)\s*yo\b', text, re.IGNORECASE)
                if match:
                    age_val = match.group(1) or match.group(2)
                    data["age"] = int(age_val)
                    break

    # Query 2: Laboratory results (Albumin and INR)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%albumin%' OR test_item_name ILIKE '%白蛋白%' OR test_item_name ILIKE '%INR%' OR test_item_name ILIKE '%international normalized ratio%')
            ORDER BY report_time DESC LIMIT 10"""
        },
    )
    rows = parse_result(result)
    for row in rows:
        item_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result", "")
        try:
            val = float(test_result)
        except (ValueError, TypeError):
            continue
        if "albumin" in item_name or "白蛋白" in item_name:
            if data["albumin"] is None:
                data["albumin"] = val
        elif "inr" in item_name or "international" in item_name:
            if data["inr"] is None:
                data["inr"] = val

    # Query 3: Vital signs (systolic BP)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT systolic_pressure, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 5"""
        },
    )
    rows = parse_result(result)
    if rows:
        sp_str = rows[0].get("systolic_pressure", "")
        try:
            sp_val = float(sp_str.split()[0])
        except (ValueError, TypeError, IndexError):
            sp_val = None
        data["systolic_bp"] = sp_val

    # Query 4: Mental status from admission record
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT physical_examination, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 1"""
        },
    )
    rows = parse_result(result)
    altered = False
    if rows:
        exam = (rows[0].get("physical_examination", "") or "").lower()
        pi = (rows[0].get("present_illness", "") or "").lower()
        combined = exam + " " + pi

        # Check for positive indicators of normal mental status
        normal_keywords = ["alert and oriented", "oriented", "neurologically intact", "alert", "awake and alert", "conscious", "mental status intact"]
        is_normal = any(kw in combined for kw in normal_keywords)

        # Check for altered mental status keywords, but only if NOT negated
        alteration_keywords = ["altered", "confused", "somnolent", "lethargic", "obtunded", "stupor", "coma", "encephalopathy", "delirium", "disoriented", "asterixis"]
        negation_terms = ["without ", "no ", "denies ", "denied ", "absent ", "negative for "]
        altered = False
        for kw in alteration_keywords:
            # Check if keyword appears negated
            negated = False
            for neg in negation_terms:
                pattern = neg + kw
                if pattern in combined:
                    negated = True
                    break
            # Also check "without" right before the keyword (within 3 words)
            if not negated and kw in combined:
                # Find position and check if preceded by negation within ~20 chars
                idx = combined.find(kw)
                preceding = combined[max(0, idx - 20):idx]
                if any(neg.strip() in preceding for neg in negation_terms):
                    negated = True
            if kw in combined and not negated:
                altered = True
                break

        # If normal mental status indicators are present and no non-negated alteration keywords, mark as not altered
        if is_normal and not altered:
            altered = False
    data["altered_mental_status"] = altered

    await manager.cleanup()
    return data


def calculate_aims65(albumin, inr, altered_mental_status, systolic_bp, age):
    """Calculate the AIMS65 score."""
    score = 0
    details = []

    # A - Albumin < 3.0 g/dL
    if albumin is not None and albumin < 3.0:
        score += 1
        details.append(f"Albumin = {albumin} g/dL (< 3.0): +1 point")
    else:
        details.append(f"Albumin = {albumin} g/dL (>= 3.0): +0 points")

    # I - INR > 1.5
    if inr is not None and inr > 1.5:
        score += 1
        details.append(f"INR = {inr} (> 1.5): +1 point")
    else:
        details.append(f"INR = {inr} (<= 1.5): +0 points")

    # M - Altered Mental Status
    if altered_mental_status:
        score += 1
        details.append("Altered mental status: +1 point")
    else:
        details.append("No altered mental status (alert and oriented): +0 points")

    # S - Systolic BP <= 90 mmHg
    if systolic_bp is not None and systolic_bp <= 90:
        score += 1
        details.append(f"Systolic BP = {systolic_bp} mmHg (<= 90): +1 point")
    else:
        details.append(f"Systolic BP = {systolic_bp} mmHg (> 90): +0 points")

    # 65 - Age > 65
    if age is not None and age > 65:
        score += 1
        details.append(f"Age = {age} (> 65): +1 point")
    else:
        details.append(f"Age = {age} (<= 65): +0 points")

    # Determine risk category
    if score <= 1:
        risk_category = "Low"
        mortality_approx = "<1%"
    elif score == 2:
        risk_category = "Intermediate"
        mortality_approx = "~1.6%"
    elif score == 3:
        risk_category = "High-Intermediate"
        mortality_approx = "~3.7%"
    elif score == 4:
        risk_category = "High"
        mortality_approx = "~8%"
    else:
        risk_category = "Very High"
        mortality_approx = "~12%"

    return {
        "score": score,
        "details": details,
        "risk_category": risk_category,
        "mortality_approx": mortality_approx,
    }


async def main():
    parser = argparse.ArgumentParser(description="AIMS65 Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await get_patient_data(patient_id)

    print("=" * 60)
    print("AIMS65 Score for Upper GI Bleeding Mortality")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)
    print()
    print("Patient Data Retrieved:")
    print(f"  Albumin: {data['albumin']} g/dL")
    print(f"  INR: {data['inr']}")
    print(f"  Altered Mental Status: {data['altered_mental_status']}")
    print(f"  Systolic BP: {data['systolic_bp']} mmHg")
    print(f"  Age: {data['age']}")
    print()

    # Calculate AIMS65 score
    result = calculate_aims65(
        albumin=data["albumin"],
        inr=data["inr"],
        altered_mental_status=data["altered_mental_status"],
        systolic_bp=data["systolic_bp"],
        age=data["age"],
    )

    print("Scoring Breakdown:")
    for detail in result["details"]:
        print(f"  {detail}")
    print()
    print(f"AIMS65 Score: {result['score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Approximate Inpatient Mortality: {result['mortality_approx']}")
    print()
    print("Interpretation:")
    if result["score"] <= 1:
        print("  Low mortality risk. Standard floor monitoring may be appropriate.")
    elif result["score"] == 2:
        print("  Intermediate mortality risk. Consider closer monitoring; early endoscopy recommended.")
    elif result["score"] == 3:
        print("  High-intermediate risk. Close monitoring recommended; consider step-down or ICU-level care.")
    else:
        print("  High mortality risk. ICU-level care and urgent endoscopic intervention recommended.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
