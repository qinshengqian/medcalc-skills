#!/usr/bin/env python3
"""
GWTG-Heart Failure Risk Score Calculator

Predicts all-cause in-hospital mortality in admitted patients with heart failure.
Uses the validated GWTG-HF risk model based on 7 clinical variables.

Reference: Peterson PN, et al. Circ Cardiovasc Qual Outcomes. 2010;3(1):25-32.
"""

import argparse
import math
import psycopg2


DB_DSN = "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch required clinical variables from EHR database."""
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    # Fetch vitals (systolic BP, heart rate)
    cur.execute("""
        SELECT systolic_pressure, heart_rate, pulse
        FROM vital_signs
        WHERE patient_id = %s
        AND is_valid = TRUE
        ORDER BY measure_time DESC
        LIMIT 1
    """, (patient_id,))
    vitals_row = cur.fetchone()
    vitals_data = {
        "systolic_pressure": int(vitals_row[0]) if vitals_row and vitals_row[0] else None,
        "heart_rate": int(vitals_row[1]) if vitals_row and vitals_row[1] else None,
        "pulse": int(vitals_row[2]) if vitals_row and vitals_row[2] else None,
    } if vitals_row else {}

    # Fetch labs (BUN, sodium)
    cur.execute("""
        SELECT test_item_name, test_result, unit
        FROM laboratory_result
        WHERE patient_id = %s
        AND is_valid = TRUE
        AND test_item_name IN ('Sodium', 'Blood Urea Nitrogen (BUN)')
        ORDER BY report_time DESC
    """, (patient_id,))
    labs_rows = cur.fetchall()
    labs_data = {}
    for row in labs_rows:
        item_name = row[0]
        result_val = row[1]
        if "Sodium" in item_name:
            labs_data["sodium"] = float(result_val) if result_val else None
        elif "BUN" in item_name or "Urea Nitrogen" in item_name:
            labs_data["bun"] = float(result_val) if result_val else None

    # Fetch patient demographics (age, ethnicity) and comorbidities
    cur.execute("""
        SELECT e.patient_age, p.ethnicity, e.medical_history
        FROM patient_information p
        LEFT JOIN examination_report e ON e.patient_id = p.patient_id
        WHERE p.patient_id = %s
        LIMIT 1
    """, (patient_id,))
    demo_row = cur.fetchone()
    demo_data = {
        "age": demo_row[0] if demo_row and demo_row[0] else None,
        "ethnicity": demo_row[1] if demo_row else None,
        "medical_history": demo_row[2] if demo_row else None,
    } if demo_row else {}

    # Check for COPD diagnosis
    cur.execute("""
        SELECT diagnosis_name
        FROM diagnostic_record
        WHERE patient_id = %s
        AND is_valid = TRUE
        AND (diagnosis_name ILIKE '%%COPD%%'
             OR diagnosis_name ILIKE '%%chronic obstructive%%'
             OR diagnosis_name ILIKE '%%emphysema%%'
             OR diagnosis_name ILIKE '%%chronic bronchitis%%')
        LIMIT 1
    """, (patient_id,))
    copd_row = cur.fetchone()
    has_copd_diagnosis = copd_row is not None

    # Also check medical history for COPD mentions
    med_hist = demo_data.get("medical_history", "") or ""
    has_copd_history = "copd" in med_hist.lower() or "chronic obstructive pulmonary" in med_hist.lower()

    cur.close()
    conn.close()

    return {
        "vitals": vitals_data,
        "labs": labs_data,
        "demographics": demo_data,
        "copd": has_copd_diagnosis or has_copd_history,
    }


