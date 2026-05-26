#!/usr/bin/env python3
"""
Edmonton Obesity Staging System (EOSS) Calculator

Stratifies the presence and severity of obesity-related health impairments
across metabolic, physical, and psychological domains.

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


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from EHR tables."""

    # Query diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC
            """
        }
    )
    diagnoses = json.loads(diag_result) if isinstance(diag_result, str) else diag_result

    # Query examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name,
                       exam_abnormal_flag, exam_item_name
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC
            """
        }
    )
    exams = json.loads(exam_result) if isinstance(exam_result, str) else exam_result

    # Query laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_item_name, test_result, abnormal_flag, normal_low, normal_high,
                       unit, reference_range, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC
            """
        }
    )
    labs = json.loads(lab_result) if isinstance(lab_result, str) else lab_result

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT systolic_pressure, diastolic_pressure, height, weight,
                       pulse, heart_rate, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC
            """
        }
    )
    vitals = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result

    return {
        "diagnoses": diagnoses,
        "exams": exams,
        "labs": labs,
        "vitals": vitals,
    }


def assess_metabolic_domain(diagnoses: list, labs: list, vitals: list) -> dict:
    """
    Assess the metabolic domain (obesity-related risk factors).

    Scoring:
        0 = None
        1 = Subclinical (borderline HTN, impaired fasting glucose, mild lipid abnormalities)
        2 = Established (HTN, T2DM, sleep apnea, dyslipidemia requiring treatment)
        3 = Significant end-organ damage (MI, HF, diabetic complications, CKD)
        4 = Severe/end-stage conditions
    """
    score = 0
    findings = []

    # Established metabolic comorbidities (score 2)
    established_metabolic_keywords = [
        "diabetes mellitus", "type 2 diabetes", "t2dm", "type ii diabetes",
        "hypertension", "essential hypertension", "primary hypertension",
        "dyslipidemia", "hyperlipidemia", "mixed hyperlipidemia",
        "sleep apnea", "obstructive sleep apnea", "osa",
        "metabolic syndrome",
    ]

    # Significant/end-organ damage keywords (score 3)
    significant_keywords = [
        "myocardial infarction", "heart failure", "cardiomyopathy",
        "diabetic nephropathy", "diabetic retinopathy", "diabetic neuropathy",
        "chronic kidney disease", "ckd", "coronary artery disease",
        "stroke", "cerebrovascular accident",
    ]

    # Severe/end-stage keywords (score 4)
    severe_keywords = [
        "end-stage renal", "dialysis", "esrd",
        "heart transplant", "lung transplant",
    ]

    # Check for severe conditions first
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for kw in severe_keywords:
            if kw in diag_name:
                score = max(score, 4)
                findings.append(f"Severe condition: {diag.get('diagnosis_name')}")

    # Check for significant/end-organ damage
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for kw in significant_keywords:
            if kw in diag_name:
                score = max(score, 3)
                findings.append(f"Significant end-organ damage: {diag.get('diagnosis_name')}")

    # Check for established metabolic comorbidities
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for kw in established_metabolic_keywords:
            if kw in diag_name:
                score = max(score, 2)
                findings.append(f"Established comorbidity: {diag.get('diagnosis_name')}")

    # Check labs for subclinical or established abnormalities
    for lab in labs:
        item_name = (lab.get("test_item_name") or "").lower()
        abnormal = lab.get("abnormal_flag")
        test_result = lab.get("test_result")

        if abnormal and abnormal.upper() in ["H", "L"]:
            # Fasting glucose abnormalities
            if "glucose" in item_name and "fasting" in item_name:
                try:
                    val = float(test_result)
                    if val >= 126:  # Established diabetic range
                        score = max(score, 2)
                        findings.append(f"Established: Fasting glucose {val} mg/dL (diabetic range)")
                    elif val >= 100:  # Impaired fasting glucose
                        score = max(score, 1)
                        findings.append(f"Subclinical: Fasting glucose {val} mg/dL (impaired)")
                except (ValueError, TypeError):
                    pass

            # Triglycerides
            if "triglyceride" in item_name:
                try:
                    val = float(test_result)
                    if val >= 200:
                        score = max(score, 2)
                        findings.append(f"Established: Triglycerides {val} mg/dL")
                    elif val >= 150:
                        score = max(score, 1)
                        findings.append(f"Subclinical: Triglycerides {val} mg/dL (borderline)")
                except (ValueError, TypeError):
                    pass

            # HDL
            if "hdl" in item_name:
                score = max(score, 1)
                findings.append(f"Abnormal HDL: {test_result} mg/dL")

    # Check blood pressure
    for vital in vitals:
        try:
            sbp = int(vital.get("systolic_pressure", 0))
            dbp = int(vital.get("diastolic_pressure", 0))
            if sbp >= 140 or dbp >= 90:
                score = max(score, 2)
                findings.append(f"Established: BP {sbp}/{dbp} mmHg (Stage 1+ HTN range)")
            elif sbp >= 130 or dbp >= 80:
                score = max(score, 1)
                findings.append(f"Subclinical: BP {sbp}/{dbp} mmHg (elevated/borderline)")
        except (ValueError, TypeError):
            pass

    return {"score": score, "findings": findings}


