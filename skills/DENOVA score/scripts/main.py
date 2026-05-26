#!/usr/bin/env python3
"""
DENOVA Score Calculator

Determines the need for echocardiographic investigation for infective
endocarditis in patients with monomicrobial Enterococcus faecalis bacteremia.

Reference:
    Berge A, Krantz A, Ostlund H, et al. The DENOVA score efficiently
    identifies patients with monomicrobial Enterococcus faecalis bacteremia
    where echocardiography is not necessary. Infection. 2019;47:45-50.
"""

import os
import json
import re
import argparse
import asyncio
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP SQL result into a list of row dictionaries."""
    if raw_result is None:
        return []
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    if isinstance(parsed, list):
        return parsed
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant clinical data from the EHR for DENOVA scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT report_id, report_item_id, test_item_name, test_result,
                       sample_name, abnormal_flag, critical_flag, comment, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
                ORDER BY report_time DESC
                """
            }
        )

        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT report_id, exam_type, exam_item_name, exam_site,
                       exam_findings, exam_conclusion, medical_history,
                       clinic_diag_name, exam_abnormal_flag, report_time
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
                ORDER BY report_time DESC
                """
            }
        )

        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_code, main_flag,
                       diagnosis_class_name, diagnosis_source, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
                ORDER BY diagnosis_time DESC
                """
            }
        )

        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT chief_complaints, present_illness, past_medical_history,
                       physical_examination, admission_diagnosis, initial_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
                """
            }
        )

        labs = parse_mcp_result(lab_result)
        exams = parse_mcp_result(exam_result)
        diags = parse_mcp_result(diag_result)
        admissions = parse_mcp_result(admission_result)

        return {
            "labs": labs,
            "exams": exams,
            "diagnostics": diags,
            "admissions": admissions
        }

    finally:
        await manager.cleanup()


def _is_negated(text, keyword):
    """Check if a keyword appears in a negated context in the text."""
    negation_words = ["no ", "not ", "without ", "negative for ",
                      "no evidence of ", "denies ", "denied ",
                      "absence of ", "free of "]
    idx = text.find(keyword)
    while idx != -1:
        prefix = text[max(0, idx - 30):idx]
        is_neg = any(neg in prefix for neg in negation_words)
        if not is_neg:
            return False
        idx = text.find(keyword, idx + len(keyword))
    return True


def evaluate_duration_symptoms(data):
    """D - Duration of symptoms >= 7 days (1 point)."""
    for exam in data.get("exams", []):
        medical_history = str(exam.get("medical_history", "")).lower()
        if medical_history:
            matches = re.findall(r'(\d+)\s*day', medical_history)
            for match in matches:
                if int(match) >= 7:
                    return 1

    for adm in data.get("admissions", []):
        for field in ["chief_complaints", "present_illness"]:
            text = str(adm.get(field, "")).lower()
            if text:
                matches = re.findall(r'(\d+)\s*day', text)
                for match in matches:
                    if int(match) >= 7:
                        return 1

    for diag in data.get("diagnostics", []):
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        if "subacute" in diag_name or "chronic" in diag_name:
            return 1

    return 0


def evaluate_embolization(data):
    """E - Evidence of embolization (1 point)."""
    embolism_keywords = ["embol", "infarct", "septic embol",
                         "splenic infarct", "cerebral embol",
                         "pulmonary embol", "embolization",
                         "janeway", "mycotic aneurysm"]

    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion"]:
            text = str(exam.get(field, "")).lower()
            for keyword in embolism_keywords:
                if keyword in text:
                    return 1

    for diag in data.get("diagnostics", []):
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        for keyword in embolism_keywords:
            if keyword in diag_name:
                return 1

    return 0


def evaluate_positive_cultures(data):
    """N - Number of positive blood cultures >= 2 (1 point)."""
    positive_culture_count = 0

    for lab in data.get("labs", []):
        test_item = str(lab.get("test_item_name", "")).lower()
        sample = str(lab.get("sample_name", "")).lower()
        result = str(lab.get("test_result", "")).lower()
        comment = str(lab.get("comment", "")).lower()

        if "culture" in test_item and "blood" in sample:
            if "positive" in result or "enterococcus" in result or "faecalis" in result:
                positive_culture_count += 1
            set_matches = re.findall(r'(\d+)/?(\d+)?\s*sets?', comment)
            if set_matches:
                if int(set_matches[0][0]) >= 2:
                    return 1

    if positive_culture_count >= 2:
        return 1

    for lab in data.get("labs", []):
        comment = str(lab.get("comment", "")).lower()
        if "growth in" in comment:
            set_matches = re.findall(r'(\d+)/\d+\s*sets?', comment)
            if set_matches and int(set_matches[0]) >= 2:
                return 1

    return 0


def evaluate_origin_unknown(data):
    """O - Origin of infection unknown (1 point).

    The origin is considered unknown if no clear primary source
    (e.g., urinary, intra-abdominal, wound, catheter-related) is identified.
    Handles negation properly so phrases like 'no abscess' do not
    count as a known source.
    """
    known_source_keywords = [
        "urinary", "cystitis", "pyelonephritis", "uti",
        "intra-abdominal", "peritonitis", "cholecystitis",
        "appendicitis", "abscess", "wound infection",
        "catheter-related", "line infection", "crbsi",
        "biliary", "cholangitis", "prostatitis", "diverticulitis",
        "cellulitis", "soft tissue", "pneumonia", "osteomyelitis"
    ]

    texts = []
    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "medical_history", "clinic_diag_name"]:
            text = str(exam.get(field, "")).lower()
            if text:
                texts.append(text)

    for diag in data.get("diagnostics", []):
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        if diag_name:
            texts.append(diag_name)

    for adm in data.get("admissions", []):
        for field in ["present_illness", "admission_diagnosis", "initial_diagnosis"]:
            text = str(adm.get(field, "")).lower()
            if text:
                texts.append(text)

    for text in texts:
        for keyword in known_source_keywords:
            if keyword in text and not _is_negated(text, keyword):
                return 0

    return 1


def evaluate_valve_disease(data):
    """V - Pre-existing valve disease (1 point).

    Checks for known pre-existing valvular heart disease that predates
    the current bacteremia episode. Does NOT include valve damage caused
    by the current episode of endocarditis.
    """
    no_prior_valve_phrases = [
        "no known prior valvular disease", "no prior valve",
        "no known valve disease", "no history of valve",
        "no history of valvular", "no prior valvular",
        "no previous valve", "no pre-existing valve"
    ]

    preexisting_valve_keywords = [
        "mitral valve prolapse", "aortic stenosis", "mitral stenosis",
        "bicuspid aortic", "rheumatic heart", "prosthetic valve",
        "bioprosthetic", "mechanical valve", "valve replacement",
        "prior valve", "previous valve", "known valve disease",
        "known valvular disease", "history of valve disease",
        "history of valvular disease", "valvulopathy"
    ]

    for exam in data.get("exams", []):
        medical_history = str(exam.get("medical_history", "")).lower()
        for phrase in no_prior_valve_phrases:
            if phrase in medical_history:
                return 0

    for adm in data.get("admissions", []):
        past_history = str(adm.get("past_medical_history", "")).lower()
        for phrase in no_prior_valve_phrases:
            if phrase in past_history:
                return 0

    for exam in data.get("exams", []):
        medical_history = str(exam.get("medical_history", "")).lower()
        for keyword in preexisting_valve_keywords:
            if keyword in medical_history:
                return 1

    for adm in data.get("admissions", []):
        past_history = str(adm.get("past_medical_history", "")).lower()
        for keyword in preexisting_valve_keywords:
            if keyword in past_history:
                return 1

    for diag in data.get("diagnostics", []):
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        for keyword in preexisting_valve_keywords:
            if keyword in diag_name:
                return 1

    return 0


def evaluate_murmur(data):
    """A - Auscultation of murmur (1 point).

    Checks for a new cardiac murmur on physical examination.
    """
    murmur_keywords = ["murmur", "holosystolic", "systolic murmur",
                       "diastolic murmur", "new murmur",
                       "regurgitation murmur"]

    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "medical_history"]:
            text = str(exam.get(field, "")).lower()
            for keyword in murmur_keywords:
                if keyword in text:
                    return 1

    for adm in data.get("admissions", []):
        physical_exam = str(adm.get("physical_examination", "")).lower()
        for keyword in murmur_keywords:
            if keyword in physical_exam:
                return 1

    for diag in data.get("diagnostics", []):
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        for keyword in murmur_keywords:
            if keyword in diag_name:
                return 1

    for exam in data.get("exams", []):
        findings = str(exam.get("exam_findings", "")).lower()
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        has_vegetation = "vegetation" in findings or "vegetation" in conclusion
        has_regurgitation = "regurgitation" in findings or "regurgitation" in conclusion
        if has_vegetation and has_regurgitation:
            return 1

    return 0


def calculate_denova_score(data):
    """Calculate the DENOVA score from patient data."""
    components = {
        "D_duration_symptoms_ge_7_days": evaluate_duration_symptoms(data),
        "E_embolization": evaluate_embolization(data),
        "N_positive_cultures_ge_2": evaluate_positive_cultures(data),
        "O_origin_unknown": evaluate_origin_unknown(data),
        "V_valve_disease": evaluate_valve_disease(data),
        "A_murmur": evaluate_murmur(data)
    }

    total_score = sum(components.values())
    echo_indicated = total_score >= 3

    return {
        "components": components,
        "denova_score": total_score,
        "echo_indicated": echo_indicated,
        "threshold": 3,
        "interpretation": (
            f"DENOVA score = {total_score}. High risk for infective endocarditis. "
            "Echocardiography (TEE preferred) IS recommended. "
            "Sensitivity 100%, Specificity 83% at this threshold."
            if echo_indicated else
            f"DENOVA score = {total_score}. Low risk for infective endocarditis. "
            "Echocardiography may not be necessary, but clinical judgment "
            "should guide decision-making."
        )
    }


async def main_async(patient_id):
    """Main async entry point."""
    data = await fetch_patient_data(patient_id)
    result = calculate_denova_score(data)

    print("=" * 60)
    print("DENOVA Score Calculator")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print("-" * 60)
    print("Component Scores:")
    for component, value in result["components"].items():
        label = component.replace("_", " ").title()
        print(f"  {label}: {value}")
    print("-" * 60)
    print(f"DENOVA Score: {result['denova_score']}")
    print(f"Threshold: {result['threshold']}")
    print(f"Echocardiography Indicated: {result['echo_indicated']}")
    print(f"Interpretation: {result['interpretation']}")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate DENOVA score for Enterococcus faecalis bacteremia"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
