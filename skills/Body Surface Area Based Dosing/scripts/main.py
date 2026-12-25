#!/usr/bin/env python3
"""
Body Surface Area Based Dosing Calculator

Calculates BSA using the Mosteller formula and computes the actual
drug dose in milligrams based on a prescribed mg/m² regimen.

Usage:
    python main.py --patient_id <PATIENT_ID> --dose_per_m2 <DOSE_PER_M2>
"""

import argparse
import math
import os
import re

import psycopg2
import psycopg2.extras


def parse_numeric(value: str) -> float:
    """Extract the leading numeric portion from a string (e.g. '160 cm' -> 160.0)."""
    match = re.match(r"^[^\d]*(\d+\.?\d*)", str(value).strip())
    if match:
        return float(match.group(1))
    raise ValueError(f"Cannot parse numeric value from '{value}'")


def get_db_connection():
    """Establish a database connection using the configured DSN."""
    dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(dsn)
    conn.set_session(autocommit=True, readonly=True)
    return conn


def get_patient_vitals(patient_id: str) -> dict:
    """Retrieve height and weight from the EHR vital_signs table."""
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        cur.execute("""
            SELECT patient_id, height, weight
            FROM vital_signs
            WHERE patient_id = %s
              AND height IS NOT NULL AND height != ''
              AND weight IS NOT NULL AND weight != ''
            ORDER BY measure_time DESC
            LIMIT 1
        """, (patient_id,))

        row = cur.fetchone()
        if not row:
            raise ValueError(f"No vital signs found for patient {patient_id}")

        height_cm = parse_numeric(row["height"])
        weight_kg = parse_numeric(row["weight"])

        return {"height_cm": height_cm, "weight_kg": weight_kg}
    finally:
        conn.close()


def calculate_bsa(height_cm: float, weight_kg: float) -> float:
    """
    Calculate Body Surface Area using the Mosteller formula.

    BSA (m²) = sqrt(height(cm) * weight(kg) / 3600)
    """
    return math.sqrt(height_cm * weight_kg / 3600)


def calculate_dose(bsa: float, dose_per_m2: float) -> float:
    """
    Calculate the actual dose in mg.

    Actual Dose (mg) = BSA × dose_per_m²
    """
    return bsa * dose_per_m2


def main():
    parser = argparse.ArgumentParser(
        description="Body Surface Area Based Dosing Calculator"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="The unique patient identifier"
    )
    parser.add_argument(
        "--dose_per_m2", type=float, required=True,
        help="Prescribed dose in mg per m²"
    )
    parser.add_argument(
        "--weight_override", type=float, required=False, default=None,
        help="Override weight (kg) for BSA calculation, e.g. adjusted body weight for obese patients"
    )
    args = parser.parse_args()

    # Step 1: Get patient vitals
    vitals = get_patient_vitals(args.patient_id)
    height_cm = vitals["height_cm"]
    actual_weight_kg = vitals["weight_kg"]
    weight_kg = args.weight_override if args.weight_override is not None else actual_weight_kg

    # Step 2: Calculate BSA
    bsa = calculate_bsa(height_cm, weight_kg)

    # Step 3: Calculate actual dose
    actual_dose_mg = calculate_dose(bsa, args.dose_per_m2)

    # Output results
    bmi = actual_weight_kg / (height_cm / 100) ** 2
    print("=" * 50)
    print("Body Surface Area Based Dosing Calculator")
    print("=" * 50)
    print(f"Patient ID:       {args.patient_id}")
    print(f"Height:           {height_cm} cm")
    print(f"Actual Weight:    {actual_weight_kg} kg")
    if args.weight_override is not None:
        print(f"Dosing Weight:    {weight_kg} kg (AdjBW override)")
    else:
        print(f"Dosing Weight:    {weight_kg} kg (actual)")
    print(f"BMI:              {bmi:.1f} kg/m²")
    print("-" * 50)
    print(f"BSA (Mosteller):  {bsa:.3f} m²")
    print(f"Dose per m²:      {args.dose_per_m2} mg/m²")
    print(f"Actual Dose:      {actual_dose_mg:.1f} mg")
    print("=" * 50)


if __name__ == "__main__":
    main()