def calculate_gwtg_hf_score(age: int, systolic_bp: int, heart_rate: int,
                             bun: float, sodium: float, copd: bool = False,
                             black_race: bool = False) -> dict:
    """
    Calculate GWTG-Heart Failure Risk Score.

    Parameters:
        age: Patient age in years
        systolic_bp: Systolic blood pressure in mm Hg
        heart_rate: Heart rate in beats per minute
        bun: Blood Urea Nitrogen in mg/dL
        sodium: Serum sodium in mEq/L
        copd: History of COPD (True/False)
        black_race: Black race (optional, True/False)

    Returns:
        Dictionary with total points and predicted mortality
    """
    points = 0

    # Age points
    if age < 55:
        points += 0
    elif 55 <= age <= 64:
        points += 4
    elif 65 <= age <= 74:
        points += 8
    elif 75 <= age <= 84:
        points += 12
    else:  # age >= 85
        points += 16

    # Systolic BP points (lower BP = higher risk)
    if systolic_bp >= 161:
        points += 0
    elif 141 <= systolic_bp <= 160:
        points += 3
    elif 121 <= systolic_bp <= 140:
        points += 6
    elif 101 <= systolic_bp <= 120:
        points += 9
    else:  # systolic_bp <= 100
        points += 12

    # Heart rate points
    if heart_rate < 61:
        points += 3
    elif 61 <= heart_rate <= 70:
        points += 2
    elif 71 <= heart_rate <= 80:
        points += 1
    elif 81 <= heart_rate <= 100:
        points += 0
    elif 101 <= heart_rate <= 120:
        points += 1
    else:  # heart_rate > 120
        points += 2

    # BUN points
    if bun < 15:
        points += 0
    elif 15 <= bun <= 24:
        points += 4
    elif 25 <= bun <= 34:
        points += 8
    elif 35 <= bun <= 44:
        points += 12
    else:  # bun >= 45
        points += 16

    # Sodium points (lower sodium = higher risk)
    if sodium > 138:
        points += 0
    elif 135 <= sodium <= 138:
        points += 3
    elif 130 <= sodium <= 134:
        points += 6
    elif 125 <= sodium <= 129:
        points += 9
    else:  # sodium < 125
        points += 12

    # COPD points
    if copd:
        points += 2

    # Black race points (optional - reduces risk)
    if black_race:
        points += -3

    # Calculate predicted mortality using logistic equation
    log_odds = -8.257 + (0.083 * points)
    probability = 1 / (1 + math.exp(-log_odds))
    predicted_mortality = probability * 100

    return {
        "total_points": points,
        "predicted_mortality_percent": round(predicted_mortality, 2),
        "variables": {
            "age": age,
            "systolic_bp": systolic_bp,
            "heart_rate": heart_rate,
            "bun": bun,
            "sodium": sodium,
            "copd": copd,
            "black_race": black_race
        }
    }


def main():
    parser = argparse.ArgumentParser(
        description="GWTG-Heart Failure Risk Score Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = fetch_patient_data(patient_id)

    # Extract variables
    vitals = data.get("vitals", {})
    labs = data.get("labs", {})
    demos = data.get("demographics", {})

    age = demos.get("age", 0) or 0
    systolic_bp = vitals.get("systolic_pressure", 0) or 0
    heart_rate = vitals.get("heart_rate", 0) or vitals.get("pulse", 0) or 0
    bun = labs.get("bun", 0) or 0
    sodium = labs.get("sodium", 0) or 0
    copd = data.get("copd", False)
    ethnicity = demos.get("ethnicity", "") or ""
    black_race = "black" in ethnicity.lower() if ethnicity else False

    # Calculate GWTG-HF score
    result = calculate_gwtg_hf_score(
        age=age,
        systolic_bp=systolic_bp,
        heart_rate=heart_rate,
        bun=bun,
        sodium=sodium,
        copd=copd,
        black_race=black_race
    )

    # Output results
    print(f"GWTG-Heart Failure Risk Score")
    print(f"=" * 50)
    print(f"Patient ID: {patient_id}")
    print(f"")
    print(f"Input Variables:")
    print(f"  Age: {result['variables']['age']} years")
    print(f"  Systolic BP: {result['variables']['systolic_bp']} mm Hg")
    print(f"  Heart Rate: {result['variables']['heart_rate']} bpm")
    print(f"  BUN: {result['variables']['bun']} mg/dL")
    print(f"  Sodium: {result['variables']['sodium']} mEq/L")
    print(f"  COPD: {'Yes' if result['variables']['copd'] else 'No'}")
    print(f"  Black Race: {'Yes' if result['variables']['black_race'] else 'No'}")
    print(f"")
    print(f"Result:")
    print(f"  Total Points: {result['total_points']}")
    print(f"  Predicted In-Hospital Mortality: {result['predicted_mortality_percent']}%")


if __name__ == "__main__":
    main()