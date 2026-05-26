#!/usr/bin/env python3
"""
ADAPT Protocol for Cardiac Event Risk Calculator

Assesses chest pain patients at 2 hours for risk of major cardiac event (30-day)
using serial troponins, ECG, and TIMI-derived clinical features.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for troponin
    troponin_query = f"""
    SELECT test_item_name, test_result, normal_high, abnormal_flag, report_time, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%troponin%' OR test_item_name ILIKE '%hs-cTn%')
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY report_time ASC
    """
    troponin_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": troponin_query}
    )

    # Query ECG examination reports
    ecg_query = f"""
    SELECT exam_findings, exam_conclusion, exam_time, medical_history
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%electrocardiogram%' OR exam_type ILIKE '%ECG%')
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY exam_time ASC
    """
    ecg_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ecg_query}
    )

    # Query examination reports for medical history and demographics
    exam_query = f"""
    SELECT patient_age, medical_history, exam_type
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY exam_time DESC
    LIMIT 5
    """
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query diagnoses for comorbidities
    dx_query = f"""
    SELECT diagnosis_name, diagnosis_code, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY diagnosis_time DESC
    """
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": dx_query}
    )

    await manager.cleanup()

    return {
        "troponin": troponin_result,
        "ecg": ecg_result,
        "exam": exam_result,
        "diagnoses": dx_result
    }


def parse_sql_result(result) -> list:
    """Parse SQL query result into a list of dictionaries."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return json.loads(parsed[0]["result"]) if isinstance(parsed[0]["result"], str) else parsed[0]["result"]
                return parsed
            return parsed if isinstance(parsed, list) else []
        except (json.JSONDecodeError, TypeError):
            return []
    elif isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            try:
                return json.loads(result[0]["result"]) if isinstance(result[0]["result"], str) else result[0]["result"]
            except (json.JSONDecodeError, TypeError):
                return []
        return result
    return []


def assess_troponin(troponin_data: list) -> dict:
    """Assess if troponin is abnormal at 0h or 2h."""
    abnormal_troponin = False
    troponin_values = []

    for row in troponin_data:
        if isinstance(row, dict):
            test_name = row.get("test_item_name", "")
            test_result = row.get("test_result", "")
            normal_high = row.get("normal_high")
            abnormal_flag = row.get("abnormal_flag", "")
            report_time = row.get("report_time", "")

            if "troponin" in test_name.lower() or "hs-ctn" in test_name.lower():
                try:
                    value = float(test_result)
                    threshold = float(normal_high) if normal_high else None
                    is_abnormal = (
                        (threshold is not None and value > threshold) or
                        abnormal_flag in ["H", "HH", "C"]
                    )
                    troponin_values.append({
                        "time": report_time,
                        "value": value,
                        "threshold": threshold,
                        "is_abnormal": is_abnormal
                    })
                    if is_abnormal:
                        abnormal_troponin = True
                except (ValueError, TypeError):
                    pass

    return {
        "abnormal_troponin_0h_or_2h": abnormal_troponin,
        "troponin_values": troponin_values
    }


def assess_ecg(ecg_data: list) -> dict:
    """Assess if ischemic changes are present on ECG."""
    ischemic_ecg = False
    ecg_reports = []

    ischemia_keywords = [
        "st-segment depression", "st depression", "st-segment elevation",
        "st elevation", "st depression", "ischemia", "ischemic",
        "t-wave inversion", "twave inversion", "st deviation"
    ]

    for row in ecg_data:
        if isinstance(row, dict):
            findings = row.get("exam_findings", "").lower()
            conclusion = row.get("exam_conclusion", "").lower()
            exam_time = row.get("exam_time", "")

            has_ischemia = any(kw in findings or kw in conclusion for kw in ischemia_keywords)

            ecg_reports.append({
                "time": exam_time,
                "has_ischemic_changes": has_ischemia,
                "findings": row.get("exam_findings", "")
            })

            if has_ischemia:
                ischemic_ecg = True

    return {
        "ischemic_ecg_changes": ischemic_ecg,
        "ecg_reports": ecg_reports
    }


