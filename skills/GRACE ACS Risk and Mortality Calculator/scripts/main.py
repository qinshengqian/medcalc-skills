#!/usr/bin/env python3
"""
GRACE ACS Risk and Mortality Calculator
Estimates in-hospital and 6-month mortality for patients with acute coronary syndrome.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import math
import json
import psycopg2

# Database connection
DB_DSN = "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"


def get_db_connection():
    """Establish a database connection."""
    return psycopg2.connect(DB_DSN)


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required clinical variables from the EHR database."""
    conn = get_db_connection()
    conn.autocommit = True
    cur = conn.cursor()

    try:
        # Vital signs (heart rate, systolic BP)
        cur.execute("""
            SELECT heart_rate, systolic_pressure
            FROM vital_signs
            WHERE patient_id = %s
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 1
        """, (patient_id,))
        vitals_row = cur.fetchone()
        vitals = {"heart_rate": vitals_row[0], "systolic_pressure": vitals_row[1]} if vitals_row else {}

        # Laboratory results (creatinine, troponin)
        cur.execute("""
            SELECT test_item_name, test_result, unit, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = %s
            AND (test_item_name ILIKE '%%creatinine%%' OR test_item_name ILIKE '%%troponin%%')
            ORDER BY report_time DESC NULLS LAST
        """, (patient_id,))
        labs = [
            {"test_item_name": r[0], "test_result": r[1], "unit": r[2], "normal_high": r[3], "abnormal_flag": r[4]}
            for r in cur.fetchall()
        ]

        # Examination reports (ECG for ST deviation, patient age)
        cur.execute("""
            SELECT exam_type, exam_findings, exam_conclusion, patient_age
            FROM examination_report
            WHERE patient_id = %s
            ORDER BY report_time DESC NULLS LAST
        """, (patient_id,))
        exams = [
            {"exam_type": r[0], "exam_findings": r[1], "exam_conclusion": r[2], "patient_age": r[3]}
            for r in cur.fetchall()
        ]

        # Admission record for cardiac arrest info
        cur.execute("""
            SELECT admission_diagnosis, present_illness, physical_examination, accessory_examination
            FROM admission_record
            WHERE patient_id = %s
            LIMIT 1
        """, (patient_id,))
        adm_row = cur.fetchone()
        admission = {
            "admission_diagnosis": adm_row[0], "present_illness": adm_row[1],
            "physical_examination": adm_row[2], "accessory_examination": adm_row[3]
        } if adm_row else {}

        # Diagnostic records for Killip class
        cur.execute("""
            SELECT diagnosis_name
            FROM diagnostic_record
            WHERE patient_id = %s
        """, (patient_id,))
        diagnoses = [{"diagnosis_name": r[0]} for r in cur.fetchall()]

        return {
            "vitals": vitals,
            "labs": labs,
            "exams": exams,
            "admission": admission,
            "diagnoses": diagnoses,
        }
    finally:
        cur.close()
        conn.close()


