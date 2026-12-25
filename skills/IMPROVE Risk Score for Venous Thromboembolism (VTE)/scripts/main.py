#!/usr/bin/env python3
"""
IMPROVE Risk Score for Venous Thromboembolism (VTE) Calculator

Predicts 3-month risk of acute VTE in hospitalized medical patients.

Scoring:
  Previous VTE: +3
  Known thrombophilia: +2
  Current lower-limb paralysis: +2
  Current cancer: +2
  Immobilized >=7 days: +1
  ICU/CCU stay: +1
  Age >60 years: +1

Usage:
  python main.py --patient_id <PATIENT_ID>
"""

import os
import asyncio
import json
import re
import argparse
from mymcp.manager import MCPManager


def is_keyword_negated(text: str, keyword: str) -> bool:
    """Check if a keyword is negated in the given text.
    
    Handles patterns like:
    - 'No known CHF, ... , or malignancy'  (negation scopes over list)
    - 'No history of malignancy'
    - 'Denies cancer'
    - 'Without evidence of malignancy'
    """
    text_lower = text.lower()
    kw_lower = keyword.lower()
    
    # Find all positions of the keyword
    kw_positions = [m.start() for m in re.finditer(r'\b' + re.escape(kw_lower) + r'\b', text_lower)]
    if not kw_positions:
        return False
    
    negation_words = [
        r'no\s+known', r'no\s+prior', r'no\s+history\s+of',
        r'no\s+evidence\s+of', r'no\s+', r'without\s+evidence\s+of',
        r'without\s+', r'denies\s+', r'denied\s+',
        r'negative\s+for', r'rule\s+out',
    ]
    
    for kw_pos in kw_positions:
        # Check the sentence containing this keyword
        # Find sentence boundaries (period, semicolon, or start/end of text)
        sentence_start = 0
        for sep in [text_lower.rfind('.', 0, kw_pos), text_lower.rfind(';', 0, kw_pos)]:
            if sep >= 0:
                sentence_start = max(sentence_start, sep + 1)
        sentence_end = len(text_lower)
        for sep in [text_lower.find('.', kw_pos), text_lower.find(';', kw_pos)]:
            if sep >= 0:
                sentence_end = min(sentence_end, sep)
        
        sentence = text_lower[sentence_start:sentence_end]
        kw_pos_in_sentence = kw_pos - sentence_start
        
        # Check if any negation word appears BEFORE the keyword in the same sentence
        text_before_kw = sentence[:kw_pos_in_sentence]
        for neg_pattern in negation_words:
            if re.search(neg_pattern, text_before_kw):
                return True
    
    return False


def keyword_present_non_negated(all_texts: list, keywords: list) -> bool:
    """Check if any keyword appears in a non-negated context across all texts."""
    for text in all_texts:
        for kw in keywords:
            if kw in text.lower():
                if not is_keyword_negated(text, kw):
                    return True
    return False