def count_timi_features(exam_data: list, dx_data: list, medical_history_text: str) -> dict:
    """Count TIMI-derived high-risk clinical features."""
    features = {}

    # 1. Age >= 65
    age = None
    for row in exam_data:
        if isinstance(row, dict):
            patient_age = row.get("patient_age")
            if patient_age is not None:
                try:
                    age = int(patient_age)
                    break
                except (ValueError, TypeError):
                    pass
    features["age_ge_65"] = age is not None and age >= 65

    # 2. >= 3 CAD risk factors
    # (hypertension, hypercholesterolemia, diabetes, family history of CAD, current smoker)
    risk_factor_count = 0
    risk_factors_found = []
    dx_names = " ".join([
        row.get("diagnosis_name", "") if isinstance(row, dict) else ""
        for row in dx_data
    ]).lower()
    history_lower = medical_history_text.lower()

    # Diabetes
    if "diabetes" in dx_names or "diabetes" in history_lower:
        risk_factor_count += 1
        risk_factors_found.append("diabetes")
    # Hypertension
    if "hypertension" in dx_names or "hypertension" in history_lower:
        risk_factor_count += 1
        risk_factors_found.append("hypertension")
    # Hypercholesterolemia
    if "hypercholesterol" in dx_names or "hypercholesterol" in history_lower or "hyperlipid" in dx_names:
        risk_factor_count += 1
        risk_factors_found.append("hypercholesterolemia")
    # Family history of CAD
    if "family history" in history_lower and ("cad" in history_lower or "coronary" in history_lower):
        risk_factor_count += 1
        risk_factors_found.append("family_history_cad")
    # Current smoker
    if "smoker" in history_lower or "smoking" in history_lower:
        risk_factor_count += 1
        risk_factors_found.append("current_smoker")

    features["cad_risk_factors_ge_3"] = risk_factor_count >= 3
    features["risk_factor_count"] = risk_factor_count
    features["risk_factors_found"] = risk_factors_found

    # 3. Known CAD (stenosis >= 50%)
    known_cad = False
    for row in dx_data:
        if isinstance(row, dict):
            dx_name = row.get("diagnosis_name", "").lower()
            if "coronary artery disease" in dx_name or "cad" in dx_name.split():
                known_cad = True
    # Check medical history for known CAD
    if "known prior obstructive cad" in history_lower or "known cad" in history_lower:
        known_cad = True
    if "no known prior obstructive cad" in history_lower or "no known cad" in history_lower:
        known_cad = False
    features["known_cad"] = known_cad

    # 4. Aspirin use in past 7 days
    aspirin_use = False
    if "aspirin" in history_lower:
        if "not on aspirin" in history_lower or "no aspirin" in history_lower:
            aspirin_use = False
        else:
            aspirin_use = True
    features["aspirin_use_7_days"] = aspirin_use

    # 5. Severe angina (>= 2 episodes in 24h or persisting discomfort)
    severe_angina = False
    if "persisting" in history_lower or "persistent" in history_lower:
        severe_angina = True
    if "crescendo" in history_lower or "worsening" in history_lower:
        severe_angia = True
    features["severe_angina"] = severe_angina

    # Count total
    timi_score = sum([
        features["age_ge_65"],
        features["cad_risk_factors_ge_3"],
        features["known_cad"],
        features["aspirin_use_7_days"],
        features["severe_angina"]
    ])
    features["timi_derived_score"] = timi_score

    return features


