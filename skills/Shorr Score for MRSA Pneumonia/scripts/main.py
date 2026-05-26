#!/usr/bin/env python3
"""
Shorr Score for MRSA Pneumonia Calculator

Identifies pneumonia patients at low risk for MRSA to guide
empiric antibiotic selection.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


def _unwrap_mcp_rows(data):
    """Recursively unwrap MCP SQL result wrappers to get the actual data rows."""
    if isinstance(data, list):
        if len(data) > 0 and isinstance(data[0], dict) and "result" in data[0] and "sql_id" in data[0]:
            inner = data[0]["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(inner, list):
                return inner
            if inner is None:
                return []
            return [inner]
        return data
    if isinstance(data, dict):
        if "result" in data and "sql_id" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(inner, list):
                return inner
            if inner is None:
                return []
            return [inner]
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(inner, list):
                return inner
            if inner is None:
                return []
            return [inner]
        return [data]
    return []


def parse_mcp_result(result):
    """Parse MCP execution result into a Python list of data rows."""
    if result is None:
        return []
    if isinstance(result, str):
        result = result.strip()
        if not result:
            return []
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
        return _unwrap_mcp_rows(parsed)
    if isinstance(result, (list, dict)):
        return _unwrap_mcp_rows(result)
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    demographics = parse_mcp_result(demo_result)

    # Query diagnostic records for comorbidities
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    diagnoses = parse_mcp_result(dx_result)

    # Query admission records for healthcare exposure history
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, present_illness, document_content,
                   personal_history, admission_time, admission_dept_name,
                   admission_ward_name, visit_id
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            """
        },
    )
    admissions = parse_mcp_result(admit_result)

    # Query examination reports for additional context
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT medical_history, exam_findings, exam_conclusion,
                   patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    exams = parse_mcp_result(exam_result)

    # Query previous visit admission records for hospitalization within 90 days
    prev_hosp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, admission_time, admission_dept_name,
                   admission_ward_name, discharge_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            """
        },
    )
    prev_hospitalizations = parse_mcp_result(prev_hosp_result)

    # Query order records for prior IV antibiotics
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_class, order_type, drug_flag,
                   usage, order_begin_time, order_end_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY order_begin_time DESC
            """
        },
    )
    orders = parse_mcp_result(order_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "diagnoses": diagnoses,
        "admissions": admissions,
        "exams": exams,
        "prev_hospitalizations": prev_hospitalizations,
        "orders": orders,
    }


def extract_age(demographics: list, exams: list = None, admissions: list = None) -> int:
    """Extract patient age from demographics data."""
    # Try from birth_date in demographics
    if demographics:
        demo = demographics[0] if isinstance(demographics, list) else demographics
        birth_date = demo.get("birth_date")
        if birth_date:
            try:
                if isinstance(birth_date, str):
                    birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
                today = datetime.now().date()
                age = today.year - birth_date.year - (
                    (today.month, today.day) < (birth_date.month, birth_date.day)
                )
                return age
            except (ValueError, AttributeError):
                pass

    # Try from exam reports (patient_age field)
    if exams:
        for exam in exams:
            exam_age = exam.get("patient_age")
            if exam_age is not None:
                try:
                    return int(exam_age)
                except (ValueError, TypeError):
                    pass

    # Try from admission document content
    if admissions:
        for adm in admissions:
            doc = str(adm.get("document_content", ""))
            age_match = re.search(r"(\d{1,3})-year-old", doc)
            if age_match:
                try:
                    return int(age_match.group(1))
                except (ValueError, TypeError):
                    pass

    return None


def extract_gender(demographics: list) -> str:
    """Extract patient gender from demographics data."""
    if not demographics:
        return ""
    demo = demographics[0] if isinstance(demographics, list) else demographics
    return str(demo.get("gender", "")).strip().lower()


