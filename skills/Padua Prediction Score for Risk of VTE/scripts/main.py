#!/usr/bin/env python3
"""
Padua Prediction Score for Risk of VTE

Calculates the Padua Prediction Score for hospitalized medical patients
to assess VTE risk and guide thromboprophylaxis decisions.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


def extract_rows(raw_result) -> list:
    """Extract actual data rows from MCP run_read_only_sql result.

    The MCP tool returns data in format: [{"sql_id": 0, "result": [...]}]
    This helper extracts the inner result list.
    """
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"] if isinstance(first["result"], list) else []
        return parsed
    return []


def keyword_match(text: str, keywords: list) -> bool:
    """Check if any keyword appears in text using word boundaries."""
    for kw in keywords:
        pattern = r'\b' + re.escape(kw) + r'\b'
        if re.search(pattern, text):
            return True
    return False


def is_negated(text: str, keyword: str, window: int = 10) -> bool:
    """Check if a keyword appears in a negated context.
    
    Looks for negation words (no, not, without, denies, negative, none)
    within `window` words before the keyword, but only within the same
    sentence/clause (respecting sentence boundaries like periods, semicolons).
    
    Args:
        text: The text to search in (lowercased)
        keyword: The keyword to check for negation
        window: Number of words to look back for negation
    """
    negation_words = ["no", "not", "without", "denies", "denied", "negative", "none",
                      "never", "nor"]
    # Sentence boundary delimiters
    sentence_breaks = ['.', ';', '!', '?']
    pattern = r'\b' + re.escape(keyword) + r'\b'
    for match in re.finditer(pattern, text):
        start = match.start()
        # Find the nearest sentence boundary before the keyword
        boundary = 0
        for ch in sentence_breaks:
            idx = text.rfind(ch, 0, start)
            if idx >= boundary:
                boundary = idx + 1
        # Get text from sentence boundary to keyword
        prefix = text[boundary:start].strip()
        # Split into words and check last `window` words
        words = prefix.split()
        recent_words = words[-window:] if len(words) >= window else words
        for w in recent_words:
            # Clean punctuation from word
            clean = w.strip('.,;:!?')
            if clean in negation_words:
                return True
    return False


def keyword_match_positive_only(text: str, keywords: list, negation_window: int = 10) -> bool:
    """Check if any keyword appears in text in a positive (non-negated) context."""
    for kw in keywords:
        pattern = r'\b' + re.escape(kw) + r'\b'
        if re.search(pattern, text):
            if not is_negated(text, kw, negation_window):
                return True
    return False


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant patient data from the EHR database."""
    data = {}

    # 1. Get patient demographics (age, gender)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_age, patient_age_unit, gender
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC LIMIT 1
            """
        },
    )
    visit_rows = extract_rows(result)
    if visit_rows:
        row = visit_rows[0]
        data["age"] = row.get("patient_age")
        data["gender"] = row.get("gender")
    else:
        data["age"] = None
        data["gender"] = None

    # 2. Get admission record for medical history, mobility assessment
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT admission_diagnosis, past_medical_history, present_illness,
                   chief_complaints, physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC LIMIT 1
            """
        },
    )
    admit_rows = extract_rows(result)
    if admit_rows:
        row = admit_rows[0]
        data["admission_diagnosis"] = row.get("admission_diagnosis", "")
        data["past_medical_history"] = row.get("past_medical_history", "")
        data["present_illness"] = row.get("present_illness", "")
        data["chief_complaints"] = row.get("chief_complaints", "")
        data["physical_examination"] = row.get("physical_examination", "")
    else:
        data["admission_diagnosis"] = ""
        data["past_medical_history"] = ""
        data["present_illness"] = ""
        data["chief_complaints"] = ""
        data["physical_examination"] = ""

    # 3. Get diagnostic records
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC LIMIT 30
            """
        },
    )
    diag_rows = extract_rows(result)
    data["diagnoses"] = diag_rows

    # 4. Get laboratory results
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 50
            """
        },
    )
    lab_rows = extract_rows(result)
    data["labs"] = lab_rows

    # 5. Get orders for hormonal treatment, chemotherapy
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, order_begin_time, order_end_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY order_begin_time DESC LIMIT 50
            """
        },
    )
    order_rows = extract_rows(result)
    data["orders"] = order_rows

    # 6. Get vital signs (height, weight for BMI)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC LIMIT 5
            """
        },
    )
    vs_rows = extract_rows(result)
    data["vital_signs"] = vs_rows

    # 7. Get examination reports (medical_history may contain mobility info)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT medical_history, exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 10
            """
        },
    )
    exam_rows = extract_rows(result)
    data["examination_reports"] = exam_rows

    return data


def calculate_padua_score(data: dict) -> dict:
    """
    Calculate the Padua Prediction Score based on patient data.

    Returns a dict with individual scores, total, risk category, and recommendation.
    """
    scores = {}

    # Collect all text fields for keyword search
    all_text = " ".join([
        data.get("admission_diagnosis", ""),
        data.get("past_medical_history", ""),
        data.get("present_illness", ""),
        data.get("chief_complaints", ""),
        data.get("physical_examination", ""),
    ]).lower()

    diagnosis_names = " ".join([
        d.get("diagnosis_name", "") for d in data.get("diagnoses", [])
    ]).lower()

    # Include examination report data (medical_history, exam_findings, exam_conclusion, intact_exam_report)
    exam_text = " ".join([
        " ".join([
            r.get("medical_history", ""),
            r.get("exam_findings", ""),
            r.get("exam_conclusion", ""),
            r.get("intact_exam_report", ""),
        ])
        for r in data.get("examination_reports", [])
    ]).lower()

    all_text_combined = all_text + " " + diagnosis_names + " " + exam_text

    # ===== HIGH-RISK FACTORS (3 points each) =====

    # 1. Active cancer (local/distant metastases and/or chemo/radiotherapy in past 6 months)
    cancer_keywords = ["cancer", "malignancy", "metastas", "chemotherapy", "chemo",
                       "radiotherapy", "tumor", "oncology", "carcinoma", "leukemia",
                       "lymphoma", "myeloma", "malignant"]
    has_active_cancer = keyword_match_positive_only(all_text_combined, cancer_keywords)
    scores["active_cancer"] = {
        "points": 3 if has_active_cancer else 0,
        "present": has_active_cancer,
        "description": "Active cancer (metastases and/or chemotherapy/radiotherapy in past 6 months)"
    }

    # 2. Previous VTE (excluding superficial vein thrombosis)
    vte_keywords = ["previous vte", "prior vte", "history of vte", "history of dvt",
                    "history of pulmonary embolism", "history of pe", "prior dvt",
                    "prior pulmonary embolism", "prior pe", "previous dvt",
                    "previous pulmonary embolism", "recurrent vte", "recurrent dvt",
                    "recurrent thrombosis", "history of venous thrombosis",
                    "history of blood clot", "history of deep vein"]
    has_previous_vte = keyword_match_positive_only(all_text_combined, vte_keywords)
    scores["previous_vte"] = {
        "points": 3 if has_previous_vte else 0,
        "present": has_previous_vte,
        "description": "Previous VTE (excluding superficial vein thrombosis)"
    }

    # 3. Reduced mobility (bed rest >3 days or inability to walk without assistance)
    mobility_keywords = ["reduced mobility", "bed rest", "bedridden", "immobiliz",
                        "unable to walk", "cannot walk", "wheelchair",
                        "limited mobility", "not ambulatory", "non-ambulatory",
                        "bedbound", "decreased mobility", "decondition",
                        "confined to bed", "chair-bound", "chairbound",
                        "ambulatory with assistance", "requires assistance walking"]
    has_reduced_mobility = keyword_match_positive_only(all_text_combined, mobility_keywords)
    scores["reduced_mobility"] = {
        "points": 3 if has_reduced_mobility else 0,
        "present": has_reduced_mobility,
        "description": "Reduced mobility (bed rest >3 days or unable to walk without assistance)"
    }

    # 4. Known thrombophilic condition
    thrombophilia_keywords = ["thrombophilia", "factor v leiden", "prothrombin mutation",
                             "antithrombin deficiency", "protein c deficiency",
                             "protein s deficiency", "antiphospholipid",
                             "lupus anticoagulant", "clotting disorder",
                             "hypercoagulable", "prothrombotic"]
    has_thrombophilia = keyword_match_positive_only(all_text_combined, thrombophilia_keywords)
    scores["thrombophilia"] = {
        "points": 3 if has_thrombophilia else 0,
        "present": has_thrombophilia,
        "description": "Known thrombophilic condition"
    }

    # ===== LOWER-RISK FACTORS (1 point each) =====

    # 5. Recent trauma and/or surgery (within past 1 month)
    surgery_keywords = ["surgery", "surgical", "operation", "post-op", "postop",
                       "postoperative", "trauma", "fracture", "recent surgery"]
    has_recent_surgery = keyword_match_positive_only(all_text_combined, surgery_keywords)
    scores["recent_surgery"] = {
        "points": 1 if has_recent_surgery else 0,
        "present": has_recent_surgery,
        "description": "Recent trauma and/or surgery (within past 1 month)"
    }

    # 6. Age >= 70 years
    age = data.get("age")
    has_elderly = age is not None and age >= 70
    scores["age_ge_70"] = {
        "points": 1 if has_elderly else 0,
        "present": has_elderly,
        "description": f"Age >= 70 years (age: {age})"
    }

    # 7. Heart and/or respiratory failure
    failure_keywords = ["heart failure", "cardiac failure", "chf", "congestive heart",
                       "respiratory failure", "ventilat", "cpap", "bipap",
                       "acute decompensated heart", "pulmonary edema"]
    has_failure = keyword_match_positive_only(all_text_combined, failure_keywords)
    scores["heart_respiratory_failure"] = {
        "points": 1 if has_failure else 0,
        "present": has_failure,
        "description": "Heart and/or respiratory failure"
    }

    # 8. Acute MI or ischemic stroke
    mi_stroke_keywords = ["acute myocardial infarction", "acute mi",
                         "stemi", "nstemi", "non-stemi",
                         "ischemic stroke", "cerebral infarction",
                         "cerebrovascular accident", "cva"]
    has_mi_stroke = keyword_match_positive_only(all_text_combined, mi_stroke_keywords)
    scores["acute_mi_stroke"] = {
        "points": 1 if has_mi_stroke else 0,
        "present": has_mi_stroke,
        "description": "Acute myocardial infarction or ischemic stroke"
    }

    # 9. Acute infection and/or rheumatologic disorder
    infection_keywords = ["infection", "sepsis", "septic", "neutropenic fever",
                         "pneumonia", "bacteremia", "cellulitis", "uti",
                         "urinary tract infection", "abscess", "osteomyelitis",
                         "rheumatoid arthritis", "vasculitis",
                         "inflammatory bowel", "crohn", "ulcerative colitis"]
    has_infection = keyword_match_positive_only(all_text_combined, infection_keywords)
    scores["acute_infection_rheumatologic"] = {
        "points": 1 if has_infection else 0,
        "present": has_infection,
        "description": "Acute infection and/or rheumatologic disorder"
    }

    # 10. Obesity (BMI >= 30)
    bmi = None
    vs = data.get("vital_signs", [])
    if vs:
        try:
            height_m = float(vs[0].get("height", 0)) / 100
            weight_kg = float(vs[0].get("weight", 0))
            if height_m > 0 and weight_kg > 0:
                bmi = weight_kg / (height_m ** 2)
        except (ValueError, TypeError, ZeroDivisionError):
            pass
    has_obesity = bmi is not None and bmi >= 30
    scores["obesity"] = {
        "points": 1 if has_obesity else 0,
        "present": has_obesity,
        "description": f"Obesity (BMI >= 30) [BMI: {f'{bmi:.1f}' if bmi else 'Not available'}]"
    }

    # 11. Ongoing hormonal treatment
    hormonal_keywords = ["oral contraceptive", "birth control", "hormone replacement",
                        "hrt", "estrogen therapy", "tamoxifen", "raloxifene",
                        "hormonal therapy", "hormonal treatment"]
    order_text = " ".join([
        o.get("order_name", "") for o in data.get("orders", [])
    ]).lower()
    has_hormonal = keyword_match_positive_only(all_text_combined, hormonal_keywords) or \
                   keyword_match_positive_only(order_text, hormonal_keywords)
    scores["hormonal_treatment"] = {
        "points": 1 if has_hormonal else 0,
        "present": has_hormonal,
        "description": "Ongoing hormonal treatment"
    }

    # Calculate total score
    total_score = sum(v["points"] for v in scores.values())

    # Determine risk category
    risk_category = "High Risk" if total_score >= 4 else "Low Risk"

    # Recommendation
    if risk_category == "High Risk":
        recommendation = (
            "PHARMACOLOGIC THROMBOPROPHYLAXIS RECOMMENDED (unless contraindicated). "
            "Options include low-molecular-weight heparin (e.g., enoxaparin 40mg SC daily), "
            "unfractionated heparin (5000 units SC TID), or fondaparinux. "
            "If pharmacologic prophylaxis is contraindicated (e.g., active bleeding, severe thrombocytopenia), "
            "use mechanical prophylaxis (intermittent pneumatic compression devices)."
        )
    else:
        recommendation = (
            "LOW RISK - Mechanical thromboprophylaxis (intermittent pneumatic compression, "
            "graduated compression stockings) may be sufficient. "
            "Pharmacologic prophylaxis is generally not indicated."
        )

    return {
        "individual_scores": scores,
        "total_score": total_score,
        "risk_category": risk_category,
        "recommendation": recommendation
    }


def format_output(result: dict) -> str:
    """Format the calculation results for display."""
    lines = []
    lines.append("=" * 70)
    lines.append("PADUA PREDICTION SCORE FOR RISK OF VTE")
    lines.append("=" * 70)
    lines.append("")
    lines.append("INDIVIDUAL RISK FACTORS:")
    lines.append("-" * 70)

    # High-risk factors
    lines.append("\nHigh-Risk Factors (3 points each):")
    for key in ["active_cancer", "previous_vte", "reduced_mobility", "thrombophilia"]:
        item = result["individual_scores"][key]
        status = "\u2713 YES" if item["present"] else "\u2717 NO"
        lines.append(f"  {status} - {item['description']}: {item['points']} points")

    # Lower-risk factors
    lines.append("\nLower-Risk Factors (1 point each):")
    for key in ["recent_surgery", "age_ge_70", "heart_respiratory_failure",
                "acute_mi_stroke", "acute_infection_rheumatologic",
                "obesity", "hormonal_treatment"]:
        item = result["individual_scores"][key]
        status = "\u2713 YES" if item["present"] else "\u2717 NO"
        lines.append(f"  {status} - {item['description']}: {item['points']} point(s)")

    lines.append("")
    lines.append("-" * 70)
    lines.append(f"TOTAL SCORE: {result['total_score']} points")
    lines.append(f"RISK CATEGORY: {result['risk_category']}")
    lines.append("-" * 70)
    lines.append("")
    lines.append(f"RECOMMENDATION: {result['recommendation']}")
    lines.append("=" * 70)

    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(description="Padua Prediction Score for Risk of VTE")
    parser.add_argument("--patient_id", type=str, required=True,
                       help="The unique patient identifier")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(args.patient_id, manager)

        # Calculate Padua score
        result = calculate_padua_score(data)

        # Format and print output
        output = format_output(result)
        print(output)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
