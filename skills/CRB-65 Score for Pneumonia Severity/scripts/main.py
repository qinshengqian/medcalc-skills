#!/usr/bin/env python3
"""
CRB-65 Score for Pneumonia Severity Calculator

Calculates the CRB-65 score for a given patient using EHR data.
Data sources:
  - Age: examination_report.patient_age or visit_inpatient.patient_age
  - Respiratory rate: vital_signs.breathe
  - Blood pressure: vital_signs.systolic_pressure, vital_signs.diastolic_pressure
  - Confusion: admission_record.physical_examination or admission_record.present_illness
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the result from manager.execute into a list of row dicts."""
    if raw_result is None:
        return []
    # If it's a string, parse as JSON
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    elif isinstance(raw_result, dict):
        parsed = raw_result
    else:
        return []

    # The result may be wrapped in a list with {"sql_id": ..., "result": [...]}
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return parsed  # Already a list of row dicts

    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all necessary patient data from the EHR database."""
    data = {}

    # 1. Get age from examination_report
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit 
            FROM examination_report 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    age_rows = parse_sql_result(age_result)
    if age_rows:
        row = age_rows[0]
        age = row.get("patient_age")
        age_unit = row.get("patient_age_unit", "years")
        if age is not None and age_unit in ("years", "岁"):
            data["age"] = int(age)

    # If age not found in examination_report, try visit_inpatient
    if "age" not in data:
        age_result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_age, patient_age_unit 
                FROM visit_inpatient 
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC NULLS LAST
                LIMIT 1
                """
            },
        )
        age_rows2 = parse_sql_result(age_result2)
        if age_rows2:
            row2 = age_rows2[0]
            age2 = row2.get("patient_age")
            age_unit2 = row2.get("patient_age_unit", "years")
            if age2 is not None and age_unit2 in ("years", "岁"):
                data["age"] = int(age2)

    # 2. Get vital signs (respiratory rate, blood pressure)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, systolic_pressure, diastolic_pressure, measure_time
            FROM vital_signs 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    vs_rows = parse_sql_result(vs_result)
    if vs_rows:
        vs_row = vs_rows[0]

        # Parse respiratory rate
        breathe_str = vs_row.get("breathe", "")
        if breathe_str:
            rr_match = re.search(r'(\d+(?:\.\d+)?)', str(breathe_str))
            if rr_match:
                data["respiratory_rate"] = int(float(rr_match.group(1)))

        # Parse systolic BP
        sbp_str = vs_row.get("systolic_pressure", "")
        if sbp_str:
            sbp_match = re.search(r'(\d+(?:\.\d+)?)', str(sbp_str))
            if sbp_match:
                data["systolic_bp"] = int(float(sbp_match.group(1)))

        # Parse diastolic BP
        dbp_str = vs_row.get("diastolic_pressure", "")
        if dbp_str:
            dbp_match = re.search(r'(\d+(?:\.\d+)?)', str(dbp_str))
            if dbp_match:
                data["diastolic_bp"] = int(float(dbp_match.group(1)))

    # 3. Get confusion status from admission_record
    confusion_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, intact_physical_examination, present_illness
            FROM admission_record 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    data["confusion"] = False  # Default to no confusion
    conf_rows = parse_sql_result(confusion_result)
    if conf_rows:
        conf_row = conf_rows[0]

        combined_text = " ".join([
            str(conf_row.get("physical_examination", "") or ""),
            str(conf_row.get("intact_physical_examination", "") or ""),
            str(conf_row.get("present_illness", "") or ""),
        ]).lower()

        # Check for confusion indicators
        confusion_keywords = ["confusion", "confused", "disoriented", "delirium",
                             "altered mental status", "lethargic", "obtunded",
                             "stupor", "coma", "gcs < 15", "gcs<15"]
        no_confusion_keywords = ["no confusion", "alert and oriented", "oriented",
                                 "no altered mental status", "gcs 15"]

        has_no_confusion = any(kw in combined_text for kw in no_confusion_keywords)
        has_confusion = any(kw in combined_text for kw in confusion_keywords)

        if has_confusion and not has_no_confusion:
            data["confusion"] = True

    return data


def calculate_crb65(age: int, respiratory_rate: int, systolic_bp: int,
                    diastolic_bp: int, confusion: bool) -> dict:
    """Calculate the CRB-65 score and determine risk category."""
    score = 0
    details = {}

    # C - Confusion
    confusion_point = 1 if confusion else 0
    details["confusion"] = {
        "value": confusion,
        "point": confusion_point,
        "reason": "New-onset confusion" if confusion else "No confusion (alert and oriented)"
    }
    score += confusion_point

    # R - Respiratory rate >= 30
    rr_point = 1 if respiratory_rate >= 30 else 0
    details["respiratory_rate"] = {
        "value": respiratory_rate,
        "point": rr_point,
        "reason": f"RR >= 30 breaths/min" if rr_point else f"RR < 30 breaths/min"
    }
    score += rr_point

    # B - Blood pressure (SBP < 90 or DBP <= 60)
    bp_point = 1 if (systolic_bp < 90 or diastolic_bp <= 60) else 0
    details["blood_pressure"] = {
        "value": f"{systolic_bp}/{diastolic_bp}",
        "point": bp_point,
        "reason": f"SBP < 90 or DBP <= 60 mmHg" if bp_point else f"SBP >= 90 and DBP > 60 mmHg"
    }
    score += bp_point

    # 65 - Age >= 65
    age_point = 1 if age >= 65 else 0
    details["age"] = {
        "value": age,
        "point": age_point,
        "reason": f"Age >= 65 years" if age_point else f"Age < 65 years"
    }
    score += age_point

    # Determine risk category and disposition
    if score == 0:
        risk_category = "Low"
        disposition = "Consider outpatient management"
        mortality = "<1%"
    elif score == 1:
        risk_category = "Intermediate"
        disposition = "Consider short hospitalization or closely supervised outpatient treatment"
        mortality = "~3%"
    elif score == 2:
        risk_category = "High"
        disposition = "Hospital admission required; consider ICU assessment"
        mortality = "~15%"
    else:
        risk_category = "Very High"
        disposition = "Hospital admission with ICU consideration; urgent assessment"
        mortality = "~40%"

    return {
        "score": score,
        "risk_category": risk_category,
        "disposition": disposition,
        "estimated_30_day_mortality": mortality,
        "details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="CRB-65 Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data from EHR
        data = await get_patient_data(args.patient_id, manager)

        # Validate required fields
        missing = []
        if "age" not in data:
            missing.append("age")
        if "respiratory_rate" not in data:
            missing.append("respiratory_rate")
        if "systolic_bp" not in data:
            missing.append("systolic_bp")
        if "diastolic_bp" not in data:
            missing.append("diastolic_bp")

        if missing:
            print(f"ERROR: Missing required data fields: {', '.join(missing)}")
            sys.exit(1)

        # Calculate CRB-65 score
        result = calculate_crb65(
            age=data["age"],
            respiratory_rate=data["respiratory_rate"],
            systolic_bp=data["systolic_bp"],
            diastolic_bp=data["diastolic_bp"],
            confusion=data.get("confusion", False)
        )

        # Output results
        print("=" * 60)
        print("CRB-65 Score for Pneumonia Severity")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("Component Scores:")
        for component, info in result["details"].items():
            label = component.replace("_", " ").title()
            print(f"  {label}: {info['value']} -> {info['point']} point ({info['reason']})")
        print()
        print(f"Total CRB-65 Score: {result['score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Estimated 30-Day Mortality: {result['estimated_30_day_mortality']}")
        print(f"Disposition: {result['disposition']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
