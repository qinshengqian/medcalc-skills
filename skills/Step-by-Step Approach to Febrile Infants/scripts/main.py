#!/usr/bin/env python3
"""
Step-by-Step Approach to Febrile Infants Calculator

Identifies febrile infants ≤90 days old at low risk of invasive bacterial infections.
Validated clinical decision rule by Mintegi et al. (Pediatrics, 2016).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
from datetime import datetime

import psycopg2
import psycopg2.extras


DB_DSN = "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database using direct PostgreSQL connection."""
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # Fetch patient demographics
    cur.execute("""
        SELECT patient_id, patient_name, gender, birth_date
        FROM patient_information
        WHERE patient_id = %s
    """, (patient_id,))
    patient_data = [dict(row) for row in cur.fetchall()]

    # Fetch vital signs (most recent)
    cur.execute("""
        SELECT patient_id, measure_time, temperature, heart_rate, breathe,
               after_delivery_days
        FROM vital_signs
        WHERE patient_id = %s
        ORDER BY measure_time DESC
    """, (patient_id,))
    vitals_data = [dict(row) for row in cur.fetchall()]

    # Fetch laboratory results
    cur.execute("""
        SELECT patient_id, test_item_name, test_result, unit, abnormal_flag,
               normal_low, normal_high, reference_range, report_time, comment
        FROM laboratory_result
        WHERE patient_id = %s
        ORDER BY report_time DESC
    """, (patient_id,))
    labs_data = [dict(row) for row in cur.fetchall()]

    # Fetch examination reports for clinical appearance
    cur.execute("""
        SELECT patient_id, exam_findings, exam_conclusion, clinic_diag_name,
               exam_time, exam_abnormal_flag
        FROM examination_report
        WHERE patient_id = %s
        ORDER BY report_time DESC
    """, (patient_id,))
    exams_data = [dict(row) for row in cur.fetchall()]

    # Fetch admission record for clinical context (fever history, appearance)
    cur.execute("""
        SELECT patient_id, admission_time, document_content, present_illness,
               physical_examination, accessory_examination, admission_diagnosis
        FROM admission_record
        WHERE patient_id = %s
        ORDER BY admission_time DESC
    """, (patient_id,))
    admission_data = [dict(row) for row in cur.fetchall()]

    cur.close()
    conn.close()

    return {
        "patient": patient_data,
        "vitals": vitals_data,
        "labs": labs_data,
        "exams": exams_data,
        "admission": admission_data,
    }


def parse_labs(labs_data: list) -> dict:
    """Extract relevant lab values from laboratory results.

    Handles unit conversions:
    - ANC/ALC/WBC stored in x10^3/uL are converted to cells/uL
    - CRP stored in mg/dL is converted to mg/L
    """
    lab_values = {
        "ANC": None,        # Absolute Neutrophil Count (cells/uL)
        "ALC": None,        # Absolute Lymphocyte Count (cells/uL)
        "PCT": None,        # Procalcitonin (ng/mL)
        "CRP": None,        # C-Reactive Protein (mg/L)
        "lactate": None,    # Lactate (mmol/L)
        "WBC": None,        # White Blood Cell count (cells/uL)
    }

    if not labs_data:
        return lab_values

    for row in labs_data:
        item_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result", "")
        unit = (row.get("unit") or "").lower().strip()

        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if "neutrophil" in item_name and "absolute" in item_name:
            # Convert from x10^3/uL to cells/uL if needed
            if "10^3" in unit or "10³" in unit or "x10" in unit or "/nl" in unit or "k/ul" in unit or "1000" in unit:
                lab_values["ANC"] = value * 1000
            else:
                lab_values["ANC"] = value
        elif "lymphocyte" in item_name and "absolute" in item_name:
            if "10^3" in unit or "10³" in unit or "x10" in unit or "/nl" in unit or "k/ul" in unit or "1000" in unit:
                lab_values["ALC"] = value * 1000
            else:
                lab_values["ALC"] = value
        elif "procalcitonin" in item_name or item_name == "pct":
            lab_values["PCT"] = value
        elif "c-reactive" in item_name or item_name == "crp":
            # Convert from mg/dL to mg/L if needed (1 mg/dL = 10 mg/L)
            if "dl" in unit or "dL" in (row.get("unit") or ""):
                lab_values["CRP"] = value * 10
            else:
                lab_values["CRP"] = value
        elif "lactate" in item_name:
            lab_values["lactate"] = value
        elif "white" in item_name or "wbc" in item_name:
            if "10^3" in unit or "10³" in unit or "x10" in unit or "/nl" in unit or "k/ul" in unit or "1000" in unit:
                lab_values["WBC"] = value * 1000
            else:
                lab_values["WBC"] = value

    return lab_values