def parse_grace_variables(data: dict) -> dict:
    """Parse raw EHR data into GRACE score variables."""
    variables = {}

    # --- Age ---
    age = None
    for exam in data.get("exams", []):
        if exam.get("patient_age"):
            age = int(exam["patient_age"])
            break
    variables["age"] = age

    # --- Heart rate ---
    import re
    hr_str = data.get("vitals", {}).get("heart_rate")
    if hr_str is not None:
        hr_match = re.search(r'[\d.]+', str(hr_str))
        variables["heart_rate"] = int(float(hr_match.group())) if hr_match else None
    else:
        variables["heart_rate"] = None

    # --- Systolic BP ---
    sbp_str = data.get("vitals", {}).get("systolic_pressure")
    if sbp_str is not None:
        sbp_match = re.search(r'[\d.]+', str(sbp_str))
        variables["systolic_bp"] = int(float(sbp_match.group())) if sbp_match else None
    else:
        variables["systolic_bp"] = None

    # --- Creatinine (mg/dL) ---
    creatinine = None
    for lab in data.get("labs", []):
        test_name = lab.get("test_item_name", "").lower()
        if "creatinine" in test_name and "clearance" not in test_name:
            try:
                creatinine = float(lab["test_result"])
            except (ValueError, TypeError):
                pass
            break
    variables["creatinine"] = creatinine

    # --- Elevated cardiac enzymes (troponin) ---
    enzymes_elevated = False
    for lab in data.get("labs", []):
        test_name = lab.get("test_item_name", "").lower()
        if "troponin" in test_name:
            try:
                result_val = float(lab["test_result"])
                normal_high = float(lab["normal_high"]) if lab.get("normal_high") else 0
                if result_val > normal_high:
                    enzymes_elevated = True
            except (ValueError, TypeError):
                if lab.get("abnormal_flag") == "H":
                    enzymes_elevated = True
            break
    variables["enzymes_elevated"] = enzymes_elevated

    # --- ST segment deviation ---
    st_deviation = False
    import re as _re

    def _has_negated_st_deviation(text: str) -> bool:
        """Check if text mentions ST deviation that is NOT negated."""
        text_lower = text.lower()
        # Check for explicit negation of ST deviation
        negation_patterns = [
            r'no\s+(?:definitive\s+)?(?:new\s+)?ischemic\s+st\s+deviation',
            r'no\s+(?:new\s+)?st\s+(?:segment\s+)?deviation',
            r'no\s+definitive\s+.*?st\s+deviation',
            r'without\s+(?:new\s+)?st\s+(?:segment\s+)?deviation',
            r'non-specific\s+repolarization',
            r'non-?diagnostic\s+for\s+(?:acute\s+)?(?:transmural\s+)?ischemia',
        ]
        for pat in negation_patterns:
            if _re.search(pat, text_lower):
                return False
        # Check for LBBB context where ST changes are secondary
        has_lbbb = 'lbbb' in text_lower or 'left bundle branch block' in text_lower
        if has_lbbb:
            # In LBBB, ST changes are typically secondary; look for explicit affirmation
            affirmation_patterns = [
                r'new\s+st\s+(?:segment\s+)?(?:depression|elevation|deviation)',
                r'st\s+(?:segment\s+)?deviation\s+(?:present|identified|noted|with)',
                r'sgarbossa\s+(?:positive|criteria\s+met)',
                r'concordant\s+st\s+(?:depression|elevation)',
                r'excessive\s+discordance',
                r'disproportionate\s+(?:st\s+)?(?:elevation|discordance|deviation)',
                r'st\s+(?:segment\s+)?(?:elevation|deviation).*disproportionate',
                r'concerning\s+for\s+(?:an?\s+)?occlusion\s+myocardial',
                r'occlusion\s+myocardial\s+infarction',
            ]
            for pat in affirmation_patterns:
                if _re.search(pat, text_lower):
                    return True
            return False
        # No LBBB: check for ST deviation keywords
        if "st" in text_lower and ("depression" in text_lower or "elevation" in text_lower or "deviation" in text_lower or "ischemic" in text_lower):
            return True
        return False

    # Check ECG examination reports
    for exam in data.get("exams", []):
        exam_type = (exam.get("exam_type", "") or "").lower()
        if "ecg" in exam_type or "electrocardiogram" in exam_type or "ekg" in exam_type:
            combined_text = (exam.get("exam_findings", "") or "") + " " + (exam.get("exam_conclusion", "") or "")
            st_deviation = _has_negated_st_deviation(combined_text)
            break
    if not st_deviation:
        for field in ["accessory_examination", "present_illness"]:
            text = data.get("admission", {}).get(field, "") or ""
            if text:
                st_deviation = _has_negated_st_deviation(text)
                if st_deviation:
                    break
    variables["st_deviation"] = st_deviation

    # --- Killip class ---
    killip_class = 1  # Default: no CHF
    all_text = ""
    for d in data.get("diagnoses", []):
        all_text += " " + (d.get("diagnosis_name", "") or "")
    admission_diag = data.get("admission", {}).get("admission_diagnosis", "") or ""
    physical_exam = data.get("admission", {}).get("physical_examination", "") or ""
    all_text += " " + admission_diag + " " + physical_exam
    all_text_lower = all_text.lower()

    if ("killip class iv" in all_text_lower or "killip iv" in all_text_lower) or "cardiogenic shock" in all_text_lower:
        killip_class = 4
    elif ("killip class iii" in all_text_lower or "killip iii" in all_text_lower) or "pulmonary edema" in all_text_lower:
        killip_class = 3
    elif ("killip class ii" in all_text_lower or "killip ii" in all_text_lower) or ("rales" in all_text_lower and ("jvd" in all_text_lower or "jugular" in all_text_lower)) or ("crackles" in all_text_lower and ("jvd" in all_text_lower or "jugular" in all_text_lower or "s3" in all_text_lower)):
        killip_class = 2
    variables["killip_class"] = killip_class

    # --- Cardiac arrest at admission ---
    cardiac_arrest = False
    # Check multiple text sources for cardiac arrest, handling negation
    texts_to_check = []
    for field in ["present_illness", "admission_diagnosis", "physical_examination", "accessory_examination"]:
        val = data.get("admission", {}).get(field, "") or ""
        texts_to_check.append(val)
    for d in data.get("diagnoses", []):
        texts_to_check.append(d.get("diagnosis_name", "") or "")
    combined_text = " ".join(texts_to_check).lower()
    # Check for cardiac arrest while handling negation
    if "cardiac arrest" in combined_text:
        import re
        # Direct negation patterns (no/without/denies immediately before 'cardiac arrest')
        direct_negation_patterns = [
            r'no\s+cardiac\s+arrest',
            r'without\s+cardiac\s+arrest',
            r'no\s+history\s+of\s+cardiac\s+arrest',
            r'denies\s+cardiac\s+arrest',
        ]
        negated = any(re.search(pat, combined_text) for pat in direct_negation_patterns)
        # Clause-level negation: 'no X or/and cardiac arrest' or 'no X, cardiac arrest'
        # where 'no' earlier in the clause governs 'cardiac arrest' via conjunction
        if not negated:
            clause_negation = re.search(
                r'no\s+\w+[\s,]*(?:or|and|,)[\s,]*cardiac\s+arrest',
                combined_text
            )
            if clause_negation:
                negated = True
        # Broader window negation: 'no' within ~30 chars before 'cardiac arrest'
        if not negated:
            window_negation = re.search(
                r'(?:no|without|denies)\s+.{0,30}cardiac\s+arrest',
                combined_text
            )
            if window_negation:
                negated = True
        if not negated:
            cardiac_arrest = True
    variables["cardiac_arrest"] = cardiac_arrest

    return variables


