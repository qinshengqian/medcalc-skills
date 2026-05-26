#!/usr/bin/env python3
"""
Guide Transplant Referral for Incident Dialysis Patients Over 70

Clinical prediction score to estimate 1-year mortality risk for incident
hemodialysis patients aged >=70 and guide kidney transplant referral decisions.

Based on Chen LX et al., Kidney Int Rep 2017; Dusseux E et al., Kidney Int 2015.
"""

import os
import re
import sys
import json
import asyncio
import argparse
from datetime import datetime

from mymcp.manager import MCPManager


def negate_match(text, keyword, negation_words=None):
    """Check if a keyword appears in text without being negated."""
    if negation_words is None:
        negation_words = ["no ", "without ", "denies ", "negative for ", "not "]
    pattern = re.compile(re.escape(keyword), re.IGNORECASE)
    for match in pattern.finditer(text):
        start = max(0, match.start() - 15)
        prefix = text[start:match.start()].lower()
        negated = any(nw in prefix for nw in negation_words)
        if not negated:
            return True
    return False


def word_match(text, keyword):
    """Check if keyword appears as a whole word (not substring)."""
    pattern = r'\b' + re.escape(keyword) + r'\b'
    return bool(re.search(pattern, text, re.IGNORECASE))


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database."""

    query = f"""
    SELECT jsonb_build_object(
        'patient', (
            SELECT row_to_json(pi.*)::jsonb
            FROM patient_information pi
            WHERE pi.patient_id = '{patient_id}'
        ),
        'vitals', (
            SELECT jsonb_agg(row_to_json(v.*)::jsonb)
            FROM vital_signs v
            WHERE v.patient_id = '{patient_id}'
        ),
        'labs', (
            SELECT jsonb_agg((row_to_json(l.*)::jsonb) ORDER BY l.report_time DESC)
            FROM laboratory_result l
            WHERE l.patient_id = '{patient_id}'
        ),
        'exams', (
            SELECT jsonb_agg((row_to_json(e.*)::jsonb) ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = '{patient_id}'
        ),
        'admissions', (
            SELECT jsonb_agg((row_to_json(a.*)::jsonb) ORDER BY a.record_time DESC)
            FROM admission_record a
            WHERE a.patient_id = '{patient_id}'
        ),
        'diagnoses', (
            SELECT jsonb_agg((row_to_json(d.*)::jsonb) ORDER BY d.diagnosis_time DESC)
            FROM diagnostic_record d
            WHERE d.patient_id = '{patient_id}'
        ),
        'visits', (
            SELECT jsonb_agg((row_to_json(vs.*)::jsonb) ORDER BY vs.admission_time DESC)
            FROM visit_inpatient vs
            WHERE vs.patient_id = '{patient_id}'
        ),
        'orders', (
            SELECT jsonb_agg((row_to_json(o.*)::jsonb) ORDER BY o.order_begin_time DESC)
            FROM order_inpatient o
            WHERE o.patient_id = '{patient_id}'
        )
    ) AS patient_data;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse result - MCP returns: [{"sql_id": 0, "result": [{"patient_data": "...JSON string..."}]}]
    outer = None
    if isinstance(result, str):
        outer = json.loads(result)
    elif isinstance(result, list):
        outer = result
    elif isinstance(result, dict):
        outer = [result]
    else:
        outer = result

    # Navigate to patient_data
    data = None
    if isinstance(outer, list) and len(outer) > 0:
        first = outer[0]
        inner_list = first.get("result", first) if isinstance(first, dict) else first
        if isinstance(inner_list, list) and len(inner_list) > 0:
            inner = inner_list[0]
        elif isinstance(inner_list, dict):
            inner = inner_list
        else:
            inner = inner_list

        if isinstance(inner, dict) and "patient_data" in inner:
            patient_data_raw = inner["patient_data"]
            if isinstance(patient_data_raw, str):
                data = json.loads(patient_data_raw)
            else:
                data = patient_data_raw
        elif isinstance(inner, dict) and "jsonb_build_object" in inner:
            obj_raw = inner["jsonb_build_object"]
            if isinstance(obj_raw, str):
                data = json.loads(obj_raw)
            else:
                data = obj_raw
        else:
            data = inner
    elif isinstance(outer, dict):
        if "patient_data" in outer:
            patient_data_raw = outer["patient_data"]
            if isinstance(patient_data_raw, str):
                data = json.loads(patient_data_raw)
            else:
                data = patient_data_raw
        else:
            data = outer

    return data or {}


def extract_variables(data: dict) -> dict:
    """Extract and map patient data to calculator input variables."""

    patient = data.get("patient") or {}
    visits = data.get("visits") or []
    diagnoses = data.get("diagnoses") or []
    labs = data.get("labs") or []
    orders = data.get("orders") or []
    admissions = data.get("admissions") or []
    exams = data.get("exams") or []
    vitals = data.get("vitals") or []

    # --- Demographics ---
    sex = patient.get("gender", "").strip().lower()
    age = None
    if visits:
        age = visits[0].get("patient_age")

    ethnicity = patient.get("ethnicity", "")

    # --- Diagnoses ---
    diag_names = [d.get("diagnosis_name", "").lower() for d in diagnoses]
    diag_text = " ".join(diag_names)

    # Also check admission record for comorbidities
    admission_text = ""
    if admissions:
        admission_text = (
            (admissions[0].get("past_medical_history") or "")
            + " "
            + (admissions[0].get("admission_diagnosis") or "")
            + " "
            + (admissions[0].get("document_content") or "")
        ).lower()

    exam_history = ""
    if exams:
        exam_history = (
            (exams[0].get("medical_history") or "")
            + " "
            + (exams[0].get("clinic_diag_name") or "")
        ).lower()

    combined_text = diag_text + " " + admission_text + " " + exam_history

    # --- Comorbidities (with negation handling and word boundaries) ---
    chf = negate_match(combined_text, "heart failure") or negate_match(combined_text, "hfr ef") or negate_match(combined_text, "hfref") or negate_match(combined_text, "systolic heart failure") or negate_match(combined_text, "reduced ejection fraction")
    atherosclerotic_hd = negate_match(combined_text, "atherosclerotic heart disease") or negate_match(combined_text, "coronary artery disease") or negate_match(combined_text, "prior mi") or negate_match(combined_text, "myocardial infarction")
    other_cardiac = (negate_match(combined_text, "valvular heart disease") or negate_match(combined_text, "valve disease")) and not atherosclerotic_hd
    cva_tia = negate_match(combined_text, "cerebrovascular accident") or negate_match(combined_text, "transient ischemic") or negate_match(combined_text, "stroke") or word_match(combined_text, "cva") or word_match(combined_text, "tia")
    pvd = negate_match(combined_text, "peripheral vascular disease") or word_match(combined_text, "pvd") or negate_match(combined_text, "claudication")
    hypertension = negate_match(combined_text, "hypertension") or word_match(combined_text, "htn")
    amputation = negate_match(combined_text, "amputation") or negate_match(combined_text, "amputated")
    insulin_diabetes = negate_match(combined_text, "insulin-treated") or negate_match(combined_text, "insulin-dependent diabetes") or negate_match(combined_text, "insulin dependent") or negate_match(combined_text, "type 2 diabetes mellitus, insulin")
    copd = negate_match(combined_text, "copd") or negate_match(combined_text, "chronic obstructive pulmonary")
    tobacco_use = (negate_match(combined_text, "tobacco use") or negate_match(combined_text, "current smoker")) and not any(kw in combined_text for kw in ["former smoker", "quit"])
    cancer = negate_match(combined_text, "cancer") or negate_match(combined_text, "malignancy") or negate_match(combined_text, "carcinoma")
    immobility = negate_match(combined_text, "immobility") or negate_match(combined_text, "wheelchair") or negate_match(combined_text, "bedbound") or negate_match(combined_text, "walker")
    adl_assistance = negate_match(combined_text, "needs help with bathing") or negate_match(combined_text, "needs assistance with adl") or negate_match(combined_text, "adl dependence") or negate_match(combined_text, "help with bathing and dressing")
    institutionalized = negate_match(combined_text, "institutionalized") or negate_match(combined_text, "nursing home") or negate_match(combined_text, "long-term care") or negate_match(combined_text, "skilled nursing")

    # --- Primary kidney disease ---
    primary_kidney_disease = "other"
    if negate_match(combined_text, "diabetic nephropathy") or negate_match(combined_text, "diabetic kidney") or negate_match(combined_text, "diabetes"):
        primary_kidney_disease = "diabetic_nephropathy"

    # --- Dialysis access / modality ---
    order_names = [o.get("order_name", "").lower() for o in orders]
    order_text = " ".join(order_names)
    diag_access_text = diag_text

    access_type = "unknown"
    dialysis_modality = "hemodialysis"

    if any(kw in order_text or kw in diag_access_text for kw in ["tunneled catheter", "catheter"]):
        access_type = "tunneled_catheter"
    elif any(kw in order_text or kw in diag_access_text for kw in ["fistula"]):
        access_type = "fistula"
    elif any(kw in order_text or kw in diag_access_text for kw in ["graft"]):
        access_type = "graft"

    if any(kw in order_text or kw in diag_access_text for kw in ["peritoneal dialysis", "pd"]):
        dialysis_modality = "peritoneal_dialysis"

    # --- Previous employment ---
    previous_employment = "unknown"
    if any(kw in combined_text for kw in ["retired"]):
        previous_employment = "retired"
    elif any(kw in combined_text for kw in ["unemployed", "disabled"]):
        previous_employment = "unemployed"
    elif any(kw in combined_text for kw in ["employed", "working"]):
        previous_employment = "employed"

    # --- Pre-dialysis care ---
    pre_dialysis_care = True
    if any(kw in combined_text for kw in ["no pre-dialysis", "no nephrology care", "late referral"]):
        pre_dialysis_care = False

    # --- Labs ---
    albumin = None
    for lab in labs:
        item_name = (lab.get("test_item_name") or "").lower()
        if "albumin" in item_name:
            try:
                albumin = float(lab.get("test_result", "0"))
            except (ValueError, TypeError):
                pass
            break

    # --- BMI ---
    bmi = None
    if vitals:
        v = vitals[0]
        h = v.get("height")
        w = v.get("weight")
        if h and w:
            try:
                height_m = float(h) / 100.0 if float(h) > 3 else float(h)
                bmi = float(w) / (height_m ** 2)
            except (ValueError, TypeError, ZeroDivisionError):
                pass

    return {
        "sex": sex,
        "age": age,
        "ethnicity": ethnicity,
        "primary_kidney_disease": primary_kidney_disease,
        "bmi": bmi,
        "previous_employment": previous_employment,
        "pre_dialysis_care": pre_dialysis_care,
        "dialysis_modality": dialysis_modality,
        "access_type": access_type,
        "chf": chf,
        "atherosclerotic_heart_disease": atherosclerotic_hd,
        "other_cardiac": other_cardiac,
        "cva_tia": cva_tia,
        "pvd": pvd,
        "hypertension": hypertension,
        "amputation": amputation,
        "insulin_diabetes": insulin_diabetes,
        "copd": copd,
        "tobacco_use": tobacco_use,
        "cancer": cancer,
        "immobility": immobility,
        "adl_assistance": adl_assistance,
        "institutionalized": institutionalized,
        "albumin": albumin,
    }


def calculate_score(vars: dict) -> dict:
    """Calculate the Guide Transplant Referral score."""

    points = 0
    details = {}

    # Sex: Male = 1 point
    sex_pts = 1 if vars["sex"] == "male" else 0
    points += sex_pts
    details["sex"] = {"value": vars["sex"], "points": sex_pts}

    # Age: >75 = 2 points; 70-75 = 1 point
    age = vars.get("age") or 0
    if age > 75:
        age_pts = 2
    elif age >= 70:
        age_pts = 1
    else:
        age_pts = 0
    points += age_pts
    details["age"] = {"value": age, "points": age_pts}

    # Ethnicity: Non-White = 1 point
    ethnicity = (vars.get("ethnicity") or "").lower()
    ethnicity_pts = 0 if "white" in ethnicity else 1
    points += ethnicity_pts
    details["ethnicity"] = {"value": vars.get("ethnicity"), "points": ethnicity_pts}

    # Primary kidney disease: Diabetic nephropathy = 1 point
    pkd_pts = 1 if vars.get("primary_kidney_disease") == "diabetic_nephropathy" else 0
    points += pkd_pts
    details["primary_kidney_disease"] = {"value": vars.get("primary_kidney_disease"), "points": pkd_pts}

    # BMI: <22 = 1 point
    bmi = vars.get("bmi")
    if bmi is not None and bmi < 22:
        bmi_pts = 1
    else:
        bmi_pts = 0
    points += bmi_pts
    details["bmi"] = {"value": bmi, "points": bmi_pts, "note": "Assumed 0 if unavailable"}

    # Previous employment: Unemployed/retired = 1 point
    emp = vars.get("previous_employment", "")
    emp_pts = 1 if emp in ["retired", "unemployed"] else 0
    points += emp_pts
    details["previous_employment"] = {"value": emp, "points": emp_pts}

    # Pre-dialysis care: No = 1 point
    pre_dialysis_pts = 0 if vars.get("pre_dialysis_care") else 1
    points += pre_dialysis_pts
    details["pre_dialysis_care"] = {"value": vars.get("pre_dialysis_care"), "points": pre_dialysis_pts}

    # Dialysis access: Tunneled catheter = 2, graft = 1, fistula = 0
    access = vars.get("access_type", "unknown")
    access_map = {"tunneled_catheter": 2, "graft": 1, "fistula": 0, "unknown": 0}
    access_pts = access_map.get(access, 0)
    points += access_pts
    details["access_type"] = {"value": access, "points": access_pts}

    # Comorbidities
    comorbidity_scoring = [
        ("chf", 2),
        ("atherosclerotic_heart_disease", 1),
        ("other_cardiac", 1),
        ("cva_tia", 1),
        ("pvd", 1),
        ("hypertension", 0),
        ("amputation", 2),
        ("insulin_diabetes", 1),
        ("copd", 1),
        ("tobacco_use", 1),
        ("cancer", 2),
        ("immobility", 2),
        ("adl_assistance", 2),
        ("institutionalized", 2),
    ]

    for comorb_name, weight in comorbidity_scoring:
        val = vars.get(comorb_name, False)
        pts = weight if val else 0
        points += pts
        details[comorb_name] = {"value": val, "points": pts}

    # Albumin: <3.0 = 2 points; 3.0-4.0 = 1 point; >4.0 = 0 points
    albumin = vars.get("albumin")
    if albumin is not None:
        if albumin < 3.0:
            alb_pts = 2
        elif albumin <= 4.0:
            alb_pts = 1
        else:
            alb_pts = 0
    else:
        alb_pts = 0
    points += alb_pts
    details["albumin"] = {"value": albumin, "points": alb_pts}

    # Risk category
    if points < 4:
        risk_category = "Low"
        mortality_desc = "<10% 1-year mortality; good transplant candidate"
    elif points < 7:
        risk_category = "Intermediate"
        mortality_desc = "10-30% 1-year mortality; transplant referral may be appropriate with individual assessment"
    else:
        risk_category = "High"
        mortality_desc = ">30% 1-year mortality; transplant referral unlikely to be beneficial; consider palliative/supportive approach"

    return {
        "total_points": points,
        "risk_category": risk_category,
        "one_year_mortality_estimate": mortality_desc,
        "details": details,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Guide Transplant Referral for Incident Dialysis Patients Over 70"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Fetch patient data
        data = await fetch_patient_data(manager, args.patient_id)

        # Step 2: Extract variables
        variables = extract_variables(data)

        # Step 3: Calculate score
        result = calculate_score(variables)

        # Step 4: Output results
        print("=" * 70)
        print("Guide Transplant Referral for Incident Dialysis Patients Over 70")
        print("=" * 70)
        print(f"Patient ID: {args.patient_id}")
        print(f"Total Points: {result['total_points']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"1-Year Mortality Estimate: {result['one_year_mortality_estimate']}")
        print("-" * 70)
        print("Scoring Breakdown:")
        for var_name, info in result["details"].items():
            print(f"  {var_name}: value={info['value']}, points={info['points']}")
        print("=" * 70)

        # Interpretation
        if result['risk_category'] == 'High':
            print("\nINTERPRETATION: This patient has a HIGH predicted 1-year mortality")
            print("on dialysis. Kidney transplant referral is unlikely to be beneficial.")
            print("Recommend focusing on symptom management and quality of life.")
            print("Consider goals-of-care discussion with patient and family.")
        elif result['risk_category'] == 'Intermediate':
            print("\nINTERPRETATION: This patient has an INTERMEDIATE predicted 1-year mortality")
            print("on dialysis. Transplant referral may be considered on a case-by-case basis.")
            print("Individual functional and psychosocial assessment recommended.")
        else:
            print("\nINTERPRETATION: This patient has a LOW predicted 1-year mortality")
            print("on dialysis. Kidney transplant referral is recommended.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())