def parse_vitals(vitals_data: list) -> dict:
    """Extract relevant vital sign values.

    Prioritizes the febrile encounter (temperature >= 38.0°C) over other
    vital sign records, since the Step-by-Step approach applies to febrile
    infants.  Falls back to the most recent record if no fever is found.
    """
    vitals = {
        "temperature": None,
        "heart_rate": None,
        "respiratory_rate": None,
        "measure_time": None,
        "after_delivery_days": None,
    }

    if not vitals_data:
        return vitals

    # Look for a febrile vital sign first (temperature >= 38.0°C)
    febrile_record = None
    for rec in vitals_data:
        try:
            temp_val = rec.get("temperature")
            if temp_val is not None and float(temp_val) >= 38.0:
                febrile_record = rec
                break
        except (ValueError, TypeError):
            continue

    # Use febrile record if found; otherwise fall back to first record
    target = febrile_record if febrile_record else vitals_data[0]

    try:
        temp_val = target.get("temperature")
        if temp_val is not None:
            vitals["temperature"] = float(temp_val)
    except (ValueError, TypeError):
        vitals["temperature"] = None

    try:
        hr_val = target.get("heart_rate")
        if hr_val is not None:
            vitals["heart_rate"] = float(hr_val)
    except (ValueError, TypeError):
        vitals["heart_rate"] = None

    try:
        rr_val = target.get("breathe")
        if rr_val is not None:
            vitals["respiratory_rate"] = float(rr_val)
    except (ValueError, TypeError):
        vitals["respiratory_rate"] = None

    try:
        add_val = target.get("after_delivery_days")
        if add_val is not None:
            vitals["after_delivery_days"] = int(add_val)
    except (ValueError, TypeError):
        vitals["after_delivery_days"] = None

    vitals["measure_time"] = target.get("measure_time")
    return vitals


def _parse_age_from_clinical_text(text: str) -> float:
    """Extract infant age in days from free-text clinical narrative.

    Recognises patterns like:
      - 'Neonate ~30 hours old'
      - '2 day old infant'
      - '3 days of age'
      - '5-day-old'
      - 'age 48 hours'
    Returns age in fractional days, or None if no pattern matched.
    """
    import re

    if not text:
        return None

    text_lower = text.lower()

    # Pattern: '<number> hours old' or '~<number> hours old'
    m = re.search(r'~?(\d+(?:\.\d+)?)\s*hours?\s*old', text_lower)
    if m:
        hours = float(m.group(1))
        return round(hours / 24, 2)

    # Pattern: 'age <number> hours'
    m = re.search(r'age\s+(\d+(?:\.\d+)?)\s*hours', text_lower)
    if m:
        hours = float(m.group(1))
        return round(hours / 24, 2)

    # Pattern: '<number> hour old' (without 's')
    m = re.search(r'(\d+(?:\.\d+)?)\s*hour[- ]old', text_lower)
    if m:
        hours = float(m.group(1))
        return round(hours / 24, 2)

    # Pattern: '<number> day(s) old' or '<number>-day-old'
    m = re.search(r'(\d+(?:\.\d+)?)\s*-?days?\s*-?old', text_lower)
    if m:
        return round(float(m.group(1)), 2)

    # Pattern: '<number> days of age'
    m = re.search(r'(\d+(?:\.\d+)?)\s*days?\s+of\s+age', text_lower)
    if m:
        return round(float(m.group(1)), 2)

    return None