def calculate_grace_score(
    age: int,
    heart_rate: int,
    systolic_bp: int,
    creatinine: float,
    killip_class: int,
    cardiac_arrest: bool,
    st_deviation: bool,
    enzymes_elevated: bool,
) -> dict:
    """
    Calculate GRACE ACS Risk Score for in-hospital and 6-month mortality.

    Uses the traditional GRACE point-based scoring system with lookup tables
    for mortality estimation, as published in the GRACE registry.
    """
    # --- Age points ---
    if age < 40:
        age_pts = 0
    elif age < 50:
        age_pts = 18
    elif age < 60:
        age_pts = 36
    elif age < 70:
        age_pts = 55
    elif age < 80:
        age_pts = 73
    elif age < 90:
        age_pts = 91
    else:
        age_pts = 100

    # --- Heart rate points ---
    if heart_rate < 50:
        hr_pts = 0
    elif heart_rate < 70:
        hr_pts = 5
    elif heart_rate < 90:
        hr_pts = 13
    elif heart_rate < 110:
        hr_pts = 21
    elif heart_rate < 150:
        hr_pts = 34
    elif heart_rate < 200:
        hr_pts = 43
    else:
        hr_pts = 46

    # --- Systolic BP points ---
    if systolic_bp < 80:
        sbp_pts = 63
    elif systolic_bp < 100:
        sbp_pts = 50
    elif systolic_bp < 120:
        sbp_pts = 35
    elif systolic_bp < 140:
        sbp_pts = 23
    elif systolic_bp < 160:
        sbp_pts = 11
    elif systolic_bp < 200:
        sbp_pts = 0
    else:
        sbp_pts = 0

    # --- Creatinine points ---
    if creatinine < 0.4:
        cr_pts = 2
    elif creatinine < 0.8:
        cr_pts = 4
    elif creatinine < 1.2:
        cr_pts = 8
    elif creatinine < 1.6:
        cr_pts = 12
    elif creatinine < 2.0:
        cr_pts = 19
    elif creatinine < 4.0:
        cr_pts = 35
    else:
        cr_pts = 41

    # --- Killip class points ---
    killip_pts = {1: 0, 2: 21, 3: 42, 4: 63}.get(killip_class, 0)

    # --- Cardiac arrest points ---
    arrest_pts = 43 if cardiac_arrest else 0

    # --- ST deviation points ---
    st_pts = 30 if st_deviation else 0

    # --- Elevated enzymes points ---
    enzyme_pts = 15 if enzymes_elevated else 0

    # --- Total GRACE score ---
    grace_score = age_pts + hr_pts + sbp_pts + cr_pts + killip_pts + arrest_pts + st_pts + enzyme_pts

    # --- In-hospital mortality lookup ---
    if grace_score <= 65:
        in_hospital_mortality = 0.4
    elif grace_score <= 85:
        in_hospital_mortality = 0.7
    elif grace_score <= 105:
        in_hospital_mortality = 1.2
    elif grace_score <= 125:
        in_hospital_mortality = 2.3
    elif grace_score <= 150:
        in_hospital_mortality = 4.4
    elif grace_score <= 175:
        in_hospital_mortality = 8.1
    elif grace_score <= 200:
        in_hospital_mortality = 14.5
    elif grace_score <= 250:
        in_hospital_mortality = 26.8
    else:
        in_hospital_mortality = 40.0

    # --- 6-month post-discharge mortality lookup ---
    if grace_score <= 70:
        six_month_mortality = 1.2
    elif grace_score <= 90:
        six_month_mortality = 2.0
    elif grace_score <= 110:
        six_month_mortality = 3.3
    elif grace_score <= 130:
        six_month_mortality = 5.4
    elif grace_score <= 155:
        six_month_mortality = 8.7
    elif grace_score <= 180:
        six_month_mortality = 14.1
    elif grace_score <= 210:
        six_month_mortality = 22.6
    elif grace_score <= 250:
        six_month_mortality = 34.9
    else:
        six_month_mortality = 50.0

    # Risk stratification based on GRACE score
    if grace_score > 140:
        risk_stratum = "High risk"
    elif grace_score > 109:
        risk_stratum = "Intermediate risk"
    else:
        risk_stratum = "Low risk"

    return {
        "grace_score": grace_score,
        "in_hospital_mortality_pct": round(in_hospital_mortality, 2),
        "six_month_mortality_pct": round(six_month_mortality, 2),
        "risk_stratum": risk_stratum,
    }


