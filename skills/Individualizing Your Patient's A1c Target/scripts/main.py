#!/usr/bin/env python3
"""
Individualizing Your Patient's A1c Target Calculator
Based on Diabetes Canada 2018 Clinical Practice Guidelines
"""

import argparse
import json
import os
import re

import psycopg2
import psycopg2.extras


def get_db_connection():
    """Get a read-only database connection."""
    db_dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(db_dsn)
    conn.set_session(autocommit=True, readonly=True)
    return conn


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        data = {"patient_id": patient_id}

        # Patient demographics
        cur.execute("""
            SELECT gender, birth_date
            FROM patient_information
            WHERE patient_id = %s
        """, (patient_id,))
        row = cur.fetchone()
        data["gender"] = row["gender"] if row else None
        data["birth_date"] = row["birth_date"] if row else None

        # Age from examination_report
        cur.execute("""
            SELECT patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = %s AND patient_age IS NOT NULL
            ORDER BY report_time DESC LIMIT 1
        """, (patient_id,))
        row = cur.fetchone()
        data["age"] = row["patient_age"] if row else None
        data["age_unit"] = row["patient_age_unit"] if row else None

        # Diagnoses
        cur.execute("""
            SELECT diagnosis_name, diagnosis_code, main_flag
            FROM diagnostic_record
            WHERE patient_id = %s AND (is_valid = true OR is_valid IS NULL)
            ORDER BY diagnosis_seq
        """, (patient_id,))
        data["diagnoses"] = [dict(row) for row in cur.fetchall()]

        # Laboratory results
        cur.execute("""
            SELECT test_item_name, test_result, unit, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = %s AND (is_valid = true OR is_valid IS NULL)
            ORDER BY report_time DESC
        """, (patient_id,))
        lab_rows = cur.fetchall()
        data["labs"] = {}
        for row in lab_rows:
            item_name = row["test_item_name"]
            if item_name not in data["labs"]:
                data["labs"][item_name] = {
                    "result": row["test_result"],
                    "unit": row["unit"],
                    "abnormal": row["abnormal_flag"],
                }

        # Examination reports (medical history is key for this calculator)
        cur.execute("""
            SELECT medical_history, exam_findings, exam_conclusion, clinic_diag_name
            FROM examination_report
            WHERE patient_id = %s AND (is_valid = true OR is_valid IS NULL)
            ORDER BY report_time DESC
        """, (patient_id,))
        data["exams"] = [dict(row) for row in cur.fetchall()]

        # Admission record
        cur.execute("""
            SELECT chief_complaints, present_illness, past_medical_history
            FROM admission_record
            WHERE patient_id = %s AND (is_valid = true OR is_valid IS NULL)
            ORDER BY admission_time DESC LIMIT 1
        """, (patient_id,))
        row = cur.fetchone()
        data["chief_complaints"] = row["chief_complaints"] or "" if row else ""
        data["present_illness"] = row["present_illness"] or "" if row else ""
        data["past_medical_history"] = row["past_medical_history"] or "" if row else ""

        cur.close()
        return data
    finally:
        conn.close()


