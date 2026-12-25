#!/usr/bin/env python3
"""
2018 Leibovich Model for Renal Cell Carcinoma (RCC)

Predicts progression-free and cancer-specific survival in patients with
non-metastatic clear cell renal cell carcinoma after nephrectomy.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import os
import re
import sys

import psycopg2
import psycopg2.extras


def get_db_connection():
    """Establish a database connection using the configured DSN."""
    dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(dsn)
    conn.set_session(autocommit=True, readonly=True)
    return conn


def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for pathology data needed for Leibovich scoring."""

    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Query diagnostic records for staging and pathology information
        cur.execute("""
            SELECT
                diagnosis_name,
                diagnosis_code,
                diagnosis_source,
                diagnosis_class_name,
                diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = %s
            ORDER BY diagnosis_time DESC
        """, (patient_id,))
        diag_records = [dict(row) for row in cur.fetchall()]

        # Query examination reports for imaging and pathology findings
        cur.execute("""
            SELECT
                exam_type,
                exam_item_name,
                exam_findings,
                exam_conclusion,
                intact_exam_report,
                clinic_diag_name,
                report_time
            FROM examination_report
            WHERE patient_id = %s
            ORDER BY report_time DESC
        """, (patient_id,))
        exam_reports = [dict(row) for row in cur.fetchall()]

        # Query admission records for discharge diagnosis with pathology details
        cur.execute("""
            SELECT
                discharge_diagnosis,
                admission_diagnosis,
                initial_diagnosis,
                modified_diagnosis,
                document_content,
                present_illness,
                accessory_examination
            FROM admission_record
            WHERE patient_id = %s
            ORDER BY update_time DESC
        """, (patient_id,))
        admission_records = [dict(row) for row in cur.fetchall()]

        cur.close()
    finally:
        conn.close()

    return {
        "diagnostic_records": diag_records,
        "examination_reports": exam_reports,
        "admission_records": admission_records
    }


