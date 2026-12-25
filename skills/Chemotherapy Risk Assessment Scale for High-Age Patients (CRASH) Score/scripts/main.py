#!/usr/bin/env python3
"""
Chemotherapy Risk Assessment Scale for High-Age Patients (CRASH) Score Calculator

Assesses the individual risk of severe toxicity from chemotherapy in older patients.
Computes hematologic and nonhematologic subscores and a combined risk category.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import re
import sys

import psycopg2


# Database connection string
DB_DSN = "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant data from the EHR for CRASH Score calculation."""
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    # Query vital signs for diastolic blood pressure
    cur.execute("""
        SELECT diastolic_pressure, measure_time
        FROM vital_signs
        WHERE patient_id = %s
          AND diastolic_pressure IS NOT NULL
          AND (is_valid IS NOT FALSE)
        ORDER BY measure_time DESC
        LIMIT 1
    """, (patient_id,))
    vitals_row = cur.fetchone()

    # Query laboratory results for LDH (search both full name and abbreviation)
    cur.execute("""
        SELECT test_result, unit, report_time
        FROM laboratory_result
        WHERE patient_id = %s
          AND (test_item_name ILIKE '%%lactate dehydrogenase%%'
               OR test_item_name ILIKE '%%ldh%%')
          AND (is_valid IS NOT FALSE)
        ORDER BY report_time DESC
        LIMIT 1
    """, (patient_id,))
    ldh_row = cur.fetchone()

    # Query examination report for ECOG, IADL, MMSE, MNA
    cur.execute("""
        SELECT exam_conclusion, exam_findings, intact_exam_report
        FROM examination_report
        WHERE patient_id = %s
          AND (is_valid IS NOT FALSE)
        ORDER BY report_time DESC
        LIMIT 1
    """, (patient_id,))
    exam_row = cur.fetchone()

    cur.close()
    conn.close()

    return {
        "vitals": vitals_row,  # (diastolic_pressure, measure_time) or None
        "ldh": ldh_row,       # (test_result, unit, report_time) or None
        "exam": exam_row,     # (exam_conclusion, exam_findings, intact_exam_report) or None
    }


def extract_exam_values(exam_row) -> dict:
    """Extract ECOG, IADL, MMSE, MNA values from exam report text fields."""
    values = {"ecog": None, "iadl": None, "mmse": None, "mna": None}

    if not exam_row:
        return values

    # Combine relevant text fields for searching
    text_parts = []
    for field in exam_row:
        if field:
            text_parts.append(str(field))
    combined_text = " ".join(text_parts)

    # Extract ECOG
    ecog_match = re.search(r"ECOG[^0-9]*(\d)", combined_text, re.IGNORECASE)
    if ecog_match:
        values["ecog"] = int(ecog_match.group(1))

    # Extract IADL
    iadl_match = re.search(r"IADL[^0-9]*(\d+)", combined_text, re.IGNORECASE)
    if iadl_match:
        values["iadl"] = int(iadl_match.group(1))

    # Extract MMSE
    mmse_match = re.search(r"MMSE[^0-9]*(\d+)", combined_text, re.IGNORECASE)
    if mmse_match:
        values["mmse"] = int(mmse_match.group(1))

    # Extract MNA
    mna_match = re.search(r"MNA[^0-9]*(\d+)", combined_text, re.IGNORECASE)
    if mna_match:
        values["mna"] = int(mna_match.group(1))

    return values


def calculate_crash_score(dbp: float, iadl: int, ldh: float, ecog: int, mmse: int, mna: int) -> dict:
    """
    Calculate the CRASH Score based on the validated scoring system.

    Hematologic Subscore:
      - Diastolic BP: ≤72 mmHg = 0, >72 mmHg = +1
      - IADL: 26-29 = 0, 10-25 = +1
      - LDH: 0-459 U/L = 0, >459 U/L = +2

    Nonhematologic Subscore:
      - ECOG PS: 0 = 0, 1-2 = +1, 3-4 = +2
      - MMSE: 30 = 0, <30 = +2
      - MNA: 28-30 = 0, <28 = +2

    Combined Score = Hematologic + Nonhematologic
    """

    hematologic_score = 0
    nonhematologic_score = 0

    # --- Hematologic Subscore ---
    # Diastolic blood pressure
    if dbp > 72:
        hematologic_score += 1

    # IADL
    if 10 <= iadl <= 25:
        hematologic_score += 1
    # 26-29 scores 0

    # LDH
    if ldh > 459:
        hematologic_score += 2

    # --- Nonhematologic Subscore ---
    # ECOG Performance Status
    if ecog == 0:
        nonhematologic_score += 0
    elif 1 <= ecog <= 2:
        nonhematologic_score += 1
    elif 3 <= ecog <= 4:
        nonhematologic_score += 2

    # MMSE
    if mmse < 30:
        nonhematologic_score += 2

    # MNA
    if mna < 28:
        nonhematologic_score += 2

    # --- Combined Score ---
    combined_score = hematologic_score + nonhematologic_score

    # Risk category
    if combined_score <= 3:
        risk_category = "Low risk"
    elif 4 <= combined_score <= 6:
        risk_category = "Medium-low risk"
    elif 7 <= combined_score <= 9:
        risk_category = "Medium-high risk"
    else:
        risk_category = "High risk"

    return {
        "hematologic_score": hematologic_score,
        "nonhematologic_score": nonhematologic_score,
        "combined_score": combined_score,
        "risk_category": risk_category,
        "details": {
            "diastolic_bp": {"value": dbp, "points": 1 if dbp > 72 else 0},
            "iadl": {"value": iadl, "points": 1 if 10 <= iadl <= 25 else 0},
            "ldh": {"value": ldh, "points": 2 if ldh > 459 else 0},
            "ecog": {
                "value": ecog,
                "points": 0 if ecog == 0 else (1 if 1 <= ecog <= 2 else 2),
            },
            "mmse": {"value": mmse, "points": 2 if mmse < 30 else 0},
            "mna": {"value": mna, "points": 2 if mna < 28 else 0},
        },
    }