def check_cerebrovascular_disease(diagnoses: list, admissions: list, exams: list) -> bool:
    """Check for any cerebrovascular disease in patient records."""
    cv_keywords = [
        "cerebrovascular", "stroke", "cerebral infarct", "tia",
        "transient ischemic", "cerebral hemorrhage", "cerebrovascular accident",
        "cva", "intracerebral hemorrhage", "subarachnoid hemorrhage",
    ]
    all_text = ""

    for dx in (diagnoses or []):
        all_text += str(dx.get("diagnosis_name", "")).lower() + " "
        all_text += str(dx.get("diagnosis_code", "")).lower() + " "

    for adm in (admissions or []):
        all_text += str(adm.get("past_medical_history", "")).lower() + " "

    for exam in (exams or []):
        all_text += str(exam.get("medical_history", "")).lower() + " "

    # Check for negation patterns - handle comma-separated lists like
    # "No known chronic pulmonary, cardiac, cerebrovascular, liver, or chronic kidney disease"
    negation_patterns = [
        r"no\s+(known\s+)?[\w\s,]*cerebrovascular",
        r"no\s+(known\s+)?[\w\s,]*stroke",
        r"no\s+(history\s+of\s+)?[\w\s,]*cerebrovascular",
        r"no\s+(known\s+)?cerebrovascular\s+disease",
        r"without\s+[\w\s,]*cerebrovascular",
    ]
    for pattern in negation_patterns:
        if re.search(pattern, all_text):
            return False

    # Check for positive mentions - ensure it's not just part of a negated list
    # Look for affirmative mentions (e.g., "history of cerebrovascular", "cerebrovascular disease")
    positive_patterns = [
        r"history\s+of\s+cerebrovascular",
        r"cerebrovascular\s+disease",
        r"cerebrovascular\s+accident",
        r"(?:prior|previous|known)\s+stroke",
        r"(?:prior|previous|known)\s+tia",
        r"diagnosis.*(?:stroke|cerebral\s+infarct|cerebral\s+hemorrhage|subarachnoid)",
    ]
    for pattern in positive_patterns:
        if re.search(pattern, all_text):
            return True

    # Check diagnostic records specifically for CV disease codes
    for dx in (diagnoses or []):
        dx_code = str(dx.get("diagnosis_code", "")).upper()
        # ICD-10 codes for cerebrovascular diseases (I60-I69)
        if dx_code.startswith(("I60", "I61", "I62", "I63", "I64", "I65", "I66", "I67", "I68", "I69")):
            return True

    return False


def check_dementia(diagnoses: list, admissions: list, exams: list) -> bool:
    """Check for dementia in patient records."""
    dementia_keywords = ["dementia", "alzheimer", "vascular dementia",
                         "lewy body", "frontotemporal dementia"]
    all_text = ""

    for dx in (diagnoses or []):
        all_text += str(dx.get("diagnosis_name", "")).lower() + " "

    for adm in (admissions or []):
        all_text += str(adm.get("past_medical_history", "")).lower() + " "

    for exam in (exams or []):
        all_text += str(exam.get("medical_history", "")).lower() + " "

    return any(kw in all_text for kw in dementia_keywords)


def check_diabetes(diagnoses: list, admissions: list, exams: list) -> bool:
    """Check for diabetes mellitus in patient records."""
    dm_keywords = ["diabetes mellitus", "type 2 diabetes", "type 1 diabetes",
                   "diabetic", "dm2", "dm1"]
    all_text = ""

    for dx in (diagnoses or []):
        all_text += str(dx.get("diagnosis_name", "")).lower() + " "
        all_text += str(dx.get("diagnosis_code", "")).lower() + " "

    for adm in (admissions or []):
        all_text += str(adm.get("past_medical_history", "")).lower() + " "
        all_text += str(adm.get("document_content", "")).lower() + " "

    for exam in (exams or []):
        all_text += str(exam.get("medical_history", "")).lower() + " "

    # Avoid false positive from "diabetes" alone if negated
    negation_patterns = [
        r"no\s+(known\s+)?diabetes",
        r"no\s+history\s+of\s+diabetes",
        r"without\s+diabetes",
    ]
    for pattern in negation_patterns:
        if re.search(pattern, all_text):
            return False

    return any(kw in all_text for kw in dm_keywords)