def extract_pathology_data(data: dict) -> dict:
    """Extract pathology variables from EHR data for Leibovich scoring."""

    pathology = {
        "pT_stage": None,
        "tumor_size_cm": None,
        "fuhrman_grade": None,
        "tumor_necrosis": None,
        "nodal_status": None,
        "histology": None
    }

    # Combine all text fields from all data sources for extraction
    all_texts = []

    # From diagnostic records
    for record in data.get("diagnostic_records", []):
        diag_name = record.get("diagnosis_name", "") or ""
        all_texts.append(diag_name)

        # Extract pT stage from diagnosis name (e.g., "pT3aN0M0")
        pt_match = re.search(r'pT([1-4][a-b]?)', diag_name)
        if pt_match:
            pathology["pT_stage"] = "pT" + pt_match.group(1)

        # Extract nodal status
        n_match = re.search(r'N([0-2])', diag_name)
        if n_match:
            pathology["nodal_status"] = "N" + n_match.group(1)

        # Extract M status
        m_match = re.search(r'M([0-1])', diag_name)
        if m_match:
            pathology["m_status"] = "M" + m_match.group(1)

        # Identify histology
        if "clear cell" in diag_name.lower():
            pathology["histology"] = "clear cell"
        elif "papillary" in diag_name.lower():
            pathology["histology"] = "papillary"
        elif "chromophobe" in diag_name.lower():
            pathology["histology"] = "chromophobe"

    # From admission records (discharge diagnosis and document_content often have full pathology)
    for record in data.get("admission_records", []):
        for field in ["document_content", "present_illness", "accessory_examination", "discharge_diagnosis", "modified_diagnosis", "initial_diagnosis", "admission_diagnosis"]:
            text = record.get(field, "") or ""
            if text:
                all_texts.append(text)

                # Extract pT stage
                if pathology["pT_stage"] is None:
                    pt_match = re.search(r'pT([1-4][a-b]?)', text)
                    if pt_match:
                        pathology["pT_stage"] = "pT" + pt_match.group(1)

                # Extract nodal status
                if pathology["nodal_status"] is None:
                    n_match = re.search(r'p?N([0-2])', text)
                    if n_match:
                        pathology["nodal_status"] = "N" + n_match.group(1)

                # Extract nodal status from patterns like "0/12 nodes" or "0 of 12 nodes"
                if pathology["nodal_status"] is None:
                    nodes_match = re.search(r'(\d+)\s*/\s*(\d+)\s*nodes?', text, re.IGNORECASE)
                    if nodes_match:
                        positive = int(nodes_match.group(1))
                        pathology["nodal_status"] = "N1" if positive > 0 else "N0"

                # Identify histology
                if pathology["histology"] is None:
                    if "clear cell" in text.lower():
                        pathology["histology"] = "clear cell"
                    elif "papillary" in text.lower():
                        pathology["histology"] = "papillary"
                    elif "chromophobe" in text.lower():
                        pathology["histology"] = "chromophobe"

    # From examination reports
    for report in data.get("examination_reports", []):
        findings = report.get("exam_findings", "") or ""
        conclusion = report.get("exam_conclusion", "") or ""
        intact = report.get("intact_exam_report", "") or ""
        combined_text = findings + " " + conclusion + " " + intact
        all_texts.append(combined_text)

    # Second pass: extract tumor size, Fuhrman grade, necrosis from all texts
    # For tumor size, prioritize pathology reports (exam_type='Pathology') over imaging
    pathology_texts = []
    nephrectomy_contexts = []
    metastasis_contexts = []
    other_contexts = []

    # Separate pathology exam reports from imaging/other reports
    for report in data.get("examination_reports", []):
        findings = report.get("exam_findings", "") or ""
        conclusion = report.get("exam_conclusion", "") or ""
        intact = report.get("intact_exam_report", "") or ""
        combined_text = findings + " " + conclusion + " " + intact
        exam_type = (report.get("exam_type", "") or "").lower()
        if exam_type == "pathology":
            pathology_texts.append(combined_text)

    for text in all_texts:
        # Skip texts that are from pathology reports (already collected separately)
        if text in pathology_texts:
            continue
        lower_text = text.lower()
        if any(kw in lower_text for kw in ['nephrectomy', 'pathology', 'fuhrman', 'primary tumor', 'tumor size', 'greatest dimension']):
            nephrectomy_contexts.append(text)
        elif any(kw in lower_text for kw in ['metastas', 'lytic', 'enhancing lesion', 'brain', 'femur', 'spine', 'vertebr']):
            metastasis_contexts.append(text)
        else:
            other_contexts.append(text)

    # Search tumor size in priority order: pathology reports > nephrectomy context > other > metastasis
    # Also extract Fuhrman grade and necrosis from all texts
    for text in pathology_texts + nephrectomy_contexts + other_contexts + metastasis_contexts:
        # Extract tumor size - prefer nephrectomy/tumor-associated sizes over imaging nodule sizes
        if pathology["tumor_size_cm"] is None:
            # Look for size explicitly associated with tumor/nephrectomy context
            tumor_size_patterns = [
                r'tumor\s+(\d+\.?\d*)\s*cm',
                r'(\d+\.?\d*)\s*cm\s*tumor',
                r'(?:nephrectomy|size|measuring|measured|dimension)[:\s]*(\d+\.?\d*)\s*cm',
                r'(\d+\.?\d*)\s*cm[^.;]*?(?:nephrectomy|tumor|mass|carcinoma)',
            ]
            for pattern in tumor_size_patterns:
                size_match = re.search(pattern, text, re.IGNORECASE)
                if size_match:
                    pathology["tumor_size_cm"] = float(size_match.group(1))
                    break

            # Fallback: if no tumor-specific size found, look for any size in nephrectomy/pathology contexts
            if pathology["tumor_size_cm"] is None:
                # Only use this fallback for pathology_texts or texts clearly about nephrectomy
                if text in pathology_texts or any(kw in text.lower() for kw in ['nephrectomy', 'fuhrman', 'pt3', 'pt2', 'pt1']):
                    size_match = re.search(r'(\d+\.?\d*)\s*cm', text)
                    if size_match:
                        pathology["tumor_size_cm"] = float(size_match.group(1))

        # Extract Fuhrman grade / WHO/ISUP grade
        if pathology["fuhrman_grade"] is None:
            grade_match = re.search(r'Fuhrman\s+grade\s*(\d)', text, re.IGNORECASE)
            if grade_match:
                pathology["fuhrman_grade"] = int(grade_match.group(1))
            else:
                # Handle Roman numeral grades (I, II, III, IV)
                roman_match = re.search(r'Fuhrman\s+grade\s+(I{1,3}V?|IV)', text, re.IGNORECASE)
                if roman_match:
                    roman = roman_match.group(1).upper()
                    roman_map = {'I': 1, 'II': 2, 'III': 3, 'IV': 4}
                    pathology["fuhrman_grade"] = roman_map.get(roman)
            if pathology["fuhrman_grade"] is None:
                # Also match WHO/ISUP or ISUP/WHO grade (equivalent grading system for clear cell RCC)
                grade_match = re.search(r'(?:WHO/ISUP|ISUP/WHO|ISUP|WHO)\s+grade\s*(\d)', text, re.IGNORECASE)
                if grade_match:
                    pathology["fuhrman_grade"] = int(grade_match.group(1))
            if pathology["fuhrman_grade"] is None:
                # Also match 'Nuclear grade' (synonymous with Fuhrman/ISUP grade in clear cell RCC)
                grade_match = re.search(r'Nuclear\s+grade\s*(\d)', text, re.IGNORECASE)
                if grade_match:
                    pathology["fuhrman_grade"] = int(grade_match.group(1))

        # Extract necrosis status
        if pathology["tumor_necrosis"] is None:
            if re.search(r'necrosis', text, re.IGNORECASE):
                if re.search(r'no\s+necrosis|without\s+necrosis|absent\s+necrosis', text, re.IGNORECASE):
                    pathology["tumor_necrosis"] = False
                else:
                    pathology["tumor_necrosis"] = True

    return pathology


