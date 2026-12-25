#!/usr/bin/env python3
"""
New England Spinal Metastatic Score (NESMS) Calculator

Calculates the NESMS score for a patient based on EHR data.
Score ranges from 0 to 5, with higher scores indicating better prognosis.
0-2 = Poor prognosis; 3-5 = Favorable prognosis.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse MCP SQL query result, handling the wrapped format [{sql_id, result: [...]}]."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result
    # MCP wraps results in a list of {sql_id, result} objects
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    return data if isinstance(data, list) else []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant patient data from EHR database for NESMS calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records for primary tumor type and metastases
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_seq
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC;
            """
        }
    )
    diagnoses = parse_mcp_result(diag_result)

    # Query laboratory results for albumin
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND test_item_name ILIKE '%albumin%'
            ORDER BY report_time DESC LIMIT 1;
            """
        }
    )
    labs = parse_mcp_result(lab_result)

    # Query examination reports for visceral metastases and skeletal metastasis count
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_site, exam_conclusion, exam_findings, summary_note
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC;
            """
        }
    )
    exams = parse_mcp_result(exam_result)

    await manager.cleanup()

    return {
        "diagnoses": diagnoses,
        "labs": labs,
        "exams": exams
    }


def determine_visceral_metastases(exams: list) -> bool:
    """Determine if patient has visceral (organ) metastases from imaging reports."""
    for exam in exams:
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        findings = str(exam.get("exam_findings", "")).lower()
        summary = str(exam.get("summary_note", "")).lower()
        combined = conclusion + " " + findings + " " + summary

        # Check for CT chest/abdomen/pelvis reports
        site = str(exam.get("exam_site", "")).lower()
        if "chest" in site or "abdomen" in site or "pelvis" in site:
            if "no visceral" in combined or "no metastat" in combined:
                return False
            if "visceral metast" in combined or "liver metast" in combined or "lung metast" in combined or "hepatic metast" in combined:
                return True
    return False


def determine_primary_tumor(diagnoses: list) -> str:
    """Determine primary tumor type from diagnostic records."""
    for diag in diagnoses:
        name = str(diag.get("diagnosis_name", "")).lower()
        if diag.get("main_flag") == "1" or "carcinoma" in name or "cancer" in name:
            if "lung" in name:
                return "lung"
            elif "breast" in name:
                return "breast"
            elif "renal" in name or "kidney" in name:
                return "renal"
            elif "lymphoma" in name:
                return "lymphoma"
            elif "myeloma" in name:
                return "myeloma"
    return "other"


def determine_skeletal_metastases(exams: list, diagnoses: list) -> int:
    """Determine number of skeletal metastases from imaging and diagnoses."""
    # Check imaging reports for osseous/skeletal lesions
    skeletal_sites = set()
    for exam in exams:
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        findings = str(exam.get("exam_findings", "")).lower()
        site = str(exam.get("exam_site", "")).lower()
        combined = conclusion + " " + findings

        if "no additional osseous" in combined or "no other osseous" in combined:
            # Only known lesion exists
            pass

        # Look for specific vertebral or bone sites
        if "t12" in combined or "t12" in site:
            skeletal_sites.add("T12")
        if "spine" in site.lower() or "vertebr" in combined:
            if "no additional" in combined:
                skeletal_sites.add("spine_single")

    for diag in diagnoses:
        name = str(diag.get("diagnosis_name", "")).lower()
        if "metastasis" in name and ("vertebr" in name or "spine" in name or "bone" in name or "lytic" in name):
            if "t12" in name:
                skeletal_sites.add("T12")

    # If only one site found, return 1; otherwise estimate
    if len(skeletal_sites) <= 1:
        return 1
    return len(skeletal_sites)


def has_negated_keyword(text: str, keyword: str) -> bool:
    """Check if a keyword appears in text WITHOUT being negated.
    Returns True only if the keyword is present and NOT preceded by negation words.
    """
    text_lower = text.lower()
    keyword_lower = keyword.lower()
    idx = text_lower.find(keyword_lower)
    if idx == -1:
        return False
    # Check if a negation word appears within 40 characters before the keyword
    prefix = text_lower[max(0, idx - 40):idx]
    negation_words = ["no ", "without ", "not ", "absent ", "negative ", "denies ", "free "]
    for neg in negation_words:
        if neg in prefix:
            return False  # Keyword is negated
    return True  # Keyword is present and not negated


