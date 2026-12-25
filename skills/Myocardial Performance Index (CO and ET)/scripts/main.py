#!/usr/bin/env python3
"""
Myocardial Performance Index (Tei Index) and Cardiac Output Calculator

Calculates MPI from Doppler-derived time intervals obtained from
echocardiographic reports and reports estimated cardiac output.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import re
import sys

import psycopg2

# Database connection
DB_DSN = "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"


def get_db_connection():
    """Establish a database connection."""
    return psycopg2.connect(DB_DSN)


def fetch_echo_data(patient_id: str) -> list:
    """Fetch echocardiogram report data for the patient."""
    conn = get_db_connection()
    conn.autocommit = True
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = %s
              AND (exam_type ILIKE '%%echo%%'
                   OR exam_item_name ILIKE '%%echo%%'
                   OR exam_type ILIKE '%%Cardiology%%'
                   OR exam_findings ILIKE '%%doppler%%'
                   OR exam_findings ILIKE '%%ejection time%%'
                   OR exam_findings ILIKE '%%myocardial performance%%'
                   OR exam_findings ILIKE '%%closure-to-opening%%'
                   OR exam_findings ILIKE '%%LVET%%')
            ORDER BY exam_time DESC
            LIMIT 5
        """, (patient_id,))
        rows = cur.fetchall()
        return [
            {
                "exam_findings": r[0],
                "exam_conclusion": r[1],
                "intact_exam_report": r[2],
            }
            for r in rows
        ]
    finally:
        cur.close()
        conn.close()