def main(patient_id: str, ecog_override=None, iadl_override=None,
         mmse_override=None, mna_override=None):
    # Fetch patient data from EHR
    raw_data = fetch_patient_data(patient_id)

    # Parse diastolic BP
    vitals_row = raw_data.get("vitals")
    if vitals_row:
        try:
            # Handle values like '68 mmHg' or plain numbers
            dbp_str = str(vitals_row[0]).strip()
            dbp = float(re.match(r'[\d.]+', dbp_str).group())
        except (ValueError, TypeError, AttributeError):
            dbp = 0.0
    else:
        dbp = 0.0

    # Parse LDH
    ldh_row = raw_data.get("ldh")
    if ldh_row:
        try:
            ldh = float(ldh_row[0])
        except (ValueError, TypeError):
            ldh = 0.0
    else:
        ldh = 0.0

    # Parse exam values (ECOG, IADL, MMSE, MNA)
    exam_row = raw_data.get("exam")
    exam_values = extract_exam_values(exam_row)

    ecog = ecog_override if ecog_override is not None else (exam_values.get("ecog") if exam_values.get("ecog") is not None else 0)
    iadl = iadl_override if iadl_override is not None else (exam_values.get("iadl") if exam_values.get("iadl") is not None else 29)
    mmse = mmse_override if mmse_override is not None else (exam_values.get("mmse") if exam_values.get("mmse") is not None else 30)
    mna = mna_override if mna_override is not None else (exam_values.get("mna") if exam_values.get("mna") is not None else 28)

    # Calculate CRASH Score
    result = calculate_crash_score(
        dbp=dbp, iadl=iadl, ldh=ldh, ecog=ecog, mmse=mmse, mna=mna
    )

    # Output
    print("=" * 60)
    print("CRASH Score: Chemotherapy Risk Assessment Scale")
    print("for High-Age Patients")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Input Values ---")
    print(f"  Diastolic BP:       {dbp} mmHg")
    print(f"  IADL Score:         {iadl}")
    print(f"  LDH:                {ldh} U/L")
    print(f"  ECOG PS:            {ecog}")
    print(f"  MMSE:               {mmse}")
    print(f"  MNA:                {mna}")
    print()
    print("--- Hematologic Subscore ---")
    d = result["details"]
    print(f"  Diastolic BP >72:   {d['diastolic_bp']['points']} pt(s)")
    print(f"  IADL 10-25:         {d['iadl']['points']} pt(s)")
    print(f"  LDH >459:           {d['ldh']['points']} pt(s)")
    print(f"  Subtotal:           {result['hematologic_score']}")
    print()
    print("--- Nonhematologic Subscore ---")
    print(f"  ECOG PS:            {d['ecog']['points']} pt(s)")
    print(f"  MMSE <30:           {d['mmse']['points']} pt(s)")
    print(f"  MNA <28:            {d['mna']['points']} pt(s)")
    print(f"  Subtotal:           {result['nonhematologic_score']}")
    print()
    print("--- Combined CRASH Score ---")
    print(f"  Total Score:        {result['combined_score']}")
    print(f"  Risk Category:      {result['risk_category']}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="CRASH Score Calculator for chemotherapy toxicity risk in older patients"
    )
    parser.add_argument(
        "--patient_id", required=True, help="The unique patient identifier"
    )
    parser.add_argument(
        "--ecog", type=int, default=None,
        help="Override ECOG Performance Status (0-4)"
    )
    parser.add_argument(
        "--iadl", type=int, default=None,
        help="Override IADL score (8-29)"
    )
    parser.add_argument(
        "--mmse", type=int, default=None,
        help="Override MMSE score (0-30)"
    )
    parser.add_argument(
        "--mna", type=int, default=None,
        help="Override MNA score (0-30)"
    )
    args = parser.parse_args()
    main(args.patient_id, ecog_override=args.ecog, iadl_override=args.iadl,
         mmse_override=args.mmse, mna_override=args.mna)
