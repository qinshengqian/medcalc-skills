#!/usr/bin/env python3
"""
Modified SAD PERSONS Scale Calculator

Assesses suicide risk based on 10 demographic, clinical, and social factors.
Each item is scored 1 if present, 0 if absent. Total score 0-10.

Risk stratification:
  0-4: Low risk
  5-6: Medium risk
  7-10: High risk
"""

import argparse
import os
import asyncio
import json
import re

from mymcp.manager import MCPManager


def parse_mcp_result(raw, single=True):
    """Parse MCP SQL query result into usable data."""
    if isinstance(raw, str):
        data = json.loads(raw)
    else:
        data = raw

    # Handle the nested structure: [{'sql_id': 0, 'result': [...]}]
    rows = []
    if isinstance(data, list) and len(data) > 0:
        entry = data[0]
        if isinstance(entry, dict) and 'result' in entry:
            rows = entry['result'] if isinstance(entry['result'], list) else []
        elif isinstance(entry, dict):
            rows = data
        else:
            rows = data
    elif isinstance(data, dict) and 'result' in data:
        rows = data['result'] if isinstance(data['result'], list) else []
    elif isinstance(data, list):
        rows = data

    if single:
        return rows[0] if isinstance(rows, list) and rows else {}
    return rows if isinstance(rows, list) else []


def is_negated(text, keyword):
    """Check if a keyword occurrence in text is negated.
    Looks for negation words within a window before the keyword.
    """
    negation_patterns = [
        r'no\s+', r'not\s+', r'denies?\s+', r'denied\s+', r'without\s+',
        r'absent\s+', r'absence\s+(of\s+)?', r'negative\s+for\s+',
        r'no\s+history\s+of\s+', r'no\s+evidence\s+of\s+'
    ]
    for match in re.finditer(re.escape(keyword), text, re.IGNORECASE):
        start = match.start()
        prefix = text[max(0, start - 60):start].lower()
        for pat in negation_patterns:
            if re.search(pat, prefix):
                return True
    return False


def keyword_present(text, keywords):
    """Check if any non-negated keyword is present in the text."""
    for kw in keywords:
        if kw.lower() in text.lower():
            if not is_negated(text, kw):
                return True
    return False


