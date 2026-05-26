#!/usr/bin/env python3
"""
Rockall Score for Upper GI Bleeding (Complete) Calculator

Calculates the complete Rockall Score incorporating both clinical
and endoscopic findings to predict rebleeding and mortality risk.
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of row dicts."""
    if result is None:
        return []

    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except:
                    return []
            result = inner
        elif "content" in result:
            content = result["content"]
            if isinstance(content, list) and len(content) > 0:
                text = content[0].get("text", "")
                try:
                    result = json.loads(text)
                except:
                    return []

    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict):
            if "result" in result[0] and "sql_id" in result[0]:
                rows = result[0]["result"]
                return rows if isinstance(rows, list) else []
            else:
                return result
        return []
    elif isinstance(result, dict):
        return [result]

    return []


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all required patient data from EHR database."""
    data = {}

    # 1. Get patient demographics
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, birth_date, gender
                      FROM patient_information
                      WHERE patient_id = '{patient_id}'"""
        }
    )
    rows = parse_mcp_result(result)
    if rows:
        data["birth_date"] = rows[0].get("birth_date")
        data["gender"] = rows[0].get("gender")

    # 1b. Fallback: Get patient age from visit_inpatient if birth_date is null
    if not data.get("birth_date"):
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, patient_age, patient_age_unit
                          FROM visit_inpatient
                          WHERE patient_id = '{patient_id}'
                          LIMIT 1"""
            }
        )
        rows = parse_mcp_result(result)
        if rows:
            data["patient_age"] = rows[0].get("patient_age")
            data["patient_age_unit"] = rows[0].get("patient_age_unit")

    # 1b. Get patient age from visit_inpatient (fallback if birth_date is null)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, patient_age, patient_age_unit
                      FROM visit_inpatient
                      WHERE patient_id = '{patient_id}'
                      LIMIT 1"""
        }
    )
    rows = parse_mcp_result(result)
    if rows:
        data["patient_age"] = rows[0].get("patient_age")
        data["patient_age_unit"] = rows[0].get("patient_age_unit")

    # 2. Get vital signs
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, heart_rate, systolic_pressure, diastolic_pressure, pulse
                      FROM vital_signs
                      WHERE patient_id = '{patient_id}'
                      ORDER BY measure_time DESC LIMIT 1"""
        }
    )
    rows = parse_mcp_result(result)
    if rows:
        data["heart_rate"] = rows[0].get("heart_rate")
        data["systolic_pressure"] = rows[0].get("systolic_pressure")
        data["diastolic_pressure"] = rows[0].get("diastolic_pressure")

    # 3. Get admission record
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, past_medical_history, present_illness, admission_diagnosis
                      FROM admission_record
                      WHERE patient_id = '{patient_id}'
                      LIMIT 1"""
        }
    )
    rows = parse_mcp_result(result)
    if rows:
        data["past_medical_history"] = rows[0].get("past_medical_history", "")
        data["present_illness"] = rows[0].get("present_illness", "")
        data["admission_diagnosis"] = rows[0].get("admission_diagnosis", "")

    # 4. Get endoscopy / examination report
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, exam_item_name, exam_findings, exam_conclusion
                      FROM examination_report
                      WHERE patient_id = '{patient_id}'
                      LIMIT 10"""
        }
    )
    rows = parse_mcp_result(result)
    if rows:
        data["examination_reports"] = rows

    # 5. Get diagnostic records
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, diagnosis_name, main_flag, diagnosis_class_name
                      FROM diagnostic_record
                      WHERE patient_id = '{patient_id}'
                      LIMIT 20"""
        }
    )
    rows = parse_mcp_result(result)
    if rows:
        data["diagnoses"] = rows

    # 6. Get relevant lab results
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, test_item_name, test_result, unit
                      FROM laboratory_result
                      WHERE patient_id = '{patient_id}'
                      AND (test_item_name ILIKE '%hemoglobin%' OR test_item_name ILIKE '%Hb%'
                           OR test_item_name ILIKE '%HGB%' OR test_item_name ILIKE '%albumin%'
                           OR test_item_name ILIKE '%ALB%' OR test_item_name ILIKE '%INR%'
                           OR test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%urea%'
                           OR test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%Cr%')
                      ORDER BY report_time DESC LIMIT 20"""
        }
    )
    rows = parse_mcp_result(result)
    if rows:
        data["lab_results"] = rows

    return data


def parse_number(value) -> float:
    """Extract numeric value from a string like '110 /min' or '105 mmHg'."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    import re
    match = re.search(r'[\d.]+', str(value))
    return float(match.group()) if match else 0.0


def calculate_age(birth_date_str: str) -> int:
    """Calculate age from birth date string."""
    if not birth_date_str:
        return 0
    try:
        birth_date = datetime.strptime(str(birth_date_str), "%Y-%m-%d")
        today = datetime.now()
        age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
        return age
    except:
        return 0


def score_age(age: int) -> int:
    """Score the age component."""
    if age < 60:
        return 0
    elif age < 80:
        return 1
    else:
        return 2


def score_shock(heart_rate: float, systolic_bp: float) -> int:
    """Score the shock/hemodynamic component."""
    if systolic_bp >= 100 and heart_rate < 100:
        return 0  # No shock
    elif systolic_bp >= 100 and heart_rate >= 100:
        return 1  # Tachycardia
    else:
        return 2  # Hypotension


def _is_negated(text: str, keyword: str) -> bool:
    """Check if a keyword is negated in the text (e.g., 'no heart failure')."""
    idx = text.find(keyword)
    if idx == -1:
        return False
    prefix_start = max(0, idx - 30)
    prefix = text[prefix_start:idx]
    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "negative for ", "no known ", "no history of "]
    for neg in negation_words:
        if neg in prefix:
            return True
    return False