def assess_physical_domain(exams: list, vitals: list) -> dict:
    """
    Assess the physical domain (symptoms or functional limitations).

    Scoring:
        0 = None
        1 = Mild (some dyspnea on exertion, occasional aches, fatigue)
        2 = Moderate (some limitations in daily activity)
        3 = Significant (unable to work or complete routine activities)
        4 = Severe (disabling functional limitations)
    """
    score = 0
    findings = []

    # Keywords for each severity level
    mild_keywords = [
        "crepitus", "mild knee", "occasional aches", "fatigue",
        "dyspnea on exertion", "mild dyspnea", "mild pain",
        "acanthosis", "limited mobility",
    ]
    moderate_keywords = [
        "moderate limitation", "difficulty walking", "limited daily activity",
        "moderate pain", "edema", "swelling",
    ]
    significant_keywords = [
        "unable to work", "significant limitation", "wheelchair",
        "bedbound", "severe limitation", "cannot complete",
    ]
    severe_keywords = [
        "disabling", "completely immobile", "bedridden",
    ]

    # Negation words to check before a keyword
    negation_words = ["no ", "without ", "absent ", "denies ", "negative ", "no\:", "without\:"]

    def is_negated(text: str, keyword: str) -> bool:
        """Check if the keyword appears in a negated context."""
        idx = text.find(keyword)
        while idx != -1:
            # Check if a negation word appears just before the keyword (within ~15 chars)
            prefix = text[max(0, idx - 15):idx]
            for neg in negation_words:
                if neg.strip() in prefix.split() or prefix.rstrip().endswith(neg.strip()):
                    return True
            # Check simple pattern: negation word immediately precedes keyword
            for neg in negation_words:
                if text[:idx].lower().rstrip().endswith(neg.strip()):
                    return True
            idx = text.find(keyword, idx + 1)
        return False

    for exam in exams:
        exam_findings = (exam.get("exam_findings") or "").lower()
        exam_conclusion = (exam.get("exam_conclusion") or "").lower()
        medical_history = (exam.get("medical_history") or "").lower()
        combined_text = f"{exam_findings} {exam_conclusion} {medical_history}"

        # Check severe
        for kw in severe_keywords:
            if kw in combined_text and not is_negated(combined_text, kw):
                score = max(score, 4)
                findings.append(f"Severe: keyword '{kw}' found")

        # Check significant
        for kw in significant_keywords:
            if kw in combined_text and not is_negated(combined_text, kw):
                score = max(score, 3)
                findings.append(f"Significant: keyword '{kw}' found")

        # Check moderate
        for kw in moderate_keywords:
            if kw in combined_text and not is_negated(combined_text, kw):
                score = max(score, 2)
                findings.append(f"Moderate: keyword '{kw}' found")

        # Check mild
        for kw in mild_keywords:
            if kw in combined_text and not is_negated(combined_text, kw):
                score = max(score, 1)
                findings.append(f"Mild: keyword '{kw}' found")

    return {"score": score, "findings": findings}


def assess_psychological_domain(exams: list, diagnoses: list) -> dict:
    """
    Assess the psychological domain.

    Scoring:
        0 = None
        1 = Mild (symptoms of well-being impairment without impact to quality of life)
        2 = Moderate (depression, anxiety, eating disorders; QoL beginning to be impacted)
        3 = Significant (major depression, suicidal ideation; QoL significantly impacted)
        4 = Severe (disabling psychological symptoms)
    """
    score = 0
    findings = []

    # Mild psychological keywords
    mild_keywords = [
        "stress-related overeating", "stress eating", "emotional eating",
        "binge", "overeat", "mild anxiety", "stress",
        "well-being impairment",
    ]
    # Moderate psychological keywords
    moderate_keywords = [
        "depression", "anxiety disorder", "eating disorder",
        "quality of life impacted", "qol impacted",
        "generalized anxiety", "dysthymia",
    ]
    # Significant psychological keywords
    significant_keywords = [
        "major depression", "suicidal ideation", "suicidal",
        "severe depression", "qol significantly impacted",
        "self-harm", "suicide attempt",
    ]
    # Severe psychological keywords
    severe_keywords = [
        "disabling psychological", "psychiatric hospitalization",
        "psychosis", "active suicidal",
    ]

    # Check examination reports
    for exam in exams:
        medical_history = (exam.get("medical_history") or "").lower()
        exam_findings = (exam.get("exam_findings") or "").lower()
        combined_text = f"{medical_history} {exam_findings}"

        for kw in severe_keywords:
            if kw in combined_text:
                score = max(score, 4)
                findings.append(f"Severe: keyword '{kw}' found")

        for kw in significant_keywords:
            if kw in combined_text:
                score = max(score, 3)
                findings.append(f"Significant: keyword '{kw}' found")

        for kw in moderate_keywords:
            if kw in combined_text:
                score = max(score, 2)
                findings.append(f"Moderate: keyword '{kw}' found")

        for kw in mild_keywords:
            if kw in combined_text:
                score = max(score, 1)
                findings.append(f"Mild: keyword '{kw}' found")

    # Check diagnoses
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name") or "").lower()

        for kw in severe_keywords:
            if kw in diag_name:
                score = max(score, 4)
                findings.append(f"Severe diagnosis: {diag.get('diagnosis_name')}")

        for kw in significant_keywords:
            if kw in diag_name:
                score = max(score, 3)
                findings.append(f"Significant diagnosis: {diag.get('diagnosis_name')}")

        for kw in moderate_keywords:
            if kw in diag_name:
                score = max(score, 2)
                findings.append(f"Moderate diagnosis: {diag.get('diagnosis_name')}")

        for kw in mild_keywords:
            if kw in diag_name:
                score = max(score, 1)
                findings.append(f"Mild diagnosis: {diag.get('diagnosis_name')}")

    return {"score": score, "findings": findings}