async def get_patient_data(patient_id):
    """Retrieve all necessary patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Patient information: gender, marriage_status
    pi_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender, marriage_status FROM patient_information WHERE patient_id = '{patient_id}' LIMIT 1;"
        }
    )
    patient_info = parse_mcp_result(pi_result, single=True)

    # 2. Examination report: age, exam_findings, exam_conclusion, intact_exam_report
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_age, patient_age_unit, medical_history, exam_findings, exam_conclusion, intact_exam_report, clinic_diag_name FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY exam_time DESC LIMIT 1;"
        }
    )
    exam_info = parse_mcp_result(exam_result, single=True)

    # 3. Diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name, diagnosis_code FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY diagnosis_time DESC;"
        }
    )
    diag_info = parse_mcp_result(diag_result, single=False)

    # 4. Admission record: personal_history, present_illness
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT personal_history, past_medical_history, present_illness, document_content FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1;"
        }
    )
    admit_info = parse_mcp_result(admit_result, single=True)

    await manager.cleanup()

    return {
        "patient_info": patient_info,
        "exam_info": exam_info,
        "diag_info": diag_info,
        "admit_info": admit_info,
    }


def calculate_modified_sad_persons(data):
    """
    Calculate the Modified SAD PERSONS Scale score.

    S - Male sex
    A - Age < 20 or > 49
    D - Depression or Hopelessness
    P - Previous Suicide Attempts
    E - Excessive Alcohol or Drug Use
    R - Rational Thinking Loss / Psychosis
    S - Separated, Divorced, or Widowed
    O - Organized Suicide Plan
    N - No (Lack of) Social Supports
    S - Stated Future Intent to Harm Self
    """
    patient_info = data.get("patient_info", {})
    exam_info = data.get("exam_info", {})
    diag_info = data.get("diag_info", [])
    admit_info = data.get("admit_info", {})

    # Combine all text fields for keyword searching
    diag_names = " ".join([d.get("diagnosis_name", "") for d in diag_info if isinstance(d, dict)]).lower()
    diag_codes = " ".join([d.get("diagnosis_code", "") for d in diag_info if isinstance(d, dict)]).lower()
    medical_history = (exam_info.get("medical_history", "") or "").lower()
    exam_findings = (exam_info.get("exam_findings", "") or "").lower()
    exam_conclusion = (exam_info.get("exam_conclusion", "") or "").lower()
    intact_report = (exam_info.get("intact_exam_report", "") or "").lower()
    clinic_diag = (exam_info.get("clinic_diag_name", "") or "").lower()
    personal_history = (admit_info.get("personal_history", "") or "").lower()
    present_illness = (admit_info.get("present_illness", "") or "").lower()
    past_medical_history = (admit_info.get("past_medical_history", "") or "").lower()
    document_content = (admit_info.get("document_content", "") or "").lower()

    all_text = " ".join([
        diag_names, diag_codes, medical_history, exam_findings,
        exam_conclusion, intact_report, clinic_diag,
        personal_history, present_illness, past_medical_history,
        document_content
    ]).replace("/", " ")

    details = {}

    # S - Male sex
    gender = (patient_info.get("gender", "") or "").lower() if isinstance(patient_info, dict) else ""
    s_sex = 1 if gender == "male" else 0
    details["S (Male sex)"] = {"value": gender, "score": s_sex}

    # A - Age < 20 or > 49 years
    age = exam_info.get("patient_age") if isinstance(exam_info, dict) else None
    age_unit = (exam_info.get("patient_age_unit", "") or "").lower() if isinstance(exam_info, dict) else ""
    a_age = 0
    if age is not None and ("year" in age_unit or age_unit == ""):
        a_age = 1 if (int(age) < 20 or int(age) > 49) else 0
    details["A (Age <20 or >49)"] = {"value": f"{age} {age_unit}", "score": a_age}

    # D - Depression or Hopelessness
    # Diagnosis names are positive by definition; clinical text needs negation handling
    depression_keywords = ["depress", "hopeless", "major depressive", "mood disorder"]
    d_depression = 0
    if any(kw in diag_names for kw in depression_keywords):
        d_depression = 1
    elif keyword_present(all_text, depression_keywords):
        d_depression = 1
    details["D (Depression/Hopelessness)"] = {"value": d_depression == 1, "score": d_depression}

    # P - Previous Suicide Attempts
    attempt_keywords = ["prior suicide attempt", "previous suicide attempt",
                        "past suicide attempt", "history of suicide attempt",
                        "history of attempted suicide", "suicide attempt history",
                        "prior attempts", "previous attempts", "past attempts"]
    attempt_diag_keywords = ["suicide attempt", "attempted suicide"]
    p_attempts = 0
    if any(kw in diag_names for kw in attempt_diag_keywords):
        p_attempts = 1
    elif keyword_present(all_text, attempt_keywords):
        p_attempts = 1
    details["P (Previous Suicide Attempts)"] = {"value": p_attempts == 1, "score": p_attempts}

    # E - Excessive Alcohol or Drug Use
    substance_keywords = ["alcohol abuse", "alcohol dependence", "alcohol use disorder",
                          "substance abuse", "substance dependence", "substance use disorder",
                          "drug abuse", "drug dependence", "drug use disorder",
                          "excessive alcohol", "substance misuse",
                          "alcohol misuse", "drug misuse"]
    # Check for substance-related ICD-10 codes (F10-F19, excluding F17 tobacco)
    has_substance_code = any(
        d.get("diagnosis_code", "").startswith(("F10", "F11", "F12", "F14", "F15", "F16", "F18", "F19"))
        for d in diag_info if isinstance(d, dict)
    )
    e_substance = 0
    if has_substance_code:
        e_substance = 1
    elif keyword_present(all_text, substance_keywords):
        e_substance = 1
    details["E (Excessive Alcohol/Drug Use)"] = {"value": e_substance == 1, "score": e_substance}

    # R - Rational Thinking Loss / Psychosis
    psychosis_keywords = ["psychosis", "psychotic", "delusion", "hallucination",
                          "paranoia", "thought disorder", "disorganized thought"]
    # Check for psychotic disorder ICD-10 codes (F20-F29)
    has_psychosis_code = any(
        d.get("diagnosis_code", "").startswith("F2")
        for d in diag_info if isinstance(d, dict)
    )
    r_psychosis = 0
    if has_psychosis_code:
        r_psychosis = 1
    elif keyword_present(all_text, psychosis_keywords):
        r_psychosis = 1
    details["R (Rational Thinking Loss/Psychosis)"] = {"value": r_psychosis == 1, "score": r_psychosis}

    # S - Separated, Divorced, or Widowed
    marriage_status = (patient_info.get("marriage_status", "") or "").lower() if isinstance(patient_info, dict) else ""
    s_marital = 1 if any(status in marriage_status for status in ["separated", "divorced", "widowed"]) else 0
    details["S (Separated/Divorced/Widowed)"] = {"value": marriage_status, "score": s_marital}

    # O - Organized Suicide Plan
    plan_keywords = ["suicide plan", "planned suicide", "organized plan",
                     "specific plan", "detailed plan", "has a plan",
                     "method planned", "plan to harm", "plan to kill"]
    o_plan = 0
    if keyword_present(all_text, plan_keywords):
        o_plan = 1
    details["O (Organized Suicide Plan)"] = {"value": o_plan == 1, "score": o_plan}

    # N - No (Lack of) Social Supports
    no_support_keywords = ["no social support", "lack of social support", "lacks social",
                           "no support system", "isolated", "socially isolated",
                           "lives alone", "no family support", "no friend"]
    has_support_keywords = ["adequate social", "supportive partner", "good social support",
                            "close friend", "family support", "decent social support",
                            "social supports", "adequate supports"]
    n_no_support = 0
    if any(kw in all_text for kw in no_support_keywords):
        n_no_support = 1
    elif any(kw in all_text for kw in has_support_keywords):
        n_no_support = 0
    details["N (Lack of Social Supports)"] = {"value": n_no_support == 1, "score": n_no_support}

    # S - Stated Future Intent to Harm Self
    intent_keywords = ["intent to harm", "intent to die", "intends to",
                       "stated intent", "suicidal intent", "wants to die",
                       "plans to end", "intent to kill"]
    s_intent = 0
    if keyword_present(all_text, intent_keywords):
        s_intent = 1
    details["S (Stated Future Intent)"] = {"value": s_intent == 1, "score": s_intent}

    total_score = sum(v["score"] for v in details.values())

    if total_score <= 4:
        risk_level = "Low"
        action = "May discharge with outpatient follow-up"
    elif total_score <= 6:
        risk_level = "Medium"
        action = "Urgent psychiatric consultation; consider admission"
    else:
        risk_level = "High"
        action = "Psychiatric admission strongly recommended"

    return {
        "score": total_score,
        "risk_level": risk_level,
        "recommended_action": action,
        "item_details": details
    }


async def main(patient_id):
    data = await get_patient_data(patient_id)
    result = calculate_modified_sad_persons(data)

    print("=" * 60)
    print("Modified SAD PERSONS Scale Assessment")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Item Scores:")
    for item, info in result["item_details"].items():
        status = "\u2713" if info["score"] == 1 else "\u2717"
        print(f"  {status} {item}: {info['value']} -> Score {info['score']}")
    print()
    print(f"Total Score: {result['score']}/10")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Recommended Action: {result['recommended_action']}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Modified SAD PERSONS Scale Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
