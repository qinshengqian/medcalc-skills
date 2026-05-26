#!/usr/bin/env python3
"""
SSIGN Score for Renal Cell Carcinoma (RCC)
Predicts progression of clear cell renal cell carcinoma after radical nephrectomy.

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


def parse_sql_result(raw):
    """Parse the result from run_read_only_sql into a list of dicts."""
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    # Handle nested result format: [{"sql_id": 0, "result": [...]}]
    if isinstance(raw, list) and len(raw) > 0:
        first = raw[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return raw
    return raw if isinstance(raw, list) else []


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient data needed for SSIGN score calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records for staging and pathology findings
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query examination reports for pathology and imaging details
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                   intact_exam_report, summary_note
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        }
    )

    # Query admission records for pathology and tumor size details
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, admission_diagnosis, discharge_diagnosis,
                   chief_complaints, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            """
        }
    )

    await manager.cleanup()

    diag_data = parse_sql_result(diag_result)
    exam_data = parse_sql_result(exam_result)
    admit_data = parse_sql_result(admit_result)

    return {
        "diagnoses": diag_data,
        "exams": exam_data,
        "admissions": admit_data
    }


def extract_ssign_parameters(data: dict) -> dict:
    """Extract SSIGN score parameters from EHR data."""
    params = {
        "t_category": None,
        "n_category": None,
        "m_category": None,
        "tumor_size": None,
        "nuclear_grade": None,
        "necrosis_present": None
    }

    # Combine all text fields for searching
    all_text = []

    # Process diagnoses
    diag_rows = data.get("diagnoses", [])
    if isinstance(diag_rows, list):
        for row in diag_rows:
            if isinstance(row, dict):
                all_text.append(row.get("diagnosis_name", ""))
                all_text.append(row.get("diagnosis_class_name", ""))
            elif isinstance(row, (list, tuple)) and len(row) >= 1:
                for field in row:
                    if isinstance(field, str):
                        all_text.append(field)

    # Process admission records
    admit_rows = data.get("admissions", [])
    if isinstance(admit_rows, list):
        for row in admit_rows:
            if isinstance(row, dict):
                all_text.append(row.get("document_content", ""))
                all_text.append(row.get("admission_diagnosis", ""))
                all_text.append(row.get("discharge_diagnosis", ""))
                all_text.append(row.get("chief_complaints", ""))
                all_text.append(row.get("present_illness", ""))
            elif isinstance(row, (list, tuple)):
                for field in row:
                    if isinstance(field, str):
                        all_text.append(field)

    # Process examination reports
    exam_rows = data.get("exams", [])
    if isinstance(exam_rows, list):
        for row in exam_rows:
            if isinstance(row, dict):
                all_text.append(row.get("exam_findings", ""))
                all_text.append(row.get("exam_conclusion", ""))
                all_text.append(row.get("intact_exam_report", ""))
                all_text.append(row.get("summary_note", ""))
                all_text.append(row.get("exam_item_name", ""))
            elif isinstance(row, (list, tuple)):
                for field in row:
                    if isinstance(field, str):
                        all_text.append(field)

    combined_text = " ".join([str(t) for t in all_text if t is not None]).lower()

    # Extract T category - preserve original case for letter suffix
    t_match = re.search(r'pt([1-4])([a-c])?', combined_text)
    if t_match:
        t_num = t_match.group(1)
        t_letter = t_match.group(2) if t_match.group(2) else ""
        params["t_category"] = "pT" + t_num + t_letter.lower()

    # Extract N category
    n_match = re.search(r'pn([0-2])', combined_text)
    if n_match:
        params["n_category"] = "pN" + n_match.group(1)

    # Extract M category - carefully handle negative metastasis statements
    # First check for explicit M0/M1 in TNM staging notation (e.g., pT3a pN0 M0)
    m_tnm = re.search(r'\bm([0-1])\b', combined_text)
    if m_tnm:
        params["m_category"] = "M" + m_tnm.group(1)
    # Check for negated metastasis statements (with possible intervening words)
    elif re.search(r'(?:no|without|absent|negative|no\s+evidence\s+of)\s+(?:\w+\s+){0,4}(?:distant\s+)?metastas', combined_text):
        params["m_category"] = "M0"
    elif re.search(r'(?:no|without|absent|negative)\s+(?:evidence\s+of\s+)?(?:distant\s+)?metastas', combined_text):
        params["m_category"] = "M0"
    elif re.search(r'distant\s+metastas', combined_text):
        # If distant metastases mentioned without negation, assume M1
        params["m_category"] = "M1"
    elif re.search(r'metastas', combined_text) and not re.search(r'no\s+metastas|without\s+metastas|absent\s+metastas|negative\s+metastas|free\s+of\s+metastas', combined_text):
        # If any form of 'metastases' or 'metastatic' mentioned without negation, assume M1
        params["m_category"] = "M1"
    else:
        params["m_category"] = "M0"

    # Extract tumor size - prioritize tumor-specific size mentions
    # Order matters: most specific/tumor-related patterns first, generic ones last

    # Pattern 1: "tumor size X cm", "tumor diameter X cm", "largest tumor diameter X cm"
    tumor_size_match = re.search(r'(?:largest\s+)?tumor\s+(?:size|diameter)\s+(\d+\.?\d*)\s*cm', combined_text)
    # Pattern 2: "X cm tumor", "X cm mass", "X cm carcinoma"
    if not tumor_size_match:
        tumor_size_match = re.search(r'(\d+\.?\d*)\s*cm\s+(?:tumor|mass|carcinoma|neoplasm|lesion)', combined_text)
    # Pattern 3: "diameter X cm" in tumor context (e.g., "largest tumor diameter 8.2 cm")
    if not tumor_size_match:
        tumor_size_match = re.search(r'diameter\s+(\d+\.?\d*)\s*cm', combined_text)
    # Pattern 4: "X cm in greatest dimension"
    if not tumor_size_match:
        tumor_size_match = re.search(r'(\d+\.?\d*)\s*cm\s+(?:in\s+)?(?:greatest\s+)?dimension', combined_text)
    # Pattern 5: "measuring X cm" but NOT in context of nodules/metastases
    if not tumor_size_match:
        measuring_match = re.search(r'(?:measuring|measured|measures)\s+(\d+\.?\d*)\s*cm', combined_text)
        if measuring_match:
            # Check that this measurement is NOT preceded by nodule/metastasis context
            match_start = measuring_match.start()
            preceding_text = combined_text[:match_start]
            if not re.search(r'(?:nodule|nodules|metastas|metastatic|pulmonary|lung)\s*$', preceding_text):
                tumor_size_match = measuring_match
    if tumor_size_match:
        params["tumor_size"] = float(tumor_size_match.group(1))
    else:
        # Fallback: look for any cm measurement and take the largest (likely tumor dimension)
        size_matches = re.findall(r'(\d+\.?\d*)\s*cm', combined_text)
        if size_matches:
            sizes = [float(s) for s in size_matches if float(s) > 0]
            if sizes:
                params["tumor_size"] = max(sizes)

    # Extract nuclear grade - prioritize tumor-specific grade (WHO/ISUP/Fuhrman) over generic grade
    # First try specific tumor grading systems
    grade_match = re.search(r'(?:who|isup|fuhrman)\s*/?\s*(?:isup|fuhrman)?\s*(?:nuclear\s*)?grade\s*(\d)', combined_text)
    if not grade_match:
        grade_match = re.search(r'(?:fuhrman|isup)\s+(?:nuclear\s*)?grade\s*(\d)', combined_text)
    if not grade_match:
        grade_match = re.search(r'(?:nuclear\s+)?grade\s*(?:[ivx]+\s*)?(?:[:\-=]\s*)?(iii|iv|ii|i)\b', combined_text)
        if grade_match:
            roman_map = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
            params["nuclear_grade"] = roman_map[grade_match.group(1).lower()]
            grade_match = None  # Already set, skip next block
    if not params["nuclear_grade"]:
        grade_match = re.search(r'grade\s*(\d)\s*(?:\(|,|;|\.|$)', combined_text)
        # Validate: only accept generic grade if not preceded by immune/inflammatory context
        if grade_match:
            start = grade_match.start()
            preceding = combined_text[:max(0, start-50)]
            if re.search(r'(?:immune|nephritis|arthritis|colitis|pneumonitis|dermatitis|hepatitis|endocrin)\s*$', preceding):
                grade_match = None
        if grade_match:
            params["nuclear_grade"] = int(grade_match.group(1))

    # If nuclear grade still not found, try to infer from pathological features
    if params["nuclear_grade"] is None:
        # Grade IV indicators: sarcomatoid differentiation (without negation), bizarre/multilobed nuclei
        has_sarcomatoid = re.search(r'sarcomatoid', combined_text) and not re.search(r'no\s+sarcomatoid|without\s+sarcomatoid|sarcomatoid\s+absent', combined_text)
        has_bizarre = bool(re.search(r'bizarre|multilobed|spindle\s+cells', combined_text))
        # Grade III indicators: prominent nucleoli, marked atypia, necrosis without sarcomatoid
        has_necrosis = bool(re.search(r'necrosis', combined_text)) and not bool(re.search(r'no\s+necrosis|necrosis\s+absent|without\s+necrosis', combined_text))
        has_no_sarcomatoid = bool(re.search(r'no\s+sarcomatoid|without\s+sarcomatoid', combined_text))
        has_prominent_nucleoli = bool(re.search(r'prominent\s+nucleoli|marked\s+(?:nuclear\s+)?atypia|marked\s+pleomorphism', combined_text))

        if has_bizarre or has_sarcomatoid:
            params["nuclear_grade"] = 4
        elif has_prominent_nucleoli:
            params["nuclear_grade"] = 3
        elif has_necrosis and has_no_sarcomatoid:
            # Necrosis strongly correlates with high-grade disease; absence of sarcomatoid argues against Grade IV
            params["nuclear_grade"] = 3
        elif has_necrosis:
            # Necrosis present but sarcomatoid status unclear - still suggestive of Grade III
            params["nuclear_grade"] = 3

    # Extract necrosis status
    if 'necrosis present' in combined_text:
        params["necrosis_present"] = True
    elif 'coagulative tumor necrosis present' in combined_text:
        params["necrosis_present"] = True
    elif re.search(r'necrosis', combined_text) and not re.search(r'no\s+necrosis|necrosis\s+absent|without\s+necrosis', combined_text):
        params["necrosis_present"] = True
    elif re.search(r'no\s+necrosis|necrosis\s+absent|without\s+necrosis', combined_text):
        params["necrosis_present"] = False

    return params