def check_nursing_facility_exposure(admissions: list, exams: list) -> bool:
    """Check for nursing home, SNF, or LTAC exposure within 90 days."""
    nh_keywords = [
        "nursing home", "skilled nursing", "long term acute care",
        "ltac", "snf", "rehabilitation facility", "extended care",
        "long-term care", "assisted living",
    ]
    all_text = ""

    for adm in (admissions or []):
        all_text += str(adm.get("past_medical_history", "")).lower() + " "
        all_text += str(adm.get("personal_history", "")).lower() + " "
        all_text += str(adm.get("document_content", "")).lower() + " "

    for exam in (exams or []):
        all_text += str(exam.get("medical_history", "")).lower() + " "

    # Check for negation patterns first - handle phrases like:
    # "Not in long-term care", "No nursing home", "lives at home; independent"
    negation_patterns = [
        r"not\s+in\s+[\w\s-]*(?:nursing|care|facility|ltac|snf|living)",
        r"no\s+(?:known\s+)?[\w\s-]*(?:nursing\s+home|long.?term\s+care|snf|ltac|assisted\s+living)",
        r"no\s+(?:recent\s+)?[\w\s,]*(?:nursing\s+home|long.?term\s+care|snf|ltac)",
        r"lives\s+at\s+home",
        r"independent\s+(?:functional\s+)?status",
        r"not\s+in\s+(?:a\s+)?(?:nursing|long.?term|skilled|assisted)",
    ]
    for pattern in negation_patterns:
        if re.search(pattern, all_text):
            return False

    return any(kw in all_text for kw in nh_keywords)


def check_prior_iv_antibiotics_30d(admissions: list, exams: list, orders: list = None) -> bool:
    """Check for prior IV antibiotic therapy within 30 days."""
    all_text = ""

    for adm in (admissions or []):
        all_text += str(adm.get("past_medical_history", "")).lower() + " "
        all_text += str(adm.get("present_illness", "")).lower() + " "
        all_text += str(adm.get("document_content", "")).lower() + " "

    for exam in (exams or []):
        all_text += str(exam.get("medical_history", "")).lower() + " "

    # Check for negation patterns first - handle compound phrases like:
    # "No recent hospitalization or IV antibiotics"
    # "No recent hospitalization (≤90 days) or IV antibiotics (≤30–60 days)"
    negation_patterns = [
        r"no\s+recent\s+[\w\s,().–-]*(?:antibiotic|iv\s+antibiotic)",
        r"no\s+prior\s+[\w\s,().–-]*(?:antibiotic|iv\s+antibiotic)",
        r"no\s+(?:known\s+)?[\w\s,().–-]*(?:iv\s+antibiotic|antibiotic\s+therapy)",
        r"no\s+antibiotic\s+(?:use|exposure|therapy)",
        r"without\s+(?:recent\s+)?[\w\s,().–-]*(?:antibiotic|iv\s+antibiotic)",
        r"no\s+recent\s+antibiotic",
    ]
    for pattern in negation_patterns:
        if re.search(pattern, all_text):
            return False

    # Check for positive mentions
    abx_keywords = [
        "iv antibiotic", "intravenous antibiotic", "antibiotic therapy",
        "prior antibiotic", "recent antibiotic", "antibiotics within",
        "antibiotic exposure",
    ]
    for keyword in abx_keywords:
        if keyword in all_text:
            return True

    return False


