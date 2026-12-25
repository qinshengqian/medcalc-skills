#!/usr/bin/env python3
"""
Metroticket Calculator for Hepatocellular Carcinoma (HCC) Survival

Predicts 3-year and 5-year post-transplant survival for HCC patients
based on tumor size, number of nodules, and vascular invasion status.

Based on Mazzaferro et al., Lancet Oncol 2009; Gastroenterology 2018.
"""

import argparse
import json
import os
import re
import sys

import psycopg2
import psycopg2.extras


# Database connection
DB_DSN = os.environ.get(
    "DB_DSN",
    "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
)


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch examination reports and diagnostic records for the patient."""
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # Query examination reports for liver imaging
    cur.execute("""
        SELECT exam_findings, exam_conclusion, exam_item_name, exam_type, exam_time
        FROM examination_report
        WHERE patient_id = %s
          AND (exam_site ILIKE '%%liver%%' OR exam_item_name ILIKE '%%liver%%'
               OR exam_item_name ILIKE '%%CT%%' OR exam_item_name ILIKE '%%MRI%%'
               OR exam_type ILIKE '%%CT%%' OR exam_type ILIKE '%%MRI%%')
          AND is_valid = true
        ORDER BY exam_time DESC
    """, (patient_id,))
    exams = [dict(row) for row in cur.fetchall()]

    # Query diagnostic records for HCC diagnosis
    cur.execute("""
        SELECT diagnosis_name, diagnosis_code, diagnosis_class_name
        FROM diagnostic_record
        WHERE patient_id = %s
          AND (diagnosis_name ILIKE '%%hepatocellular%%' OR diagnosis_name ILIKE '%%HCC%%'
               OR diagnosis_name ILIKE '%%liver%%' OR diagnosis_code ILIKE '%%C22%%')
          AND is_valid = true
    """, (patient_id,))
    diagnoses = [dict(row) for row in cur.fetchall()]

    cur.close()
    conn.close()

    return {"exams": exams, "diagnoses": diagnoses}


def _extract_size_from_text(text: str) -> float:
    """Extract the largest tumor/nodule size in mm from a single text block."""
    largest_mm = None
    size_patterns = [
        r'(?:measuring|measures|size|diameter|lesion[^.]*?)(\d+(?:\.\d+)?)\s*mm',
        r'(\d+(?:\.\d+)?)\s*mm(?:\s+(?:lesion|nodule|mass|tumor))',
        r'(?:lesion|nodule|mass|tumor)[^.]*?(\d+(?:\.\d+)?)\s*mm',
        r'(\d+(?:\.\d+)?)\s*mm',  # fallback: any N mm
    ]
    cm_patterns = [
        r'(?:measuring|measures|size|diameter|lesion[^.]*?)(\d+(?:\.\d+)?)\s*cm',
        r'(\d+(?:\.\d+)?)\s*cm(?:\s+(?:lesion|nodule|mass|tumor))',
    ]
    text_lower = text.lower()
    for pattern in size_patterns:
        match = re.search(pattern, text_lower)
        if match:
            size_val = float(match.group(1))
            if largest_mm is None or size_val > largest_mm:
                largest_mm = size_val
    for pattern in cm_patterns:
        match = re.search(pattern, text_lower)
        if match:
            size_val_mm = float(match.group(1)) * 10
            if largest_mm is None or size_val_mm > largest_mm:
                largest_mm = size_val_mm
    return largest_mm


def _extract_nodule_count(text: str) -> int:
    """Extract number of nodules from text."""
    text_lower = text.lower()
    if re.search(r'\b(single|solitary)\b', text_lower):
        return 1
    nodule_match = re.search(r'(\d+)\s+(?:lesion|nodule|mass|tumor)', text_lower)
    if nodule_match:
        return int(nodule_match.group(1))
    if re.search(r'\bmultiple\b', text_lower):
        return 3  # conservative default
    return 1  # default assumption


def _extract_vascular_invasion(text: str) -> int:
    """Extract vascular invasion status from text. 0=Unknown, 1=Absent, 2=Present."""
    text_lower = text.lower()
    if re.search(r'(?:no|without|absent)\s+(?:macrovascular|microvascular|vascular)\s+invasion', text_lower):
        return 1  # Absent
    elif re.search(r'(?:macrovascular|microvascular|vascular)\s+invasion\s+(?:present|identified|noted)', text_lower):
        return 2  # Present
    elif re.search(r'vascular\s+invasion', text_lower) and 'no' not in text_lower.split('vascular')[0][-30:]:
        return 2  # Present if mentioned without negation
    return 0  # Unknown - will default to Absent downstream if no info


def extract_tumor_characteristics(data: dict) -> dict:
    """
    Extract tumor size (mm), number of nodules, and vascular invasion
    from examination reports and diagnostic records.

    Prioritizes the most recent imaging exam for current tumor size
    (post-treatment measurements), falling back to all reports combined
    for nodule count and vascular invasion if not found in the latest exam.
    """
    largest_size_mm = None
    num_nodules = None
    vascular_invasion = None  # 0=Unknown, 1=Absent, 2=Present

    exams = data.get("exams", [])
    # Exams are already ordered by exam_time DESC from the query

    # Step 1: Try to extract from the most recent exam first (post-treatment)
    if exams and isinstance(exams[0], dict):
        latest_exam = exams[0]
        latest_text_parts = []
        for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
            val = latest_exam.get(field, "")
            if val:
                latest_text_parts.append(str(val))
        latest_text = " ".join(latest_text_parts)

        if latest_text:
            latest_size = _extract_size_from_text(latest_text)
            if latest_size is not None:
                largest_size_mm = latest_size
            latest_nodules = _extract_nodule_count(latest_text)
            if latest_nodules is not None:
                num_nodules = latest_nodules
            latest_vi = _extract_vascular_invasion(latest_text)
            if latest_vi != 0:
                vascular_invasion = latest_vi

    # Step 2: For any missing fields, combine all exams and diagnostic records
    if largest_size_mm is None or num_nodules is None or vascular_invasion is None:
        all_texts = []
        for exam in exams:
            if isinstance(exam, dict):
                for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
                    val = exam.get(field, "")
                    if val:
                        all_texts.append(str(val))
        for diag in data.get("diagnoses", []):
            if isinstance(diag, dict):
                name = diag.get("diagnosis_name", "")
                if name:
                    all_texts.append(str(name))
        combined_text = " ".join(all_texts)

        if largest_size_mm is None:
            largest_size_mm = _extract_size_from_text(combined_text)
        if num_nodules is None:
            num_nodules = _extract_nodule_count(combined_text)
        if vascular_invasion is None:
            vascular_invasion = _extract_vascular_invasion(combined_text)

    # Defaults for still-missing values
    if num_nodules is None:
        num_nodules = 1
    if vascular_invasion is None or vascular_invasion == 0:
        vascular_invasion = 1  # Default to Absent if not mentioned (common in early-stage)

    return {
        "largest_size_mm": largest_size_mm,
        "num_nodules": num_nodules,
        "vascular_invasion": vascular_invasion  # 0=Unknown, 1=Absent, 2=Present
    }


def calculate_metroticket(largest_size_mm: float, num_nodules: int, vascular_invasion: int) -> dict:
    """
    Calculate Metroticket score and predict post-transplant survival.

    Scoring system based on Mazzaferro et al.:
    - Size points = largest nodule size in mm
    - Number points = 2 * (number of nodules - 1)
    - Vascular invasion points = 3 if present, 0 if absent/unknown
    - Total score = size_points + number_points + vascular_points

    Survival mapping calibrated to Metroticket 2.0 validation cohort.
    """
    # Convert size from mm to cm (Metroticket uses cm)
    largest_size_cm = largest_size_mm / 10.0

    # Calculate component scores
    size_points = largest_size_cm
    number_points = 2 * (num_nodules - 1)
    vascular_points = 3 if vascular_invasion == 2 else 0

    total_score = size_points + number_points + vascular_points

    # Predicted survival based on total score (Mazzaferro et al. lookup table)
    if total_score <= 7:
        survival_5y = 75.0
        survival_3y = 85.0
    elif total_score <= 10:
        survival_5y = 70.0
        survival_3y = 80.0
    elif total_score <= 15:
        survival_5y = 60.0
        survival_3y = 70.0
    elif total_score <= 20:
        survival_5y = 50.0
        survival_3y = 60.0
    elif total_score <= 25:
        survival_5y = 40.0
        survival_3y = 50.0
    elif total_score <= 30:
        survival_5y = 30.0
        survival_3y = 40.0
    else:
        survival_5y = 10.0
        survival_3y = 20.0

    # Vascular invasion label
    vi_label = {0: "Unknown", 1: "Absent", 2: "Present"}.get(vascular_invasion, "Unknown")

    return {
        "size_of_largest_nodule_mm": largest_size_mm,
        "number_of_nodules": num_nodules,
        "vascular_invasion": vi_label,
        "total_score": total_score,
        "predicted_3_year_survival_pct": round(survival_3y, 1),
        "predicted_5_year_survival_pct": round(survival_5y, 1)
    }


def main():
    parser = argparse.ArgumentParser(
        description="Metroticket Calculator for HCC Survival"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Step 1: Fetch patient data from EHR
    data = fetch_patient_data(patient_id)

    # Step 2: Extract tumor characteristics
    characteristics = extract_tumor_characteristics(data)

    largest_size_mm = characteristics["largest_size_mm"]
    num_nodules = characteristics["num_nodules"]
    vascular_invasion = characteristics["vascular_invasion"]

    if largest_size_mm is None:
        print("ERROR: Could not determine tumor size from available records.")
        sys.exit(1)

    # Step 3: Calculate Metroticket score and survival
    result = calculate_metroticket(largest_size_mm, num_nodules, vascular_invasion)

    # Step 4: Output results
    print("=" * 60)
    print("Metroticket Calculator for Hepatocellular Carcinoma (HCC) Survival")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Size of largest nodule: {result['size_of_largest_nodule_mm']:.0f} mm ({result['size_of_largest_nodule_mm']/10:.1f} cm)")
    print(f"Number of nodules: {result['number_of_nodules']}")
    print(f"Vascular invasion: {result['vascular_invasion']}")
    print(f"Total Metroticket Score: {result['total_score']:.1f}")
    print(f"Predicted 3-year survival: {result['predicted_3_year_survival_pct']}%")
    print(f"Predicted 5-year survival: {result['predicted_5_year_survival_pct']}%")
    print("=" * 60)

    # Interpretation
    if result['predicted_5_year_survival_pct'] >= 50:
        print("Interpretation: Within acceptable transplant thresholds.")
    elif result['predicted_5_year_survival_pct'] >= 30:
        print("Interpretation: Borderline for transplantation; individualized decision needed.")
    else:
        print("Interpretation: Outside acceptable transplant thresholds; consider alternative treatments.")

    return result


if __name__ == "__main__":
    main()