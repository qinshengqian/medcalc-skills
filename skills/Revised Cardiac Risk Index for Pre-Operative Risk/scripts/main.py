#!/usr/bin/env python3
"""
Revised Cardiac Risk Index (RCRI) Calculator

Calculates the RCRI score for preoperative cardiac risk assessment.
Uses patient data from the EHR database to evaluate 6 criteria:
1. High-risk surgery (intraperitoneal, intrathoracic, or suprainguinal vascular)
2. Ischemic heart disease
3. Heart failure
4. Cerebrovascular disease
5. Insulin therapy for diabetes
6. Preoperative creatinine >= 2.0 mg/dL
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the result from MCPManager SQL execution into a list of row dicts."""
    if raw_result is None:
        return []
    data = raw_result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []
    if isinstance(data, list) and len(data) > 0:
        item = data[0]
        if isinstance(item, dict) and "result" in item:
            inner = item["result"]
            if isinstance(inner, list):
                return inner
            else:
                return []
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, list):
            return inner
        return []
    if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
        return data
    return []


def keyword_matches(text, keywords, word_boundary_keywords=None):
    """Check if any keyword appears in text, with optional word boundary matching for short keywords."""
    text_lower = text.lower()
    word_boundary_set = set(kw.lower() for kw in (word_boundary_keywords or []))
    for kw in keywords:
        kw_lower = kw.lower()
        if kw_lower in word_boundary_set:
            # Use word boundary matching for short/ambiguous keywords
            pattern = r'\b' + re.escape(kw_lower) + r'\b'
            if re.search(pattern, text_lower):
                return kw
        else:
            if kw_lower in text_lower:
                return kw
    return None


def is_negated(text, keyword):
    """Check if a keyword is negated in the text (e.g., 'no CAD', 'denies CAD')."""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    # Find position of keyword
    idx = text_lower.find(kw_lower)
    if idx == -1:
        # Try word boundary
        pattern = r'\b' + re.escape(kw_lower) + r'\b'
        match = re.search(pattern, text_lower)
        if match:
            idx = match.start()
        else:
            return False
    # Check for negation words before the keyword (within 80 chars)
    prefix = text_lower[max(0, idx - 80):idx]
    negation_patterns = [
        r'no\s+', r'not\s+', r'without\s+', r'denies?\s+', r'denied\s+',
        r'negative\s+for\s+', r'absence\s+of\s+', r'never\s+had\s+',
        r'history\s+of\s+no\s+', r'r/o\s+', r'non-?\s*',
    ]
    for neg_pattern in negation_patterns:
        if re.search(neg_pattern, prefix):
            return True
    return False


