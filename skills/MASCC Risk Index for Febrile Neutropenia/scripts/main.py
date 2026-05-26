#!/usr/bin/env python3
"""
MASCC Risk Index for Febrile Neutropenia Calculator

Calculates the MASCC Risk Index score to stratify febrile neutropenia patients
into low-risk (≥21) and high-risk (<21) categories for serious complications.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import argparse
import asyncio
import json
from datetime import datetime, date
from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse SQL query result from MCP into a list of row dicts."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            inner = result[0]["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str) and ("no results" in inner.lower() or "no rows" in inner.lower()):
                return []
            return []
        return result
    if isinstance(result, dict) and "result" in result:
        inner = result["result"]
        if isinstance(inner, list):
            return inner
        return []
    return []


def has_negated_keyword(text: str, keyword: str) -> bool:
    """Check if a keyword appears in text without being negated."""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    idx = text_lower.find(kw_lower)
    if idx == -1:
        return False
    # Check for negation words before the keyword
    # Use a large window (300 chars) to handle long comma-separated negation lists
    # e.g., "No arrhythmia, valvular disease, cerebrovascular disease, ..., COPD, ..."
    preceding_text = text_lower[max(0, idx - 300):idx]
    negation_words = ["no ", "not ", "without ", "denies ", "negative ", "absent ", "denied ", "no history of "]
    for neg in negation_words:
        neg_idx = preceding_text.rfind(neg)
        if neg_idx != -1:
            # Check if the text between negation and keyword is a comma-separated list
            # (commas, "and", "or" connecting items)
            between = preceding_text[neg_idx + len(neg):]
            # If there are commas or list connectors between the negation and keyword,
            # the negation applies to the whole list including our keyword
            if between.strip() == "" or "," in between or " or " in between:
                return False  # Keyword is negated as part of a list
    return True  # Keyword is present and not negated


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all relevant clinical data from EHR for MASCC scoring."""

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    patient_data = parse_sql_result(patient_result)

    # Query vital signs (most recent)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, systolic_pressure, diastolic_pressure,
                   temperature, heart_rate, pulse, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )
    vitals_data = parse_sql_result(vitals_result)

    # Query admission record for clinical context (burden of illness, symptoms, PMH)
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, chief_complaints, present_illness, past_medical_history,
                   physical_examination, admission_diagnosis, admission_time
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )
    admission_data = parse_sql_result(admission_result)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )
    diag_data = parse_sql_result(diag_result)

    # Query visit info for outpatient/inpatient status
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, admission_way, admission_dept_name
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    visit_data = parse_sql_result(visit_result)

    # Query order inpatient for IV fluids (dehydration assessment)
    iv_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND (order_name ILIKE '%fluid%' OR order_name ILIKE '%saline%'
                 OR order_name ILIKE '%lactated%' OR order_name ILIKE '%dextrose%'
                 OR order_name ILIKE '%hydration%')
            """
        }
    )
    iv_fluid_orders = parse_sql_result(iv_result)

    # Query examination report for additional clinical context
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, medical_history, exam_findings, exam_conclusion,
                   visit_type, clinic_diag_name, summary_note, patient_age
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 1
            """
        }
    )
    exam_data = parse_sql_result(exam_result)

    return {
        "patient": patient_data,
        "vitals": vitals_data,
        "admission": admission_data,
        "diagnoses": diag_data,
        "visit": visit_data,
        "iv_fluid_orders": iv_fluid_orders,
        "exam": exam_data,
    }