def parse_mcp_result(result):
    """Parse MCP SQL query result into a list of row dicts."""
    if result is None:
        return []
    if isinstance(result, list):
        return result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # Handle the format: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            return []
        # Already a list of row dicts
        return parsed
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # 1. Get age and ward info from visit_inpatient
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit, admission_ward_name,
                   admission_dept_name, current_ward_name, current_dept_name
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    data["visit"] = parse_mcp_result(visit_result)

    # 2. Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC NULLS LAST
            """
        }
    )
    data["diagnoses"] = parse_mcp_result(diag_result)

    # 3. Get admission record (past medical history, present illness, etc.)
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, present_illness, chief_complaints,
                   personal_history, physical_examination, admission_diagnosis,
                   admission_ward_name, admission_dept_name, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    data["admission"] = parse_mcp_result(admit_result)

    # 4. Get examination reports (additional age and clinical info)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit, exam_findings,
                   exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )
    data["exams"] = parse_mcp_result(exam_result)

    await manager.cleanup()
    return data


def extract_clinical_parameters(data: dict) -> dict:
    """Extract IMPROVE VTE risk factors from patient EHR data."""
    params = {
        "prior_vte": False,
        "known_thrombophilia": False,
        "current_paralysis": False,
        "current_cancer": False,
        "immobilized_7_days": False,
        "icu_ccu_stay": False,
        "age_gt_60": False,
    }

    # Keyword lists
    vte_keywords = [
        "venous thromboembolism", "deep vein thrombosis", "dvt",
        "pulmonary embolism", "thromboembolism", "blood clot",
    ]
    vte_negation_patterns = [
        "no prior vte", "no previous vte", "no history of vte",
        "no prior dvt", "no previous dvt", "no history of dvt",
        "no prior pulmonary embol", "no previous pulmonary embol",
        "no history of pulmonary embol", "no venous thromboembolism",
    ]
    thrombophilia_keywords = [
        "thrombophilia", "factor v leiden", "antiphospholipid",
        "protein c deficiency", "protein s deficiency", "antithrombin deficiency",
        "prothrombin mutation", "lupus anticoagulant", "hypercoagulable",
    ]
    thrombophilia_negation_patterns = [
        "no known thrombophilia", "no thrombophilia",
    ]
    cancer_keywords = [
        "cancer", "carcinoma", "adenocarcinoma", "malignancy", "malignant",
        "tumor", "tumour", "neoplasm", "lymphoma", "leukemia", "leukaemia",
        "metastatic", "metastasis", "oncolog", "sarcoma", "melanoma", "myeloma",
    ]
    paralysis_keywords = [
        "paralysis", "paraplegia", "paraplegic", "hemiplegia", "hemiplegic",
        "quadriplegia", "tetraplegia", "lower-limb paralysis", "leg paralysis",
        "paraparesis", "hemiparesis", "spinal cord injury",
    ]
    icu_keywords = ["icu", "intensive care", "ccu", "critical care"]
    immobilization_keywords = [
        "immobilized", "immobilised", "bedbound", "bed-bound", "bed bound",
        "bedridden", "non-ambulatory", "nonambulatory", "unable to walk",
        "wheelchair-bound", "chairbound",
    ]

    # Collect all text fields for keyword matching
    all_texts = []
    pmh_text = ""  # past medical history specifically

    # Process admission records
    for adm in data.get("admission", []):
        for field in ["past_medical_history", "present_illness", "chief_complaints",
                      "personal_history", "physical_examination", "admission_diagnosis",
                      "document_content"]:
            val = adm.get(field, "") or ""
            if val:
                all_texts.append(val.lower())
                if field == "past_medical_history":
                    pmh_text += " " + val.lower()

    # Process diagnoses
    for diag in data.get("diagnoses", []):
        name = diag.get("diagnosis_name", "") or ""
        cls = diag.get("diagnosis_class_name", "") or ""
        if name:
            all_texts.append(name.lower())
        if cls:
            all_texts.append(cls.lower())

    # Process exams
    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = exam.get(field, "") or ""
            if val:
                all_texts.append(val.lower())

    combined_text = " ".join(all_texts)

    # === 1. Prior VTE (+3) ===
    # Use negation-aware keyword matching on all texts
    vte_found = keyword_present_non_negated(all_texts, vte_keywords)
    if vte_found:
        params["prior_vte"] = True
    else:
        # Also check diagnostic records
        for diag in data.get("diagnoses", []):
            name = (diag.get("diagnosis_name", "") or "").lower()
            for kw in vte_keywords:
                if kw in name:
                    if "suspected" in name:
                        continue
                    params["prior_vte"] = True
                    break
            if params["prior_vte"]:
                break

    # === 2. Known thrombophilia (+2) ===
    params["known_thrombophilia"] = keyword_present_non_negated(all_texts, thrombophilia_keywords)

    # === 3. Current lower-limb paralysis (+2) ===
    for text in all_texts:
        for kw in paralysis_keywords:
            if kw in text:
                params["current_paralysis"] = True
                break
        if params["current_paralysis"]:
            break

    # === 4. Current cancer (+2) ===
    params["current_cancer"] = keyword_present_non_negated(all_texts, cancer_keywords)

    # Also check diagnosis records explicitly if not already found
    if not params["current_cancer"]:
        for diag in data.get("diagnoses", []):
            name = (diag.get("diagnosis_name", "") or "").lower()
            cls = (diag.get("diagnosis_class_name", "") or "").lower()
            for kw in cancer_keywords:
                if kw in name or kw in cls:
                    params["current_cancer"] = True
                    break
            if params["current_cancer"]:
                break

    # === 5. Immobilized >=7 days (+1) ===
    for text in all_texts:
        for kw in immobilization_keywords:
            if kw in text:
                params["immobilized_7_days"] = True
                break
        if params["immobilized_7_days"]:
            break

    # === 6. ICU/CCU stay (+1) ===
    # Check visit_inpatient ward/dept
    for visit in data.get("visit", []):
        for field in ["admission_ward_name", "current_ward_name",
                      "admission_dept_name", "current_dept_name"]:
            val = (visit.get(field, "") or "").lower()
            for kw in icu_keywords:
                if kw in val:
                    params["icu_ccu_stay"] = True
                    break
            if params["icu_ccu_stay"]:
                break
        if params["icu_ccu_stay"]:
            break

    # Also check admission record ward/dept
    for adm in data.get("admission", []):
        for field in ["admission_ward_name", "admission_dept_name"]:
            val = (adm.get(field, "") or "").lower()
            for kw in icu_keywords:
                if kw in val:
                    params["icu_ccu_stay"] = True
                    break
            if params["icu_ccu_stay"]:
                break
        if params["icu_ccu_stay"]:
            break

    # === 7. Age >60 years (+1) ===
    # Check visit_inpatient first
    for visit in data.get("visit", []):
        age = visit.get("patient_age")
        age_unit = (visit.get("patient_age_unit", "") or "").lower()
        if age is not None and age_unit in ["years", "year", "y", "岁"]:
            try:
                if int(age) > 60:
                    params["age_gt_60"] = True
            except (ValueError, TypeError):
                pass
        if params["age_gt_60"]:
            break

    # Check examination reports for age
    if not params["age_gt_60"]:
        for exam in data.get("exams", []):
            age = exam.get("patient_age")
            age_unit = (exam.get("patient_age_unit", "") or "").lower()
            if age is not None and age_unit in ["years", "year", "y", "岁"]:
                try:
                    if int(age) > 60:
                        params["age_gt_60"] = True
                except (ValueError, TypeError):
                    pass
            if params["age_gt_60"]:
                break

    return params


def calculate_improve_score(params: dict) -> dict:
    """Calculate the IMPROVE VTE Risk Score from clinical parameters."""
    scoring = [
        ("Previous VTE", "prior_vte", 3),
        ("Known thrombophilia", "known_thrombophilia", 2),
        ("Current lower-limb paralysis", "current_paralysis", 2),
        ("Current cancer", "current_cancer", 2),
        ("Immobilized >=7 days", "immobilized_7_days", 1),
        ("ICU/CCU stay", "icu_ccu_stay", 1),
        ("Age >60 years", "age_gt_60", 1),
    ]

    score = 0
    score_breakdown = []
    for factor_name, param_key, points in scoring:
        if params.get(param_key, False):
            score += points
            score_breakdown.append({"factor": factor_name, "present": True, "points": points})
        else:
            score_breakdown.append({"factor": factor_name, "present": False, "points": 0})

    # Risk stratification
    if score >= 2:
        risk_category = "High Risk"
        management = (
            "Start appropriate pharmacologic (e.g., LMWH) or mechanical prophylaxis. "
            "Evaluate bleeding risk with IMPROVE Bleeding Risk Score."
        )
    else:
        risk_category = "Low Risk"
        management = (
            "Pharmacologic thromboprophylaxis not warranted. "
            "Early ambulation with or without mechanical prophylaxis may be appropriate."
        )

    # Estimated 3-month VTE risk
    risk_map = {
        0: "0.4%", 1: "0.7%", 2: "1.0%", 3: "1.6%",
        4: "2.8%", 5: "4.0%", 6: "6.0-8.0%", 7: "6.0-8.0%",
        8: ">8.0%", 9: ">8.0%", 10: ">8.0%",
    }
    estimated_risk = risk_map.get(score, ">8.0%" if score > 5 else "Unknown")

    return {
        "improve_score": score,
        "risk_category": risk_category,
        "estimated_3month_vte_risk": estimated_risk,
        "management": management,
        "score_breakdown": score_breakdown,
        "clinical_parameters": params,
    }


async def main(patient_id: str):
    """Main function to calculate IMPROVE VTE Risk Score for a patient."""
    # Step 1: Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Step 2: Extract clinical parameters
    params = extract_clinical_parameters(data)

    # Step 3: Calculate IMPROVE score
    result = calculate_improve_score(params)

    # Step 4: Output results
    print("=" * 60)
    print("IMPROVE Risk Score for Venous Thromboembolism (VTE)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Score Breakdown:")
    print("-" * 40)
    for item in result["score_breakdown"]:
        status = "Yes" if item["present"] else "No"
        pts = item["points"]
        pt_str = f"{pts} pt{'s' if pts != 1 else ''}" if pts > 0 else "0 pts"
        print(f"  {item['factor']}: {status} ({pt_str})")
    print("-" * 40)
    print(f"  Total IMPROVE Score: {result['improve_score']}")
    print()
    print(f"Risk Category: {result['risk_category']}")
    print(f"Estimated 3-Month VTE Risk: {result['estimated_3month_vte_risk']}")
    print()
    print(f"Management: {result['management']}")
    print("=" * 60)

    # Also output JSON for programmatic use
    print()
    print("JSON Output:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate IMPROVE Risk Score for VTE"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR lookup",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