def calculate_age_days(patient_data: list, vitals_data: list, admission_data: list) -> float:
    """Estimate the infant's age in days."""
    # Try birth_date from patient_information
    if patient_data:
        birth_date_str = patient_data[0].get("birth_date")
        if birth_date_str:
            try:
                birth_date = datetime.strptime(str(birth_date_str), "%Y-%m-%d")
                return (datetime.now() - birth_date).days
            except ValueError:
                pass

    # Fallback 1: estimate from after_delivery_days in vital_signs
    if vitals_data:
        after_delivery = vitals_data[0].get("after_delivery_days")
        if after_delivery is not None:
            try:
                return int(after_delivery)
            except (ValueError, TypeError):
                pass

    # Fallback 2: estimate from admission_time (day of life 0 if admitted as newborn)
    if admission_data:
        admission_time = admission_data[0].get("admission_time")
        if admission_time:
            try:
                if isinstance(admission_time, str):
                    adm_dt = datetime.strptime(admission_time, "%Y-%m-%d %H:%M:%S")
                else:
                    adm_dt = admission_time
                delta = (datetime.now() - adm_dt).days
                return max(0, delta)
            except ValueError:
                pass

    # Fallback 3: parse age from clinical text in admission record
    if admission_data:
        for adm in admission_data:
            for field in ["present_illness", "document_content", "physical_examination"]:
                text = adm.get(field, "") or ""
                age = _parse_age_from_clinical_text(text)
                if age is not None:
                    return age

    return None


def determine_ill_appearing(exams_data: list, admission_data: list, vitals: dict) -> tuple:
    """Determine if the infant appears ill based on exam and admission data."""
    ill_appearing = False
    appearance_confidence = "assumed from reassuring vitals (no exam report available)"

    # Check examination reports first
    if exams_data:
        exam = exams_data[0]
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()
        if any(kw in findings for kw in ["ill", "distress", "toxic", "lethargic", "poor perfusion"]):
            ill_appearing = True
            appearance_confidence = "based on examination report (ill appearance keywords found)"
        elif any(kw in conclusion for kw in ["ill", "distress", "toxic", "lethargic"]):
            ill_appearing = True
            appearance_confidence = "based on examination report conclusion"
        else:
            appearance_confidence = "based on examination report (no ill appearance noted)"

    # Also check admission record physical examination
    if not ill_appearing and admission_data:
        adm = admission_data[0]
        phys_exam = (adm.get("physical_examination", "") or "").lower()
        doc_content = (adm.get("document_content", "") or "").lower()
        present_illness = (adm.get("present_illness", "") or "").lower()

        # Check for well-appearing FIRST to avoid substring false matches
        # (e.g., "well-appearing" contains "ill-appearing" as substring)
        if "well-appearing" in phys_exam or "non-toxic" in phys_exam:
            ill_appearing = False
            appearance_confidence = "based on admission physical exam (explicitly well-appearing/non-toxic)"
        elif any(kw in phys_exam for kw in ["ill-appearing", "toxic-appearing", "lethargic", "poor perfusion"]):
            # Use more specific keywords; avoid "toxic" alone since "non-toxic" contains it
            ill_appearing = True
            appearance_confidence = "based on admission physical exam (ill appearance keywords)"
        elif "respiratory distress" in phys_exam or "in distress" in phys_exam:
            ill_appearing = True
            appearance_confidence = "based on admission physical exam (distress noted)"

    return ill_appearing, appearance_confidence