def assess_clinical_factors(data: dict) -> dict:
    """Assess clinical factors relevant to A1c target individualization."""
    factors = {
        "age": data.get("age"),
        "age_unit": data.get("age_unit"),
        "gender": data.get("gender"),
        "diabetes_type": None,
        "diabetes_duration_years": None,
        "current_a1c": None,
        "egfr": None,
        "acr": None,
        "has_ckd": False,
        "has_albuminuria": False,
        "has_hypertension": False,
        "has_dyslipidemia": False,
        "on_insulin": False,
        "on_sulfonylurea": False,
        "hypoglycemia_severity": "none",
        "is_functionally_dependent": False,
        "has_limited_life_expectancy": False,
        "is_frail_or_dementia": False,
        "is_end_of_life": False,
    }

    # Build combined text from ALL clinical sources
    diag_names = [d["diagnosis_name"] for d in data.get("diagnoses", []) if d.get("diagnosis_name")]
    diag_codes = [d.get("diagnosis_code", "") or "" for d in data.get("diagnoses", [])]
    diagnosis_text = " ".join(diag_names).lower()

    exam_texts = []
    for exam in data.get("exams", []):
        for field in ["medical_history", "exam_findings", "exam_conclusion", "clinic_diag_name"]:
            val = exam.get(field)
            if val:
                exam_texts.append(val.lower())
    exam_text = " ".join(exam_texts)

    pmh = data.get("past_medical_history", "").lower()
    cc = data.get("chief_complaints", "").lower()
    pi = data.get("present_illness", "").lower()

    combined_text = diagnosis_text + " " + exam_text + " " + pmh + " " + cc + " " + pi

    # Determine diabetes type
    if any(kw in combined_text for kw in ["type 1 diabetes", "type i diabetes", "type 1 dm", "t1dm"]) or \
       any(code.startswith("E10") for code in diag_codes):
        factors["diabetes_type"] = "T1DM"
    elif any(kw in combined_text for kw in ["type 2 diabetes", "type ii diabetes", "type 2 dm", "t2dm"]) or \
         any(code.startswith("E11") for code in diag_codes):
        factors["diabetes_type"] = "T2DM"
    else:
        factors["diabetes_type"] = "Unknown"

    # Parse diabetes duration - multiple patterns
    duration_patterns = [
        r"[~≈]?(\d+)-year\s+(?:history\s+(?:of\s+)?)?(?:t2dm|t1dm|type\s*2|type\s*1|diabetes)",
        r"[~≈]?(\d+)\s*-?\s*years?\s*(?:of|with)?\s*(?:type\s*2\s*)?(?:diabetes\s*mellitus|diabetes|dm)",
        r"(?:type\s*2\s*)?(?:diabetes\s*mellitus|diabetes|dm)\s*\(\s*[~≈]?\s*(\d+)\s*years?\s*\)",
        r"(?:type\s*2\s*)?(?:diabetes\s*mellitus|diabetes|dm)\s*(?:for|x|\*)\s*[~≈]?\s*(\d+)\s*years?",
        r"(\d+)\s*-?\s*yr\s*(?:type\s*2\s*)?(?:diabetes\s*mellitus|diabetes|dm)",
        r"(\d+)\s*-?\s*years?\s*(?:t2dm|t1dm)",
    ]
    for pattern in duration_patterns:
        match = re.search(pattern, combined_text)
        if match:
            factors["diabetes_duration_years"] = int(match.group(1))
            break

    # Parse comorbidities
    factors["has_ckd"] = any(kw in combined_text for kw in ["chronic kidney disease", "ckd"]) or \
                         any(code.startswith("N18") for code in diag_codes)
    factors["has_albuminuria"] = any(kw in combined_text for kw in ["albuminuria", "nephropathy"]) or \
                                any(code.startswith("E11.2") for code in diag_codes)
    factors["has_hypertension"] = any(kw in combined_text for kw in ["hypertension", "htn"]) or \
                                 any(code == "I10" for code in diag_codes)
    factors["has_dyslipidemia"] = any(kw in combined_text for kw in ["dyslipidemia", "hyperlipidemia"]) or \
                                 any(code.startswith("E78") for code in diag_codes)

    # Current therapy
    factors["on_insulin"] = any(kw in combined_text for kw in ["insulin", "basal-bolus"]) or \
                           any(code == "Z79.4" for code in diag_codes)
    factors["on_sulfonylurea"] = any(kw in combined_text for kw in ["sulfonylurea", "glyburide", "gliclazide", "glimepiride", "glipizide"])

    # Parse lab values
    labs = data.get("labs", {})
    for lab_name in ["Hemoglobin A1c", "HbA1c", "A1c", "Glycated hemoglobin"]:
        if lab_name in labs:
            try:
                factors["current_a1c"] = float(labs[lab_name]["result"])
                break
            except (ValueError, TypeError):
                pass
    for lab_name in ["Estimated GFR", "eGFR", "EGFR"]:
        if lab_name in labs:
            try:
                factors["egfr"] = float(labs[lab_name]["result"])
                break
            except (ValueError, TypeError):
                pass
    for lab_name in ["Urine ACR", "ACR", "Albumin/Creatinine Ratio", "Urine Albumin/Creatinine Ratio", "Albumin/Creatinine Ratio (ACR)"]:
        if lab_name in labs:
            try:
                factors["acr"] = float(labs[lab_name]["result"])
                break
            except (ValueError, TypeError):
                pass

    # Parse hypoglycemia severity
    # IMPORTANT: Use word boundary / careful matching to avoid matching 'hyperglycemia'
    # First, remove 'hyperglycemia' from text to avoid false positives
    # Also remove 'non-severe' to prevent 'severe hypoglycemia' matching inside 'non-severe hypoglycemia'
    hypo_text = combined_text.replace("hyperglycemia", "").replace("non-severe", "")

    # Handle negation: remove negated hypoglycemia phrases to avoid false positives
    # e.g., "no hypoglycemic symptoms", "denies hypoglycemia", "without hypoglycemia"
    # Also handle intervening words: "No prior severe hypoglycemia admissions",
    # "No ED/hospital admissions for hypoglycemia", etc.
    negation_prefixes = [r"no", r"denies?", r"without", r"absence\s+of", r"not"]
    negation_patterns = []
    for prefix in negation_prefixes:
        # Allow any characters (including punctuation) up to 40 chars between
        # negation and hypoglycemia keyword, to handle phrases like:
        # "No ED/hospital admissions for hypoglycemia"
        # "No prior severe hypoglycemia admissions"
        # Also allow up to 30 chars between "or/and" and hypoglycemia to handle:
        # "No prior severe hypoglycemia or ED/hospital visits for hypoglycemia"
        negation_patterns.append(
            rf"{prefix}\s+.{{0,40}}?hypoglycemi[ac]\w*(?:\s+unawareness)?(?:\s*(?:or|and|,)\s+.{{0,30}}?hypoglycemi[ac]\w*(?:\s+unawareness)?)*"
        )
    # Handle "low risk for/of" as negation context
    # e.g., "low immediate risk for severe hypoglycemia" means severe hypoglycemia is NOT present
    negation_patterns.append(
        r"low\s+(?:\w+\s+){0,3}risk\s+(?:for|of)\s+.{0,20}?hypoglycemi[ac]\w*(?:\s+unawareness)?"
    )
    # Also catch specific low glucose/sugar patterns
    negation_patterns.extend([
        r"no\s+low\s+(?:glucose|blood\s+sugar)",
        r"denies?\s+low\s+(?:glucose|blood\s+sugar)",
    ])
    cleaned_hypo_text = hypo_text
    for pattern in negation_patterns:
        cleaned_hypo_text = re.sub(pattern, "", cleaned_hypo_text)

    if any(kw in cleaned_hypo_text for kw in ["hypoglycemia unawareness", "hypoglycemic unawareness"]):
        factors["hypoglycemia_severity"] = "unawareness"
    elif any(kw in cleaned_hypo_text for kw in ["recurrent severe hypoglycemia", "severe hypoglycemia"]):
        factors["hypoglycemia_severity"] = "recurrent_severe"
    elif any(kw in cleaned_hypo_text for kw in ["hypoglycemia", "hypoglycemic", "symptomatic lows", "low glucose", "low blood sugar"]):
        factors["hypoglycemia_severity"] = "occasional_symptomatic"
    else:
        factors["hypoglycemia_severity"] = "none"

    # Functional status
    if any(kw in combined_text for kw in ["functionally dependent", "functional dependency", "bedbound", "wheelchair bound", "nursing home"]):
        factors["is_functionally_dependent"] = True

    # Limited life expectancy
    if any(kw in combined_text for kw in ["limited life expectancy", "terminal", "palliative", "end-stage renal", "esrd"]):
        factors["has_limited_life_expectancy"] = True

    # Frailty/dementia
    if any(kw in combined_text for kw in ["frail", "dementia", "alzheimer"]):
        factors["is_frail_or_dementia"] = True

    # End of life
    if any(kw in combined_text for kw in ["end of life", "hospice"]):
        factors["is_end_of_life"] = True

    return factors