def calculate_adapt(troponin_assessment: dict, ecg_assessment: dict, timi_features: dict) -> dict:
    """Calculate ADAPT Protocol risk category."""
    abnormal_troponin = troponin_assessment["abnormal_troponin_0h_or_2h"]
    ischemic_ecg = ecg_assessment["ischemic_ecg_changes"]
    timi_score = timi_features["timi_derived_score"]

    # Low risk criteria:
    # 1. Troponin negative at 0h AND 2h
    # 2. No ischemic ECG changes
    # 3. TIMI-derived score < 3
    is_low_risk = (
        (not abnormal_troponin) and
        (not ischemic_ecg) and
        (timi_score < 3)
    )

    risk_category = "Low Risk" if is_low_risk else "Not Low Risk"

    if is_low_risk:
        interpretation = (
            "Patient meets ADAPT low-risk criteria: 0-0.3% risk of major cardiac event "
            "in 30 days. Consider discharge with close follow-up with primary care "
            "physician after negative 0h and 2h troponin testing."
        )
    else:
        reasons = []
        if abnormal_troponin:
            reasons.append("abnormal troponin at 0h and/or 2h")
        if ischemic_ecg:
            reasons.append("ischemic ECG changes")
        if timi_score >= 3:
            reasons.append(f"TIMI-derived score >= 3 (score = {timi_score})")
        interpretation = (
            f"Patient does NOT meet ADAPT low-risk criteria due to: {', '.join(reasons)}. "
            "Patient should be ruled out for myocardial infarction with serial ECGs "
            "and biomarkers and risk stratified as per normal chest pain guidelines."
        )

    return {
        "abnormal_troponin_0h_or_2h": abnormal_troponin,
        "ischemic_ecg_changes": ischemic_ecg,
        "timi_derived_features": timi_features,
        "timi_derived_score": timi_score,
        "is_low_risk": is_low_risk,
        "risk_category": risk_category,
        "interpretation": interpretation
    }


async def main(patient_id: str):
    """Main function to calculate ADAPT Protocol for a given patient."""
    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Parse SQL results
    troponin_data = parse_sql_result(data.get("troponin", []))
    ecg_data = parse_sql_result(data.get("ecg", []))
    exam_data = parse_sql_result(data.get("exam", []))
    dx_data = parse_sql_result(data.get("diagnoses", []))

    # Extract medical history text from exam reports
    medical_history_text = ""
    for row in exam_data:
        if isinstance(row, dict):
            mh = row.get("medical_history", "")
            if mh:
                medical_history_text += " " + mh

    # Also check ECG data for medical history
    for row in ecg_data:
        if isinstance(row, dict):
            mh = row.get("medical_history", "")
            if mh:
                medical_history_text += " " + mh

    # Perform assessments
    troponin_assessment = assess_troponin(troponin_data)
    ecg_assessment = assess_ecg(ecg_data)
    timi_features = count_timi_features(exam_data, dx_data, medical_history_text)

    # Calculate ADAPT risk
    result = calculate_adapt(troponin_assessment, ecg_assessment, timi_features)

    # Print results
    print("=" * 60)
    print("ADAPT Protocol for Cardiac Event Risk")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Troponin Assessment ---")
    print(f"Abnormal troponin at 0h or 2h: {result['abnormal_troponin_0h_or_2h']}")
    for tv in troponin_assessment.get("troponin_values", []):
        print(f"  Time: {tv['time']}, Value: {tv['value']}, "
              f"Threshold: {tv['threshold']}, Abnormal: {tv['is_abnormal']}")
    print()
    print("--- ECG Assessment ---")
    print(f"Ischemic ECG changes: {result['ischemic_ecg_changes']}")
    for er in ecg_assessment.get("ecg_reports", []):
        print(f"  Time: {er['time']}, Ischemic: {er['has_ischemic_changes']}")
    print()
    print("--- TIMI-Derived Clinical Features ---")
    print(f"Age >= 65: {result['timi_derived_features']['age_ge_65']}")
    print(f">= 3 CAD risk factors: {result['timi_derived_features']['cad_risk_factors_ge_3']} "
          f"(count: {result['timi_derived_features'].get('risk_factor_count', 'N/A')}, "
          f"found: {result['timi_derived_features'].get('risk_factors_found', [])})")
    print(f"Known CAD (stenosis >= 50%): {result['timi_derived_features']['known_cad']}")
    print(f"Aspirin use in past 7 days: {result['timi_derived_features']['aspirin_use_7_days']}")
    print(f"Severe angina: {result['timi_derived_features']['severe_angina']}")
    print(f"TIMI-derived score: {result['timi_derived_score']}")
    print()
    print("--- ADAPT Risk Category ---")
    print(f"Low Risk: {result['is_low_risk']}")
    print(f"Risk Category: {result['risk_category']}")
    print()
    print("Interpretation:")
    print(result['interpretation'])
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="ADAPT Protocol for Cardiac Event Risk Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
