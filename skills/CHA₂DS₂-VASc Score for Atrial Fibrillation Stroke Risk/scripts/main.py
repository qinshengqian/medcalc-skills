#!/usr/bin/env python3
"""
CHA₂DS₂-VASc Score Calculator for Atrial Fibrillation Stroke Risk

Calculates the CHA₂DS₂-VASc score based on patient data from the EHR database.
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant patient data from the EHR database."""
    data = {}

    # 1. Get patient demographics (gender, age)
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.gender, p.birth_date,
                   EXTRACT(YEAR FROM AGE(v.admission_time, p.birth_date)) AS age_from_dob,
                   v.patient_age, v.patient_age_unit
            FROM patient_information p
            LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
            ORDER BY v.admission_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    demo_parsed = json.loads(demo_result) if isinstance(demo_result, str) else demo_result
    # Handle nested structure: [{"sql_id": 0, "result": [...]}]
    if isinstance(demo_parsed, list) and len(demo_parsed) > 0 and "result" in demo_parsed[0]:
        demo_rows = demo_parsed[0]["result"]
    elif isinstance(demo_parsed, dict) and "result" in demo_parsed:
        demo_rows = demo_parsed["result"]
    else:
        demo_rows = demo_parsed if isinstance(demo_parsed, list) else []
    if demo_rows and len(demo_rows) > 0:
        row = demo_rows[0]
        if isinstance(row, dict):
            data["gender"] = row.get("gender", "")
            data["birth_date"] = row.get("birth_date")
            data["age"] = row.get("age_from_dob") or row.get("patient_age")

    # 2. Get diagnostic records for scoring conditions
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            """
        }
    )
    diag_parsed = json.loads(diag_result) if isinstance(diag_result, str) else diag_result
    if isinstance(diag_parsed, list) and len(diag_parsed) > 0 and "result" in diag_parsed[0]:
        diag_rows = diag_parsed[0]["result"]
    elif isinstance(diag_parsed, dict) and "result" in diag_parsed:
        diag_rows = diag_parsed["result"]
    else:
        diag_rows = diag_parsed if isinstance(diag_parsed, list) else []
    data["diagnoses"] = []
    if diag_rows:
        for row in diag_rows:
            if isinstance(row, dict):
                data["diagnoses"].append({
                    "name": row.get("diagnosis_name", ""),
                    "code": row.get("diagnosis_code", "")
                })
            elif isinstance(row, (list, tuple)):
                data["diagnoses"].append({
                    "name": row[0] if len(row) > 0 else "",
                    "code": row[1] if len(row) > 1 else ""
                })

    # 3. Get lab results for additional context (creatinine, hemoglobin)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND test_item_name IN ('Creatinine', 'eGFR', 'Hemoglobin', 'creatinine', 'eGFR', 'hemoglobin')
            ORDER BY report_time DESC
            """
        }
    )
    lab_parsed = json.loads(lab_result) if isinstance(lab_result, str) else lab_result
    if isinstance(lab_parsed, list) and len(lab_parsed) > 0 and "result" in lab_parsed[0]:
        lab_rows = lab_parsed[0]["result"]
    elif isinstance(lab_parsed, dict) and "result" in lab_parsed:
        lab_rows = lab_parsed["result"]
    else:
        lab_rows = lab_parsed if isinstance(lab_parsed, list) else []
    data["labs"] = {}
    if lab_rows:
        for row in lab_rows:
            if isinstance(row, dict):
                name = row.get("test_item_name", "")
                value = row.get("test_result", "")
                if name and name not in data["labs"]:
                    data["labs"][name] = value
            elif isinstance(row, (list, tuple)):
                name = row[0] if len(row) > 0 else ""
                value = row[1] if len(row) > 1 else ""
                if name and name not in data["labs"]:
                    data["labs"][name] = value

    return data


def has_condition(diagnoses: list, keywords: list, icd_codes: list = None) -> bool:
    """Check if any diagnosis matches the given keywords or ICD code prefixes."""
    for diag in diagnoses:
        name = diag.get("name", "").lower()
        code = diag.get("code", "")
        for kw in keywords:
            if kw.lower() in name:
                return True
        if icd_codes and code:
            for prefix in icd_codes:
                if code.startswith(prefix):
                    return True
    return False


