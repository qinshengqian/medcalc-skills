#!/usr/bin/env python3
"""
DIPSS/DIPSS Plus Calculator for Myelofibrosis

Calculates the Dynamic International Prognostic Scoring System (DIPSS)
and DIPSS Plus scores for patients with primary myelofibrosis.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the raw result from MCP postgres_executor into a list of row dicts."""
    if raw_result is None:
        return []
    # The result may be a string or already parsed
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    elif isinstance(raw_result, list):
        parsed = raw_result
    else:
        return []

    # The postgres_executor returns format: [{"sql_id": 0, "result": [...]}]
    rows = []
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
        else:
            rows = parsed
    return rows


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient age from visit_inpatient
    age_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )

    age = None
    age_rows = parse_sql_result(age_raw)
    if age_rows and len(age_rows) > 0:
        row = age_rows[0]
        age = row.get("patient_age")
        if row.get("patient_age_unit") == "years" and age is not None:
            age = int(age)

    # Get laboratory results
    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, comment
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        }
    )

    labs = {}
    lab_comments = {}
    lab_rows = parse_sql_result(lab_raw)
    for row in lab_rows:
        item_name = row.get("test_item_name", "").lower()
        result_val = row.get("test_result")
        comment = row.get("comment", "") or ""
        if "hemoglobin" in item_name:
            try:
                labs["hemoglobin"] = float(result_val) if result_val else None
            except (ValueError, TypeError):
                labs["hemoglobin"] = None
            lab_comments["hemoglobin"] = comment
        elif "white blood cell" in item_name or "wbc" in item_name:
            try:
                labs["wbc"] = float(result_val) if result_val else None
            except (ValueError, TypeError):
                labs["wbc"] = None
        elif "platelet" in item_name:
            try:
                labs["platelets"] = float(result_val) if result_val else None
            except (ValueError, TypeError):
                labs["platelets"] = None
        elif "blast" in item_name:
            try:
                labs["blasts"] = float(result_val) if result_val else None
            except (ValueError, TypeError):
                labs["blasts"] = None

    # Check transfusion dependency from diagnosis
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    transfusion_dependent = False
    diag_rows = parse_sql_result(diag_raw)
    for row in diag_rows:
        diag_name = row.get("diagnosis_name", "").lower()
        if "transfusion" in diag_name:
            transfusion_dependent = True
            break

    # Also check lab comments for transfusion dependency
    for key, comment in lab_comments.items():
        if "transfusion" in comment.lower():
            transfusion_dependent = True
            break

    # Check order records for transfusion
    order_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND (order_name ILIKE '%transfus%' OR order_name ILIKE '%packed%'
                 OR order_name ILIKE '%red cell%' OR order_name ILIKE '%PRBC%')
            """
        }
    )

    order_rows = parse_sql_result(order_raw)
    if order_rows and len(order_rows) > 0:
        transfusion_dependent = True

    # Get examination reports for cytogenetics and constitutional symptoms
    exam_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_findings, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    karyotype_info = ""
    constitutional_symptoms = False
    exam_rows = parse_sql_result(exam_raw)
    for row in exam_rows:
        exam_type = row.get("exam_type", "").lower()
        findings = row.get("exam_findings", "") or ""
        conclusion = row.get("exam_conclusion", "") or ""
        med_history = row.get("medical_history", "") or ""

        if "cytogenetic" in exam_type or "karyotype" in exam_type:
            karyotype_info = (findings + " " + conclusion).lower()

        # Check for constitutional symptoms in findings, conclusion, and medical history
        combined_text = (findings + " " + conclusion + " " + med_history).lower()
        symptom_keywords = ["night sweat", "drenching night sweat", "fever", "weight loss", "constitutional"]
        for kw in symptom_keywords:
            if kw in combined_text:
                constitutional_symptoms = True

    await manager.cleanup()

    return {
        "age": age,
        "hemoglobin": labs.get("hemoglobin"),
        "wbc": labs.get("wbc"),
        "blasts": labs.get("blasts"),
        "platelets": labs.get("platelets"),
        "transfusion_dependent": transfusion_dependent,
        "karyotype_info": karyotype_info,
        "constitutional_symptoms": constitutional_symptoms,
    }


def calculate_dipss(data: dict) -> dict:
    """Calculate DIPSS and DIPSS Plus scores."""

    # DIPSS scoring (5 variables, each worth 1 point)
    dipss_points = 0
    details = {}

    # Age > 65 years
    age = data.get("age")
    age_present = age is not None and age > 65
    if age_present:
        dipss_points += 1
    details["age_gt_65"] = {
        "value": age,
        "criterion_met": age_present,
        "points": 1 if age_present else 0,
    }

    # Hemoglobin < 10 g/dL
    hgb = data.get("hemoglobin")
    hgb_present = hgb is not None and hgb < 10
    if hgb_present:
        dipss_points += 1
    details["hemoglobin_lt_10"] = {
        "value": hgb,
        "criterion_met": hgb_present,
        "points": 1 if hgb_present else 0,
    }

    # WBC > 25,000/uL
    wbc = data.get("wbc")
    wbc_present = wbc is not None and wbc > 25
    if wbc_present:
        dipss_points += 1
    details["wbc_gt_25k"] = {
        "value": wbc,
        "criterion_met": wbc_present,
        "points": 1 if wbc_present else 0,
    }

    # Peripheral blood blasts >= 1%
    blasts = data.get("blasts")
    blasts_present = blasts is not None and blasts >= 1
    if blasts_present:
        dipss_points += 1
    details["blasts_gte_1pct"] = {
        "value": blasts,
        "criterion_met": blasts_present,
        "points": 1 if blasts_present else 0,
    }

    # Constitutional symptoms
    const_present = data.get("constitutional_symptoms", False)
    if const_present:
        dipss_points += 1
    details["constitutional_symptoms"] = {
        "value": const_present,
        "criterion_met": const_present,
        "points": 1 if const_present else 0,
    }

    # DIPSS Plus additional variables
    plus_points = 0

    # Platelet count < 100 x10^9/L
    plt = data.get("platelets")
    plt_present = plt is not None and plt < 100
    if plt_present:
        plus_points += 1
    details["platelets_lt_100"] = {
        "value": plt,
        "criterion_met": plt_present,
        "points": 1 if plt_present else 0,
    }

    # Red cell transfusion dependency
    transfusion = data.get("transfusion_dependent", False)
    if transfusion:
        plus_points += 1
    details["transfusion_dependent"] = {
        "value": transfusion,
        "criterion_met": transfusion,
        "points": 1 if transfusion else 0,
    }

    # Unfavorable karyotype
    karyotype_info = data.get("karyotype_info", "")
    unfavorable_patterns = ["-7", "7q-", "i(17q)", "inv(3)", "3q21", "12p-", "11q23"]
    unfavorable_present = any(pattern in karyotype_info for pattern in unfavorable_patterns)
    # Also check for "monosomal karyotype" or "complex karyotype" as unfavorable
    if "monosomal" in karyotype_info or "complex" in karyotype_info:
        unfavorable_present = True
    if unfavorable_present:
        plus_points += 1
    details["unfavorable_karyotype"] = {
        "value": karyotype_info if karyotype_info else "Not available",
        "criterion_met": unfavorable_present,
        "points": 1 if unfavorable_present else 0,
    }

    # Total scores
    dipss_plus_points = dipss_points + plus_points

    # Risk stratification based on DIPSS Plus
    if dipss_plus_points <= 1:
        risk_category = "Low"
        median_survival = "Not reached (>11 years)"
    elif dipss_plus_points <= 3:
        risk_category = "Intermediate-1"
        median_survival = "~6.5 years"
    elif dipss_plus_points <= 5:
        risk_category = "Intermediate-2"
        median_survival = "~2.9 years"
    else:
        risk_category = "High"
        median_survival = "~1.3 years"

    return {
        "dipss_score": dipss_points,
        "dipss_plus_score": dipss_plus_points,
        "risk_category": risk_category,
        "median_survival": median_survival,
        "details": details,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="DIPSS/DIPSS Plus Calculator for Myelofibrosis"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Calculate DIPSS/DIPSS Plus
    result = calculate_dipss(data)

    # Print results
    print("=" * 60)
    print("DIPSS/DIPSS Plus Calculator for Myelofibrosis")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Variable Assessment ---")
    for var_name, var_info in result["details"].items():
        met_str = "YES" if var_info["criterion_met"] else "NO"
        print(f"  {var_name}: value={var_info['value']}, met={met_str}, points={var_info['points']}")
    print()
    print("--- Results ---")
    print(f"  DIPSS Score: {result['dipss_score']}")
    print(f"  DIPSS Plus Score: {result['dipss_plus_score']}")
    print(f"  Risk Category: {result['risk_category']}")
    print(f"  Median Overall Survival: {result['median_survival']}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())