def determine_burden_of_illness(data: dict) -> tuple:
    """
    Determine burden of illness from clinical notes.
    Returns (category, points, rationale).
    """
    # Gather all relevant clinical text
    admission = data.get("admission", [])
    exam = data.get("exam", [])

    combined_text = ""
    if admission and isinstance(admission, list) and len(admission) > 0:
        rec = admission[0]
        combined_text += " " + (rec.get("present_illness", "") or "")
        combined_text += " " + (rec.get("physical_examination", "") or "")
        combined_text += " " + (rec.get("chief_complaints", "") or "")
        combined_text += " " + (rec.get("admission_diagnosis", "") or "")
    if exam and isinstance(exam, list) and len(exam) > 0:
        rec = exam[0]
        combined_text += " " + (rec.get("exam_findings", "") or "")
        combined_text += " " + (rec.get("exam_conclusion", "") or "")
        combined_text += " " + (rec.get("summary_note", "") or "")

    combined_text = combined_text.lower()

    if not combined_text.strip():
        return ("Moderate", 3, "Insufficient clinical data - defaulting to moderate")

    # Check for severe symptoms (only if not negated)
    # Exclude 'severe neutropenia' and 'severe anemia' as those are lab grades, not symptom burden
    severe_keywords = ["severe", "critically ill", "organ failure", "shock",
                       "altered mental status", "confusion", "septic shock"]
    # Patterns that use 'severe' for lab grading rather than symptom burden
    severe_lab_patterns = ["severe neutropenia", "severe anemia", "severe thrombocytopenia",
                           "severe cytopenia", "severe pancytopenia"]
    for kw in severe_keywords:
        if has_negated_keyword(combined_text, kw):
            # Check if this is a lab grading rather than symptom severity
            is_lab_grade = False
            for lab_pattern in severe_lab_patterns:
                if lab_pattern in combined_text:
                    # Check if 'severe' is only appearing in the context of the lab pattern
                    # by looking at surrounding context
                    idx = combined_text.find(lab_pattern)
                    if idx != -1:
                        is_lab_grade = True
                        break
            if not is_lab_grade:
                return ("Severe", 0, f"Severe symptoms detected ('{kw}')")

    # Check for moderate symptoms (only if not negated)
    # Note: 'moderate' alone matches 'moderate decrease in food intake' which is not symptom burden
    # Use more specific patterns for symptom severity
    moderate_keywords = ["moderate symptom", "moderately symptomatic", "moderately ill",
                         "vomiting", "diarrhea", "dyspnea", "chest pain",
                         "abdominal pain", "severe sore throat"]
    # Also check standalone 'moderate' but exclude patterns about food/appetite/activity
    moderate_food_patterns = ["moderate decrease", "moderate reduction", "moderate decline",
                              "moderate intake", "moderate appetite"]
    # Exclude patterns where these are negated or part of different context
    moderate_found = False
    # Check standalone 'moderate' only if not about food/appetite
    if has_negated_keyword(combined_text, "moderate"):
        is_food_context = any(pat in combined_text for pat in moderate_food_patterns)
        if not is_food_context:
            moderate_found = True
    for kw in moderate_keywords:
        if kw != "moderate" and has_negated_keyword(combined_text, kw):
            moderate_found = True
            break

    # Check for none/mild symptoms
    mild_keywords = ["mild", "no hypotension", "no end-organ", "stable",
                     "well-appearing", "hemodynamically stable", "clear",
                     "non-tender", "nontender", "intact", "non-focal",
                     "nontoxic", "no acute", "within normal", "no findings",
                     "no rash", "unremarkable", "soft, nontender",
                     "ill-appearing, nontoxic"]
    mild_count = sum(1 for kw in mild_keywords if kw in combined_text)

    # If multiple mild/stable indicators and no moderate indicators, classify as mild
    if mild_count >= 2 and not moderate_found:
        return ("None or mild", 5, f"None or mild symptoms ({mild_count} mild/stable indicators)")

    if mild_count >= 1 and not moderate_found:
        return ("None or mild", 5, "None or mild symptoms")

    if moderate_found:
        return ("Moderate", 3, "Moderate symptoms present")

    # Default to moderate if unclear
    return ("Moderate", 3, "Symptom severity unclear - defaulting to moderate")


def determine_hypotension(data: dict) -> tuple:
    """
    Determine hypotension status from vital signs.
    Returns (has_hypotension, points, rationale).
    """
    vitals = data.get("vitals", [])
    if not vitals:
        return (True, 0, "No vital signs available - defaulting to hypotension for safety")

    rec = vitals[0] if isinstance(vitals, list) else vitals
    sbp_str = rec.get("systolic_pressure", "")

    # Extract numeric value from string that may include units (e.g., '108 mmHg')
    import re
    try:
        if isinstance(sbp_str, (int, float)):
            sbp = float(sbp_str)
        elif isinstance(sbp_str, str):
            match = re.search(r'(\d+(?:\.\d+)?)', sbp_str)
            if match:
                sbp = float(match.group(1))
            else:
                return (True, 0, "Unable to parse BP - defaulting to hypotension for safety")
        else:
            return (True, 0, "Unable to determine BP - defaulting to hypotension for safety")
        if sbp >= 90:
            return (False, 5, f"No hypotension (sBP = {int(sbp)} mmHg, ≥90)")
        else:
            return (True, 0, f"Hypotension present (sBP = {int(sbp)} mmHg, <90)")
    except (ValueError, TypeError):
        return (True, 0, "Unable to determine BP - defaulting to hypotension for safety")


