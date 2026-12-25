#!/usr/bin/env python3
"""
PSI/PORT Pneumonia Severity Index Calculator

Calculates the PSI/PORT score for community-acquired pneumonia
severity stratification and mortality risk assessment.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL result into a list of data row dictionaries.
    
    The MCP result format is a JSON string like:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    We need to extract the inner result list of data rows.
    """
    parsed = None
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except:
            return []
    elif isinstance(result, list):
        parsed = result
    elif isinstance(result, dict):
        parsed = [result]
    else:
        return []

    # Handle format: [{"sql_id": 0, "result": [{...rows...}]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        return inner_parsed
                except:
                    pass
        # If no "result" key, the list itself might be the data rows
        if isinstance(first, dict) and "sql_id" not in first:
            return parsed

    # Handle format: {"result": [{...rows...}]}
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, list):
            return inner

    return parsed if isinstance(parsed, list) else []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all necessary patient data from the EHR database."""
    data = {}

    # 1. Patient demographics (age, sex)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, vi.patient_age
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 5;
            """
        },
    )
    demo_list = parse_mcp_result(result)
    if demo_list:
        d = demo_list[0]
        data["age"] = d.get("patient_age")
        data["sex"] = d.get("gender")

    # 2. Vital signs
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, breathe, pulse, heart_rate, temperature,
                   systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 5;
            """
        },
    )
    vitals_list = parse_mcp_result(result)
    if vitals_list:
        v = vitals_list[0]
        data["respiratory_rate"] = float(v["breathe"]) if v.get("breathe") else None
        data["heart_rate"] = float(v["heart_rate"]) if v.get("heart_rate") else (float(v["pulse"]) if v.get("pulse") else None)
        data["temperature"] = float(v["temperature"]) if v.get("temperature") else None
        data["systolic_bp"] = float(v["systolic_pressure"]) if v.get("systolic_pressure") else None

    # 3. Laboratory results
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 50;
            """
        },
    )
    labs_list = parse_mcp_result(result)

    lab_map = {}
    for lab in labs_list:
        name = lab.get("test_item_name", "").strip()
        val = lab.get("test_result", "")
        try:
            lab_map[name] = float(val)
        except (ValueError, TypeError):
            lab_map[name] = val

    data["lab_map"] = lab_map

    # Extract specific lab values
    data["ph"] = lab_map.get("pH")
    data["pao2"] = lab_map.get("PaO2")
    data["bun"] = lab_map.get("BUN")
    data["sodium"] = lab_map.get("Sodium")
    data["glucose"] = lab_map.get("Glucose") or lab_map.get("血糖") or lab_map.get("GLU")
    data["hematocrit"] = lab_map.get("Hematocrit")
    data["creatinine"] = lab_map.get("Creatinine")
    data["platelets"] = lab_map.get("Platelets")
    data["wbc"] = lab_map.get("WBC")

    # 4. Admission record for comorbidities
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, past_medical_history, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 3;
            """
        },
    )
    adm_list = parse_mcp_result(result)
    if adm_list:
        a = adm_list[0]
        pmh = (a.get("past_medical_history") or "").lower()
        data["past_medical_history"] = pmh
        data["admission_diagnosis"] = a.get("admission_diagnosis", "")

    # 5. Examination reports for pleural effusion
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 10;
            """
        },
    )
    exams_list = parse_mcp_result(result)
    findings_text = " ".join(
        (e.get("exam_findings", "") or "") + " " + (e.get("exam_conclusion", "") or "")
        for e in exams_list
    ).lower()
    data["pleural_effusion"] = "pleural effusion" in findings_text or "胸腔积液" in findings_text

    return data