def check_hospitalization_2days_90d(admissions: list, exams: list, prev_hospitalizations: list = None) -> bool:
    """Check for hospitalization for >=2 days within 90 days."""
    all_text = ""

    for adm in (admissions or []):
        all_text += str(adm.get("past_medical_history", "")).lower() + " "
        all_text += str(adm.get("present_illness", "")).lower() + " "
        all_text += str(adm.get("document_content", "")).lower() + " "

    for exam in (exams or []):
        all_text += str(exam.get("medical_history", "")).lower() + " "

    # Check for negation first
    negation_patterns = [
        r"no\s+recent\s+hospitalization",
        r"no\s+recent\s+hospitalisation",
        r"no\s+hospitalization\s+within",
        r"without\s+recent\s+hospitalization",
    ]
    for pattern in negation_patterns:
        if re.search(pattern, all_text):
            return False

    # Check for positive mentions
    hosp_keywords = [
        "recent hospitalization", "recent hospitalisation",
        "recently hospitalized", "recently hospitalised",
        "hospitalization within", "hospitalised within",
    ]
    for keyword in hosp_keywords:
        if keyword in all_text:
            return True

    # Check previous visit records for hospitalization dates within 90 days
    if prev_hospitalizations and len(prev_hospitalizations) > 1:
        current_visit_id = None
        current_admission_time = None
        if admissions:
            current_visit_id = admissions[0].get("visit_id") if admissions else None
            current_admission_time = admissions[0].get("admission_time") if admissions else None

        if current_admission_time:
            try:
                if isinstance(current_admission_time, str):
                    curr_dt = datetime.strptime(current_admission_time[:19], "%Y-%m-%d %H:%M:%S")
                else:
                    curr_dt = current_admission_time

                for prev in prev_hospitalizations:
                    if prev.get("visit_id") == current_visit_id:
                        continue
                    adm_time = prev.get("admission_time")
                    if adm_time:
                        try:
                            if isinstance(adm_time, str):
                                adm_dt = datetime.strptime(adm_time[:19], "%Y-%m-%d %H:%M:%S")
                            else:
                                adm_dt = adm_time
                            days_diff = (curr_dt - adm_dt).days
                            if 0 < days_diff <= 90:
                                return True
                        except (ValueError, TypeError):
                            pass
            except (ValueError, TypeError):
                pass

    return False


def check_icu_admission(admissions: list) -> bool:
    """Check for ICU admission on or before index culture."""
    icu_keywords = [
        "icu", "intensive care", "critical care", "micu",
        "sicu", "ccu", "cardiac care unit",
    ]

    for adm in (admissions or []):
        ward = str(adm.get("admission_ward_name", "")).lower()
        dept = str(adm.get("admission_dept_name", "")).lower()
        doc = str(adm.get("document_content", "")).lower()
        combined = ward + " " + dept + " " + doc
        for keyword in icu_keywords:
            if keyword in combined:
                return True
    return False


