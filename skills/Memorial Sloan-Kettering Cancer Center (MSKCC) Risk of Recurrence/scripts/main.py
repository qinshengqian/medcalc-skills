#!/usr/bin/env python3
"""
MSKCC Risk of Recurrence Calculator for Renal Cell Carcinoma

Predicts the 5-year probability of treatment failure among patients with
newly diagnosed renal cell carcinoma (RCC) after nephrectomy.

Based on the Sorbellini/Kattan nomogram (J Urol 2005).
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_sql_result(raw_result) -> list:
    """Parse MCP SQL result format: [{"sql_id": N, "result": [{...rows...}]}]"""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    elif isinstance(raw_result, list):
        data = raw_result
    else:
        return []

    # Navigate: [{sql_id: N, result: [{col: val, ...}]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]

    return data if isinstance(data, list) else []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get diagnostic records for histology and diagnosis
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name, diagnosis_class_name, diagnosis_code, diagnosis_source FROM diagnostic_record WHERE patient_id = '{patient_id}' ORDER BY diagnosis_time DESC"
        }
    )
    diagnostics = parse_mcp_sql_result(diag_result)

    # Get examination reports for pathology details (tumor size, stage, histology, symptoms)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, summary_note, intact_exam_report, clinic_diag_name, medical_history FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY report_time DESC"
        }
    )
    examinations = parse_mcp_sql_result(exam_result)

    # Get admission record for detailed clinical info and symptom assessment
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT document_content, chief_complaints, present_illness, special_examination, admission_diagnosis, discharge_diagnosis FROM admission_record WHERE patient_id = '{patient_id}'"
        }
    )
    admissions = parse_mcp_sql_result(admit_result)

    # Get visit inpatient for major diagnosis
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT major_diagnosis, patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}'"
        }
    )
    visits = parse_mcp_sql_result(visit_result)

    await manager.cleanup()

    return {
        "diagnostics": diagnostics,
        "examinations": examinations,
        "admissions": admissions,
        "visits": visits,
    }


def extract_mskcc_inputs(data: dict) -> dict:
    """Extract MSKCC Risk of Recurrence inputs from EHR data."""
    # Build comprehensive search text from all sources
    search_text = ""

    # Diagnostic records
    diags = data.get("diagnostics", [])
    for d in diags:
        search_text += " " + str(d.get("diagnosis_name", "") or "")
        search_text += " " + str(d.get("diagnosis_class_name", "") or "")
        search_text += " " + str(d.get("diagnosis_code", "") or "")
        search_text += " " + str(d.get("diagnosis_source", "") or "")

    # Examination reports (especially pathology)
    exams = data.get("examinations", [])
    for exam in exams:
        for field in ["exam_findings", "exam_conclusion", "summary_note", "intact_exam_report", "medical_history", "clinic_diag_name"]:
            val = exam.get(field, "")
            if val:
                search_text += " " + val

    # Admission records
    for adm in data.get("admissions", []):
        for field in ["document_content", "chief_complaints", "present_illness", "special_examination", "admission_diagnosis", "discharge_diagnosis"]:
            val = adm.get(field, "")
            if val:
                search_text += " " + val

    # Visit inpatient
    for vis in data.get("visits", []):
        search_text += " " + str(vis.get("major_diagnosis", "") or "")

    search_lower = search_text.lower()

    # --- Histology ---
    histology = "None"
    if "clear cell" in search_lower or "conventional" in search_lower:
        histology = "Conventional"
    elif "chromophobe" in search_lower:
        histology = "Chromophobe"
    elif "papillary" in search_lower:
        histology = "Papillary"

    # --- Symptoms ---
    # MSKCC classifies: Incidental (asymptomatic), Local (flank pain, hematuria), Systemic (weight loss, fatigue, etc.)
    symptoms = "Incidental"  # Default
    # Check for Local symptoms first (flank pain, hematuria) - these are common presenting symptoms
    has_local = bool(re.search(r'flank\s+pain|hematuria|local\s+symptom', search_lower))
    # Check for Systemic symptoms - must NOT be negated
    # Negation patterns: "no systemic", "without systemic", "no ... weight loss"
    systemic_keywords = r'weight\s+loss|anorexia|malaise|cachexia'
    has_systemic_keyword = bool(re.search(systemic_keywords, search_lower))
    # Check if systemic keyword is negated
    systemic_negated = bool(re.search(r'no\s+(?:current\s+)?(?:urinary\s+or\s+)?systemic|without\s+systemic|denies\s+systemic|no\s+weight\s+loss|without\s+weight\s+loss', search_lower))
    has_systemic = has_systemic_keyword and not systemic_negated
    # Also check standalone "systemic" not in negation context
    if not has_systemic and re.search(r'\bsystemic\b', search_lower):
        # If "systemic" appears but is negated, don't count it
        if not systemic_negated:
            # Check if systemic appears in a positive context (not negated)
            # Look for patterns like "systemic symptoms" without negation nearby
            sys_match = re.search(r'(?:no|without|denies)\s+.{0,30}systemic', search_lower)
            if not sys_match:
                has_systemic = True

    if has_systemic:
        symptoms = "Systemic"
    elif has_local:
        symptoms = "Local"
    elif re.search(r'incidental|asymptomatic|incidentally', search_lower):
        symptoms = "Incidental"

    # --- Tumor size ---
    tumor_size_cm = None
    tumor_size_patterns = [
        r'(\d+\.?\d*)\s*cm\s+(?:clear\s+cell\s+)?(?:rcc|renal|carcinoma)',
        r'(\d+\.?\d*)\s*cm\s+(?:clear|papillary|chromophobe)',
        r'tumor(?:\s+size)?\s*(\d+\.?\d*)\s*cm',
        r'(\d+\.?\d*)\s*cm\s*(?:tumor|mass|lesion)',
        r'greatest\s+dimension\s*(\d+\.?\d*)\s*cm',
    ]
    # Priority: pathology exam findings
    for exam in exams:
        if str(exam.get("exam_type", "") or "").lower() == "pathology":
            findings = (str(exam.get("exam_findings", "") or "") + " " + str(exam.get("exam_conclusion", "") or "") + " " + str(exam.get("intact_exam_report", "") or "")).lower()
            for pattern in tumor_size_patterns:
                sz = re.search(pattern, findings)
                if sz:
                    tumor_size_cm = float(sz.group(1))
                    break
            if tumor_size_cm is None:
                # Generic cm pattern as fallback within pathology
                sz = re.search(r'(\d+\.?\d*)\s*cm', findings)
                if sz:
                    tumor_size_cm = float(sz.group(1))
            if tumor_size_cm is not None:
                break
    # Fallback: diagnostic records (check diagnosis_name for tumor size)
    if tumor_size_cm is None:
        for d in diags:
            diag_text = str(d.get("diagnosis_name", "") or "").lower()
            for pattern in tumor_size_patterns:
                sz = re.search(pattern, diag_text)
                if sz:
                    tumor_size_cm = float(sz.group(1))
                    break
            if tumor_size_cm is not None:
                break
            # Generic cm pattern within diagnosis
            if tumor_size_cm is None:
                sz = re.search(r'(\d+\.?\d*)\s*cm', diag_text)
                if sz:
                    tumor_size_cm = float(sz.group(1))
                    break
    # Fallback: admission records (check present_illness, chief_complaints for tumor size)
    if tumor_size_cm is None:
        for adm in data.get("admissions", []):
            adm_text = (str(adm.get("present_illness", "") or "") + " " + str(adm.get("chief_complaints", "") or "") + " " + str(adm.get("admission_diagnosis", "") or "") + " " + str(adm.get("discharge_diagnosis", "") or "")).lower()
            for pattern in tumor_size_patterns:
                sz = re.search(pattern, adm_text)
                if sz:
                    tumor_size_cm = float(sz.group(1))
                    break
            if tumor_size_cm is not None:
                break
            if tumor_size_cm is None:
                sz = re.search(r'(\d+\.?\d*)\s*cm', adm_text)
                if sz:
                    tumor_size_cm = float(sz.group(1))
                    break
    # Fallback: general search text
    if tumor_size_cm is None:
        for pattern in tumor_size_patterns:
            sz = re.search(pattern, search_lower)
            if sz:
                tumor_size_cm = float(sz.group(1))
                break
        if tumor_size_cm is None:
            sz = re.search(r'(\d+\.?\d*)\s*cm', search_lower)
            if sz:
                tumor_size_cm = float(sz.group(1))

    # --- Pathologic T stage ---
    pathologic_stage = None
    # Priority patterns (most specific first)
    pt_patterns = [
        r'pt3b[/]c',
        r'pt3b',
        r'pt3a',
        r'pt2b',
        r'pt2a',
        r'pt1b',
        r'pt1a',
        r'pt3',
        r'pt2',
        r'pt1',
    ]
    for pattern in pt_patterns:
        match = re.search(pattern, search_lower)
        if match:
            stage_str = match.group(0)
            if '3b' in stage_str or '3b/c' in stage_str:
                pathologic_stage = "pT3b/c"
            elif '3a' in stage_str:
                pathologic_stage = "pT3a"
            elif '2b' in stage_str:
                pathologic_stage = "pT2"
            elif '2a' in stage_str:
                pathologic_stage = "pT2"
            elif '1b' in stage_str:
                pathologic_stage = "pT1"
            elif '1a' in stage_str:
                pathologic_stage = "pT1"
            elif stage_str == 'pt3':
                pathologic_stage = "pT3a"
            elif stage_str == 'pt2':
                pathologic_stage = "pT2"
            elif stage_str == 'pt1':
                pathologic_stage = "pT1"
            break

    return {
        "histology": histology,
        "symptoms": symptoms,
        "tumor_size_cm": tumor_size_cm,
        "pathologic_stage": pathologic_stage,
    }


def calculate_mskcc(histology: str, symptoms: str, tumor_size_cm: float, pathologic_stage: str) -> dict:
    """Calculate MSKCC Risk of Recurrence score and probabilities."""
    points = 0.0
    details = []

    # Histology points
    histology_points = {"Conventional": 4, "Chromophobe": 0, "Papillary": 0, "None": 0}
    h_pts = histology_points.get(histology, 0)
    points += h_pts
    details.append(f"Histology '{histology}': +{h_pts}")

    # Symptom points
    symptom_points = {"Incidental": 0, "None": 0, "Local": 1, "Systemic": 2}
    s_pts = symptom_points.get(symptoms, 0)
    points += s_pts
    details.append(f"Symptoms '{symptoms}': +{s_pts}")

    # Tumor size points (continuous)
    if tumor_size_cm is not None:
        size_pts = max(0, (tumor_size_cm - 3) * 0.6)
        points += size_pts
        details.append(f"Tumor size {tumor_size_cm} cm: +{size_pts:.2f}")
    else:
        details.append("Tumor size: unknown (+0)")

    # Pathologic T stage points
    pt_points = {"pT1": 0, "pT2": 1.5, "pT3a": 2.5, "pT3b/c": 4}
    p_pts = pt_points.get(pathologic_stage, 0)
    points += p_pts
    details.append(f"Pathologic stage '{pathologic_stage}': +{p_pts}")

    # Map total points to 5-year recurrence-free probability
    if points <= 2:
        recurrence_free_prob = 95.0
    elif points <= 4:
        recurrence_free_prob = 85.0
    elif points <= 6:
        recurrence_free_prob = 70.0
    elif points <= 8:
        recurrence_free_prob = 50.0
    else:
        recurrence_free_prob = 30.0

    treatment_failure_prob = 100.0 - recurrence_free_prob

    return {
        "total_points": round(points, 2),
        "recurrence_free_probability": recurrence_free_prob,
        "treatment_failure_probability": treatment_failure_prob,
        "score_details": details,
        "inputs": {
            "histology": histology,
            "symptoms": symptoms,
            "tumor_size_cm": tumor_size_cm,
            "pathologic_stage": pathologic_stage,
        },
    }


async def main():
    parser = argparse.ArgumentParser(
        description="MSKCC Risk of Recurrence Calculator for RCC"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval",
    )
    parser.add_argument(
        "--tumor_size",
        type=float,
        default=None,
        help="Tumor size in cm (fallback if not found in EHR)",
    )
    parser.add_argument(
        "--pathologic_stage",
        type=str,
        default=None,
        help="Pathologic T stage (fallback if not found in EHR), e.g. pT3a",
    )
    parser.add_argument(
        "--histology",
        type=str,
        default=None,
        help="Histology subtype (fallback if not found in EHR), e.g. Conventional",
    )
    parser.add_argument(
        "--symptoms",
        type=str,
        default=None,
        help="Symptom classification (fallback if not found in EHR), e.g. Local",
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    data = await fetch_patient_data(args.patient_id)

    # Extract calculator inputs
    inputs = extract_mskcc_inputs(data)

    # Apply command-line overrides for missing values
    if inputs["tumor_size_cm"] is None and args.tumor_size is not None:
        inputs["tumor_size_cm"] = args.tumor_size
    if inputs["pathologic_stage"] is None and args.pathologic_stage is not None:
        inputs["pathologic_stage"] = args.pathologic_stage
    if inputs["histology"] == "None" and args.histology is not None:
        inputs["histology"] = args.histology
    if inputs["symptoms"] == "Incidental" and args.symptoms is not None:
        inputs["symptoms"] = args.symptoms

    # Validate required inputs
    if inputs["tumor_size_cm"] is None:
        print("ERROR: Could not determine tumor size from patient records.")
        print("       Provide --tumor_size argument as fallback.")
        sys.exit(1)
    if inputs["pathologic_stage"] is None:
        print("ERROR: Could not determine pathologic T stage from patient records.")
        print("       Provide --pathologic_stage argument as fallback.")
        sys.exit(1)

    # Calculate MSKCC Risk of Recurrence
    result = calculate_mskcc(
        histology=inputs["histology"],
        symptoms=inputs["symptoms"],
        tumor_size_cm=inputs["tumor_size_cm"],
        pathologic_stage=inputs["pathologic_stage"],
    )

    # Output results
    print("=" * 60)
    print("MSKCC Risk of Recurrence for Renal Cell Carcinoma")
    print("=" * 60)
    print(f"\nPatient ID: {args.patient_id}")
    print(f"\n--- Inputs ---")
    print(f"  Histology:          {result['inputs']['histology']}")
    print(f"  Symptoms:           {result['inputs']['symptoms']}")
    print(f"  Tumor Size:         {result['inputs']['tumor_size_cm']} cm")
    print(f"  Pathologic Stage:   {result['inputs']['pathologic_stage']}")
    print(f"\n--- Score Calculation ---")
    for detail in result["score_details"]:
        print(f"  {detail}")
    print(f"\n--- Results ---")
    print(f"  Total Points:                    {result['total_points']}")
    print(f"  5-Year Recurrence-Free Prob:     {result['recurrence_free_probability']}%")
    print(f"  5-Year Treatment Failure Prob:   {result['treatment_failure_probability']}%")
    print("\n--- Interpretation ---")
    if result['treatment_failure_probability'] >= 50:
        print("  High risk of recurrence; adjuvant therapy (e.g., pembrolizumab)")
        print("  and intensive surveillance should be considered.")
    elif result['treatment_failure_probability'] >= 30:
        print("  Intermediate risk; surveillance with consideration of")
        print("  adjuvant therapy and clinical trial enrollment.")
    else:
        print("  Lower risk of recurrence; standard surveillance may be appropriate.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())