def calculate_leibovich_score(pathology: dict) -> dict:
    """
    Calculate the 2018 Leibovich prognostic score for clear cell RCC.

    Point system:
    - pT stage: T1/T2 = 0, T3a/T3b = 3, T4 = 7
    - Tumor size: <5 cm = 0, 5-7 cm = 2, >7 cm = 4
    - Fuhrman grade: 1/2 = 0, 3 = 3, 4 = 5
    - Tumor necrosis: absent = 0, present = 3
    - Nodal status: N0 = 0, N1 = 5
    """

    missing_data = []

    # pT stage points
    pt_stage = pathology.get("pT_stage")
    if pt_stage in ["pT1", "pT2"]:
        t_points = 0
    elif pt_stage in ["pT3a", "pT3b"]:
        t_points = 3
    elif pt_stage == "pT4":
        t_points = 7
    else:
        t_points = 0
        if pt_stage is None:
            missing_data.append("pT_stage")

    # Tumor size points
    tumor_size = pathology.get("tumor_size_cm")
    if tumor_size is not None:
        if tumor_size < 5:
            size_points = 0
        elif tumor_size <= 7:
            size_points = 2
        else:
            size_points = 4
    else:
        size_points = None
        missing_data.append("tumor_size_cm")

    # Fuhrman grade points
    fuhrman_grade = pathology.get("fuhrman_grade")
    if fuhrman_grade in [1, 2]:
        grade_points = 0
    elif fuhrman_grade == 3:
        grade_points = 3
    elif fuhrman_grade == 4:
        grade_points = 5
    else:
        grade_points = None
        if fuhrman_grade is None:
            missing_data.append("fuhrman_grade")

    # Tumor necrosis points
    necrosis = pathology.get("tumor_necrosis", False)
    necrosis_points = 3 if necrosis else 0

    # Nodal status points
    nodal_status = pathology.get("nodal_status", "N0")
    node_points = 5 if nodal_status == "N1" else 0

    # Total score (treat missing points as 0 for minimum estimate, flag as incomplete)
    score_components = [t_points, size_points, grade_points, necrosis_points, node_points]
    if any(p is None for p in score_components):
        total_score = sum(p for p in score_components if p is not None)
        score_incomplete = True
    else:
        total_score = sum(score_components)
        score_incomplete = False

    # Risk group
    if total_score <= 5:
        risk_group = "Low"
    elif total_score <= 9:
        risk_group = "Intermediate"
    else:
        risk_group = "High"

    # 5-year outcome estimates based on risk group
    if risk_group == "Low":
        recurrence_risk_5yr = "10-15%"
        css_survival_5yr = "90-95%"
    elif risk_group == "Intermediate":
        recurrence_risk_5yr = "40-50%"
        css_survival_5yr = "70-80%"
    else:  # High
        recurrence_risk_5yr = "70-80%"
        css_survival_5yr = "40-50%"

    return {
        "score_breakdown": {
            "pT_stage": {"value": pt_stage, "points": t_points},
            "tumor_size_cm": {"value": tumor_size, "points": size_points},
            "fuhrman_grade": {"value": fuhrman_grade, "points": grade_points},
            "tumor_necrosis": {"value": necrosis, "points": necrosis_points},
            "nodal_status": {"value": nodal_status, "points": node_points}
        },
        "total_score": total_score,
        "score_incomplete": score_incomplete,
        "missing_data": missing_data,
        "risk_group": risk_group,
        "recurrence_risk_5yr": recurrence_risk_5yr,
        "css_survival_5yr": css_survival_5yr
    }


def main(patient_id: str):
    """Main function to calculate the Leibovich score for a given patient."""

    # Step 1: Query patient data from EHR
    data = query_patient_data(patient_id)

    # Step 2: Extract pathology variables
    pathology = extract_pathology_data(data)

    # Step 3: Calculate Leibovich score
    result = calculate_leibovich_score(pathology)

    # Step 4: Output results
    print("=" * 60)
    print("2018 Leibovich Model for Renal Cell Carcinoma")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Warn about missing data
    if result.get("missing_data"):
        print("WARNING: The following data could not be extracted from the EHR:")
        for field in result["missing_data"]:
            print(f"  - {field}")
        if result.get("score_incomplete"):
            print("  Score is a MINIMUM estimate (missing fields counted as 0 points).")
        print()

    print("Score Breakdown:")
    for var, info in result["score_breakdown"].items():
        value_str = info['value'] if info['value'] is not None else "NOT FOUND"
        points_str = info['points'] if info['points'] is not None else "?"
        print(f"  {var}: {value_str} -> {points_str} points")
    print()
    print(f"Total Leibovich Score: {result['total_score']}")
    if result.get("score_incomplete"):
        print(f"  (minimum estimate - {len(result.get('missing_data', []))} field(s) missing)")
    print(f"Risk Group: {result['risk_group']}")
    print(f"5-Year Recurrence Risk: {result['recurrence_risk_5yr']}")
    print(f"5-Year Cancer-Specific Survival: {result['css_survival_5yr']}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="2018 Leibovich Model for Renal Cell Carcinoma"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    main(args.patient_id)
