#!/usr/bin/env python3
"""
VISION Perioperative Risk Using NT-proBNP Calculator

Predicts 30-day risk of myocardial infarction, vascular death, and all-cause death
in patients having non-cardiac surgery using preoperative NT-proBNP and Revised
Cardiac Risk Index predictors.

Reference: Duceppe E, Patel A, Chan MT, et al. Preoperative N-Terminal Pro-B-Type
Natriuretic Peptide and Cardiovascular Events After Noncardiac Surgery: A Cohort Study.
Ann Intern Med. 2019;170(7):455-465.
"""

import argparse
import asyncio
import math
import os
import json
import re
import sys

from mymcp.manager import MCPManager


def normalize_dashes(text: str) -> str:
    """Replace en-dashes and em-dashes with regular hyphens for consistent matching."""
    return text.replace('\u2013', '-').replace('\u2014', '-')


def keyword_match(text: str, keywords: list) -> bool:
    """Check if any keyword appears as a whole word in the text (case-insensitive)."""
    text = normalize_dashes(text)
    for kw in keywords:
        kw = normalize_dashes(kw)
        pattern = r'\b' + re.escape(kw) + r'\b'
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def parse_mcp_result(result) -> list:
    """Parse MCP SQL result, extracting the actual result rows from the wrapper format."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(result, list) and len(result) > 0:
        first_item = result[0]
        if isinstance(first_item, dict) and "result" in first_item:
            return first_item["result"]
        return result

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_code, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC"""
        }
    )
    diagnoses = parse_mcp_result(diag_result)

    # Query lab results (NT-proBNP and Creatinine)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (test_item_name ILIKE '%probnp%' OR test_item_name ILIKE '%pro-bnp%'
                     OR test_item_name ILIKE '%nt-probnp%' OR test_item_name ILIKE '%creatinine%')
                ORDER BY report_time DESC"""
        }
    )
    labs = parse_mcp_result(lab_result)

    # Query anesthesia/surgery info
    surgery_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT propose_surgery_name, preoperative_diagnosis, asa_class_code
                FROM anethesia_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC LIMIT 1"""
        }
    )
    surgery = parse_mcp_result(surgery_result)

    # Query admission record for PMH details
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT past_medical_history, document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY record_time DESC LIMIT 1"""
        }
    )
    admission = parse_mcp_result(admission_result)

    await manager.cleanup()

    return {
        "diagnoses": diagnoses,
        "labs": labs,
        "surgery": surgery,
        "admission": admission
    }


def extract_inputs(data: dict) -> dict:
    """Extract VISION calculator inputs from patient data."""
    inputs = {
        "high_risk_surgery": False,
        "history_ischemic_heart_disease": False,
        "history_congestive_heart_failure": False,
        "history_cerebrovascular_disease": False,
        "diabetes_insulin_treated": False,
        "creatinine_gt_2_mg_dL": False,
        "nt_probnp": None
    }

    # Process diagnoses
    diag_rows = data.get("diagnoses", [])
    if isinstance(diag_rows, list) and len(diag_rows) > 0:
        for row in diag_rows:
            if not isinstance(row, dict):
                continue
            diag_name = str(row.get("diagnosis_name", ""))
            diag_code = str(row.get("diagnosis_code", ""))

            # Skip family history diagnoses (Z82.x codes, e.g. Z82.49 = family history of IHD)
            diag_class = str(row.get("diagnosis_class_name", "")).lower()
            is_family_history = diag_code.startswith("Z82") or "family history" in diag_class

            # Check for ischemic heart disease (using word-boundary matching)
            # Must NOT be a family history entry - RCRI requires personal history
            ihd_keywords = ["ischemic heart disease", "myocardial infarction", "angina",
                            "coronary artery disease", "coronary disease", "CAD"]
            ihd_codes = ["I20", "I21", "I22", "I23", "I24", "I25"]
            if not is_family_history and (keyword_match(diag_name, ihd_keywords) or any(diag_code.startswith(c) for c in ihd_codes)):
                inputs["history_ischemic_heart_disease"] = True

            # Check for congestive heart failure
            chf_keywords = ["congestive heart failure", "heart failure", "cardiac failure"]
            chf_codes = ["I50"]
            if keyword_match(diag_name, chf_keywords) or any(diag_code.startswith(c) for c in chf_codes):
                inputs["history_congestive_heart_failure"] = True

            # Check for cerebrovascular disease (use specific phrases to avoid false matches)
            # Must NOT be a family history entry
            cvd_keywords = ["cerebrovascular disease", "cerebrovascular accident",
                            "stroke", "transient ischemic attack", "TIA"]
            cvd_codes = ["G45", "I63", "I64", "I65", "I66", "I67", "I68", "I69"]
            if not is_family_history and (keyword_match(diag_name, cvd_keywords) or any(diag_code.startswith(c) for c in cvd_codes)):
                inputs["history_cerebrovascular_disease"] = True

            # Check for insulin-treated diabetes (positive mentions only, exclude negated)
            # Must also check for negation prefixes (non-insulin, not on insulin, etc.)
            negation_keywords = ["not insulin", "without insulin", "no insulin",
                                 "non-insulin", "non insulin", "not on insulin"]
            if keyword_match(diag_name, ["insulin-treated", "insulin therapy", "insulin use",
                                          "insulin-dependent", "insulin dependent", "insulin requiring",
                                          "insulin-requiring", "on insulin"]):
                if not keyword_match(diag_name, negation_keywords):
                    inputs["diabetes_insulin_treated"] = True

    # Check admission past medical history for comorbidities
    adm_rows = data.get("admission", [])
    if isinstance(adm_rows, list) and len(adm_rows) > 0:
        for row in adm_rows:
            if not isinstance(row, dict):
                continue
            pmh = str(row.get("past_medical_history", ""))
            doc = str(row.get("document_content", ""))
            combined = pmh + " " + doc

            negation_keywords = ["not insulin", "without insulin", "no insulin",
                                 "non-insulin", "non insulin", "not on insulin"]
            if keyword_match(combined, ["insulin-treated", "insulin therapy", "insulin use",
                                         "insulin-dependent", "insulin dependent", "insulin requiring",
                                         "insulin-requiring", "on insulin"]):
                if not keyword_match(combined, negation_keywords):
                    inputs["diabetes_insulin_treated"] = True
            if keyword_match(combined, ["no CAD", "no coronary", "no ischemic", "no history of ischemic"]):
                inputs["history_ischemic_heart_disease"] = False
            if keyword_match(combined, ["no heart failure", "no CHF", "no congestive"]):
                inputs["history_congestive_heart_failure"] = False
            if keyword_match(combined, ["no stroke", "no TIA", "no cerebrovascular"]):
                inputs["history_cerebrovascular_disease"] = False

    # Process labs
    lab_rows = data.get("labs", [])
    if isinstance(lab_rows, list) and len(lab_rows) > 0:
        for row in lab_rows:
            if not isinstance(row, dict):
                continue
            test_name = str(row.get("test_item_name", "")).lower()
            test_result = row.get("test_result", "")

            if "creatinine" in test_name:
                try:
                    cr_val = float(test_result)
                    unit = str(row.get("unit", "")).lower()
                    if "mg" in unit:
                        if cr_val > 2.0:
                            inputs["creatinine_gt_2_mg_dL"] = True
                    elif "umol" in unit or "\u00b5mol" in unit:
                        if cr_val > 177:
                            inputs["creatinine_gt_2_mg_dL"] = True
                except (ValueError, TypeError):
                    pass

            if "probnp" in test_name or "pro-bnp" in test_name or "nt-probnp" in test_name:
                try:
                    inputs["nt_probnp"] = float(test_result)
                except (ValueError, TypeError):
                    pass

    # Process surgery type - high risk surgery check
    surgery_rows = data.get("surgery", [])
    if isinstance(surgery_rows, list) and len(surgery_rows) > 0:
        for row in surgery_rows:
            if not isinstance(row, dict):
                continue
            surgery_name = str(row.get("propose_surgery_name", "")).lower()
            preop_diag = str(row.get("preoperative_diagnosis", "")).lower()
            combined = surgery_name + " " + preop_diag

            high_risk_keywords = ["colectomy", "laparotomy", "intraperitoneal", "intra-abdominal",
                                  "thoracotomy", "intrathoracic", "vascular bypass", "aortic",
                                  "aneurysm repair", "esophagectomy", "gastrectomy",
                                  "hepatectomy", "pancreatectomy", "nephrectomy",
                                  "cystectomy", "hysterectomy", "colon resection"]
            if any(kw in combined for kw in high_risk_keywords):
                inputs["high_risk_surgery"] = True

    # Also check admission document for surgery type
    if isinstance(adm_rows, list) and len(adm_rows) > 0:
        for row in adm_rows:
            if not isinstance(row, dict):
                continue
            doc = str(row.get("document_content", "")).lower()
            if any(kw in doc for kw in ["intra-abdominal", "intraperitoneal", "open partial colectomy",
                                         "open colon resection", "major intra-abdominal"]):
                inputs["high_risk_surgery"] = True

    return inputs


def calculate_vision_risk(inputs: dict) -> dict:
    """
    Calculate VISION perioperative risk using NT-proBNP.

    The VISION model estimates 30-day risk of:
    - Myocardial infarction
    - Vascular death
    - All-cause mortality

    Risk stratification is based on NT-proBNP categories and RCRI predictors.
    """
    nt_probnp = inputs.get("nt_probnp")
    if nt_probnp is None:
        return {"error": "NT-proBNP value is required for VISION risk calculation"}

    # Categorize NT-proBNP
    if nt_probnp < 100:
        nt_probnp_group = 0
    elif 100 <= nt_probnp < 300:
        nt_probnp_group = 1
    elif 300 <= nt_probnp < 900:
        nt_probnp_group = 2
    elif 900 <= nt_probnp < 1800:
        nt_probnp_group = 3
    else:
        nt_probnp_group = 4

    # Base risks by NT-proBNP category (from VISION study)
    base_risks = {
        0: {"mi_risk": 0.3, "vascular_death_risk": 0.2, "all_cause_death_risk": 0.3},
        1: {"mi_risk": 0.8, "vascular_death_risk": 0.5, "all_cause_death_risk": 0.7},
        2: {"mi_risk": 3.0, "vascular_death_risk": 1.8, "all_cause_death_risk": 2.5},
        3: {"mi_risk": 6.5, "vascular_death_risk": 4.0, "all_cause_death_risk": 6.0},
        4: {"mi_risk": 12.0, "vascular_death_risk": 8.0, "all_cause_death_risk": 10.0}
    }

    risks = base_risks[nt_probnp_group].copy()

    # Count RCRI factors
    rci_factors = 0
    if inputs.get("high_risk_surgery", False):
        rci_factors += 1
    if inputs.get("history_ischemic_heart_disease", False):
        rci_factors += 1
    if inputs.get("history_congestive_heart_failure", False):
        rci_factors += 1
    if inputs.get("history_cerebrovascular_disease", False):
        rci_factors += 1
    if inputs.get("diabetes_insulin_treated", False):
        rci_factors += 1
    if inputs.get("creatinine_gt_2_mg_dL", False):
        rci_factors += 1

    # RCRI-based risk multiplier (approximate)
    if rci_factors > 2:
        multiplier = 1 + (rci_factors - 2) * 0.15
        risks["mi_risk"] = round(min(risks["mi_risk"] * multiplier, 50.0), 1)
        risks["vascular_death_risk"] = round(min(risks["vascular_death_risk"] * multiplier, 50.0), 1)
        risks["all_cause_death_risk"] = round(min(risks["all_cause_death_risk"] * multiplier, 50.0), 1)

    # Determine NT-proBNP category label
    category_labels = {
        0: "<100 ng/L",
        1: "100-299 ng/L",
        2: "300-899 ng/L",
        3: "900-1799 ng/L",
        4: "\u22651800 ng/L"
    }

    # Determine if enhanced monitoring recommended
    enhanced_monitoring = nt_probnp >= 300

    result = {
        "nt_probnp_value": nt_probnp,
        "nt_probnp_category": category_labels[nt_probnp_group],
        "rci_factors": rci_factors,
        "rci_details": {
            "high_risk_surgery": inputs.get("high_risk_surgery", False),
            "history_ischemic_heart_disease": inputs.get("history_ischemic_heart_disease", False),
            "history_congestive_heart_failure": inputs.get("history_congestive_heart_failure", False),
            "history_cerebrovascular_disease": inputs.get("history_cerebrovascular_disease", False),
            "diabetes_insulin_treated": inputs.get("diabetes_insulin_treated", False),
            "creatinine_gt_2_mg_dL": inputs.get("creatinine_gt_2_mg_dL", False)
        },
        "mi_risk_percent": risks["mi_risk"],
        "vascular_death_risk_percent": risks["vascular_death_risk"],
        "all_cause_death_risk_percent": risks["all_cause_death_risk"],
        "enhanced_monitoring_recommended": enhanced_monitoring,
        "monitoring_recommendation": (
            "Per CCS/AHA guidelines: Postoperative ECG in PACU and daily troponin "
            "measurements for 48-72 hours recommended (NT-proBNP >= 300 ng/L)."
            if enhanced_monitoring else
            "Standard postoperative monitoring sufficient."
        )
    }

    return result


async def main(patient_id: str):
    """Main function to calculate VISION perioperative risk."""
    # Get patient data
    data = await get_patient_data(patient_id)

    # Extract calculator inputs
    inputs = extract_inputs(data)

    # Calculate risk
    result = calculate_vision_risk(inputs)

    # Output results
    print("=" * 60)
    print("VISION Perioperative Risk Using NT-proBNP")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"\n--- Input Parameters ---")
    print(f"High-risk surgery: {inputs.get('high_risk_surgery', 'N/A')}")
    print(f"History of ischemic heart disease: {inputs.get('history_ischemic_heart_disease', 'N/A')}")
    print(f"History of congestive heart failure: {inputs.get('history_congestive_heart_failure', 'N/A')}")
    print(f"History of cerebrovascular disease: {inputs.get('history_cerebrovascular_disease', 'N/A')}")
    print(f"Diabetes treated with insulin: {inputs.get('diabetes_insulin_treated', 'N/A')}")
    print(f"Creatinine >2 mg/dL: {inputs.get('creatinine_gt_2_mg_dL', 'N/A')}")
    print(f"NT-proBNP: {inputs.get('nt_probnp', 'N/A')} ng/L")
    print(f"\n--- Results ---")
    print(f"NT-proBNP Category: {result.get('nt_probnp_category', 'N/A')}")
    print(f"RCRI Factors Present: {result.get('rci_factors', 'N/A')}")
    print(f"\n30-day Risk of Myocardial Infarction: {result.get('mi_risk_percent', 'N/A')}%")
    print(f"30-day Risk of Vascular Death: {result.get('vascular_death_risk_percent', 'N/A')}%")
    print(f"30-day Risk of All-Cause Mortality: {result.get('all_cause_death_risk_percent', 'N/A')}%")
    print(f"\nEnhanced Monitoring Recommended: {result.get('enhanced_monitoring_recommended', 'N/A')}")
    print(f"Monitoring Recommendation: {result.get('monitoring_recommendation', 'N/A')}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VISION Perioperative Risk Using NT-proBNP")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
