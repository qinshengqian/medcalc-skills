#!/usr/bin/env python3
"""
Metabolic Syndrome (IDF) Calculator

Assesses metabolic syndrome using the International Diabetes Federation (IDF)
2006 consensus criteria, requiring central obesity plus at least two additional
cardiometabolic risk factors.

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


def extract_sql_rows(raw_result: str) -> list:
    """Extract the actual result rows from the nested SQL result format."""
    parsed = json.loads(raw_result)
    # Handle nested format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            # If result is a list of dicts, return it
            if isinstance(inner, list):
                return inner
            # If result is a string (e.g., 'No results returned'), return empty list
            return []
    # Fallback: return as-is if already a flat list of dicts
    return parsed


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all required patient data from the EHR database."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Get gender and ethnicity
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender, ethnicity FROM patient_information WHERE patient_id = '{patient_id}' LIMIT 1;"
        }
    )
    patient_info = extract_sql_rows(result)
    if not patient_info:
        await manager.cleanup()
        raise ValueError(f"Patient {patient_id} not found in patient_information")
    gender = patient_info[0].get("gender", "")
    ethnicity = patient_info[0].get("ethnicity") or ""

    # 2. Get vital signs (BP, height, weight)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT systolic_pressure, diastolic_pressure, height, weight, measure_time FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY measure_time DESC LIMIT 1;"
        }
    )
    vitals = extract_sql_rows(result)
    if not vitals:
        await manager.cleanup()
        raise ValueError(f"No vital signs found for patient {patient_id}")

    sbp = vitals[0].get("systolic_pressure")
    dbp = vitals[0].get("diastolic_pressure")
    height_cm = vitals[0].get("height")
    weight_kg = vitals[0].get("weight")

    # 3. Get lab results (fasting glucose, triglycerides, HDL)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, report_time FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (test_item_name ILIKE '%血糖%' OR test_item_name ILIKE '%葡萄糖%'
                     OR test_item_name ILIKE '%甘油三酯%' OR test_item_name ILIKE '%triglycer%'
                     OR test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%fasting%'
                     OR test_item_name ILIKE '%高密度脂蛋白%' OR test_item_name ILIKE '%HDL%')
                ORDER BY report_time DESC LIMIT 20;"""
        }
    )
    lab_results = extract_sql_rows(result)

    fasting_glucose = None
    triglycerides = None
    hdl = None

    for lab in lab_results:
        item_name = lab.get("test_item_name", "").lower()
        test_result = lab.get("test_result")
        try:
            val = float(test_result)
        except (TypeError, ValueError):
            continue

        if "glucose" in item_name or "fasting" in item_name or "血糖" in item_name or "葡萄糖" in item_name:
            if fasting_glucose is None:
                fasting_glucose = val
        elif "triglycer" in item_name or "甘油三酯" in item_name:
            if triglycerides is None:
                triglycerides = val
        elif "hdl" in item_name or "高密度脂蛋白" in item_name:
            if hdl is None:
                hdl = val

    # 4. Get waist circumference from examination report
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_findings, medical_history, intact_exam_report, exam_time FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (exam_findings ILIKE '%腰围%' OR exam_findings ILIKE '%waist%'
                     OR medical_history ILIKE '%腰围%' OR medical_history ILIKE '%waist%'
                     OR intact_exam_report ILIKE '%腰围%' OR intact_exam_report ILIKE '%waist%'
                     OR exam_item_name ILIKE '%physical%' OR exam_item_name ILIKE '%体格%')
                ORDER BY exam_time DESC LIMIT 5;"""
        }
    )
    exam_results = extract_sql_rows(result)

    waist_cm = None
    waist_raw = None
    waist_unit = None
    for exam in exam_results:
        # Search multiple fields for waist circumference
        text_fields = [
            exam.get("exam_findings", ""),
            exam.get("medical_history", ""),
            exam.get("intact_exam_report", ""),
        ]
        for findings in text_fields:
            if not findings:
                continue
            # Try to extract waist circumference from text
            patterns = [
                (r'[Ww]aist[^0-9]*(\d+(?:\.\d+)?)\s*cm', 'cm'),
                (r'腰围[^0-9]*(\d+(?:\.\d+)?)\s*cm', 'cm'),
                (r'[Ww]aist[^0-9]*(\d+(?:\.\d+)?)\s*in(?:ch)?', 'in'),
                (r'waist\s+circumference[^0-9]*(\d+(?:\.\d+)?)\s*in(?:ch)?', 'in'),
                (r'[Ww]aist[^0-9]*(\d+(?:\.\d+)?)', 'unknown'),
                (r'腰围[^0-9]*(\d+(?:\.\d+)?)', 'unknown'),
            ]
            for pattern, unit in patterns:
                match = re.search(pattern, findings)
                if match:
                    waist_raw = float(match.group(1))
                    waist_unit = unit
                    break
            if waist_raw is not None:
                break
        if waist_raw is not None:
            break

    # If not found in examination_report, try admission_record.physical_examination
    if waist_raw is None:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT physical_examination FROM admission_record
                    WHERE patient_id = '{patient_id}' AND is_valid = true
                    AND (physical_examination ILIKE '%waist%' OR physical_examination ILIKE '%腰围%')
                    ORDER BY admission_time DESC LIMIT 5;"""
            }
        )
        admit_results = extract_sql_rows(result)
        for admit in admit_results:
            phys_text = admit.get("physical_examination", "")
            patterns = [
                (r'[Ww]aist[^0-9]*(\d+(?:\.\d+)?)\s*cm', 'cm'),
                (r'腰围[^0-9]*(\d+(?:\.\d+)?)\s*cm', 'cm'),
                (r'[Ww]aist[^0-9]*(\d+(?:\.\d+)?)\s*in', 'in'),
                (r'[Ww]aist[^0-9]*(\d+(?:\.\d+)?)', 'unknown'),
                (r'腰围[^0-9]*(\d+(?:\.\d+)?)', 'unknown'),
            ]
            for pattern, unit in patterns:
                match = re.search(pattern, phys_text)
                if match:
                    waist_raw = float(match.group(1))
                    waist_unit = unit
                    break
            if waist_raw is not None:
                break

    # Convert to cm if needed
    if waist_raw is not None:
        if waist_unit == 'in':
            waist_cm = round(waist_raw * 2.54, 1)
        elif waist_unit == 'cm':
            waist_cm = waist_raw
        else:
            # Heuristic: if < 60 assume inches, else cm
            if waist_raw < 60:
                waist_cm = round(waist_raw * 2.54, 1)
            else:
                waist_cm = waist_raw

    # 5. Check for relevant medication orders (antihypertensives, lipid-lowering, glucose-lowering)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, order_type FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (order_name ILIKE '%降压%' OR order_name ILIKE '%降脂%'
                     OR order_name ILIKE '%降糖%' OR order_name ILIKE '%胰岛素%'
                     OR order_name ILIKE '%他汀%' OR order_name ILIKE '%贝特%'
                     OR order_name ILIKE '%statin%' OR order_name ILIKE '%fibrate%'
                     OR order_name ILIKE '%antihypertensive%' OR order_name ILIKE '%metformin%'
                     OR order_name ILIKE '%insulin%' OR order_name ILIKE '%glucose-lower%'
                     OR order_name ILIKE '%amlodipine%' OR order_name ILIKE '%lisinopril%'
                     OR order_name ILIKE '%losartan%' OR order_name ILIKE '%metoprolol%'
                     OR order_name ILIKE '%atorvastatin%' OR order_name ILIKE '%rosuvastatin%'
                     OR order_name ILIKE '%ezetimibe%' OR order_name ILIKE '%gemfibrozil%'
                     OR order_name ILIKE '%fenofibrate%' OR order_name ILIKE '%sitagliptin%'
                     OR order_name ILIKE '%glimepiride%' OR order_name ILIKE '%empagliflozin%')
                LIMIT 20;"""
        }
    )
    med_results = extract_sql_rows(result)

    on_antihypertensive = False
    on_lipid_lowering = False
    on_glucose_lowering = False

    antihypertensive_keywords = ["降压", "antihypertensive", "amlodipine", "lisinopril",
                                  "losartan", "metoprolol", "nifedipine", "valsartan",
                                  "captopril", "enalapril", "hydrochlorothiazide",
                                  "spironolactone", "carvedilol", "atenolol"]
    lipid_keywords = ["降脂", "他汀", "statin", "fibrate", "贝特", "ezetimibe",
                      "fenofibrate", "gemfibrozil", "atorvastatin", "rosuvastatin",
                      "simvastatin", "pravastatin", "niacin", "cholestyramine"]
    glucose_keywords = ["降糖", "胰岛素", "insulin", "metformin", "二甲双胍",
                        "glucose-lower", "sitagliptin", "glimepiride", "empagliflozin",
                        "glipizide", "glyburide", "pioglitazone", "liraglutide",
                        "semaglutide", "dulaglutide", "canagliflozin", "dapagliflozin"]

    for med in med_results:
        order_name = med.get("order_name", "").lower()
        if any(kw in order_name for kw in antihypertensive_keywords):
            on_antihypertensive = True
        if any(kw in order_name for kw in lipid_keywords):
            on_lipid_lowering = True
        if any(kw in order_name for kw in glucose_keywords):
            on_glucose_lowering = True

    # 6. Check for relevant diagnoses
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_code FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (diagnosis_name ILIKE '%高血压%' OR diagnosis_name ILIKE '%糖尿病%'
                     OR diagnosis_name ILIKE '%高脂血症%' OR diagnosis_name ILIKE '%血脂异常%'
                     OR diagnosis_name ILIKE '%hypertension%' OR diagnosis_name ILIKE '%diabetes%'
                     OR diagnosis_name ILIKE '%dyslipidemia%')
                LIMIT 10;"""
        }
    )
    diag_results = extract_sql_rows(result)

    diagnosed_hypertension = False
    diagnosed_diabetes = False
    diagnosed_dyslipidemia = False

    for diag in diag_results:
        dname = (diag.get("diagnosis_name") or "").lower()
        dcode = diag.get("diagnosis_code") or ""
        if "高血压" in dname or "hypertension" in dname or (dcode and dcode.startswith("I10")):
            diagnosed_hypertension = True
        if "糖尿病" in dname or "diabetes" in dname or (dcode and dcode.startswith("E1")):
            diagnosed_diabetes = True
        if "高脂血症" in dname or "血脂异常" in dname or "dyslipidemia" in dname or (dcode and dcode.startswith("E78")):
            diagnosed_dyslipidemia = True

    await manager.cleanup()

    return {
        "gender": gender,
        "ethnicity": ethnicity,
        "sbp": float(sbp) if sbp else None,
        "dbp": float(dbp) if dbp else None,
        "height_cm": float(height_cm) if height_cm else None,
        "weight_kg": float(weight_kg) if weight_kg else None,
        "fasting_glucose": fasting_glucose,
        "triglycerides": triglycerides,
        "hdl": hdl,
        "waist_cm": waist_cm,
        "on_antihypertensive": on_antihypertensive,
        "on_lipid_lowering": on_lipid_lowering,
        "on_glucose_lowering": on_glucose_lowering,
        "diagnosed_hypertension": diagnosed_hypertension,
        "diagnosed_diabetes": diagnosed_diabetes,
        "diagnosed_dyslipidemia": diagnosed_dyslipidemia,
    }