async def main():
    parser = argparse.ArgumentParser(description="Revised Cardiac Risk Index Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # --- RCRI Criteria ---
    rcri_details = {
        "high_risk_surgery": {"name": "High-risk surgery (intraperitoneal, intrathoracic, or suprainguinal vascular)", "met": False, "evidence": ""},
        "ischemic_heart_disease": {"name": "Ischemic heart disease", "met": False, "evidence": ""},
        "heart_failure": {"name": "Heart failure", "met": False, "evidence": ""},
        "cerebrovascular_disease": {"name": "Cerebrovascular disease (TIA or stroke)", "met": False, "evidence": ""},
        "insulin_therapy": {"name": "Insulin therapy for diabetes", "met": False, "evidence": ""},
        "creatinine_ge_2": {"name": "Preoperative creatinine >= 2.0 mg/dL", "met": False, "evidence": ""},
    }

    # --- Criterion 1: High-risk surgery ---
    high_risk_keywords = [
        "intraperitoneal", "intra-abdominal", "intrathoracic", "suprainguinal",
        "vascular surgery", "aortic", "colectomy", "hemi-colectomy",
        "partial colectomy", "bowel resection", "esophagectomy", "gastrectomy",
        "hepatectomy", "pancreatectomy", "nephrectomy",
        "open abdominal", "open partial colectomy",
        "AAA repair", "aortofemoral bypass",
    ]

    # Query admission record for surgery type
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT admission_diagnosis, record_title, chief_complaints, present_illness, past_medical_history
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC LIMIT 3
            """
        },
    )
    admission_rows = parse_sql_result(result)

    surgery_text = ""
    pmh_text = ""
    for row in admission_rows:
        for key in ["admission_diagnosis", "record_title", "chief_complaints", "present_illness"]:
            if row.get(key):
                surgery_text += " " + str(row[key])
        if row.get("past_medical_history"):
            pmh_text += " " + str(row["past_medical_history"]).lower()

    # Also check diagnostic records
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        },
    )
    diag_rows = parse_sql_result(result)

    diag_text = ""
    for row in diag_rows:
        if row.get("diagnosis_name"):
            diag_text += " " + str(row["diagnosis_name"])

    combined_text = (surgery_text + " " + diag_text).lower()

    # Check for high-risk surgery
    high_risk_found = any(kw.lower() in combined_text for kw in high_risk_keywords)
    if high_risk_found:
        rcri_details["high_risk_surgery"]["met"] = True
        matched = [kw for kw in high_risk_keywords if kw.lower() in combined_text]
        rcri_details["high_risk_surgery"]["evidence"] = f"Surgery type keywords found: {', '.join(matched)}"
    else:
        rcri_details["high_risk_surgery"]["evidence"] = "No high-risk surgery type identified from records"

    # --- Criteria 2, 3, 4: Ischemic heart disease, heart failure, cerebrovascular disease ---
    # Keywords that need word boundary matching (short/ambiguous abbreviations)
    ihd_word_boundary = ["cad", "ihd", "acs"]
    ihd_keywords = [
        "ischemic heart disease", "coronary artery disease", "myocardial infarction",
        "heart attack", "angina", "coronary artery bypass", "cabg", "pci",
        "stent", "positive exercise test", "nitrate therapy", "pathological q waves",
        "cad", "ihd", "acute coronary syndrome", "acs",
    ]
    hf_word_boundary = ["chf", "hf"]
    hf_keywords = [
        "heart failure", "congestive heart failure", "chf", "pulmonary edema",
        "paroxysmal nocturnal dyspnea", "pnd", "s3 gallop", "bilateral rales",
        "ventricular dysfunction", "ejection fraction", "cardiomyopathy",
        "lv dysfunction", "rv dysfunction",
    ]
    cvd_word_boundary = ["tia", "cva"]
    cvd_keywords = [
        "cerebrovascular disease", "stroke", "tia", "transient ischemic attack",
        "cerebrovascular accident", "cva", "brain infarction", "hemiparesis",
        "carotid stenosis", "carotid endarterectomy",
    ]

    # Check diagnostic records (exclude family history — RCRI requires personal history)
    for row in diag_rows:
        dname = str(row.get("diagnosis_name", ""))
        dclass = str(row.get("diagnosis_class_name", "")).lower()
        dname_lower = dname.lower()
        # Skip family history diagnoses for IHD, HF, CVD criteria
        is_family_history = ("family history" in dclass or dname_lower.startswith("family history"))
        # Check IHD
        matched_kw = keyword_matches(dname_lower, ihd_keywords, ihd_word_boundary)
        if matched_kw and not is_negated(dname_lower, matched_kw) and not is_family_history:
            rcri_details["ischemic_heart_disease"]["met"] = True
            rcri_details["ischemic_heart_disease"]["evidence"] = f"Diagnosis: {row['diagnosis_name']}"
        # Check HF
        matched_kw = keyword_matches(dname_lower, hf_keywords, hf_word_boundary)
        if matched_kw and not is_negated(dname_lower, matched_kw) and not is_family_history:
            rcri_details["heart_failure"]["met"] = True
            rcri_details["heart_failure"]["evidence"] = f"Diagnosis: {row['diagnosis_name']}"
        # Check CVD
        matched_kw = keyword_matches(dname_lower, cvd_keywords, cvd_word_boundary)
        if matched_kw and not is_negated(dname_lower, matched_kw) and not is_family_history:
            rcri_details["cerebrovascular_disease"]["met"] = True
            rcri_details["cerebrovascular_disease"]["evidence"] = f"Diagnosis: {row['diagnosis_name']}"

    # Check in PMH with negation awareness
    if not rcri_details["ischemic_heart_disease"]["met"]:
        matched_kw = keyword_matches(pmh_text, ihd_keywords, ihd_word_boundary)
        if matched_kw:
            if is_negated(pmh_text, matched_kw):
                rcri_details["ischemic_heart_disease"]["evidence"] = "Explicitly denied in past medical history"
            else:
                rcri_details["ischemic_heart_disease"]["met"] = True
                rcri_details["ischemic_heart_disease"]["evidence"] = f"Found in PMH: {matched_kw}"
        else:
            rcri_details["ischemic_heart_disease"]["evidence"] = "No evidence of ischemic heart disease found in records"

    if not rcri_details["heart_failure"]["met"]:
        matched_kw = keyword_matches(pmh_text, hf_keywords, hf_word_boundary)
        if matched_kw:
            if is_negated(pmh_text, matched_kw):
                rcri_details["heart_failure"]["evidence"] = "Explicitly denied in past medical history"
            else:
                rcri_details["heart_failure"]["met"] = True
                rcri_details["heart_failure"]["evidence"] = f"Found in PMH: {matched_kw}"
        else:
            rcri_details["heart_failure"]["evidence"] = "No evidence of heart failure found in records"

    if not rcri_details["cerebrovascular_disease"]["met"]:
        matched_kw = keyword_matches(pmh_text, cvd_keywords, cvd_word_boundary)
        if matched_kw:
            if is_negated(pmh_text, matched_kw):
                rcri_details["cerebrovascular_disease"]["evidence"] = "Explicitly denied in past medical history"
            else:
                rcri_details["cerebrovascular_disease"]["met"] = True
                rcri_details["cerebrovascular_disease"]["evidence"] = f"Found in PMH: {matched_kw}"
        else:
            rcri_details["cerebrovascular_disease"]["evidence"] = "No evidence of cerebrovascular disease found in records"

    # --- Criterion 5: Insulin therapy for diabetes ---
    has_insulin = False

    # Check diagnostic records for insulin use
    for row in diag_rows:
        dname = str(row.get("diagnosis_name", "")).lower()
        if "insulin" in dname:
            if not is_negated(dname, "insulin"):
                has_insulin = True
                rcri_details["insulin_therapy"]["evidence"] = f"Diagnosis: {row['diagnosis_name']}"
            else:
                rcri_details["insulin_therapy"]["evidence"] = f"Diagnosis explicitly negates insulin: {row['diagnosis_name']}"

    # Also check order_inpatient for insulin orders
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, drug_flag
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (order_name ILIKE '%insulin%' OR order_name ILIKE '%glargine%'
                 OR order_name ILIKE '%lispro%' OR order_name ILIKE '%aspart%'
                 OR order_name ILIKE '%neutral protamine%')
            LIMIT 5
            """
        },
    )
    insulin_order_rows = parse_sql_result(result)

    for row in insulin_order_rows:
        if row.get("order_name"):
            has_insulin = True
            rcri_details["insulin_therapy"]["evidence"] = f"Insulin order found: {row['order_name']}"

    # Check PMH for insulin mention
    if not has_insulin:
        if "insulin" in pmh_text and not is_negated(pmh_text, "insulin"):
            has_insulin = True
            rcri_details["insulin_therapy"]["evidence"] = "Insulin use documented in past medical history"

    if has_insulin:
        rcri_details["insulin_therapy"]["met"] = True
    else:
        if not rcri_details["insulin_therapy"]["evidence"]:
            rcri_details["insulin_therapy"]["evidence"] = "No insulin therapy found in records"

    # --- Criterion 6: Preoperative creatinine >= 2.0 mg/dL ---
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%serum creatinine%'
                 OR test_item_name ILIKE '%blood creatinine%' OR test_item_name ILIKE '%Scr%')
            ORDER BY report_time DESC LIMIT 5
            """
        },
    )
    creatinine_rows = parse_sql_result(result)

    if creatinine_rows:
        for row in creatinine_rows:
            try:
                creatinine_val = float(row["test_result"])
                unit = str(row.get("unit", "")).lower()
                if "umol" in unit or "\u00b5mol" in unit:
                    creatinine_val = creatinine_val / 88.4

                if creatinine_val >= 2.0:
                    rcri_details["creatinine_ge_2"]["met"] = True
                    rcri_details["creatinine_ge_2"]["evidence"] = f"Creatinine = {creatinine_val:.1f} mg/dL (>= 2.0)"
                else:
                    rcri_details["creatinine_ge_2"]["evidence"] = f"Creatinine = {creatinine_val:.1f} mg/dL (< 2.0)"
                break
            except (ValueError, TypeError):
                rcri_details["creatinine_ge_2"]["evidence"] = f"Could not parse creatinine value: {row.get('test_result')}"
    else:
        rcri_details["creatinine_ge_2"]["evidence"] = "No creatinine result found in records"

    # --- Calculate Total Score ---
    total_score = sum(1 for k, v in rcri_details.items() if v["met"])

    # --- Determine Risk Class and Complication Rate ---
    if total_score == 0:
        risk_class = "Very Low"
        complication_rate = 0.4
    elif total_score == 1:
        risk_class = "Low"
        complication_rate = 0.9
    elif total_score == 2:
        risk_class = "Moderate"
        complication_rate = 6.6
    else:
        risk_class = "High"
        complication_rate = 11.0

    # --- Output Results ---
    output = {
        "patient_id": patient_id,
        "calculator": "Revised Cardiac Risk Index (RCRI)",
        "criteria": rcri_details,
        "rcri_score": total_score,
        "risk_class": risk_class,
        "complication_rate_pct": complication_rate,
        "interpretation": (
            f"RCRI Score: {total_score} ({risk_class} risk). "
            f"Estimated rate of major perioperative cardiac complications: {complication_rate}%. "
        ),
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