def calculate_chads2_vasc(data: dict) -> dict:
    """Calculate the CHA₂DS₂-VASc score from patient data."""
    score = 0
    components = {}
    diagnoses = data.get("diagnoses", [])
    age = data.get("age")
    gender = data.get("gender", "")

    # Try to convert age to integer
    try:
        age = int(age) if age is not None else None
    except (ValueError, TypeError):
        age = None

    # C - Congestive Heart Failure / Left Ventricular Dysfunction
    chf = has_condition(diagnoses,
                         keywords=["heart failure", "cardiac failure", "congestive heart", "left ventricular dysfunction", "LVD", "心功能", "心力衰竭"],
                         icd_codes=["I50", "I42", "I43"])
    components["congestive_heart_failure"] = 1 if chf else 0
    score += components["congestive_heart_failure"]

    # H - Hypertension
    htn = has_condition(diagnoses,
                        keywords=["hypertension", "high blood pressure", "elevated blood pressure", "高血压"],
                        icd_codes=["I10", "I11", "I12", "I13", "I15"])
    components["hypertension"] = 1 if htn else 0
    score += components["hypertension"]

    # A₂ - Age ≥ 75 (2 points)
    age_ge_75 = age is not None and age >= 75
    components["age_75_or_older"] = 2 if age_ge_75 else 0
    score += components["age_75_or_older"]

    # D - Diabetes Mellitus
    dm = has_condition(diagnoses,
                       keywords=["diabetes", "diabetic", "diabetes mellitus", "糖尿病"],
                       icd_codes=["E10", "E11", "E12", "E13", "E14"])
    components["diabetes_mellitus"] = 1 if dm else 0
    score += components["diabetes_mellitus"]

    # S₂ - Stroke / TIA / Thromboembolism (2 points)
    stroke = has_condition(diagnoses,
                           keywords=["stroke", "transient ischemic attack", "transient ischaemic attack", "thromboembolism", "cerebral infarct", "cerebral infarction", "cerebrovascular accident", "脑卒中", "脑梗死"],
                           icd_codes=["I63", "I64", "I69", "G45"])
    components["stroke_tia_thromboembolism"] = 2 if stroke else 0
    score += components["stroke_tia_thromboembolism"]

    # V - Vascular Disease (prior MI, peripheral arterial disease, aortic plaque)
    vasc = has_condition(diagnoses,
                         keywords=["myocardial infarction", "peripheral arterial", "peripheral vascular", "aortic plaque", "aortic aneurysm", "coronary artery", "vascular disease", "心肌梗死", "外周动脉"],
                         icd_codes=["I21", "I22", "I25", "I70", "I71", "I73", "I74"])
    components["vascular_disease"] = 1 if vasc else 0
    score += components["vascular_disease"]

    # A - Age 65-74 (1 point)
    age_65_74 = age is not None and 65 <= age <= 74 and not age_ge_75
    components["age_65_to_74"] = 1 if age_65_74 else 0
    score += components["age_65_to_74"]

    # Sc - Sex Category (Female = 1 point)
    is_female = gender.lower() in ["female", "f", "女"]
    components["sex_category_female"] = 1 if is_female else 0
    score += components["sex_category_female"]

    # Determine annual stroke risk based on score
    # Risk table from Lip et al. 2010 (adjusted for men)
    stroke_risk_table = {
        0: 0.0,
        1: 1.3,
        2: 2.2,
        3: 3.2,
        4: 4.0,
        5: 6.7,
        6: 9.8,
        7: 9.6,
        8: 6.7,
        9: 15.2,
    }
    annual_stroke_risk = stroke_risk_table.get(score, None)

    # Determine recommendation
    if is_female:
        if score <= 1:
            recommendation = "Low risk: No antithrombotic therapy recommended."
        elif score == 2:
            recommendation = "Moderate risk: Consider anticoagulation therapy (Class IIa)."
        else:
            recommendation = "High risk: Anticoagulation therapy recommended (Class I)."
    else:
        if score == 0:
            recommendation = "Low risk: No antithrombotic therapy recommended."
        elif score == 1:
            recommendation = "Moderate risk: Consider anticoagulation therapy (Class IIa)."
        else:
            recommendation = "High risk: Anticoagulation therapy recommended (Class I)."

    return {
        "score": score,
        "components": components,
        "annual_stroke_risk_percent": annual_stroke_risk,
        "recommendation": recommendation,
        "patient_data": {
            "age": age,
            "gender": gender,
            "diagnoses_count": len(diagnoses),
            "labs": data.get("labs", {})
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="CHA₂DS₂-VASc Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(args.patient_id, manager)

        # Calculate CHA₂DS₂-VASc score
        result = calculate_chads2_vasc(data)

        # Print results
        print("=" * 60)
        print("CHA₂DS₂-VASc Score for Atrial Fibrillation Stroke Risk")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print(f"Age: {result['patient_data']['age']}")
        print(f"Gender: {result['patient_data']['gender']}")
        print()
        print("Score Components:")
        print(f"  C - Congestive Heart Failure:      {result['components']['congestive_heart_failure']} point(s)")
        print(f"  H - Hypertension:                  {result['components']['hypertension']} point(s)")
        print(f"  A₂ - Age ≥ 75:                     {result['components']['age_75_or_older']} point(s)")
        print(f"  D - Diabetes Mellitus:              {result['components']['diabetes_mellitus']} point(s)")
        print(f"  S₂ - Stroke/TIA/Thromboembolism:   {result['components']['stroke_tia_thromboembolism']} point(s)")
        print(f"  V - Vascular Disease:               {result['components']['vascular_disease']} point(s)")
        print(f"  A - Age 65-74:                      {result['components']['age_65_to_74']} point(s)")
        print(f"  Sc - Sex Category (Female):         {result['components']['sex_category_female']} point(s)")
        print()
        print(f"Total CHA₂DS₂-VASc Score: {result['score']}")
        print(f"Annual Stroke Risk: {result['annual_stroke_risk_percent']}%")
        print(f"Recommendation: {result['recommendation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