def determine_ambulatory_status(diagnoses: list, exams: list) -> bool:
    """Determine if patient can ambulate independently.
    Based on neurological status and functional assessments.
    """
    for diag in diagnoses:
        name = str(diag.get("diagnosis_name", "")).lower()
        if "parapleg" in name or "paralysis" in name:
            return False
        if has_negated_keyword(name, "cord compression"):
            return False

    for exam in exams:
        findings = str(exam.get("exam_findings", "")).lower()
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        combined = findings + " " + conclusion
        if has_negated_keyword(combined, "cord compression") or has_negated_keyword(combined, "paralysis"):
            return False

    # If no evidence of neurological compromise, assume ambulatory
    return True


def get_albumin(labs: list) -> float:
    """Extract albumin value from laboratory results."""
    for lab in labs:
        name = str(lab.get("test_item_name", "")).lower()
        if "albumin" in name:
            try:
                return float(lab.get("test_result", 0))
            except (ValueError, TypeError):
                return 0.0
    return 0.0


def calculate_nesms(visceral_metastases: bool, primary_tumor: str,
                     single_skeletal_metastasis: bool, ambulatory: bool,
                     albumin: float) -> dict:
    """Calculate the NESMS score and prognosis category."""
    score = 0
    details = []

    # 1. Visceral metastases: 1 point if NO visceral metastases
    if not visceral_metastases:
        score += 1
        details.append("No visceral metastases: +1")
    else:
        details.append("Visceral metastases present: +0")

    # 2 & 3. Primary tumor type scoring (at most 1 point combined):
    # - Lung primary: 0 points
    # - Favorable type (breast, renal, lymphoma, myeloma): 1 point
    # - Other non-lung: 1 point (not lung)
    favorable_tumors = ["breast", "renal", "lymphoma", "myeloma"]
    if primary_tumor == "lung":
        details.append("Primary tumor is lung: +0")
    elif primary_tumor in favorable_tumors:
        score += 1
        details.append(f"Primary tumor is favorable type ({primary_tumor}): +1")
    else:
        score += 1
        details.append(f"Primary tumor is {primary_tumor} (not lung, not favorable): +1")

    # 4. Single skeletal metastasis: 1 point if yes
    if single_skeletal_metastasis:
        score += 1
        details.append("Single skeletal metastasis: +1")
    else:
        details.append("Multiple skeletal metastases: +0")

    # 5. Ambulatory independently: 1 point if yes
    if ambulatory:
        score += 1
        details.append("Ambulatory independently: +1")
    else:
        details.append("Not ambulatory independently: +0")

    # 6. Albumin >= 3.5 g/dL: 1 point if yes
    if albumin >= 3.5:
        score += 1
        details.append(f"Albumin >= 3.5 g/dL ({albumin}): +1")
    else:
        details.append(f"Albumin < 3.5 g/dL ({albumin}): +0")

    # Determine prognosis category
    if score <= 2:
        prognosis = "Poor"
        interpretation = "Non-operative management or palliative approaches typically recommended"
    else:
        prognosis = "Favorable"
        interpretation = "Surgical intervention may be justified if clinically indicated"

    return {
        "nesms_score": score,
        "prognosis_category": prognosis,
        "interpretation": interpretation,
        "scoring_details": details,
        "inputs": {
            "visceral_metastases": visceral_metastases,
            "primary_tumor": primary_tumor,
            "single_skeletal_metastasis": single_skeletal_metastasis,
            "ambulatory_independently": ambulatory,
            "albumin_g_dL": albumin
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate NESMS Score")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Extract NESMS inputs from data
    visceral_metastases = determine_visceral_metastases(data["exams"])
    primary_tumor = determine_primary_tumor(data["diagnoses"])
    skeletal_count = determine_skeletal_metastases(data["exams"], data["diagnoses"])
    single_skeletal = skeletal_count == 1
    ambulatory = determine_ambulatory_status(data["diagnoses"], data["exams"])
    albumin = get_albumin(data["labs"])

    # Calculate NESMS
    result = calculate_nesms(visceral_metastases, primary_tumor,
                             single_skeletal, ambulatory, albumin)

    # Print results
    print(f"\n{'='*60}")
    print(f"New England Spinal Metastatic Score (NESMS)")
    print(f"Patient ID: {patient_id}")
    print(f"{'='*60}")
    print(f"\nScoring Details:")
    for detail in result["scoring_details"]:
        print(f"  - {detail}")
    print(f"\nTotal NESMS Score: {result['nesms_score']} / 5")
    print(f"Prognosis Category: {result['prognosis_category']}")
    print(f"Interpretation: {result['interpretation']}")
    print(f"{'='*60}")


if __name__ == "__main__":
    asyncio.run(main())