def calculate_metabolic_syndrome_idf(data: dict) -> dict:
    """
    Calculate Metabolic Syndrome using IDF 2006 criteria.

    IDF requires:
    1. Central obesity (waist circumference >= ethnicity/gender-specific threshold) - MANDATORY
    2. Plus at least 2 of the following 4 criteria:
       a. Elevated triglycerides (>= 150 mg/dL or on treatment)
       b. Reduced HDL (< 40 mg/dL males, < 50 mg/dL females, or on treatment)
       c. Elevated BP (SBP >= 130 or DBP >= 85 mmHg, or on antihypertensive treatment)
       d. Elevated fasting glucose (>= 100 mg/dL or on treatment or diagnosed T2DM)
    """

    gender = data["gender"]
    ethnicity = data.get("ethnicity", "")

    # Determine waist circumference threshold based on ethnicity and gender
    # South Asian / Chinese / Japanese use lower thresholds
    lower_threshold_ethnicities = ["south asian", "chinese", "japanese", "asian", "南亚", "中国", "日本", "亚洲"]

    if any(e in ethnicity.lower() for e in lower_threshold_ethnicities):
        waist_threshold = 90 if gender == "Male" else 80
    else:
        # Europid / Other / Unknown
        waist_threshold = 94 if gender == "Male" else 80

    # Criterion 1: Central Obesity (mandatory)
    waist_cm = data.get("waist_cm")
    if waist_cm is not None:
        central_obesity = waist_cm >= waist_threshold
    else:
        central_obesity = None  # Cannot determine

    # Criterion 2a: Elevated Triglycerides
    triglycerides = data.get("triglycerides")
    on_lipid_lowering = data.get("on_lipid_lowering", False)
    diagnosed_dyslipidemia = data.get("diagnosed_dyslipidemia", False)

    if triglycerides is not None:
        elevated_triglycerides = (triglycerides >= 150) or on_lipid_lowering
    elif on_lipid_lowering or diagnosed_dyslipidemia:
        elevated_triglycerides = True
    else:
        elevated_triglycerides = None

    # Criterion 2b: Reduced HDL
    hdl = data.get("hdl")
    hdl_threshold = 40 if gender == "Male" else 50

    if hdl is not None:
        reduced_hdl = (hdl < hdl_threshold) or on_lipid_lowering
    elif on_lipid_lowering or diagnosed_dyslipidemia:
        reduced_hdl = True
    else:
        reduced_hdl = None

    # Criterion 2c: Elevated Blood Pressure
    sbp = data.get("sbp")
    dbp = data.get("dbp")
    on_antihypertensive = data.get("on_antihypertensive", False)
    diagnosed_hypertension = data.get("diagnosed_hypertension", False)

    if sbp is not None and dbp is not None:
        elevated_bp = (sbp >= 130) or (dbp >= 85) or on_antihypertensive
    elif on_antihypertensive or diagnosed_hypertension:
        elevated_bp = True
    else:
        elevated_bp = None

    # Criterion 2d: Elevated Fasting Glucose
    fasting_glucose = data.get("fasting_glucose")
    on_glucose_lowering = data.get("on_glucose_lowering", False)
    diagnosed_diabetes = data.get("diagnosed_diabetes", False)

    if fasting_glucose is not None:
        elevated_glucose = (fasting_glucose >= 100) or on_glucose_lowering or diagnosed_diabetes
    elif on_glucose_lowering or diagnosed_diabetes:
        elevated_glucose = True
    else:
        elevated_glucose = None

    # Count additional criteria met
    additional_criteria = [elevated_triglycerides, reduced_hdl, elevated_bp, elevated_glucose]
    criteria_met = [c for c in additional_criteria if c is True]
    criteria_none = [c for c in additional_criteria if c is None]
    criteria_met_count = len(criteria_met)

    # Determine metabolic syndrome
    if central_obesity is True and criteria_met_count >= 2:
        metabolic_syndrome = "Yes"
    elif central_obesity is True and criteria_met_count < 2 and len(criteria_none) == 0:
        metabolic_syndrome = "No"
    elif central_obesity is False:
        metabolic_syndrome = "No"
    else:
        metabolic_syndrome = "Cannot determine - missing data"

    return {
        "patient_id": data.get("patient_id", "N/A"),
        "gender": gender,
        "ethnicity": ethnicity or "Other/Unknown",
        "waist_cm": waist_cm,
        "waist_threshold_cm": waist_threshold,
        "central_obesity": central_obesity,
        "triglycerides_mg_dL": triglycerides,
        "elevated_triglycerides": elevated_triglycerides,
        "hdl_mg_dL": hdl,
        "hdl_threshold_mg_dL": hdl_threshold,
        "reduced_hdl": reduced_hdl,
        "sbp_mmHg": sbp,
        "dbp_mmHg": dbp,
        "elevated_blood_pressure": elevated_bp,
        "fasting_glucose_mg_dL": fasting_glucose,
        "elevated_fasting_glucose": elevated_glucose,
        "criteria_met_count": criteria_met_count,
        "additional_criteria_needed": 2,
        "metabolic_syndrome": metabolic_syndrome,
    }


