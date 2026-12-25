#!/usr/bin/env python3
"""
PROMISE Score for Malignant Pleural Effusion Calculator

Predicts 3-month mortality in patients with malignant pleural effusion
using clinical variables: hemoglobin, WBC, CRP, ECOG, cancer type,
prior chemotherapy, and prior radiotherapy.

Reference: Psallidas I, et al. Lancet Oncol. 2018;19(9):1254-1263.
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all relevant patient data from the EHR database."""

    # Query laboratory results for hemoglobin, WBC, CRP
    lab_query = f"""
    SELECT test_item_name, test_result, unit, sample_name, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
      AND test_item_name IN (
          'Hemoglobin', 'WBC Count', 'C-reactive protein',
          'C-reactive Protein', 'CRP', 'Hb',
          'White Blood Cell Count', 'WBC'
      )
    ORDER BY report_time DESC
    """

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Query diagnostic records for cancer type
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY diagnosis_time DESC
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    # Query admission records for ECOG status and treatment history
    admit_query = f"""
    SELECT present_illness, past_medical_history, document_content,
           medical_history, personal_history, accessory_examination,
           intact_physical_examination, chief_complaints, initial_diagnosis,
           admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY admission_time DESC
    """

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )

    # Query examination reports for medical history mentioning chemo/radiation
    exam_query = f"""
    SELECT medical_history, exam_conclusion, intact_exam_report,
           exam_findings, clinic_diag_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    return {
        "labs": lab_result,
        "diagnoses": diag_result,
        "admissions": admit_result,
        "exams": exam_result
    }


def parse_lab_values(lab_data: list) -> dict:
    """Extract hemoglobin, WBC, and CRP values from lab results."""
    lab_values = {}

    for record in lab_data:
        item_name = record.get("test_item_name", "").lower()
        test_result = record.get("test_result", "")

        # Hemoglobin
        if "hemoglobin" in item_name or item_name == "hb":
            try:
                lab_values["hemoglobin"] = float(test_result)
            except (ValueError, TypeError):
                pass

        # WBC Count
        if "wbc" in item_name or "white blood cell" in item_name:
            try:
                lab_values["wbc"] = float(test_result)
            except (ValueError, TypeError):
                pass

        # CRP
        if "c-reactive protein" in item_name or item_name == "crp":
            try:
                lab_values["crp"] = float(test_result)
            except (ValueError, TypeError):
                pass

    return lab_values


def parse_cancer_type(diag_data: list) -> str:
    """Determine cancer type from diagnostic records."""
    for record in diag_data:
        diag_name = (record.get("diagnosis_name", "") or "").lower()

        # Check for mesothelioma first (specific)
        if "mesothelioma" in diag_name:
            return "Mesothelioma"

        # Check for lung cancer
        if ("lung" in diag_name or "pulmonary" in diag_name) and (
            "cancer" in diag_name or "carcinoma" in diag_name or "malignan" in diag_name
            or "nodule" in diag_name or "neoplasm" in diag_name or "tumor" in diag_name
        ):
            return "Lung"

    # Default to "Other" if no specific type found
    return "Other"


def parse_ecog_and_treatment(admit_data: list, exam_data: list) -> dict:
    """Parse ECOG performance status and treatment history from clinical notes."""
    ecog = None
    prev_chemo = False
    prev_rad = False

    # Combine all text fields to search
    all_text = ""
    for record in admit_data:
        for field in ["present_illness", "past_medical_history", "document_content",
                      "medical_history", "personal_history", "accessory_examination",
                      "intact_physical_examination", "chief_complaints", "initial_diagnosis",
                      "admission_diagnosis"]:
            val = record.get(field, "") or ""
            all_text += " " + val.lower()

    for record in exam_data:
        for field in ["medical_history", "exam_conclusion", "intact_exam_report",
                      "exam_findings", "clinic_diag_name"]:
            val = record.get(field, "") or ""
            all_text += " " + val.lower()

    # Parse ECOG status
    ecog_match = re.search(r'ecog\s*(\d)', all_text)
    if ecog_match:
        ecog = int(ecog_match.group(1))

    # Parse chemotherapy history
    # Check negation patterns FIRST (e.g., 'no prior chemotherapy')
    if re.search(r'no\s+(prior\s+|previous\s+)?chemo', all_text):
        prev_chemo = False
    elif re.search(r'(prior|previous|received)\s+chemo|chemo\s+(prior|previous)|history\s+of\s+chemo', all_text):
        prev_chemo = True

    # Parse radiotherapy history
    # Check negation patterns FIRST
    # Handle 'no prior chemotherapy or radiotherapy' pattern
    if re.search(r'no\s+(prior\s+|previous\s+)?radio', all_text):
        prev_rad = False
    elif re.search(r'no\s+(prior|previous)\s+chemo.*or\s+radio', all_text):
        prev_rad = False
    elif re.search(r'(prior|previous|received)\s+radio|radio\s+(prior|previous)|history\s+of\s+radio', all_text):
        prev_rad = True

    return {
        "ecog": ecog if ecog is not None else 0,
        "previous_chemotherapy": "Yes" if prev_chemo else "No",
        "previous_radiotherapy": "Yes" if prev_rad else "No"
    }


def calculate_promise_score(hemoglobin: float, wbc: float, crp: float,
                             ecog: int, cancer_type: str,
                             previous_chemo: str, previous_radio: str) -> dict:
    """Calculate the Clinical PROMISE Score."""
    score = 0
    details = {}

    # 1. Hemoglobin (g/dL)
    if hemoglobin < 10:
        hgb_pts = 6
    elif 10 <= hemoglobin < 12:
        hgb_pts = 4
    elif 12 <= hemoglobin < 14:
        hgb_pts = 2
    elif 14 <= hemoglobin < 16:
        hgb_pts = 1
    else:
        hgb_pts = 0
    score += hgb_pts
    details["Hemoglobin"] = {"value": f"{hemoglobin} g/dL", "points": hgb_pts}

    # 2. WBC Count (10^9/L)
    if wbc >= 15.8:
        wbc_pts = 6
    elif 10 <= wbc < 15.8:
        wbc_pts = 4
    elif 6.3 <= wbc < 10:
        wbc_pts = 2
    elif 4 <= wbc < 6.3:
        wbc_pts = 1
    else:
        wbc_pts = 0
    score += wbc_pts
    details["WBC Count"] = {"value": f"{wbc} x10^9/L", "points": wbc_pts}

    # 3. CRP (mg/L)
    if crp >= 100:
        crp_pts = 6
    elif 32 <= crp < 100:
        crp_pts = 4
    elif 10 <= crp < 32:
        crp_pts = 2
    elif 3 <= crp < 10:
        crp_pts = 1
    else:
        crp_pts = 0
    score += crp_pts
    details["CRP"] = {"value": f"{crp} mg/L", "points": crp_pts}

    # 4. ECOG Performance Status
    if ecog in [2, 3, 4]:
        ecog_pts = 4
    else:
        ecog_pts = 0
    score += ecog_pts
    details["ECOG"] = {"value": str(ecog), "points": ecog_pts}

    # 5. Cancer Type
    if cancer_type == "Mesothelioma":
        cancer_pts = 4
    else:
        cancer_pts = 0
    score += cancer_pts
    details["Cancer Type"] = {"value": cancer_type, "points": cancer_pts}

    # 6. Previous Chemotherapy
    if previous_chemo == "Yes":
        chemo_pts = 2
    else:
        chemo_pts = 0
    score += chemo_pts
    details["Previous Chemotherapy"] = {"value": previous_chemo, "points": chemo_pts}

    # 7. Previous Radiotherapy
    if previous_radio == "Yes":
        rad_pts = 2
    else:
        rad_pts = 0
    score += rad_pts
    details["Previous Radiotherapy"] = {"value": previous_radio, "points": rad_pts}

    # Risk stratification
    if score <= 20:
        mortality_risk = "<25%"
        risk_category = "Low (Category A)"
    elif 21 <= score <= 27:
        mortality_risk = "25-50%"
        risk_category = "Intermediate (Category B-C)"
    else:
        mortality_risk = ">50%"
        risk_category = "High (Category D)"

    return {
        "clinical_promise_score": score,
        "mortality_risk_3_month": mortality_risk,
        "risk_category": risk_category,
        "score_details": details
    }


def extract_records(mcp_result):
    """Extract records from MCP execution result."""
    if mcp_result is None:
        return []

    # If it's a string, try to parse as JSON
    if isinstance(mcp_result, str):
        try:
            mcp_result = json.loads(mcp_result)
        except (json.JSONDecodeError, TypeError):
            return []

    # Handle dict with 'result' key
    if isinstance(mcp_result, dict):
        if "result" in mcp_result:
            inner = mcp_result["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            mcp_result = inner

    # Handle list of SQL result objects: [{"sql_id": 0, "result": [...]}]
    if isinstance(mcp_result, list):
        if len(mcp_result) > 0 and isinstance(mcp_result[0], dict):
            # Check if it's SQL result format
            if "result" in mcp_result[0]:
                all_records = []
                for sql_row in mcp_result:
                    if isinstance(sql_row.get("result"), list):
                        all_records.extend(sql_row["result"])
                    elif isinstance(sql_row.get("result"), str):
                        try:
                            all_records.extend(json.loads(sql_row["result"]))
                        except (json.JSONDecodeError, TypeError):
                            pass
                return all_records
            else:
                # Already a list of records
                return mcp_result
        return mcp_result

    return []


async def main(patient_id: str):
    """Main function to calculate PROMISE Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(patient_id, manager)

        # Parse raw results using robust extraction
        lab_records = extract_records(data.get("labs"))
        diag_records = extract_records(data.get("diagnoses"))
        admit_records = extract_records(data.get("admissions"))
        exam_records = extract_records(data.get("exams"))

        # Extract lab values
        lab_values = parse_lab_values(lab_records)

        # Extract cancer type
        cancer_type = parse_cancer_type(diag_records)

        # Extract ECOG and treatment history
        treatment_info = parse_ecog_and_treatment(admit_records, exam_records)

        # Calculate PROMISE Score
        result = calculate_promise_score(
            hemoglobin=lab_values.get("hemoglobin", 0),
            wbc=lab_values.get("wbc", 0),
            crp=lab_values.get("crp", 0),
            ecog=treatment_info["ecog"],
            cancer_type=cancer_type,
            previous_chemo=treatment_info["previous_chemotherapy"],
            previous_radio=treatment_info["previous_radiotherapy"]
        )

        # Print results
        print(f"Patient ID: {patient_id}")
        print(f"\n=== PROMISE Score Calculation ===")
        for component, detail in result["score_details"].items():
            print(f"  {component}: {detail['value']} -> {detail['points']} points")
        print(f"\nClinical PROMISE Score: {result['clinical_promise_score']}")
        print(f"3-Month Mortality Risk: {result['mortality_risk_3_month']}")
        print(f"Risk Category: {result['risk_category']}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate PROMISE Score for Malignant Pleural Effusion"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