async def calculate_eoss(patient_id: str) -> dict:
    """Main function to calculate EOSS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Query patient data from EHR
        data = await query_patient_data(patient_id, manager)

        # Helper to parse SQL results from MCP executor
        def parse_sql_result(raw):
            """Parse SQL result from MCP executor into a list of row dicts."""
            if not raw:
                return []
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(raw, list) and len(raw) > 0:
                first_row = raw[0]
                if isinstance(first_row, dict) and "result" in first_row:
                    result_val = first_row["result"]
                    if isinstance(result_val, str):
                        # Handle non-JSON strings like "Query executed successfully. No results returned."
                        try:
                            return json.loads(result_val)
                        except (json.JSONDecodeError, TypeError):
                            return []
                    elif isinstance(result_val, list):
                        return result_val
                    else:
                        return []
                else:
                    return raw
            return []

        diagnoses = parse_sql_result(data.get("diagnoses"))
        exams = parse_sql_result(data.get("exams"))
        labs = parse_sql_result(data.get("labs"))
        vitals = parse_sql_result(data.get("vitals"))

        # Step 2: Assess each domain
        metabolic = assess_metabolic_domain(diagnoses, labs, vitals)
        physical = assess_physical_domain(exams, vitals)
        psychological = assess_psychological_domain(exams, diagnoses)

        # Step 3: Determine overall EOSS stage (highest domain score)
        eoss_stage = max(metabolic["score"], physical["score"], psychological["score"])

        # Build result
        result = {
            "patient_id": patient_id,
            "eoss_stage": eoss_stage,
            "domains": {
                "metabolic": {
                    "score": metabolic["score"],
                    "findings": metabolic["findings"],
                },
                "physical": {
                    "score": physical["score"],
                    "findings": physical["findings"],
                },
                "psychological": {
                    "score": psychological["score"],
                    "findings": psychological["findings"],
                },
            },
            "interpretation": interpret_eoss(eoss_stage),
        }

        return result

    finally:
        await manager.cleanup()


def interpret_eoss(stage: int) -> str:
    """Provide clinical interpretation and management guidance for each EOSS stage."""
    interpretations = {
        0: (
            "Stage 0: No obesity-related risk factors. "
            "Management: Identify factors contributing to increased body weight; "
            "provide counseling on lifestyle measures (healthy eating, physical activity)."
        ),
        1: (
            "Stage 1: Subclinical obesity-related risk factors. "
            "Management: Investigate non-weight contributors; implement intensive lifestyle "
            "interventions (diet, exercise); monitor risk factors and health status."
        ),
        2: (
            "Stage 2: Established obesity-related comorbidities. "
            "Management: Initiate obesity treatments including consideration for all "
            "behavioral, pharmacological, and surgical options; closely monitor and "
            "manage comorbidities as indicated."
        ),
        3: (
            "Stage 3: Significant end-organ damage from obesity-related conditions. "
            "Management: Initiate more intensive obesity treatment; aggressively manage "
            "comorbidities as indicated."
        ),
        4: (
            "Stage 4: Severe/end-stage obesity-related conditions. "
            "Management: Pursue aggressive obesity management as deemed feasible; "
            "consider additional measures including pain management, occupational therapy, "
            "and psychosocial support."
        ),
    }
    return interpretations.get(stage, "Unknown stage")


def main():
    parser = argparse.ArgumentParser(
        description="Edmonton Obesity Staging System (EOSS) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier",
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_eoss(args.patient_id))

    # Print structured result
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()