def determine_copd(data: dict) -> tuple:
    """
    Determine active COPD status from clinical data.
    Returns (has_copd, points, rationale).
    """
    admission = data.get("admission", [])
    exam = data.get("exam", [])
    diagnoses = data.get("diagnoses", [])

    combined_text = ""
    if admission and isinstance(admission, list) and len(admission) > 0:
        rec = admission[0]
        combined_text += " " + (rec.get("past_medical_history", "") or "")
        combined_text += " " + (rec.get("physical_examination", "") or "")
    if exam and isinstance(exam, list) and len(exam) > 0:
        rec = exam[0]
        combined_text += " " + (rec.get("medical_history", "") or "")
    if diagnoses and isinstance(diagnoses, list):
        for d in diagnoses:
            combined_text += " " + (d.get("diagnosis_name", "") or "")

    combined_text = combined_text.lower()

    copd_keywords = ["copd", "chronic obstructive pulmonary", "emphysema", "chronic bronchitis"]
    for kw in copd_keywords:
        if has_negated_keyword(combined_text, kw):
            return (True, 0, f"Active COPD present ('{kw}')")

    return (False, 4, "No active COPD")


def determine_cancer_type(data: dict) -> tuple:
    """
    Determine type of cancer from clinical data.
    Returns (cancer_type, points, rationale).
    """
    admission = data.get("admission", [])
    exam = data.get("exam", [])
    diagnoses = data.get("diagnoses", [])

    combined_text = ""
    if admission and isinstance(admission, list) and len(admission) > 0:
        rec = admission[0]
        combined_text += " " + (rec.get("past_medical_history", "") or "")
        combined_text += " " + (rec.get("present_illness", "") or "")
    if exam and isinstance(exam, list) and len(exam) > 0:
        rec = exam[0]
        combined_text += " " + (rec.get("medical_history", "") or "")
        combined_text += " " + (rec.get("clinic_diag_name", "") or "")
    if diagnoses and isinstance(diagnoses, list):
        for d in diagnoses:
            combined_text += " " + (d.get("diagnosis_name", "") or "")

    combined_text = combined_text.lower()

    # Check for hematologic malignancy
    # Note: 'all' removed as it matches too many substrings; use 'acute lymphoblastic' instead
    hematologic_keywords = ["leukemia", "lymphoma", "myeloma", "hematologic malignancy",
                            "acute myeloid", "aml ", "acute lymphoblastic",
                            "hodgkin", "non-hodgkin", "multiple myeloma"]
    has_hematologic = any(kw in combined_text for kw in hematologic_keywords)

    # Check for prior fungal infection
    fungal_keywords = ["fungal infection", "aspergill", "candid", "invasive fungal",
                       "prior fungal"]
    has_fungal = any(kw in combined_text for kw in fungal_keywords)

    if has_hematologic and has_fungal:
        return ("Hematologic, prior fungal infection", 0, "Hematologic malignancy with prior fungal infection")
    elif has_hematologic:
        return ("Hematologic, no prior fungal infection", 4, "Hematologic malignancy without prior fungal infection")

    # Check for solid tumor
    solid_keywords = ["solid tumor", "solid tumour", "carcinoma", "adenocarcinoma",
                      "sarcoma", "melanoma", "breast", "lung cancer", "colon",
                      "rectal", "pancreatic", "gastric", "prostate", "ovarian"]
    has_solid = any(kw in combined_text for kw in solid_keywords)

    # Also check for chemo without hematologic
    chemo_keywords = ["chemotherapy", "chemo", "antineoplastic", "cytotoxic"]
    has_chemo = any(kw in combined_text for kw in chemo_keywords)

    if has_solid or (has_chemo and not has_hematologic):
        return ("Solid tumor", 4, "Solid tumor")

    return ("Solid tumor", 4, "Cancer type unclear - defaulting to solid tumor")


