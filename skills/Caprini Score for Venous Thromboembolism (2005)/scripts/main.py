#!/usr/bin/env python3
"""
Caprini Score for Venous Thromboembolism (2005) Calculator

Stratifies VTE risk in surgical patients based on patient-specific risk factors.
Queries EHR database for patient data and computes the Caprini Score.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP and return the result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    rows = []
    # Format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(result, list):
        for item in result:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        continue
                if isinstance(inner, list):
                    rows.extend(inner)
            elif isinstance(item, dict):
                rows.append(item)
    elif isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    pass
            if isinstance(inner, list):
                rows = inner
        else:
            rows = [result]

    return rows


def is_negated(text: str, keyword: str, window: int = 200) -> bool:
    """Check if a keyword occurrence in text is preceded by a negation word."""
    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "negative for ", "negative ", "none "]
    idx = 0
    while True:
        idx = text.find(keyword, idx)
        if idx == -1:
            return False
        start = max(0, idx - window)
        prefix = text[start:idx]
        for neg in negation_words:
            if neg in prefix:
                return True
        idx += 1
    return False


def keyword_present_no_negation(text: str, keywords: list) -> bool:
    """Check if any keyword is present and NOT negated in the text."""
    for kw in keywords:
        if kw in text and not is_negated(text, kw):
            return True
    return False


async def calculate_caprini(patient_id: str):
    """Calculate the Caprini Score (2005) for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ─── Step 1: Query patient demographics ───
        rows = await execute_sql(
            manager,
            f"""SELECT patient_id, gender, birth_date,
                      EXTRACT(YEAR FROM AGE(CURRENT_DATE, birth_date))::int AS age
               FROM patient_information
               WHERE patient_id = '{patient_id}' AND is_valid = true;"""
        )
        if not rows:
            print(f"No patient found with ID: {patient_id}")
            return
        patient = rows[0]
        age = int(patient.get("age", 0) or 0)
        gender = patient.get("gender", "") or ""

        # Fallback: extract age from other sources if birth_date is null
        if age == 0 or patient.get("birth_date") is None:
            # Try examination_report first (has patient_age field)
            age_exam_rows = await execute_sql(
                manager,
                f"""SELECT patient_age, patient_age_unit
                   FROM examination_report
                   WHERE patient_id = '{patient_id}' AND is_valid = true
                     AND patient_age IS NOT NULL
                   ORDER BY report_time DESC LIMIT 1;"""
            )
            if age_exam_rows:
                try:
                    extracted_age = int(age_exam_rows[0].get("patient_age", 0) or 0)
                    age_unit = (age_exam_rows[0].get("patient_age_unit", "") or "").lower()
                    if extracted_age > 0 and ("year" in age_unit or age_unit == ""):
                        age = extracted_age
                except (ValueError, TypeError):
                    pass

            # If still no age, try extracting from clinical text
            if age == 0:
                age_text_rows = await execute_sql(
                    manager,
                    f"""SELECT present_illness, past_medical_history, admission_diagnosis
                       FROM admission_record
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       ORDER BY record_time DESC LIMIT 1;"""
                )
                if age_text_rows:
                    import re
                    combined = " ".join([
                        age_text_rows[0].get("present_illness", "") or "",
                        age_text_rows[0].get("past_medical_history", "") or "",
                        age_text_rows[0].get("admission_diagnosis", "") or ""
                    ]).lower()
                    # Look for patterns like "62-year-old", "62 year old", "age 62"
                    age_match = re.search(r'(\d{1,3})[-\s]year[-\s]old|age[:\s]*(\d{1,3})', combined)
                    if age_match:
                        age = int(age_match.group(1) or age_match.group(2))

        # ─── Step 2: Query vital signs (height, weight for BMI) ───
        rows = await execute_sql(
            manager,
            f"""SELECT weight, height
               FROM vital_signs
               WHERE patient_id = '{patient_id}' AND is_valid = true
                 AND weight IS NOT NULL AND height IS NOT NULL
               ORDER BY measure_time DESC LIMIT 1;"""
        )
        bmi = None
        if rows:
            try:
                w = float(rows[0].get("weight", 0) or 0)
                h_cm = float(rows[0].get("height", 0) or 0)
                if h_cm > 0:
                    bmi = w / (h_cm / 100) ** 2
            except (ValueError, TypeError):
                bmi = None

        # ─── Step 3: Query diagnostic records ───
        rows = await execute_sql(
            manager,
            f"""SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag
               FROM diagnostic_record
               WHERE patient_id = '{patient_id}' AND is_valid = true;"""
        )
        diag_names = [r.get("diagnosis_name", "").lower() for r in rows]
        diag_codes = [r.get("diagnosis_code", "").lower() for r in rows]
        all_diag_text = " ".join(diag_names)

        # ─── Step 4: Query admission record for history and mobility ───
        rows = await execute_sql(
            manager,
            f"""SELECT past_medical_history, present_illness, physical_examination,
                      family_history, admission_diagnosis
               FROM admission_record
               WHERE patient_id = '{patient_id}' AND is_valid = true
               ORDER BY record_time DESC LIMIT 1;"""
        )
        past_medical_history = ""
        present_illness = ""
        physical_examination = ""
        family_history_text = ""
        admission_diagnosis = ""
        if rows:
            past_medical_history = (rows[0].get("past_medical_history", "") or "").lower()
            present_illness = (rows[0].get("present_illness", "") or "").lower()
            physical_examination = (rows[0].get("physical_examination", "") or "").lower()
            family_history_text = (rows[0].get("family_history", "") or "").lower()
            admission_diagnosis = (rows[0].get("admission_diagnosis", "") or "").lower()

        # ─── Step 5: Calculate Caprini Score (2005) ───
        score = 0
        breakdown = []

        # --- Age (0-3 points) ---
        if age <= 40:
            age_pts = 0
        elif 41 <= age <= 60:
            age_pts = 1
        elif 61 <= age <= 74:
            age_pts = 2
        else:
            age_pts = 3
        score += age_pts
        if age <= 40:
            age_bracket = "≤40"
        elif 41 <= age <= 60:
            age_bracket = "41-60"
        elif 61 <= age <= 74:
            age_bracket = "61-74"
        else:
            age_bracket = "≥75"
        breakdown.append((f"Age ({age} years, {age_bracket})", age_pts))

        # --- Type of Surgery ---
        # Determine from diagnoses and admission context
        surgery_pts = 0
        surgery_label = "None"

        # Check for elective major lower extremity arthroplasty
        if any(kw in all_diag_text for kw in ["arthroplasty", "joint replacement", "knee replacement", "hip replacement"]):
            surgery_pts = 5
            surgery_label = "Elective major lower extremity arthroplasty"
        # Check for major surgery (fracture with ORIF = major surgery >45 min)
        elif any(kw in all_diag_text for kw in ["fracture"]) or \
             any(kw in admission_diagnosis for kw in ["fracture", "orif"]) or \
             any(kw in present_illness for kw in ["orif", "surgical fixation"]):
            surgery_pts = 2
            surgery_label = "Major surgery (>45 min)"
        elif any(kw in all_diag_text for kw in ["minor surgery"]):
            surgery_pts = 1
            surgery_label = "Minor surgery (<45 min)"
        else:
            surgery_pts = 0
            surgery_label = "None"

        score += surgery_pts
        breakdown.append((f"Type of surgery ({surgery_label})", surgery_pts))

        # --- Recent major surgery <1 month (+1 point) ---
        # This is separate from the surgery type above per Caprini 2005
        # Already counted as surgery type, do not double-count
        # (The planned ORIF is the index surgery, not a prior surgery)

        # --- CHF (+1) ---
        has_chf = any(kw in d for d in diag_names for kw in ["heart failure", "chf", "congestive"])
        pts = 1 if has_chf else 0
        score += pts
        breakdown.append(("CHF", pts))

        # --- Sepsis (+1) ---
        has_sepsis = any(kw in d for d in diag_names for kw in ["sepsis", "septic"])
        pts = 1 if has_sepsis else 0
        score += pts
        breakdown.append(("Sepsis", pts))

        # --- Pneumonia (+1) ---
        has_pneumonia = any(kw in d for d in diag_names for kw in ["pneumonia"])
        pts = 1 if has_pneumonia else 0
        score += pts
        breakdown.append(("Pneumonia", pts))

        # --- Immobilizing plaster cast (+2) ---
        # Check admission record text AND order_inpatient for cast/plaster orders
        order_rows = await execute_sql(
            manager,
            f"""SELECT order_name FROM order_inpatient
               WHERE patient_id = '{patient_id}' AND is_valid = true;"""
        )
        order_text = " ".join([r.get("order_name", "").lower() for r in order_rows])
        has_cast = ("cast" in present_illness or "cast" in past_medical_history or
                    "long-leg cast" in present_illness or "plaster" in present_illness or
                    "cast" in order_text or "plaster" in order_text)
        pts = 2 if has_cast else 0
        score += pts
        breakdown.append(("Immobilizing plaster cast", pts))

        # --- Bed rest / Immobility ---
        # Check multiple clinical text fields for mobility status
        combined_mobility_text = (present_illness + " " + physical_examination + " " +
                                  past_medical_history + " " + admission_diagnosis)
        bed_rest_kw = ["bed rest", "confined to bed", "immobile", "immobility",
                       "non-ambulatory", "unable to ambulate", "unable to walk",
                       "wheelchair", "walker", "bedbound", "bed-bound",
                       "bed confinement", "bed confinement status"]
        is_bed_rest = any(kw in combined_mobility_text for kw in bed_rest_kw)

        # Also check diagnostic records for bed confinement/immobility diagnoses
        bed_confinement_diag_kw = ["bed confinement", "z74.0", "z74.01",
                                    "immobility syndrome", "impaired mobility"]
        has_bed_confinement_diag = any(
            kw in d for d in diag_names for kw in bed_confinement_diag_kw
        ) or any(
            kw in d for d in diag_codes for kw in bed_confinement_diag_kw
        )

        # Also check order_inpatient for bed rest orders
        bed_rest_order_rows = await execute_sql(
            manager,
            f"""SELECT order_name FROM order_inpatient
               WHERE patient_id = '{patient_id}' AND is_valid = true
                 AND (lower(order_name) LIKE '%bed rest%'
                      OR lower(order_name) LIKE '%confined to bed%'
                      OR lower(order_name) LIKE '%immobility%'
                      OR lower(order_name) LIKE '%bed confinement%')
               LIMIT 1;"""
        )
        has_bed_rest_order = len(bed_rest_order_rows) > 0

        is_bed_rest = is_bed_rest or has_bed_confinement_diag or has_bed_rest_order
        bed_gt_72h = "confined to bed" in combined_mobility_text or \
                     any(kw in combined_mobility_text for kw in [">72 hour", "bed >72", ">72h"])
        # Hip/pelvis/leg fracture patients are typically on strict bed rest
        if bed_gt_72h:
            mobility_pts = 2
            mobility_label = "Confined to bed >72 hours"
        elif is_bed_rest:
            mobility_pts = 1
            mobility_label = "Medical patient currently on bed rest"
        else:
            mobility_pts = 0
            mobility_label = "Normal mobility"
        score += mobility_pts
        breakdown.append((f"Mobility ({mobility_label})", mobility_pts))

        # --- Hip, pelvis, or leg fracture (+5) ---
        has_leg_fracture = any(
            kw in d for d in diag_names
            for kw in ["fracture of shaft of tibia", "tibial fracture", "tibia fracture",
                       "fracture of shaft of fibula", "hip fracture", "pelvis fracture",
                       "femoral fracture", "fracture of femur", "fracture of lower limb",
                       "leg fracture"]
        ) or any(kw in d for d in diag_codes for kw in ["s72", "s82", "s73"])
        pts = 5 if has_leg_fracture else 0
        score += pts
        breakdown.append(("Hip, pelvis, or leg fracture", pts))

        # --- Stroke (+5) ---
        has_stroke = any(kw in d for d in diag_names for kw in ["stroke", "cerebrovascular accident", "cva"])
        pts = 5 if has_stroke else 0
        score += pts
        breakdown.append(("Stroke", pts))

        # --- Multiple trauma (+5) ---
        has_multiple_trauma = any(kw in d for d in diag_names for kw in ["multiple trauma", "polytrauma"])
        pts = 5 if has_multiple_trauma else 0
        score += pts
        breakdown.append(("Multiple trauma", pts))

        # --- Acute spinal cord injury (+5) ---
        has_sci = any(kw in d for d in diag_names for kw in ["spinal cord injury", "paraplegia", "quadriplegia"])
        pts = 5 if has_sci else 0
        score += pts
        breakdown.append(("Acute spinal cord injury causing paralysis", pts))

        # --- Varicose veins (+1) ---
        has_varicose = any(kw in d for d in diag_names for kw in ["varicose vein"])
        pts = 1 if has_varicose else 0
        score += pts
        breakdown.append(("Varicose veins", pts))

        # --- Current swollen legs (+1) ---
        # The Caprini criterion refers to bilateral/venous lower extremity edema,
        # NOT localized swelling at a fracture site.
        # Only count if explicitly described as "swollen legs", "bilateral edema",
        # or "lower extremity edema" that is clearly venous in origin.
        has_venous_swelling = any(kw in physical_examination for kw in [
            "swollen legs", "bilateral edema", "lower extremity edema",
            "bilateral lower extremity edema", "leg edema", "pitting edema"
        ])
        pts = 1 if has_venous_swelling else 0
        score += pts
        breakdown.append(("Current swollen legs", pts))

        # --- Current central venous access (+2) ---
        has_cvc = any(kw in physical_examination for kw in ["central venous", "cvc", "picc"]) or \
                  any(kw in past_medical_history for kw in ["central venous", "cvc", "picc"])
        pts = 2 if has_cvc else 0
        score += pts
        breakdown.append(("Current central venous access", pts))

        # --- History of DVT/PE (+3) ---
        has_dvt_pe = keyword_present_no_negation(
            past_medical_history,
            ["dvt", "deep vein thrombosis", "pulmonary embolism", "venous thromboembolism"]
        ) or any(kw in d for d in diag_names for kw in ["deep vein thrombosis", "pulmonary embolism", "venous thromboembolism"])
        pts = 3 if has_dvt_pe else 0
        score += pts
        breakdown.append(("History of DVT/PE", pts))

        # --- Family history of thrombosis (+3) ---
        # Must NOT be negated
        has_family_thrombosis = keyword_present_no_negation(
            family_history_text,
            ["thrombosis", "thrombophilia", "dvt", "blood clot", "pulmonary embolism", "venous thromboembolism"]
        )
        pts = 3 if has_family_thrombosis else 0
        score += pts
        breakdown.append(("Family history of thrombosis", pts))

        # --- Thrombophilia markers (+3) ---
        thrombophilia_keywords = ["factor v leiden", "prothrombin 20210", "homocysteine",
                                  "lupus anticoagulant", "anticardiolipin",
                                  "heparin-induced thrombocytopenia", "thrombophilia",
                                  "antiphospholipid", "protein c deficiency", "protein s deficiency",
                                  "antithrombin deficiency"]
        combined_med_text = past_medical_history + " " + all_diag_text
        has_thrombophilia = keyword_present_no_negation(combined_med_text, thrombophilia_keywords)
        pts = 3 if has_thrombophilia else 0
        score += pts
        breakdown.append(("Thrombophilia", pts))

        # --- IBD (+1) ---
        has_ibd = any(kw in d for d in diag_names for kw in ["crohn", "ulcerative colitis", "inflammatory bowel"])
        pts = 1 if has_ibd else 0
        score += pts
        breakdown.append(("History of inflammatory bowel disease", pts))

        # --- BMI >25 (+1) ---
        if bmi and bmi > 25:
            score += 1
            breakdown.append((f"BMI >25 ({bmi:.1f} kg/m²)", 1))
        else:
            breakdown.append(("BMI >25", 0))

        # --- Acute MI (+1) ---
        has_mi = any(kw in d for d in diag_names for kw in ["myocardial infarction", "acute mi", "stemi", "nstemi"])
        pts = 1 if has_mi else 0
        score += pts
        breakdown.append(("Acute MI", pts))

        # --- COPD (+1) ---
        has_copd = any(kw in d for d in diag_names for kw in ["copd", "chronic obstructive pulmonary"])
        pts = 1 if has_copd else 0
        score += pts
        breakdown.append(("COPD", pts))

        # --- Malignancy (+2) ---
        # Check diagnoses AND past medical history, but handle negation
        has_malignancy_diag = any(kw in d for d in diag_names
                                  for kw in ["cancer", "malignancy", "carcinoma", "lymphoma",
                                             "leukemia", "melanoma", "sarcoma", "neoplasm"])
        has_malignancy_pmh = keyword_present_no_negation(
            past_medical_history,
            ["cancer", "malignancy", "carcinoma", "lymphoma", "leukemia", "melanoma", "sarcoma", "neoplasm"]
        )
        pts = 2 if (has_malignancy_diag or has_malignancy_pmh) else 0
        score += pts
        breakdown.append(("Present or previous malignancy", pts))

        # --- Other risk factors (+1) ---
        # This is a catch-all for conditions not otherwise listed
        # Not applying automatically - only if explicitly documented
        breakdown.append(("Other risk factors", 0))

        # ─── Determine risk category ───
        if score <= 1:
            risk_category = "Low"
        elif score == 2:
            risk_category = "Moderate"
        elif 3 <= score <= 4:
            risk_category = "High"
        else:
            risk_category = "Highest"

        # ─── Output results ───
        print("=" * 60)
        print("CAPRINI SCORE FOR VENOUS THROMBOEMBOLISM (2005)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        if bmi:
            print(f"Age: {age} | Gender: {gender} | BMI: {bmi:.1f} kg/m²")
        else:
            print(f"Age: {age} | Gender: {gender} | BMI: N/A")
        print("-" * 60)
        print("Score Breakdown:")
        for factor, pts in breakdown:
            if pts > 0:
                print(f"  {factor}: +{pts}")
            else:
                print(f"  {factor}: 0")
        print("-" * 60)
        print(f"Total Caprini Score: {score}")
        print(f"Risk Category: {risk_category}")
        print("=" * 60)

        return {
            "patient_id": patient_id,
            "caprini_score": score,
            "risk_category": risk_category,
            "score_breakdown": breakdown,
            "age": age,
            "gender": gender,
            "bmi": round(bmi, 1) if bmi else None
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Caprini Score for VTE (2005) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    result = asyncio.run(calculate_caprini(args.patient_id))


if __name__ == "__main__":
    main()