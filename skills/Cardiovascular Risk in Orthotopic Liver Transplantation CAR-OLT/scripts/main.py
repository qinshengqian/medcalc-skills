#!/usr/bin/env python3
"""
CAR-OLT (Cardiovascular Risk in Orthotopic Liver Transplantation) Score Calculator

Predicts cardiovascular risk in orthotopic liver transplantation using a point-based scoring system.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def extract_rows(raw_result):
    """Extract rows from MCP SQL query result format."""
    if isinstance(raw_result, str):
        raw_result = json.loads(raw_result)
    if isinstance(raw_result, list) and len(raw_result) > 0:
        inner = raw_result[0]
        if isinstance(inner, dict) and "result" in inner:
            return inner["result"]
    return raw_result if isinstance(raw_result, list) else []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database for CAR-OLT calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics + age from visit
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.gender, p.ethnicity, p.birth_date,
                   v.patient_age, v.patient_age_unit
            FROM patient_information p
            LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
            ORDER BY v.admission_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    demographics = extract_rows(demo_result)

    # Query diagnoses for comorbidities
    diag_result = await manager.execute(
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
    diagnoses = extract_rows(diag_result)

    # Query admission record for personal history (working status, education)
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT personal_history, past_medical_history, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    admission = extract_rows(admit_result)

    # Query examination reports for additional comorbidity info
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_conclusion, medical_history, clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )
    exams = extract_rows(exam_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "diagnoses": diagnoses,
        "admission": admission,
        "exams": exams
    }


def parse_comorbidities(data: dict) -> dict:
    """Parse patient data to extract CAR-OLT input variables."""
    # === Extract demographics ===
    demos = data.get("demographics", [])
    sex = ""
    ethnicity = ""
    age = None
    if demos and len(demos) > 0:
        d = demos[0]
        sex = d.get("gender", "") or ""
        ethnicity = d.get("ethnicity", "") or ""
        age = d.get("patient_age")

    # === Collect all text for keyword search ===
    # Diagnoses
    diags = data.get("diagnoses", [])
    diag_names = [d.get("diagnosis_name", "") or "" for d in diags]
    diag_text = " ".join(diag_names).lower()

    # Admission record
    admit = data.get("admission", [])
    personal_history = ""
    past_medical_history = ""
    document_content = ""
    if admit and len(admit) > 0:
        a = admit[0]
        personal_history = (a.get("personal_history") or "").lower()
        past_medical_history = (a.get("past_medical_history") or "").lower()
        document_content = (a.get("document_content") or "").lower()

    # Examination reports
    exams = data.get("exams", [])
    exam_texts = []
    for e in exams:
        for field in ["exam_conclusion", "medical_history", "clinic_diag_name"]:
            val = e.get(field, "") or ""
            if val:
                exam_texts.append(val.lower())
    exam_text = " ".join(exam_texts)

    # Combined text for keyword matching
    combined_text = f"{diag_text} {personal_history} {past_medical_history} {document_content} {exam_text}"

    # === Helper to check negation before keyword ===
    import re
    def is_negated(text, keyword):
        """Check if a keyword appears in a non-negated context in the text.
        
        Uses a two-phase approach:
        1. Check a narrow window (40 chars) before the keyword for negation cues
        2. For short-window matches, verify with word-boundary awareness to avoid
           false matches like 'no' in 'nonalcoholic'
        """
        negation_patterns = [
            r'\bno\s+', r'\bno\s+known\s+', r'\bwithout\s+', r'\bdenies\s+',
            r'\bdenied\s+', r'\babsent\s+', r'\bno\s+history\s+of\s+',
            r'\bnegative\s+for\s+', r'\bnot\s+on\s+'
        ]
        pattern = re.compile(r'\b' + re.escape(keyword) + r'\b', re.IGNORECASE)
        for match in pattern.finditer(text):
            start = match.start()
            # Check the 100 characters before the keyword for negation cues
            window = 100
            preceding = text[max(0, start - window):start]
            negated = False
            for neg_pat in negation_patterns:
                if re.search(neg_pat, preceding, re.IGNORECASE):
                    negated = True
                    break
            if negated:
                continue  # This occurrence is negated; try next match
            return True  # Not negated, keyword IS present
        return False  # All occurrences negated or keyword not found

    # === Determine comorbidities from combined text ===
    atrial_fibrillation = any(
        is_negated(combined_text, kw)
        for kw in ["atrial fibrillation", "afib", "a. fib", "a-fib"]
    )
    pulmonary_hypertension = any(
        is_negated(combined_text, kw)
        for kw in ["pulmonary hypertension", "portopulmonary"]
    )
    heart_failure = any(
        is_negated(combined_text, kw)
        for kw in ["heart failure", "cardiac failure", "chf", "congestive heart"]
    )
    hypertension = any(
        is_negated(combined_text, kw)
        for kw in ["hypertension"]
    )
    diabetes = any(
        is_negated(combined_text, kw)
        for kw in ["diabetes", "diabetic", "type 2 diabetes", "type ii diabetes"]
    )
    hcc = any(
        is_negated(combined_text, kw)
        for kw in ["hepatocellular carcinoma", "hcc"]
    )
    respiratory_failure_ventilator = any(
        is_negated(combined_text, kw)
        for kw in ["respiratory failure on ventilator", "ventilator", "mechanical ventilation"]
    )

    # === Determine working status ===
    working_status = "Not working for income"  # default for hospitalized cirrhotic patients
    if "working for income" in personal_history and "not working" not in personal_history:
        working_status = "Working for income"
    elif "not working" in personal_history or "unemployed" in personal_history:
        working_status = "Not working for income"
    elif "working" in document_content and "not working" not in document_content:
        working_status = "Working for income"

    # === Determine education level ===
    education_level = "≤ High school/unknown"  # default
    if "college" in combined_text or "university" in combined_text or "graduate" in combined_text:
        education_level = "College+"
    elif "≤ high school" in combined_text or "high school" in personal_history:
        education_level = "≤ High school/unknown"

    # === Map race ===
    race = "Others"
    if ethnicity:
        eth_lower = ethnicity.lower()
        if "white" in eth_lower:
            race = "White"
        elif "black" in eth_lower:
            race = "Black"

    return {
        "sex": sex,
        "age": age,
        "race": race,
        "working_status": working_status,
        "education_level": education_level,
        "atrial_fibrillation": atrial_fibrillation,
        "respiratory_failure_ventilator": respiratory_failure_ventilator,
        "pulmonary_hypertension": pulmonary_hypertension,
        "hcc": hcc,
        "hypertension": hypertension,
        "diabetes": diabetes,
        "heart_failure": heart_failure,
    }


def calculate_car_olt(inputs: dict) -> dict:
    """Calculate the CAR-OLT score based on input variables."""
    score = 0
    details = []

    # Sex
    sex = inputs.get("sex", "")
    if sex.lower() in ["women", "female"]:
        score += 1
        details.append("Sex (Women): +1")
    else:
        details.append("Sex (Men): 0")

    # Age
    age = inputs.get("age")
    if age is not None:
        try:
            age = int(age)
        except (ValueError, TypeError):
            age = None
    if age is not None:
        if age < 45:
            details.append(f"Age ({age}, <45): 0")
        elif 45 <= age <= 49:
            score -= 6
            details.append(f"Age ({age}, 45-49): -6")
        elif 50 <= age <= 54:
            score -= 4
            details.append(f"Age ({age}, 50-54): -4")
        elif 55 <= age <= 59:
            score += 2
            details.append(f"Age ({age}, 55-59): +2")
        elif 60 <= age <= 64:
            score += 5
            details.append(f"Age ({age}, 60-64): +5")
        else:
            score += 8
            details.append(f"Age ({age}, ≥65): +8")
    else:
        details.append("Age: unknown (0)")

    # Race
    race = inputs.get("race", "Others")
    if race == "White":
        score += 7
        details.append("Race (White): +7")
    elif race == "Black":
        score += 10
        details.append("Race (Black): +10")
    else:
        details.append("Race (Others): 0")

    # Working status
    working = inputs.get("working_status", "Not working for income")
    if working == "Not working for income":
        score += 10
        details.append("Working status (Not working for income): +10")
    else:
        details.append("Working status (Working for income): 0")

    # Education level
    education = inputs.get("education_level", "≤ High school/unknown")
    if education == "≤ High school/unknown":
        score += 5
        details.append("Education level (≤ High school/unknown): +5")
    else:
        details.append("Education level (College+): 0")

    # Atrial fibrillation
    afib = inputs.get("atrial_fibrillation", False)
    if afib:
        score += 25
        details.append("Atrial fibrillation (Yes): +25")
    else:
        details.append("Atrial fibrillation (No): 0")

    # Respiratory failure on ventilator
    resp_fail = inputs.get("respiratory_failure_ventilator", False)
    if resp_fail:
        score += 13
        details.append("Respiratory failure on ventilator (Yes): +13")
    else:
        details.append("Respiratory failure on ventilator (No): 0")

    # Pulmonary hypertension
    phtn = inputs.get("pulmonary_hypertension", False)
    if phtn:
        score += 9
        details.append("Pulmonary hypertension (Yes): +9")
    else:
        details.append("Pulmonary hypertension (No): 0")

    # HCC
    hcc = inputs.get("hcc", False)
    if not hcc:
        score += 6
        details.append("HCC (No): +6")
    else:
        details.append("HCC (Yes): 0")

    # Hypertension
    htn = inputs.get("hypertension", False)
    if htn:
        score += 4
        details.append("Hypertension (Yes): +4")
    else:
        details.append("Hypertension (No): 0")

    # Diabetes
    dm = inputs.get("diabetes", False)
    if dm:
        score += 4
        details.append("Diabetes (Yes): +4")
    else:
        details.append("Diabetes (No): 0")

    # Heart failure
    hf = inputs.get("heart_failure", False)
    if hf:
        score += 7
        details.append("Heart failure (Yes): +7")
    else:
        details.append("Heart failure (No): 0")

    return {
        "score": score,
        "details": details
    }


async def main():
    parser = argparse.ArgumentParser(
        description="CAR-OLT Score Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()

    # Retrieve patient data
    data = await get_patient_data(args.patient_id)

    # Parse comorbidities
    inputs = parse_comorbidities(data)

    # Calculate score
    result = calculate_car_olt(inputs)

    # Output
    print(f"CAR-OLT Score: {result['score']}")
    print("\nScoring Breakdown:")
    for detail in result["details"]:
        print(f"  {detail}")
    print(f"\nTotal CAR-OLT Score: {result['score']}")


if __name__ == "__main__":
    asyncio.run(main())