def score_comorbidity(past_medical_history: str, diagnoses: list) -> int:
    """Score the comorbidity component based on past medical history and diagnoses."""
    pmh = (past_medical_history or "").lower()

    renal_failure_keywords = ["renal failure", "chronic kidney disease", "ckd", "esrd", "dialysis", "renal insufficiency"]
    liver_failure_keywords = ["liver failure", "cirrhosis", "hepatic failure", "portal hypertension", "esophageal varices"]
    malignancy_keywords = ["disseminated malignancy", "metastatic", "metastases", "advanced cancer"]
    cardiac_keywords = ["heart failure", "cardiac failure", "ischemic heart disease", "coronary artery disease", "chf", "cardiomyopathy"]

    # Check for renal failure, liver failure, disseminated malignancy -> Score 3
    for keyword in renal_failure_keywords + liver_failure_keywords + malignancy_keywords:
        if keyword in pmh and not _is_negated(pmh, keyword):
            return 3

    if diagnoses:
        for diag in (diagnoses if isinstance(diagnoses, list) else [diagnoses]):
            diag_name = (diag.get("diagnosis_name", "") or "").lower()
            for keyword in renal_failure_keywords + liver_failure_keywords + malignancy_keywords:
                if keyword in diag_name:
                    return 3

    # Check for heart failure, IHD, other major comorbidity -> Score 2
    for keyword in cardiac_keywords:
        if keyword in pmh and not _is_negated(pmh, keyword):
            return 2

    if diagnoses:
        for diag in (diagnoses if isinstance(diagnoses, list) else [diagnoses]):
            diag_name = (diag.get("diagnosis_name", "") or "").lower()
            for keyword in cardiac_keywords:
                if keyword in diag_name:
                    return 2

    return 0


def score_endoscopic_diagnosis(examination_reports: list) -> int:
    """Score the endoscopic diagnosis component."""
    if not examination_reports:
        return 1  # Default to "other diagnosis"

    for report in (examination_reports if isinstance(examination_reports, list) else [examination_reports]):
        findings = (report.get("exam_findings", "") or "").lower()
        conclusion = (report.get("exam_conclusion", "") or "").lower()
        combined = findings + " " + conclusion

        # Mallory-Weiss tear -> Score 0
        if "mallory-weiss" in combined or "mallory weiss" in combined:
            return 0

        # No lesion found -> Score 0 (be very specific to avoid false matches)
        if "no lesion" in combined or "no abnormality" in combined:
            return 0
        # Check if conclusion specifically says normal/none
        if "normal examination" in conclusion or "no finding" in conclusion:
            return 0

        # Upper GI malignancy -> Score 2
        malignancy_keywords = ["malignancy", "carcinoma", "cancer", "adenocarcinoma", "lymphoma", "sarcoma", "neoplasm", "tumor"]
        for keyword in malignancy_keywords:
            if keyword in combined:
                return 2

        # All other diagnoses (peptic ulcer, erosions, esophagitis, etc.) -> Score 1
        return 1

    return 1  # Default


