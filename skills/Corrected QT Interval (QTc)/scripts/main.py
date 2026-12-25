#!/usr/bin/env python3
"""
Corrected QT Interval (QTc) Calculator using Bazett's Formula.

Retrieves QT interval and heart rate from the EHR database,
then calculates the rate-corrected QT interval.

Bazett's Formula: QTc = QT / sqrt(RR)
where RR = 60 / HR (in seconds), QT in seconds
"""

import argparse
import math
import re

import psycopg2


def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for QT interval and heart rate."""
    DB_DSN = "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    # Query examination_report for ECG with QT interval
    cur.execute("""
        SELECT report_id, exam_item_name, exam_findings, exam_conclusion, intact_exam_report
        FROM examination_report
        WHERE patient_id = %s
        AND (exam_item_name ILIKE '%%ECG%%' OR exam_item_name ILIKE '%%心电图%%'
             OR exam_findings ILIKE '%%QT%%' OR exam_conclusion ILIKE '%%QT%%')
        ORDER BY exam_time DESC LIMIT 5
    """, (patient_id,))
    ecg_rows = cur.fetchall()

    # Query vital_signs for heart rate
    cur.execute("""
        SELECT heart_rate, pulse, measure_time
        FROM vital_signs
        WHERE patient_id = %s
        ORDER BY measure_time DESC LIMIT 5
    """, (patient_id,))
    hr_rows = cur.fetchall()

    cur.close()
    conn.close()

    # Extract QT interval from ECG findings
    qt_ms = None
    for row in ecg_rows:
        # row: (report_id, exam_item_name, exam_findings, exam_conclusion, intact_exam_report)
        findings = row[2] or ""
        conclusion = row[3] or ""
        intact = row[4] or ""
        combined_text = f"{findings} {conclusion} {intact}"
        # Look for QT interval pattern (e.g., 'QT interval 220 ms', 'QT=220ms', 'QT 220 ms')
        qt_match = re.search(r'QT[^0-9]*?(\d+(?:\.\d+)?)\s*ms', combined_text, re.IGNORECASE)
        if qt_match:
            qt_ms = float(qt_match.group(1))
            break

    # Extract heart rate from vital signs
    hr_bpm = None
    for row in hr_rows:
        # row: (heart_rate, pulse, measure_time)
        hr_val = row[0] or row[1]
        if hr_val:
            try:
                # Extract numeric value from strings like '168 /min'
                hr_match = re.search(r'(\d+(?:\.\d+)?)', str(hr_val))
                if hr_match:
                    hr_bpm = float(hr_match.group(1))
                    break
            except (ValueError, TypeError):
                continue

    # Fallback: try to extract HR from ECG findings
    if hr_bpm is None:
        for row in ecg_rows:
            findings = row[2] or ""
            intact = row[4] or ""
            combined_text = f"{findings} {intact}"
            hr_match = re.search(r'(?:heart rate|HR|rate)\s*(?:of|:|=|~|approx|approximately)?\s*(\d+(?:\.\d+)?)', combined_text, re.IGNORECASE)
            if not hr_match:
                hr_match = re.search(r'(\d+(?:\.\d+)?)\s*bpm', combined_text, re.IGNORECASE)
            if hr_match:
                hr_bpm = float(hr_match.group(1))
                break

    return {"qt_ms": qt_ms, "hr_bpm": hr_bpm}


def calculate_qtc(qt_ms: float, hr_bpm: float) -> dict:
    """
    Calculate QTc using Bazett, Fridericia, and Framingham formulas.
    
    Bazett:     QTc = QT / sqrt(RR)
    Fridericia: QTc = QT / RR^(1/3)        — more accurate at high HR
    Framingham: QTc = QT + 0.154*(1-RR)*1000 — linear correction
    RR = 60 / HR (in seconds)
    """
    rr_seconds = 60.0 / hr_bpm
    qt_seconds = qt_ms / 1000.0

    # Bazett formula
    qtc_bazett_ms = (qt_seconds / math.sqrt(rr_seconds)) * 1000.0

    # Fridericia formula (preferred at HR > 100 bpm)
    qtc_fridericia_ms = (qt_seconds / (rr_seconds ** (1.0/3.0))) * 1000.0

    # Framingham formula (linear correction)
    qtc_framingham_ms = qt_ms + 0.154 * (1.0 - rr_seconds) * 1000.0

    # Determine preferred method based on heart rate
    if hr_bpm > 100:
        preferred_qtc = qtc_fridericia_ms
        preferred_method = "Fridericia (preferred at HR > 100 bpm)"
    else:
        preferred_qtc = qtc_bazett_ms
        preferred_method = "Bazett (standard at normal heart rates)"

    # Interpretation based on preferred QTc
    if preferred_qtc < 350:
        interpretation = "Short QTc — consider short QT syndrome"
    elif preferred_qtc <= 440:
        interpretation = "Normal QTc — no significant repolarization delay; low proarrhythmia risk"
    elif preferred_qtc <= 470:
        interpretation = "Borderline QTc — mild prolongation possible; use QT-prolonging drugs with caution"
    elif preferred_qtc <= 500:
        interpretation = "Prolonged QTc — increased risk of proarrhythmia; avoid QT-prolonging drugs if possible"
    else:
        interpretation = "Markedly prolonged QTc — significant risk of torsades de pointes; avoid QT-prolonging drugs"

    return {
        "qt_measured_ms": qt_ms,
        "heart_rate_bpm": hr_bpm,
        "rr_interval_s": round(rr_seconds, 4),
        "qtc_bazett_ms": round(qtc_bazett_ms, 1),
        "qtc_fridericia_ms": round(qtc_fridericia_ms, 1),
        "qtc_framingham_ms": round(qtc_framingham_ms, 1),
        "preferred_method": preferred_method,
        "preferred_qtc_ms": round(preferred_qtc, 1),
        "interpretation": interpretation
    }


def main():
    parser = argparse.ArgumentParser(description="Calculate Corrected QT Interval (QTc)")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data
    data = get_patient_data(patient_id)
    qt_ms = data.get("qt_ms")
    hr_bpm = data.get("hr_bpm")

    if qt_ms is None:
        print("ERROR: Could not find QT interval in ECG records for this patient.")
        return

    if hr_bpm is None:
        print("ERROR: Could not find heart rate for this patient.")
        return

    # Calculate QTc
    result = calculate_qtc(qt_ms, hr_bpm)

    # Output
    print("=" * 60)
    print("Corrected QT Interval (QTc) Calculation")
    print("=" * 60)
    print(f"Patient ID:           {patient_id}")
    print(f"Measured QT:          {result['qt_measured_ms']} ms")
    print(f"Heart Rate:           {result['heart_rate_bpm']} bpm")
    print(f"RR Interval:          {result['rr_interval_s']} s")
    print("-" * 60)
    print("QTc Results:")
    print(f"  Bazett formula:      {result['qtc_bazett_ms']} ms")
    print(f"  Fridericia formula:  {result['qtc_fridericia_ms']} ms")
    print(f"  Framingham formula:  {result['qtc_framingham_ms']} ms")
    print("-" * 60)
    print(f"Preferred method:     {result['preferred_method']}")
    print(f"Preferred QTc:        {result['preferred_qtc_ms']} ms")
    print("-" * 60)
    print(f"Interpretation:       {result['interpretation']}")
    print("=" * 60)


if __name__ == "__main__":
    main()