def main(patient_id: str):
    """Main function to compute GRACE score for a given patient."""
    # Step 1: Fetch patient data from EHR
    data = fetch_patient_data(patient_id)

    # Step 2: Parse GRACE variables
    variables = parse_grace_variables(data)

    # Validate required variables
    missing = [k for k, v in variables.items() if v is None]
    if missing:
        print(f"ERROR: Missing required variables: {', '.join(missing)}")
        return

    print("=" * 60)
    print("GRACE ACS Risk and Mortality Calculator")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Input Variables:")
    print(f"  Age: {variables['age']} years")
    print(f"  Heart rate: {variables['heart_rate']} bpm")
    print(f"  Systolic BP: {variables['systolic_bp']} mmHg")
    print(f"  Creatinine: {variables['creatinine']} mg/dL")
    print(f"  Killip class: {variables['killip_class']}")
    print(f"  Cardiac arrest at admission: {'Yes' if variables['cardiac_arrest'] else 'No'}")
    print(f"  ST segment deviation: {'Yes' if variables['st_deviation'] else 'No'}")
    print(f"  Elevated cardiac enzymes: {'Yes' if variables['enzymes_elevated'] else 'No'}")
    print()

    # Step 3: Calculate GRACE score
    result = calculate_grace_score(
        age=variables["age"],
        heart_rate=variables["heart_rate"],
        systolic_bp=variables["systolic_bp"],
        creatinine=variables["creatinine"],
        killip_class=variables["killip_class"],
        cardiac_arrest=variables["cardiac_arrest"],
        st_deviation=variables["st_deviation"],
        enzymes_elevated=variables["enzymes_elevated"],
    )

    print("Results:")
    print(f"  GRACE Score: {result['grace_score']} points")
    print(f"  In-hospital mortality risk: {result['in_hospital_mortality_pct']}%")
    print(f"  6-month post-discharge mortality risk: {result['six_month_mortality_pct']}%")
    print(f"  Risk stratification: {result['risk_stratum']}")
    print()

    # Clinical interpretation
    if result["risk_stratum"] == "High risk":
        print("Clinical Interpretation:")
        print("  This patient is at HIGH risk for major adverse cardiac events.")
        print("  Per ESC 2023 and ACC/AHA 2025 guidelines (GRACE score >140):")
        print("  - Early invasive strategy (coronary angiography within 24 hours)")
        print("  - Aggressive guideline-directed medical therapy")
        print("  - Intensive monitoring (telemetry, serial troponins)")
        print("  - Close outpatient follow-up upon discharge")
    elif result["risk_stratum"] == "Intermediate risk":
        print("Clinical Interpretation:")
        print("  This patient is at INTERMEDIATE risk (GRACE score 110-140).")
        print("  Recommend invasive strategy within 72 hours with standard monitoring.")
    else:
        print("Clinical Interpretation:")
        print("  This patient is at LOW risk (GRACE score <110).")
        print("  Selective invasive strategy with routine monitoring may be appropriate.")

    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="GRACE ACS Risk and Mortality Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    main(args.patient_id)