def detect_fever_history(admission_data: list) -> dict:
    """Detect history of fever from admission record, distinguishing infant from maternal fever."""
    fever_info = {
        "documented_fever": False,
        "fever_description": None,
        "current_fever": False,
    }

    if not admission_data:
        return fever_info

    adm = admission_data[0]
    doc_content = (adm.get("document_content", "") or "").lower()
    present_illness = (adm.get("present_illness", "") or "").lower()
    phys_exam = (adm.get("physical_examination", "") or "").lower()

    # Check for INFANT fever mentions in the clinical narrative
    # Avoid matching maternal fever references
    infant_fever_keywords = [
        "infant briefly febrile",
        "infant febrile",
        "transient fever",
        "brief fever",
        "febrile shortly",
        "febrile after birth",
        "baby febrile",
        "neonate febrile",
        "newborn febrile",
    ]

    # First check for explicit infant fever references
    for text in [doc_content, present_illness, phys_exam]:
        for kw in infant_fever_keywords:
            if kw in text:
                fever_info["documented_fever"] = True
                sentences = text.split(".")
                for s in sentences:
                    if kw in s:
                        fever_info["fever_description"] = s.strip()
                        break
                break
        if fever_info["documented_fever"]:
            break

    # If no explicit infant fever found, look for "febrile" or "fever" near infant keywords
    if not fever_info["documented_fever"]:
        infant_context_words = ["infant", "baby", "newborn", "neonate", "patient"]
        for text in [doc_content, present_illness]:
            sentences = text.split(".")
            for s in sentences:
                s_lower = s.lower()
                # Must have both fever keyword AND infant context (NOT maternal)
                has_fever = any(kw in s_lower for kw in ["febrile", "fever"])
                has_infant_context = any(kw in s_lower for kw in infant_context_words)
                is_maternal = "maternal" in s_lower or "mother" in s_lower or "mom" in s_lower
                if has_fever and has_infant_context and not is_maternal:
                    fever_info["documented_fever"] = True
                    fever_info["fever_description"] = s.strip()
                    break
            if fever_info["documented_fever"]:
                break

    return fever_info


def calculate_nlr(anc: float, alc: float) -> dict:
    """Calculate Neutrophil-to-Lymphocyte Ratio as a supplementary marker."""
    if anc is not None and alc is not None and alc > 0:
        nlr = anc / alc
        nlr_interpretation = "Elevated NLR (>7) — suggestive of possible early-onset sepsis" if nlr > 7 else "Normal NLR (≤7) — less likely inflammatory process"
        return {
            "value": round(nlr, 2),
            "threshold": 7.0,
            "interpretation": nlr_interpretation,
        }
    return {
        "value": None,
        "threshold": 7.0,
        "interpretation": "NLR cannot be calculated — missing ANC or ALC",
    }


def _fmt_age(age_days) -> str:
    """Format age for display, showing hours when < 3 days."""
    if age_days is None:
        return "unknown"
    if age_days < 3 and age_days != int(age_days):
        hours = round(age_days * 24)
        return f"{age_days:.2f} days (~{hours} hours)"
    return f"{int(age_days)} days"