def fetch_vital_signs(patient_id: str) -> dict:
    """Fetch vital signs for the patient."""
    conn = get_db_connection()
    conn.autocommit = True
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT heart_rate, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = %s
            ORDER BY measure_time DESC
            LIMIT 5
        """, (patient_id,))
        row = cur.fetchone()
        if row:
            return {
                "heart_rate": row[0],
                "systolic_pressure": row[1],
                "diastolic_pressure": row[2],
            }
        return {}
    finally:
        cur.close()
        conn.close()


def parse_echo_values(echo_data: list) -> dict:
    """Parse Doppler timing values from echo report text."""
    parsed = {
        "vc_to_opening_ms": None,
        "lvet_ms": None,
        "estimated_co": None,
    }

    combined_text = ""
    for row in echo_data:
        combined_text += " " + str(row.get("exam_findings", "") or "")
        combined_text += " " + str(row.get("intact_exam_report", "") or "")
        combined_text += " " + str(row.get("exam_conclusion", "") or "")

    # Parse valve closure-to-opening interval
    vc_patterns = [
        r'(?:closure-to-opening|VC-to-opening)[^0-9]*(\d+(?:\.\d+)?)\s*ms',
        r'(?:valve closure to opening)[^0-9]*(\d+(?:\.\d+)?)\s*ms',
    ]
    for pattern in vc_patterns:
        match = re.search(pattern, combined_text, re.IGNORECASE)
        if match:
            parsed["vc_to_opening_ms"] = float(match.group(1))
            break

    # Parse LV ejection time
    lvet_patterns = [
        r'(?:LV ejection time|LVET)[^0-9]*(\d+(?:\.\d+)?)\s*ms',
        r'(?:ejection time)[^0-9]*(\d+(?:\.\d+)?)\s*ms',
    ]
    for pattern in lvet_patterns:
        match = re.search(pattern, combined_text, re.IGNORECASE)
        if match:
            parsed["lvet_ms"] = float(match.group(1))
            break

    # Parse estimated cardiac output
    co_patterns = [
        r'(?:estimated cardiac output|estimated CO|cardiac output)[^0-9]*~?(\d+(?:\.\d+)?)\s*L/min',
        r'(?:CO)[^0-9]*~?(\d+(?:\.\d+)?)\s*L/min',
    ]
    for pattern in co_patterns:
        match = re.search(pattern, combined_text, re.IGNORECASE)
        if match:
            parsed["estimated_co"] = float(match.group(1))
            break

    return parsed


def parse_heart_rate(vital_data: dict) -> float:
    """Parse heart rate from vital signs data."""
    hr_str = str(vital_data.get("heart_rate", ""))
    match = re.search(r'(\d+(?:\.\d+)?)', hr_str)
    if match:
        return float(match.group(1))
    return None


def calculate_mpi(vc_to_opening_ms: float, lvet_ms: float) -> dict:
    """
    Calculate Myocardial Performance Index (Tei Index).

    Formula:
        Tei Index = (a - b) / b
    where:
        a = valve closure-to-opening interval (ICT + IRT + ET)
        b = LV ejection time (ET)
        ICT + IRT = a - b (isovolumic contraction + relaxation time)
    """
    ict_plus_irt = vc_to_opening_ms - lvet_ms
    tei_index = ict_plus_irt / lvet_ms

    return {
        "vc_to_opening_ms": vc_to_opening_ms,
        "lvet_ms": lvet_ms,
        "ict_plus_irt_ms": ict_plus_irt,
        "tei_index": round(tei_index, 3),
    }


def interpret_tei_index(tei_index: float) -> str:
    """Provide clinical interpretation of Tei Index value."""
    if tei_index < 0.40:
        return "Normal LV function"
    elif tei_index < 0.55:
        return "Mildly impaired LV function"
    elif tei_index < 0.70:
        return "Moderately impaired LV function"
    elif tei_index < 1.0:
        return "Severely impaired LV function"
    else:
        return "Very severely impaired LV function; consistent with cardiogenic shock physiology"


def interpret_cardiac_output(co: float) -> str:
    """Provide clinical interpretation of cardiac output value."""
    if co >= 4.0:
        return "Normal cardiac output"
    elif co >= 2.5:
        return "Low-normal / mildly reduced cardiac output"
    elif co >= 2.0:
        return "Moderately reduced cardiac output"
    else:
        return "Severely reduced cardiac output; cardiogenic shock territory"


def main(patient_id: str):
    """Main function to compute MPI and CO for a given patient."""
    # Step 1: Fetch patient data
    echo_data = fetch_echo_data(patient_id)
    vital_data = fetch_vital_signs(patient_id)

    if not echo_data:
        print(f"ERROR: No echocardiogram data found for patient {patient_id}")
        sys.exit(1)

    # Step 2: Parse echo data
    parsed_echo = parse_echo_values(echo_data)

    if parsed_echo["vc_to_opening_ms"] is None or parsed_echo["lvet_ms"] is None:
        print("ERROR: Could not extract Doppler timing intervals from echo reports")
        print(f"  Parsed data: {parsed_echo}")
        sys.exit(1)

    # Parse heart rate
    heart_rate = parse_heart_rate(vital_data)

    # Step 3: Calculate MPI
    mpi_results = calculate_mpi(
        parsed_echo["vc_to_opening_ms"],
        parsed_echo["lvet_ms"]
    )

    # Compile results
    results = {
        "patient_id": patient_id,
        "doppler_intervals": {
            "valve_closure_to_opening_ms": mpi_results["vc_to_opening_ms"],
            "lv_ejection_time_ms": mpi_results["lvet_ms"],
            "ict_plus_irt_ms": mpi_results["ict_plus_irt_ms"],
        },
        "myocardial_performance_index": mpi_results["tei_index"],
        "mpi_interpretation": interpret_tei_index(mpi_results["tei_index"]),
        "heart_rate_bpm": heart_rate,
    }

    # Add cardiac output if available
    if parsed_echo["estimated_co"] is not None:
        results["estimated_cardiac_output_l_min"] = parsed_echo["estimated_co"]
        results["cardiac_output_interpretation"] = interpret_cardiac_output(
            parsed_echo["estimated_co"]
        )

    # Print results
    separator = "=" * 80
    print(separator)
    print("MYOCARDIAL PERFORMANCE INDEX (Tei Index) & CARDIAC OUTPUT")
    print(separator)
    print(f"Patient ID: {patient_id}")
    print()
    print("Doppler-Derived Time Intervals:")
    print(f"  Valve closure-to-opening interval (a): {mpi_results['vc_to_opening_ms']:.0f} ms")
    print(f"  LV ejection time (b):                 {mpi_results['lvet_ms']:.0f} ms")
    print(f"  ICT + IRT (a - b):                     {mpi_results['ict_plus_irt_ms']:.0f} ms")
    print()
    print(f"Myocardial Performance Index (Tei Index): {mpi_results['tei_index']:.3f}")
    print(f"  Interpretation: {interpret_tei_index(mpi_results['tei_index'])}")
    print()
    if parsed_echo["estimated_co"] is not None:
        print(f"Estimated Cardiac Output: {parsed_echo['estimated_co']:.1f} L/min")
        print(f"  Interpretation: {interpret_cardiac_output(parsed_echo['estimated_co'])}")
    if heart_rate is not None:
        print(f"Heart Rate: {heart_rate:.0f} bpm")
    print()
    print("Formula: Tei Index = (a - b) / b")
    print(f"  = ({mpi_results['vc_to_opening_ms']:.0f} - {mpi_results['lvet_ms']:.0f}) / {mpi_results['lvet_ms']:.0f}")
    print(f"  = {mpi_results['ict_plus_irt_ms']:.0f} / {mpi_results['lvet_ms']:.0f}")
    print(f"  = {mpi_results['tei_index']:.3f}")
    print()
    print("Reference Ranges (Left Ventricle):")
    print("  Tei Index < 0.40: Normal")
    print("  Tei Index 0.40-0.55: Mildly impaired")
    print("  Tei Index 0.55-0.70: Moderately impaired")
    print("  Tei Index > 0.70: Severely impaired")
    print("  Tei Index > 1.0: Very severely impaired / cardiogenic shock")
    print()
    print("Reference Ranges (Cardiac Output):")
    print("  CO 4.0-8.0 L/min: Normal")
    print("  CO 2.5-4.0 L/min: Low-normal / mildly reduced")
    print("  CO 2.0-2.5 L/min: Moderately reduced")
    print("  CO < 2.0 L/min: Severely reduced / cardiogenic shock")
    print(separator)

    # Also output JSON for programmatic use
    print()
    print("JSON_OUTPUT:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Myocardial Performance Index (Tei Index) and report Cardiac Output"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID to calculate MPI for"
    )
    args = parser.parse_args()
    main(args.patient_id)