async def main():
    parser = argparse.ArgumentParser(description="Metabolic Syndrome (IDF) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data
    data = await get_patient_data(patient_id)
    data["patient_id"] = patient_id

    # Calculate metabolic syndrome
    result = calculate_metabolic_syndrome_idf(data)

    # Print results
    print("=" * 60)
    print("METABOLIC SYNDROME (IDF) ASSESSMENT")
    print("=" * 60)
    print(f"Patient ID:              {result['patient_id']}")
    print(f"Gender:                  {result['gender']}")
    print(f"Ethnicity:               {result['ethnicity']}")
    print()
    print("--- CRITERIA EVALUATION ---")
    print(f"Waist Circumference:     {result['waist_cm']} cm (threshold: >= {result['waist_threshold_cm']} cm)")
    print(f"  Central Obesity:       {'YES' if result['central_obesity'] else 'NO' if result['central_obesity'] is False else 'Unknown'}")
    print()
    print(f"Triglycerides:           {result['triglycerides_mg_dL']} mg/dL (threshold: >= 150 mg/dL)")
    print(f"  Elevated Triglycerides: {'YES' if result['elevated_triglycerides'] else 'NO' if result['elevated_triglycerides'] is False else 'Unknown'}")
    print()
    print(f"HDL Cholesterol:         {result['hdl_mg_dL']} mg/dL (threshold: < {result['hdl_threshold_mg_dL']} mg/dL for {result['gender']})")
    print(f"  Reduced HDL:           {'YES' if result['reduced_hdl'] else 'NO' if result['reduced_hdl'] is False else 'Unknown'}")
    print()
    print(f"Blood Pressure:          {result['sbp_mmHg']}/{result['dbp_mmHg']} mmHg (threshold: SBP >= 130 or DBP >= 85 mmHg)")
    print(f"  Elevated BP:           {'YES' if result['elevated_blood_pressure'] else 'NO' if result['elevated_blood_pressure'] is False else 'Unknown'}")
    print()
    print(f"Fasting Glucose:         {result['fasting_glucose_mg_dL']} mg/dL (threshold: >= 100 mg/dL)")
    print(f"  Elevated Glucose:      {'YES' if result['elevated_fasting_glucose'] else 'NO' if result['elevated_fasting_glucose'] is False else 'Unknown'}")
    print()
    print("--- SUMMARY ---")
    print(f"Central Obesity (Mandatory): {'Met' if result['central_obesity'] else 'Not Met' if result['central_obesity'] is False else 'Unknown'}")
    print(f"Additional Criteria Met:     {result['criteria_met_count']} of 4 (need >= 2)")
    print(f"Metabolic Syndrome (IDF):    {result['metabolic_syndrome']}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())