def calculate_ssign_score(params: dict) -> dict:
    """Calculate the SSIGN score based on extracted parameters."""
    score = 0
    component_points = {}

    # T category points
    # SSIGN uses 2002 TNM: pT1=0, pT2=1 (includes pT2a/pT2b), pT3a-c=2, pT4=4
    t = params.get("t_category", "").lower()
    if t == "pt1":
        t_points = 0
    elif t in ("pt2", "pt2a", "pt2b"):
        t_points = 1
    elif t in ("pt3a", "pt3b", "pt3c", "pt3"):
        t_points = 2
    elif t == "pt4":
        t_points = 4
    else:
        t_points = 0
    component_points["t_category_points"] = t_points
    score += t_points

    # N category points
    n = params.get("n_category", "")
    if n in ("pN1", "pN2"):
        n_points = 2
    else:
        n_points = 0
    component_points["n_category_points"] = n_points
    score += n_points

    # M category points
    m = params.get("m_category", "")
    if m == "M1":
        m_points = 4
    else:
        m_points = 0
    component_points["m_category_points"] = m_points
    score += m_points

    # Tumor size points
    size = params.get("tumor_size")
    if size is not None and size >= 5:
        size_points = 2
    else:
        size_points = 0
    component_points["size_points"] = size_points
    score += size_points

    # Nuclear grade points
    grade = params.get("nuclear_grade")
    if grade in (1, 2):
        grade_points = 0
    elif grade == 3:
        grade_points = 1
    elif grade == 4:
        grade_points = 3
    else:
        grade_points = 0
    component_points["grade_points"] = grade_points
    score += grade_points

    # Necrosis points
    necrosis = params.get("necrosis_present")
    if necrosis is True:
        necrosis_points = 2
    else:
        necrosis_points = 0
    component_points["necrosis_points"] = necrosis_points
    score += necrosis_points

    result = {
        "ssign_score": score,
        **component_points,
        "extracted_parameters": params
    }
    return result


async def main():
    parser = argparse.ArgumentParser(description="SSIGN Score for RCC Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    parser.add_argument("--nuclear_grade", type=int, required=False, choices=[1, 2, 3, 4],
                        help="Fuhrman/ISUP nuclear grade (1-4) if not extractable from EHR")
    parser.add_argument("--necrosis", type=str, required=False, choices=["yes", "no"],
                        help="Tumor necrosis status (yes/no) if not extractable from EHR")
    parser.add_argument("--tumor_size", type=float, required=False,
                        help="Tumor size in cm if not extractable from EHR")
    args = parser.parse_args()

    # Query patient data
    data = await query_patient_data(args.patient_id)

    # Extract SSIGN parameters
    params = extract_ssign_parameters(data)

    # Override with command-line arguments if provided
    if args.nuclear_grade is not None:
        params["nuclear_grade"] = args.nuclear_grade
    if args.necrosis is not None:
        params["necrosis_present"] = (args.necrosis == "yes")
    if args.tumor_size is not None:
        params["tumor_size"] = args.tumor_size

    # Calculate SSIGN score
    result = calculate_ssign_score(params)

    # Output
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())