def calculate_shorr_score(
    age: int,
    gender: str,
    nursing_facility: bool,
    prior_iv_antibiotics: bool,
    hospitalization_2d_90d: bool,
    icu_admission: bool,
    cerebrovascular_disease: bool,
    dementia: bool,
    female_with_diabetes: bool,
) -> dict:
    """Calculate the Shorr Score for MRSA Pneumonia."""
    score = 0
    details = {}

    # Age 19-29 or >79 years
    age_criterion = (19 <= age <= 29) or (age > 79) if age is not None else False
    if age_criterion:
        score += 1
    details["age_19_29_or_over_79"] = {
        "value": age_criterion, "points": 1 if age_criterion else 0, "age": age
    }

    # Nursing home, SNF, or LTAC exposure within 90 days
    if nursing_facility:
        score += 1
    details["nursing_facility_exposure_90d"] = {
        "value": nursing_facility, "points": 1 if nursing_facility else 0
    }

    # Prior IV antibiotic therapy within 30 days
    if prior_iv_antibiotics:
        score += 1
    details["prior_iv_antibiotics_30d"] = {
        "value": prior_iv_antibiotics, "points": 1 if prior_iv_antibiotics else 0
    }

    # Hospitalization for >=2 days within 90 days
    if hospitalization_2d_90d:
        score += 2
    details["hospitalization_ge2days_90d"] = {
        "value": hospitalization_2d_90d, "points": 2 if hospitalization_2d_90d else 0
    }

    # ICU admission on or before index culture
    if icu_admission:
        score += 2
    details["icu_admission"] = {
        "value": icu_admission, "points": 2 if icu_admission else 0
    }

    # Any cerebrovascular disease prior to admission
    if cerebrovascular_disease:
        score += 1
    details["cerebrovascular_disease"] = {
        "value": cerebrovascular_disease, "points": 1 if cerebrovascular_disease else 0
    }

    # Dementia
    if dementia:
        score += 1
    details["dementia"] = {
        "value": dementia, "points": 1 if dementia else 0
    }

    # Female with diabetes mellitus
    if female_with_diabetes:
        score += 1
    details["female_with_diabetes"] = {
        "value": female_with_diabetes, "points": 1 if female_with_diabetes else 0
    }

    # Determine risk category
    if score <= 1:
        risk_category = "Low"
        risk_description = "Low risk for MRSA; consider routine antibiotic coverage without anti-MRSA agents."
    elif score <= 5:
        risk_category = "Intermediate"
        risk_description = "Intermediate risk for MRSA; consider MRSA coverage based on clinical context and local epidemiology."
    else:
        risk_category = "High"
        risk_description = "High risk for MRSA; strongly consider empiric anti-MRSA coverage."

    return {
        "shorr_score": score,
        "risk_category": risk_category,
        "risk_description": risk_description,
        "component_details": details,
    }


async def main_async(patient_id: str):
    """Main async function to compute the Shorr Score."""
    data = await fetch_patient_data(patient_id)

    demographics = data.get("demographics", [])
    diagnoses = data.get("diagnoses", [])
    admissions = data.get("admissions", [])
    exams = data.get("exams", [])
    prev_hospitalizations = data.get("prev_hospitalizations", [])
    orders = data.get("orders", [])

    # Extract patient demographics
    age = extract_age(demographics, exams, admissions)
    gender = extract_gender(demographics)

    # Assess comorbidities
    has_cvd = check_cerebrovascular_disease(diagnoses, admissions, exams)
    has_dementia = check_dementia(diagnoses, admissions, exams)
    has_diabetes = check_diabetes(diagnoses, admissions, exams)

    # Assess healthcare exposures
    has_nh_exposure = check_nursing_facility_exposure(admissions, exams)
    has_prior_iv_abx = check_prior_iv_antibiotics_30d(admissions, exams, orders)
    has_recent_hosp = check_hospitalization_2days_90d(admissions, exams, prev_hospitalizations)
    has_icu = check_icu_admission(admissions)

    # Female with diabetes
    is_female_with_dm = (gender == "female") and has_diabetes

    # Calculate Shorr Score
    result = calculate_shorr_score(
        age=age,
        gender=gender,
        nursing_facility=has_nh_exposure,
        prior_iv_antibiotics=has_prior_iv_abx,
        hospitalization_2d_90d=has_recent_hosp,
        icu_admission=has_icu,
        cerebrovascular_disease=has_cvd,
        dementia=has_dementia,
        female_with_diabetes=is_female_with_dm,
    )

    # Print results
    print(f"\n{'='*60}")
    print(f"SHORR SCORE FOR MRSA PNEUMONIA")
    print(f"{'='*60}")
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age}")
    print(f"Gender: {gender.capitalize() if gender else 'Unknown'}")
    print(f"\n--- Component Breakdown ---")
    for component, detail in result["component_details"].items():
        status = "✓" if detail["value"] else "✗"
        print(f"  {status} {component}: {detail['points']} point(s)")
    print(f"\n--- Result ---")
    print(f"Shorr Score: {result['shorr_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Interpretation: {result['risk_description']}")
    print(f"{'='*60}")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Shorr Score for MRSA Pneumonia"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database",
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()