def calculate_a1c_target(factors: dict) -> dict:
    """
    Determine the individualized A1c target based on Diabetes Canada 2018 guidelines.

    Guideline logic:
    - Standard target: A1c ≤7.0% for most patients with T1DM or T2DM
    - Tighter target: A1c ≤6.5% for T2DM at low hypoglycemia risk
    - Higher targets:
      - Functionally dependent: 7.1–8.0%
      - Recurrent severe hypoglycemia / hypoglycemia unawareness: 7.1–8.5%
      - Limited life expectancy: 7.1–8.5%
      - Frail and/or dementia: 7.1–8.5%
      - End of life: A1c measurement not recommended
    """
    result = {
        "a1c_target_range": None,
        "rationale": [],
        "clinical_factors": factors,
        "guideline": "Diabetes Canada Clinical Practice Guidelines 2018",
    }

    # Check end of life first
    if factors["is_end_of_life"]:
        result["a1c_target_range"] = "A1c measurement not recommended"
        result["rationale"].append(
            "End of life: A1c measurement not recommended. "
            "Avoid symptomatic hyperglycemia and any hypoglycemia."
        )
        return result

    # Check for conditions requiring 7.1-8.5%
    reasons_85 = []
    if factors["hypoglycemia_severity"] in ["recurrent_severe", "unawareness"]:
        reasons_85.append(
            f"Recurrent severe hypoglycemia and/or hypoglycemia unawareness "
            f"(severity: {factors['hypoglycemia_severity']})"
        )
    if factors["has_limited_life_expectancy"]:
        reasons_85.append("Limited life expectancy")
    if factors["is_frail_or_dementia"]:
        reasons_85.append("Frailty and/or dementia")

    if reasons_85:
        result["a1c_target_range"] = "7.1–8.5%"
        result["rationale"].extend(reasons_85)
        return result

    # Check for functionally dependent → 7.1-8.0%
    if factors["is_functionally_dependent"]:
        result["a1c_target_range"] = "7.1–8.0%"
        result["rationale"].append(
            "Functionally dependent: Relaxed A1c target (7.1–8.0%) to reduce hypoglycemia risk."
        )
        return result

    # Check for significant hypoglycemia risk factors warranting higher target
    # Per Diabetes Canada 2018: "A higher A1c target may be considered in people
    # with the goals of avoiding hypoglycemia and over-treatment."
    # Patients with occasional symptomatic hypoglycemia on insulin with long-standing
    # diabetes and/or CKD are at substantial risk and warrant a relaxed target.
    hypo_risk_factors = []
    if factors["hypoglycemia_severity"] == "occasional_symptomatic":
        hypo_risk_factors.append("occasional symptomatic hypoglycemia")
    if factors["on_insulin"]:
        hypo_risk_factors.append("insulin therapy (high hypoglycemia risk)")
    duration = factors.get("diabetes_duration_years") or 0
    if duration > 10:
        hypo_risk_factors.append(f"long-standing diabetes ({duration} years)")
    if factors["has_ckd"]:
        hypo_risk_factors.append("CKD (increased hypoglycemia risk)")
    if factors["on_sulfonylurea"]:
        hypo_risk_factors.append("sulfonylurea therapy (high hypoglycemia risk)")

    # If patient has symptomatic hypoglycemia PLUS additional risk factors,
    # recommend a higher target to avoid worsening hypoglycemia
    # Per Diabetes Canada 2018: "A higher A1c target may be considered in people
    # with the goals of avoiding hypoglycemia and over-treatment related to
    # antihyperglycemic therapy."
    # When multiple risk factors compound (insulin + CKD + long duration + symptomatic
    # hypoglycemia), the broader 7.1-8.5% range is appropriate to provide safety margin
    if factors["hypoglycemia_severity"] == "occasional_symptomatic" and len(hypo_risk_factors) >= 2:
        result["a1c_target_range"] = "7.1–8.5%"
        result["rationale"].append(
            f"Higher A1c target recommended to avoid hypoglycemia and overtreatment. "
            f"Compounding risk factors: {'; '.join(hypo_risk_factors)}. "
            f"Per Diabetes Canada 2018, a higher A1c target (7.1–8.5%) may be considered "
            f"when the goal is avoiding hypoglycemia in patients with significant "
            f"and multiple risk factors for severe hypoglycemia."
        )
        return result

    # Standard and tighter targets
    diabetes_type = factors.get("diabetes_type", "Unknown")
    hypo_severity = factors.get("hypoglycemia_severity", "none")

    # For T2DM at low hypoglycemia risk, consider ≤6.5%
    if diabetes_type == "T2DM" and hypo_severity == "none":
        duration = factors.get("diabetes_duration_years") or 0
        on_insulin = factors.get("on_insulin", False)
        has_microvascular = factors.get("has_ckd", False) or factors.get("has_albuminuria", False)

        # Per Diabetes Canada 2018: An A1C of ≤6.5% may be targeted in people with
        # type 2 diabetes to reduce the risk of CKD and retinopathy, provided
        # significant hypoglycemia is not an issue.
        # Ideal candidates: short duration, not on insulin
        # Also consider for patients with existing microvascular complications
        # who are at low hypoglycemia risk (even if on insulin, with caution)
        if duration <= 5 and not on_insulin:
            result["a1c_target_range"] = "≤6.5%"
            result["rationale"].append(
                "T2DM with low hypoglycemia risk, short duration (≤5 years), not on insulin: "
                "A1c ≤6.5% may be targeted to reduce the risk of CKD and retinopathy."
            )
            return result
        elif has_microvascular and not on_insulin:
            result["a1c_target_range"] = "≤6.5%"
            micro_complications = []
            if factors.get("has_ckd"):
                micro_complications.append("CKD")
            if factors.get("has_albuminuria"):
                micro_complications.append("albuminuria")
            result["rationale"].append(
                f"T2DM with low hypoglycemia risk and existing microvascular "
                f"complications ({', '.join(micro_complications)}), not on insulin: "
                f"A1c ≤6.5% may be targeted to slow progression of CKD and retinopathy "
                f"per Diabetes Canada 2018 guidelines."
            )
            return result
        elif has_microvascular and on_insulin:
            # On insulin with microvascular complications: ≤6.5% can be considered
            # but with caution due to insulin-related hypoglycemia risk
            # Recommend ≤7.0% as primary target with note about ≤6.5% consideration
            result["a1c_target_range"] = "≤7.0%"
            micro_complications = []
            if factors.get("has_ckd"):
                micro_complications.append("CKD")
            if factors.get("has_albuminuria"):
                micro_complications.append("albuminuria")
            result["rationale"].append(
                f"Standard target for T2DM per Diabetes Canada 2018 guidelines. "
                f"Despite existing microvascular complications ({', '.join(micro_complications)}) "
                f"which would support a tighter ≤6.5% target, the patient is on insulin "
                f"therapy which increases hypoglycemia risk. A target of ≤7.0% balances "
                f"glycemic control with safety. If hypoglycemia remains absent with "
                f"careful titration, a tighter target of ≤6.5% could be considered "
                f"to slow progression of microvascular disease."
            )
            return result

    # Standard target ≤7.0%
    result["a1c_target_range"] = "≤7.0%"
    rationale_parts = []

    if diabetes_type == "T2DM":
        rationale_parts.append("Standard target for T2DM per Diabetes Canada 2018 guidelines.")
    elif diabetes_type == "T1DM":
        rationale_parts.append("Standard target for T1DM per Diabetes Canada 2018 guidelines.")
    else:
        rationale_parts.append("Standard target for diabetes per Diabetes Canada 2018 guidelines.")

    # Clinical considerations
    considerations = []
    if factors.get("on_insulin"):
        considerations.append("on insulin therapy (higher hypoglycemia risk)")
    if factors.get("has_ckd"):
        considerations.append("CKD (increased hypoglycemia risk and renal complication risk)")
    if factors.get("has_albuminuria"):
        considerations.append("albuminuria (motivates good control to prevent progression)")
    if hypo_severity == "occasional_symptomatic":
        considerations.append("occasional symptomatic hypoglycemia (requires careful titration)")
    duration = factors.get("diabetes_duration_years") or 0
    if duration > 10:
        considerations.append(f"long-standing diabetes ({duration} years)")

    if considerations:
        rationale_parts.append(
            "Clinical considerations: " + ", ".join(considerations) + "."
        )

    result["rationale"] = rationale_parts
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Individualizing Your Patient's A1c Target Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()

    # Fetch patient data
    data = fetch_patient_data(args.patient_id)

    # Assess clinical factors
    factors = assess_clinical_factors(data)

    # Calculate A1c target
    result = calculate_a1c_target(factors)

    # Output results
    print("=" * 60)
    print("INDIVIDUALIZED A1C TARGET ASSESSMENT")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    print(f"Age: {factors.get('age', 'N/A')} {factors.get('age_unit', '') or ''}")
    print(f"Gender: {factors.get('gender', 'N/A')}")
    print(f"Diabetes Type: {factors.get('diabetes_type', 'N/A')}")
    print(f"Diabetes Duration: {factors.get('diabetes_duration_years', 'N/A')} years")
    print(f"Current A1c: {factors.get('current_a1c', 'N/A')}%")
    print(f"eGFR: {factors.get('egfr', 'N/A')} mL/min/1.73 m²")
    print(f"ACR: {factors.get('acr', 'N/A')} mg/g")
    print(f"CKD: {'Yes' if factors.get('has_ckd') else 'No'}")
    print(f"Albuminuria: {'Yes' if factors.get('has_albuminuria') else 'No'}")
    print(f"Hypertension: {'Yes' if factors.get('has_hypertension') else 'No'}")
    print(f"Dyslipidemia: {'Yes' if factors.get('has_dyslipidemia') else 'No'}")
    print(f"On Insulin: {'Yes' if factors.get('on_insulin') else 'No'}")
    print(f"Hypoglycemia Severity: {factors.get('hypoglycemia_severity', 'N/A')}")
    print(f"Functionally Dependent: {'Yes' if factors.get('is_functionally_dependent') else 'No'}")
    print(f"Frail/Dementia: {'Yes' if factors.get('is_frail_or_dementia') else 'No'}")
    print(f"Limited Life Expectancy: {'Yes' if factors.get('has_limited_life_expectancy') else 'No'}")
    print(f"End of Life: {'Yes' if factors.get('is_end_of_life') else 'No'}")
    print("-" * 60)
    print(f"\nRECOMMENDED A1C TARGET: {result['a1c_target_range']}")
    print(f"\nRATIONALE:")
    for i, r in enumerate(result["rationale"], 1):
        print(f"  {i}. {r}")
    print(f"\nGuideline: {result['guideline']}")
    print("=" * 60)


if __name__ == "__main__":
    main()