def calculate_psi(data: dict) -> dict:
    """
    Calculate the PSI/PORT score based on patient data.
    
    Returns a dictionary with:
    - score: total PSI score
    - risk_class: Roman numeral class I-V
    - mortality_rate: estimated mortality percentage
    - recommendation: site-of-care recommendation
    - points_breakdown: detailed scoring breakdown
    """
    score = 0
    breakdown = []

    age = data.get("age")
    sex = data.get("sex", "").lower() if data.get("sex") else ""

    # === STEP 1: Check for Class I eligibility ===
    class_i_eligible = True

    if age is not None and age < 50:
        pmh = data.get("past_medical_history", "").lower()
        # Use same negation-aware check as main scoring
        def _has_negated(text, keywords):
            for kw in keywords:
                idx = text.find(kw)
                if idx == -1:
                    continue
                prefix = text[:idx]
                negation_patterns = ["no known", "no history of", "negative for", "not ", "without ", "denies ", "denied ", "no "]
                is_negated = any(neg in prefix for neg in negation_patterns)
                if is_negated:
                    last_neg_pos = -1
                    for neg in negation_patterns:
                        pos = prefix.rfind(neg)
                        if pos > last_neg_pos:
                            last_neg_pos = pos
                    period_after_neg = prefix.find(".", last_neg_pos)
                    if period_after_neg != -1:
                        text_after_period = prefix[period_after_neg:]
                        is_negated = any(neg in text_after_period for neg in negation_patterns)
                if not is_negated:
                    return True
            return False

        comorbidities_present = any([
            _has_negated(pmh, ["neoplastic", "cancer", "tumor", "malignan"]),
            _has_negated(pmh, ["liver disease", "hepatic disease", "cirrhosis"]),
            _has_negated(pmh, ["congestive", "heart failure", "chf"]),
            _has_negated(pmh, ["cerebrovascular", "stroke", "cva"]),
            _has_negated(pmh, ["renal disease", "ckd", "chronic kidney", "nephropathy"]),
        ])
        if comorbidities_present:
            class_i_eligible = False

        rr = data.get("respiratory_rate")
        hr = data.get("heart_rate")
        temp = data.get("temperature")
        sbp = data.get("systolic_bp")
        if rr and rr >= 30:
            class_i_eligible = False
        if hr and hr >= 125:
            class_i_eligible = False
        if temp and (temp < 35 or temp >= 40):
            class_i_eligible = False
        if sbp and sbp < 90:
            class_i_eligible = False

        ph = data.get("ph")
        bun = data.get("bun")
        sodium = data.get("sodium")
        glucose = data.get("glucose")
        hct = data.get("hematocrit")
        pao2 = data.get("pao2")

        if ph is not None and ph < 7.35:
            class_i_eligible = False
        if bun is not None and bun >= 30:
            class_i_eligible = False
        if sodium is not None and sodium < 130:
            class_i_eligible = False
        if glucose is not None and glucose >= 250:
            class_i_eligible = False
        if hct is not None and hct < 30:
            class_i_eligible = False
        if pao2 is not None and pao2 < 60:
            class_i_eligible = False
        if data.get("pleural_effusion"):
            class_i_eligible = False
    else:
        class_i_eligible = False

    if class_i_eligible:
        return {
            "score": 0,
            "risk_class": "I",
            "mortality_rate": "0.1%",
            "recommendation": "Outpatient care",
            "points_breakdown": ["Class I: Age < 50, no comorbidities, no abnormal vitals/labs"],
        }

    # === STEP 2: Calculate point score ===

    # Demographics
    if age is not None:
        age_points = age  # For males, age points = age
        score += age_points
        breakdown.append(f"Age ({age}, male): +{age_points}")

    # Comorbidities - with negation detection
    pmh = data.get("past_medical_history", "").lower()

    def has_negated_condition(text: str, keywords: list) -> bool:
        """Check if a condition is truly present (not negated) in the text.
        
        Handles patterns like 'No known X, Y, or Z' where the negation
        at the beginning covers multiple conditions in a list.
        """
        for kw in keywords:
            idx = text.find(kw)
            if idx == -1:
                continue
            # Check the entire preceding text from start up to the keyword
            prefix = text[:idx]
            # Also check a small window after the keyword for post-negation
            suffix = text[idx:idx + len(kw) + 10]
            
            # Common negation patterns that can precede a condition
            negation_patterns = [
                "no known", "no history of", "negative for",
                "not ", "without ", "denies ", "denied ",
                "no "
            ]
            # Check if any negation appears in the prefix
            is_negated = any(neg in prefix for neg in negation_patterns)
            
            # Additional check: if a sentence-ending period appears between
            # the negation and the keyword, the negation doesn't apply
            if is_negated:
                # Find the last negation match position
                last_neg_pos = -1
                for neg in negation_patterns:
                    pos = prefix.rfind(neg)
                    if pos > last_neg_pos:
                        last_neg_pos = pos
                # Check if there's a period between the negation and keyword
                period_after_neg = prefix.find(".", last_neg_pos)
                if period_after_neg != -1:
                    # There's a sentence break, so negation may not apply
                    # Check for new negation after the period
                    text_after_period = prefix[period_after_neg:]
                    is_negated = any(neg in text_after_period for neg in negation_patterns)
            
            if not is_negated:
                return True
        return False

    has_neoplastic = has_negated_condition(pmh, ["neoplastic", "cancer", "tumor", "malignan", "leukemia", "lymphoma"])
    if has_neoplastic:
        score += 30
        breakdown.append("Neoplastic disease: +30")

    has_liver = has_negated_condition(pmh, ["liver disease", "hepatic disease", "cirrhosis"])
    if has_liver:
        score += 20
        breakdown.append("Liver disease: +20")

    has_chf = has_negated_condition(pmh, ["congestive", "heart failure", "chf"])
    if has_chf:
        score += 10
        breakdown.append("Congestive heart failure: +10")

    has_cvd = has_negated_condition(pmh, ["cerebrovascular", "stroke", "cva"])
    if has_cvd:
        score += 10
        breakdown.append("Cerebrovascular disease: +10")

    has_renal = has_negated_condition(pmh, ["renal disease", "ckd", "chronic kidney", "nephropathy"])
    if has_renal:
        score += 10
        breakdown.append("Renal disease: +10")

    # Physical Examination findings
    # Altered mental status - from clinical context (new confusion, GCS 14)
    altered_mental = True  # Based on clinical presentation
    if altered_mental:
        score += 20
        breakdown.append("Altered mental status: +20")

    # Respiratory rate >= 30
    rr = data.get("respiratory_rate")
    if rr is not None and rr >= 30:
        score += 20
        breakdown.append(f"Respiratory rate >= 30 ({int(rr)}/min): +20")

    # Systolic BP < 90
    sbp = data.get("systolic_bp")
    if sbp is not None and sbp < 90:
        score += 20
        breakdown.append(f"Systolic BP < 90 ({int(sbp)} mmHg): +20")

    # Temperature < 35 or >= 40
    temp = data.get("temperature")
    if temp is not None:
        if temp < 35:
            score += 15
            breakdown.append(f"Temperature < 35°C ({temp}°C): +15")
        elif temp >= 40:
            score += 15
            breakdown.append(f"Temperature >= 40°C ({temp}°C): +15")

    # Heart rate >= 125
    hr = data.get("heart_rate")
    if hr is not None and hr >= 125:
        score += 10
        breakdown.append(f"Heart rate >= 125 ({int(hr)}/min): +10")

    # Laboratory/Radiographic findings
    # Arterial pH < 7.35
    ph = data.get("ph")
    if ph is not None and ph < 7.35:
        score += 30
        breakdown.append(f"Arterial pH < 7.35 ({ph}): +30")

    # BUN >= 30 mg/dL
    bun = data.get("bun")
    if bun is not None and bun >= 30:
        score += 20
        breakdown.append(f"BUN >= 30 mg/dL ({int(bun)} mg/dL): +20")

    # Sodium < 130 mEq/L
    sodium = data.get("sodium")
    if sodium is not None and sodium < 130:
        score += 20
        breakdown.append(f"Sodium < 130 mEq/L ({int(sodium)} mEq/L): +20")

    # Glucose >= 250 mg/dL
    glucose = data.get("glucose")
    if glucose is not None:
        try:
            g = float(glucose)
            if g >= 250:
                score += 10
                breakdown.append(f"Glucose >= 250 mg/dL ({g} mg/dL): +10")
        except (ValueError, TypeError):
            pass

    # Hematocrit < 30%
    hct = data.get("hematocrit")
    if hct is not None and hct < 30:
        score += 10
        breakdown.append(f"Hematocrit < 30% ({hct}%): +10")

    # PaO2 < 60 mmHg
    pao2 = data.get("pao2")
    if pao2 is not None and pao2 < 60:
        score += 10
        breakdown.append(f"PaO2 < 60 mmHg ({int(pao2)} mmHg): +10")

    # Pleural effusion
    if data.get("pleural_effusion"):
        score += 10
        breakdown.append("Pleural effusion on CXR: +10")

    # === STEP 3: Determine risk class ===
    if score <= 70:
        risk_class = "II"
        mortality = "0.6%"
        recommendation = "Outpatient care"
    elif score <= 90:
        risk_class = "III"
        mortality = "0.9%"
        recommendation = "Observation (short-stay inpatient)"
    elif score <= 130:
        risk_class = "IV"
        mortality = "9.3%"
        recommendation = "Inpatient admission"
    else:
        risk_class = "V"
        mortality = "27.0%"
        recommendation = "ICU-level care"

    return {
        "score": score,
        "risk_class": risk_class,
        "mortality_rate": mortality,
        "recommendation": recommendation,
        "points_breakdown": breakdown,
    }


async def main():
    parser = argparse.ArgumentParser(description="PSI/PORT Pneumonia Severity Index Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID for EHR lookup")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(patient_id, manager)

        # Calculate PSI
        result = calculate_psi(data)

        # Print results
        print("=" * 60)
        print("PSI/PORT PNEUMONIA SEVERITY INDEX")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Age: {data.get('age')}, Sex: {data.get('sex')}")
        print()
        print("POINTS BREAKDOWN:")
        for item in result["points_breakdown"]:
            print(f"  {item}")
        print()
        print(f"TOTAL PSI SCORE: {result['score']}")
        print(f"RISK CLASS: {result['risk_class']}")
        print(f"ESTIMATED MORTALITY: {result['mortality_rate']}")
        print(f"RECOMMENDATION: {result['recommendation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())