def determine_dehydration(data: dict) -> tuple:
    """
    Determine dehydration requiring IV fluids.
    Returns (has_dehydration, points, rationale).
    """
    iv_fluid_orders = data.get("iv_fluid_orders", [])
    admission = data.get("admission", [])
    exam = data.get("exam", [])

    # Check for IV fluid orders
    if iv_fluid_orders and isinstance(iv_fluid_orders, list) and len(iv_fluid_orders) > 0:
        return (True, 0, "Dehydration requiring IV fluids (IV fluid orders present)")

    # Check clinical notes for dehydration
    combined_text = ""
    if admission and isinstance(admission, list) and len(admission) > 0:
        rec = admission[0]
        combined_text += " " + (rec.get("present_illness", "") or "")
        combined_text += " " + (rec.get("physical_examination", "") or "")
    if exam and isinstance(exam, list) and len(exam) > 0:
        rec = exam[0]
        combined_text += " " + (rec.get("exam_findings", "") or "")
        combined_text += " " + (rec.get("medical_history", "") or "")

    combined_text = combined_text.lower()

    # Check for explicit denial of dehydration
    if "no dehydration" in combined_text:
        return (False, 3, "No dehydration requiring IV fluids")

    # Check for dehydration indicators (non-negated)
    dehydration_keywords = ["dehydrat", "dry mucosa", "poor skin turgor",
                            "volume depletion", "hypovolemia", "fluid resuscitation"]
    for kw in dehydration_keywords:
        if has_negated_keyword(combined_text, kw):
            return (True, 0, f"Dehydration present ('{kw}')")

    return (False, 3, "No dehydration requiring IV fluids")


def determine_outpatient_status(data: dict) -> tuple:
    """
    Determine if patient was outpatient at onset of fever.
    Returns (is_outpatient, points, rationale).
    """
    admission = data.get("admission", [])
    visit = data.get("visit", [])
    exam = data.get("exam", [])

    # Check admission record for clues about where fever started
    present_illness = ""
    if admission and isinstance(admission, list) and len(admission) > 0:
        present_illness = (admission[0].get("present_illness", "") or "").lower()

    # Check visit admission way and visit type
    admission_way = ""
    visit_type = ""
    if visit and isinstance(visit, list) and len(visit) > 0:
        admission_way = (visit[0].get("admission_way", "") or "").lower()
        visit_type = (visit[0].get("visit_type", "") or "").lower()

    # Check exam report for visit type
    exam_visit_type = ""
    if exam and isinstance(exam, list) and len(exam) > 0:
        exam_visit_type = (exam[0].get("visit_type", "") or "").lower()

    # Check for inpatient onset indicators
    inpatient_keywords = ["inpatient", "hospitalized", "on the floor", "during admission",
                          "while admitted", "hospital-acquired", "nosocomial"]
    for kw in inpatient_keywords:
        if kw in present_illness:
            return (False, 0, "Inpatient at onset of fever")

    # Check for outpatient onset indicators in clinical notes
    outpatient_keywords = ["at home", "outpatient", "presented to ed", "presented to emergency",
                          "came to er", "fever at home", "while at home"]
    for kw in outpatient_keywords:
        if kw in present_illness:
            return (True, 3, "Outpatient at onset of fever")

    # If admitted through ED or as outpatient, likely outpatient onset
    if "emergency" in admission_way:
        return (True, 3, "Outpatient at onset of fever (presented to ED)")
    if "outpatient" in admission_way:
        return (True, 3, "Outpatient at onset of fever (admitted as outpatient)")

    # Check visit_type field as additional source
    if "outpatient" in visit_type:
        return (True, 3, "Outpatient at onset of fever (visit type: outpatient)")
    if exam_visit_type and "outpatient" in exam_visit_type:
        return (True, 3, "Outpatient at onset of fever (exam visit type: outpatient)")

    # Default to inpatient for safety
    return (False, 0, "Status at onset unclear - defaulting to inpatient for safety")