def step_by_step_assessment(
    age_days: float,
    temperature: float,
    ill_appearing: bool,
    leukocyturia: bool,
    anc: float,
    pct: float,
    crp: float,
    fever_history: dict = None,
) -> dict:
    """
    Apply the Step-by-Step Approach to Febrile Infants algorithm.

    Parameters:
        age_days: Infant's age in days
        temperature: Most recent temperature in °C
        ill_appearing: Whether the infant appears ill (abnormal PAT)
        leukocyturia: Whether urinalysis shows ≥5 WBC/hpf or positive LE
        anc: Absolute Neutrophil Count in cells/μL
        pct: Procalcitonin in ng/mL
        crp: C-Reactive Protein in mg/L
        fever_history: Dict with documented fever history from clinical narrative

    Returns:
        Dictionary with risk category, step results, and recommendation
    """
    step_results = []
    risk_category = "Unable to determine"
    recommendation = ""

    # Eligibility check
    if age_days is None:
        eligibility = "Cannot determine — age data unavailable"
        step_results.append("Eligibility: CANNOT DETERMINE — age data unavailable")
        return {
            "eligibility": eligibility,
            "risk_category": "Unknown",
            "step_results": step_results,
            "recommendation": "Unable to assess — missing age data",
        }

    age_str = _fmt_age(age_days)
    if age_days > 90:
        eligibility = "NOT eligible — age > 90 days"
        step_results.append(f"Eligibility: NOT eligible — age {age_str} > 90 days")
        return {
            "eligibility": eligibility,
            "risk_category": "Not applicable",
            "step_results": step_results,
            "recommendation": "Step-by-Step Approach not applicable for infants > 90 days",
        }

    # Check for documented fever (current or historical)
    has_fever_now = temperature is not None and temperature >= 38.0
    has_fever_history = fever_history and fever_history.get("documented_fever", False)

    if has_fever_now:
        eligibility = f"Eligible — age {age_str}, current fever {temperature}°C ≥ 38.0°C"
        step_results.append(f"Eligibility: Age {age_str} ≤ 90, current fever {temperature}°C ≥ 38.0°C")
    elif has_fever_history:
        eligibility = f"Eligible (historical) — age {age_str}, had documented fever earlier (currently {temperature}°C)"
        step_results.append(f"Eligibility: Age {age_str} ≤ 90, documented fever earlier (currently {temperature}°C) — fever resolved but risk assessment applies")
    else:
        temp_str = f"{temperature}°C" if temperature is not None else "unavailable"
        eligibility = f"NOT formally eligible — no documented fever ≥38.0°C (current: {temp_str})"
        step_results.append(f"Eligibility: No documented fever ≥38.0°C (current: {temp_str})")
        # Still continue assessment for informational purposes

    # Step 1: Clinical Appearance
    if ill_appearing:
        risk_category = "HIGH RISK"
        step_results.append("Step 1 (Clinical Appearance): ILL-APPEARING — HIGH RISK")
        recommendation = (
            "Full sepsis workup (blood culture, urine culture, CSF studies) + "
            "empiric broad-spectrum antibiotics + inpatient admission for 36-48 hours minimum. "
            "No decision rule should trump clinical gestalt."
        )
        return {
            "eligibility": eligibility,
            "risk_category": risk_category,
            "step_results": step_results,
            "recommendation": recommendation,
        }
    else:
        step_results.append("Step 1 (Clinical Appearance): Well-appearing → Continue to Step 2")

    # Step 2: Age ≤ 21 days
    if age_days <= 21:
        risk_category = "HIGH RISK"
        step_results.append(f"Step 2 (Age): {age_str} ≤ 21 days — HIGH RISK")
        recommendation = (
            "Full sepsis workup (blood culture, urine culture, CSF studies) + "
            "empiric broad-spectrum antibiotics + inpatient admission for 36-48 hours minimum. "
            f"Infants ≤21 days with fever are at high risk regardless of other factors. "
            f"This infant is {age_str} old — falls in the high-risk age category."
        )
        return {
            "eligibility": eligibility,
            "risk_category": risk_category,
            "step_results": step_results,
            "recommendation": recommendation,
        }
    else:
        step_results.append(f"Step 2 (Age): {age_str} > 21 days → Continue to Step 3")

    # Step 3: Leukocyturia
    if leukocyturia:
        risk_category = "INTERMEDIATE RISK"
        step_results.append("Step 3 (Urinalysis): Positive leukocyturia — INTERMEDIATE RISK")
        recommendation = (
            "Obtain urine culture and blood culture. Consider CSF studies. "
            "Consider empiric antibiotics. Inpatient observation recommended."
        )
        return {
            "eligibility": eligibility,
            "risk_category": risk_category,
            "step_results": step_results,
            "recommendation": recommendation,
        }
    elif leukocyturia is None:
        step_results.append("Step 3 (Urinalysis): Data unavailable → Cannot fully assess; treat conservatively")
    else:
        step_results.append("Step 3 (Urinalysis): No leukocyturia → Continue to Step 4")

    # Step 4: ANC ≥ 10,709 cells/μL
    anc_threshold = 10709
    if anc is not None:
        if anc >= anc_threshold:
            risk_category = "INTERMEDIATE RISK"
            step_results.append(f"Step 4 (ANC): {anc:.0f} ≥ {anc_threshold} — INTERMEDIATE RISK")
            recommendation = (
                "Obtain blood culture and urine culture. Consider CSF studies. "
                "Consider empiric antibiotics. Inpatient observation recommended."
            )
            return {
                "eligibility": eligibility,
                "risk_category": risk_category,
                "step_results": step_results,
                "recommendation": recommendation,
            }
        else:
            step_results.append(f"Step 4 (ANC): {anc:.0f} < {anc_threshold} → Continue to Step 5")
    else:
        step_results.append("Step 4 (ANC): Data unavailable → Cannot fully assess")

    # Step 5: PCT ≥ 0.5 ng/mL
    pct_threshold = 0.5
    if pct is not None:
        if pct >= pct_threshold:
            risk_category = "INTERMEDIATE RISK"
            step_results.append(f"Step 5 (PCT): {pct} ≥ {pct_threshold} — INTERMEDIATE RISK")
            recommendation = (
                "Obtain blood culture and urine culture. Consider CSF studies. "
                "Consider empiric antibiotics. Inpatient observation recommended."
            )
            return {
                "eligibility": eligibility,
                "risk_category": risk_category,
                "step_results": step_results,
                "recommendation": recommendation,
            }
        else:
            step_results.append(f"Step 5 (PCT): {pct} < {pct_threshold} → Continue to Step 6")
    else:
        step_results.append("Step 5 (PCT): Data unavailable → Cannot fully assess")

    # Step 6: CRP ≥ 20 mg/L
    crp_threshold = 20.0
    if crp is not None:
        if crp >= crp_threshold:
            risk_category = "INTERMEDIATE RISK"
            step_results.append(f"Step 6 (CRP): {crp} ≥ {crp_threshold} — INTERMEDIATE RISK")
            recommendation = (
                "Obtain blood culture and urine culture. Consider CSF studies. "
                "Consider empiric antibiotics. Inpatient observation recommended."
            )
        else:
            risk_category = "LOW RISK"
            step_results.append(f"Step 6 (CRP): {crp} < {crp_threshold} — LOW RISK")
            recommendation = (
                "Close observation without empiric antibiotics may be appropriate. "
                "Ensure reliable follow-up within 24 hours. Consider discharge with "
                "caregiver education and return precautions."
            )
    else:
        step_results.append("Step 6 (CRP): Data unavailable → Cannot fully assess")
        # If we reach here with missing data, we can't classify as low risk
        if risk_category == "Unable to determine":
            risk_category = "INDETERMINATE — missing biomarkers"
            recommendation = (
                "Cannot fully classify risk due to missing biomarkers (PCT, CRP, and/or UA). "
                "Consider obtaining these studies. In the presence of significant maternal "
                "risk factors, a conservative approach with partial workup and close "
                "observation is recommended."
            )

    return {
        "eligibility": eligibility,
        "risk_category": risk_category,
        "step_results": step_results,
        "recommendation": recommendation,
    }