def score_stigmata(examination_reports: list) -> int:
    """Score the stigmata of recent hemorrhage component based on endoscopic findings."""
    if not examination_reports:
        return 2  # Default if no report

    for report in (examination_reports if isinstance(examination_reports, list) else [examination_reports]):
        findings = (report.get("exam_findings", "") or "").lower()
        conclusion = (report.get("exam_conclusion", "") or "").lower()
        combined = findings + " " + conclusion

        # High risk stigmata -> Score 2
        high_risk_keywords = [
            "visible vessel", "adherent clot", "blood clot", "active bleeding",
            "active spurting", "oozing", "blood in", "sputting",
            "forrest i", "forrest ii a", "forrest ii b", "forrest ia", "forrest ib",
            "forrest ii", "stigmata"
        ]

        for keyword in high_risk_keywords:
            if keyword in combined:
                return 2

        # No stigmata / clean base / dark spot only -> Score 0
        low_risk_keywords = ["clean base", "clean-based", "dark spot", "flat spot", "no stigmata", "forrest iii"]
        # Only return 0 if no high risk keywords were found
        for keyword in low_risk_keywords:
            if keyword in combined:
                return 0

    return 0  # Default to no stigmata if unclear


def get_risk_category(score: int) -> tuple:
    """Determine risk category, rebleeding risk, and mortality risk based on score."""
    if score <= 2:
        return "Low", "< 5%", "< 1%"
    elif score <= 4:
        return "Moderate", "5-25%", "3-10%"
    else:
        return "High", "> 25%", "> 10%"


async def main(patient_id: str):
    """Main function to calculate the Complete Rockall Score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(patient_id, manager)

        # Calculate age (fallback to visit_inpatient patient_age if birth_date is null)
        age = 0
        if data.get("birth_date"):
            age = calculate_age(data.get("birth_date"))
        # Fallback: use patient_age from visit_inpatient if birth_date-based age is 0
        if age == 0 and data.get("patient_age") is not None:
            age_unit = (data.get("patient_age_unit") or "").lower()
            if "year" in age_unit:
                age = int(data["patient_age"])
            elif "month" in age_unit:
                age = 0  # Less than 1 year

        heart_rate = parse_number(data.get("heart_rate", 0))
        systolic_bp = parse_number(data.get("systolic_pressure", 0))

        age_score = score_age(age)
        shock_score = score_shock(heart_rate, systolic_bp)
        comorbidity_score = score_comorbidity(
            data.get("past_medical_history", ""),
            data.get("diagnoses", [])
        )
        endoscopic_diagnosis_score = score_endoscopic_diagnosis(
            data.get("examination_reports", [])
        )
        stigmata_score = score_stigmata(
            data.get("examination_reports", [])
        )

        total_score = age_score + shock_score + comorbidity_score + endoscopic_diagnosis_score + stigmata_score

        risk_category, rebleeding_risk, mortality_risk = get_risk_category(total_score)

        print("=" * 60)
        print("ROCKALL SCORE FOR UPPER GI BLEEDING (COMPLETE)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Age: {age} years")
        print(f"Heart Rate: {heart_rate} bpm")
        print(f"Systolic BP: {systolic_bp} mmHg")
        print(f"Past Medical History: {data.get('past_medical_history', 'N/A')}")
        print("-" * 60)
        print("COMPONENT SCORES:")
        print(f"  Age ({age} years):                    {age_score}")
        print(f"  Shock (HR={heart_rate}, SBP={systolic_bp}):      {shock_score}")
        print(f"  Comorbidity:                         {comorbidity_score}")
        print(f"  Endoscopic Diagnosis:                {endoscopic_diagnosis_score}")
        print(f"  Stigmata of Recent Hemorrhage:       {stigmata_score}")
        print("-" * 60)
        print(f"TOTAL ROCKALL SCORE: {total_score}")
        print(f"Risk Category: {risk_category}")
        print(f"Rebleeding Risk: {rebleeding_risk}")
        print(f"Mortality Risk: {mortality_risk}")
        print("=" * 60)

        if risk_category == "Low":
            print("RECOMMENDATION: Low risk. Early discharge with outpatient")
            print("follow-up may be appropriate.")
        elif risk_category == "Moderate":
            print("RECOMMENDATION: Moderate risk. Inpatient observation recommended;")
            print("floor admission usually sufficient.")
        else:
            print("RECOMMENDATION: High risk. Close monitoring needed; consider")
            print("ICU-level care; early endoscopic intervention if rebleeding occurs.")
            print("Extended observation period recommended before discharge.")

        return {
            "patient_id": patient_id,
            "age": age,
            "heart_rate": heart_rate,
            "systolic_bp": systolic_bp,
            "age_score": age_score,
            "shock_score": shock_score,
            "comorbidity_score": comorbidity_score,
            "endoscopic_diagnosis_score": endoscopic_diagnosis_score,
            "stigmata_score": stigmata_score,
            "total_rockall_score": total_score,
            "risk_category": risk_category,
            "rebleeding_risk": rebleeding_risk,
            "mortality_risk": mortality_risk
        }

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Complete Rockall Score for Upper GI Bleeding"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