def calculate_age(birth_date_str: str, exam_data: list = None) -> tuple:
    """
    Calculate age from birth date string or exam data.
    Returns (age, points, rationale).
    """
    # Try exam data first (most direct)
    if exam_data and isinstance(exam_data, list) and len(exam_data) > 0:
        exam_age = exam_data[0].get("patient_age")
        if exam_age is not None:
            try:
                age = int(exam_age)
                if age < 60:
                    return (age, 2, f"Age {age} years (<60)")
                else:
                    return (age, 0, f"Age {age} years (≥60)")
            except (ValueError, TypeError):
                pass

    # Try birth date
    if birth_date_str:
        try:
            birth_date = datetime.strptime(birth_date_str, "%Y-%m-%d").date()
            today = date.today()
            age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            if age < 60:
                return (age, 2, f"Age {age} years (<60)")
            else:
                return (age, 0, f"Age {age} years (≥60)")
        except (ValueError, TypeError):
            pass

    return (None, 0, "Unable to determine age - defaulting to ≥60 for safety")


def calculate_mascc_score(data: dict) -> dict:
    """Calculate the MASCC Risk Index score."""

    patient_data = data.get("patient", [])

    # 1. Burden of illness
    burden_cat, burden_pts, burden_rationale = determine_burden_of_illness(data)

    # 2. Hypotension
    _, htn_pts, htn_rationale = determine_hypotension(data)

    # 3. Active COPD
    _, copd_pts, copd_rationale = determine_copd(data)

    # 4. Type of cancer
    _, cancer_pts, cancer_rationale = determine_cancer_type(data)

    # 5. Dehydration requiring IV fluids
    _, dehy_pts, dehy_rationale = determine_dehydration(data)

    # 6. Status at onset of fever
    _, status_pts, status_rationale = determine_outpatient_status(data)

    # 7. Age
    patient_record = patient_data[0] if isinstance(patient_data, list) and patient_data else {}
    birth_date = patient_record.get("birth_date", "")
    exam_data = data.get("exam", [])
    age_val, age_pts, age_rationale = calculate_age(birth_date, exam_data)

    # Total score
    mascc_score = burden_pts + htn_pts + copd_pts + cancer_pts + dehy_pts + status_pts + age_pts

    # Risk classification
    risk_category = "Low risk" if mascc_score >= 21 else "High risk"

    scoring_details = {
        "Burden of illness": {"points": burden_pts, "max": 5, "rationale": burden_rationale},
        "Hypotension (sBP ≥90)": {"points": htn_pts, "max": 5, "rationale": htn_rationale},
        "No active COPD": {"points": copd_pts, "max": 4, "rationale": copd_rationale},
        "Solid tumor / hematologic (no fungal)": {"points": cancer_pts, "max": 4, "rationale": cancer_rationale},
        "No dehydration requiring IV fluids": {"points": dehy_pts, "max": 3, "rationale": dehy_rationale},
        "Outpatient at onset of fever": {"points": status_pts, "max": 3, "rationale": status_rationale},
        "Age <60 years": {"points": age_pts, "max": 2, "rationale": age_rationale},
    }

    return {
        "mascc_score": mascc_score,
        "risk_category": risk_category,
        "scoring_details": scoring_details,
    }


async def main():
    parser = argparse.ArgumentParser(description="MASCC Risk Index for Febrile Neutropenia Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(manager, args.patient_id)
        result = calculate_mascc_score(data)

        print(f"\n{'='*60}")
        print(f"MASCC Risk Index for Febrile Neutropenia")
        print(f"Patient ID: {args.patient_id}")
        print(f"{'='*60}")
        print(f"\nScoring Breakdown:")
        print(f"-" * 60)
        for component, detail in result["scoring_details"].items():
            print(f"  {component}: {detail['points']}/{detail['max']} — {detail['rationale']}")
        print(f"-" * 60)
        print(f"  Total MASCC Score: {result['mascc_score']} / 26")
        print(f"\nRisk Category: {result['risk_category']}")
        print(f"  Threshold: ≥21 = Low risk; <21 = High risk")
        if result["risk_category"] == "Low risk":
            print(f"\n  Interpretation: Low risk for serious complications.")
            print(f"  Consider oral and/or outpatient empiric antibiotic therapy")
            print(f"  after discussion with oncology.")
            print(f"\n  CAVEAT: Even with low risk, patients with prolonged neutropenia")
            print(f"  (>7 days), profound neutropenia (ANC <100), or significant")
            print(f"  comorbidities may still warrant inpatient management.")
        else:
            print(f"\n  Interpretation: High risk for serious complications.")
            print(f"  Requires admission for IV antibiotics.")
        print(f"\n{'='*60}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