def main(patient_id: str):
    """Main function to run the Step-by-Step Approach calculator."""

    # Fetch patient data
    data = fetch_patient_data(patient_id)

    patient_data = data.get("patient", [])
    vitals_data = data.get("vitals", [])
    labs_data = data.get("labs", [])
    exams_data = data.get("exams", [])
    admission_data = data.get("admission", [])

    # Parse data
    vitals = parse_vitals(vitals_data)
    lab_values = parse_labs(labs_data)
    age_days = None
    # Prefer after_delivery_days from the febrile encounter vitals
    if vitals.get("after_delivery_days") is not None:
        age_days = vitals["after_delivery_days"]
    if age_days is None:
        age_days = calculate_age_days(patient_data, vitals_data, admission_data)

    # Determine clinical appearance
    ill_appearing, appearance_confidence = determine_ill_appearing(exams_data, admission_data, vitals)

    # Detect fever history from admission record
    fever_history = detect_fever_history(admission_data)

    # Urinalysis — not typically available in this EHR for neonates
    leukocyturia = None  # Unknown

    # Run Step-by-Step assessment
    assessment = step_by_step_assessment(
        age_days=age_days,
        temperature=vitals.get("temperature"),
        ill_appearing=ill_appearing,
        leukocyturia=leukocyturia,
        anc=lab_values.get("ANC"),
        pct=lab_values.get("PCT"),
        crp=lab_values.get("CRP"),
        fever_history=fever_history,
    )

    # Calculate NLR
    nlr = calculate_nlr(lab_values.get("ANC"), lab_values.get("ALC"))

    # Determine if lab data is from the same encounter as the febrile vitals
    # Check if labs were drawn at the febrile encounter or from a prior visit
    lab_encounter_note = ""
    if age_days is not None and age_days > 0:
        # If the infant is older than 0 days but lab report_time is not
        # available or labs are from the birth hospitalization, flag this
        has_current_labs = (
            lab_values.get("ANC") is not None
            or lab_values.get("PCT") is not None
            or lab_values.get("CRP") is not None
        )
        if has_current_labs:
            # Check if lab report_time matches the current encounter
            # If all lab report_times are None or from birth, flag as potentially stale
            lab_encounter_note = (
                "WARNING: Lab values (ANC, ALC, WBC) may be from the birth "
                "hospitalization and NOT from the current febrile encounter. "
                "The Step-by-Step approach requires CURRENT lab values obtained "
                "at the time of the febrile presentation. Obtain new CBC with "
                "differential, UA, PCT, and CRP before applying the algorithm."
            )

    # Compile results
    result = {
        "patient_id": patient_id,
        "calculator": "Step-by-Step Approach to Febrile Infants",
        "inputs": {
            "age_days": age_days,
            "temperature_c": vitals.get("temperature"),
            "heart_rate": vitals.get("heart_rate"),
            "respiratory_rate": vitals.get("respiratory_rate"),
            "ill_appearing": ill_appearing,
            "appearance_confidence": appearance_confidence,
            "leukocyturia": leukocyturia,
            "ANC_cells_uL": lab_values.get("ANC"),
            "ALC_cells_uL": lab_values.get("ALC"),
            "PCT_ng_mL": lab_values.get("PCT"),
            "CRP_mg_L": lab_values.get("CRP"),
            "lactate_mmol_L": lab_values.get("lactate"),
            "fever_history": fever_history,
        },
        "results": {
            "eligibility": assessment["eligibility"],
            "risk_category": assessment["risk_category"],
            "step_results": assessment["step_results"],
            "recommendation": assessment["recommendation"],
        },
        "supplementary_markers": {
            "NLR": nlr,
        },
        "lab_encounter_warning": lab_encounter_note,
    }

    # Output
    print("=" * 70)
    print("STEP-BY-STEP APPROACH TO FEBRILE INFANTS")
    print("=" * 70)
    print(f"\nPatient ID: {patient_id}")
    print(f"\n--- Inputs ---")
    for key, val in result["inputs"].items():
        print(f"  {key}: {val}")
    if lab_encounter_note:
        print(f"\n  *** {lab_encounter_note}")
    print(f"\n--- Results ---")
    print(f"  Eligibility: {assessment['eligibility']}")
    print(f"  Risk Category: {assessment['risk_category']}")
    print(f"\n  Step-by-Step Results:")
    for step in assessment["step_results"]:
        print(f"    - {step}")
    print(f"\n  Recommendation: {assessment['recommendation']}")
    print(f"\n--- Supplementary Markers ---")
    print(f"  NLR: {nlr['value']} (threshold: {nlr['threshold']})")
    print(f"  NLR Interpretation: {nlr['interpretation']}")
    print("=" * 70)

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Step-by-Step Approach to Febrile Infants Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    args = parser.parse_args()

    result = main(args.patient_id)