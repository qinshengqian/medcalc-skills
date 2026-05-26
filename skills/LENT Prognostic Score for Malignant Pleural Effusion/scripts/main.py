#!/usr/bin/env python3
"""
LENT Prognostic Score for Malignant Pleural Effusion

Predicts survival in patients with malignant pleural effusion using:
- Pleural fluid LDH (L)
- ECOG performance status (E)
- Neutrophil-to-Lymphocyte ratio (N)
- Tumor type (T)

Reference: Clive AO, et al. Thorax. 2014;69(12):1098-1104
"""

import os
import re
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


def parse_mcp_result(raw_output) -> list:
    """Parse the raw string output from MCP manager.execute() into a list of row dicts."""
    if isinstance(raw_output, list):
        # Already parsed
        return raw_output
    if isinstance(raw_output, str):
        try:
            parsed = json.loads(raw_output)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = raw_output

    # The SQL result format is: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return parsed
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch required clinical data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for pleural fluid LDH and NLR
    lab_query = f"""
    SELECT test_item_name, test_result, sample_name, comment
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid IS DISTINCT FROM FALSE
    """
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Query diagnostic records for tumor type
    diag_query = f"""
    SELECT diagnosis_name, main_flag, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid IS DISTINCT FROM FALSE
    """
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    # Query examination reports for ECOG status and clinical context
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid IS DISTINCT FROM FALSE
    """
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query admission record for ECOG status (often documented in H&P)
    admit_query = f"""
    SELECT document_content, past_medical_history, physical_examination, accessory_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid IS DISTINCT FROM FALSE
    """
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )

    await manager.cleanup()

    return {
        "labs": parse_mcp_result(lab_result),
        "diagnoses": parse_mcp_result(diag_result),
        "exams": parse_mcp_result(exam_result),
        "admission": parse_mcp_result(admit_result)
    }


def parse_lab_data(lab_rows: list) -> dict:
    """Parse laboratory results to extract pleural fluid LDH and NLR."""
    pf_ldh = None
    nlr = None

    for row in lab_rows:
        if isinstance(row, dict):
            item_name = row.get("test_item_name", "")
            test_result = row.get("test_result", "")
            sample_name = row.get("sample_name", "")
        elif isinstance(row, (list, tuple)) and len(row) >= 3:
            item_name = row[0]
            test_result = row[1]
            sample_name = row[2]
        else:
            continue

        item_lower = item_name.lower()
        sample_lower = sample_name.lower()

        # Extract pleural fluid LDH
        if "ldh" in item_lower and "pleural" in sample_lower:
            try:
                pf_ldh = float(test_result)
            except (ValueError, TypeError):
                pass

        # Also check item name containing both LDH and pleural
        if "ldh" in item_lower and "pleural" in item_lower:
            try:
                pf_ldh = float(test_result)
            except (ValueError, TypeError):
                pass

        # Extract NLR
        if any(term in item_lower for term in [
            "neutrophil-to-lymphocyte",
            "neutrophil to lymphocyte",
            "neutrophil-to-lymphocyte ratio"
        ]) or item_lower == "nlr":
            try:
                nlr = float(test_result)
            except (ValueError, TypeError):
                pass

    return {"pf_ldh": pf_ldh, "nlr": nlr}


def parse_ecog(exam_rows: list, admit_rows: list = None) -> int:
    """Parse ECOG performance status from clinical notes/reports."""
    # First search admission records (most authoritative source for ECOG)
    if admit_rows:
        for row in admit_rows:
            text = ""
            if isinstance(row, dict):
                text = " ".join([
                    str(row.get("document_content", "")),
                    str(row.get("past_medical_history", "")),
                    str(row.get("physical_examination", "")),
                    str(row.get("accessory_examination", ""))
                ])
            elif isinstance(row, (list, tuple)):
                text = " ".join([str(x) for x in row])
            else:
                continue

            # Look for explicit ECOG pattern
            ecog_match = re.search(r'ECOG[^0-9]*(\d)', text, re.IGNORECASE)
            if ecog_match:
                return int(ecog_match.group(1))

    # Then search examination reports
    for row in exam_rows:
        text = ""
        if isinstance(row, dict):
            text = " ".join([
                str(row.get("medical_history", "")),
                str(row.get("exam_findings", "")),
                str(row.get("exam_conclusion", "")),
                str(row.get("intact_exam_report", "")),
                str(row.get("clinic_diag_name", ""))
            ])
        elif isinstance(row, (list, tuple)):
            text = " ".join([str(x) for x in row])
        else:
            continue

        # Look for explicit ECOG pattern
        ecog_match = re.search(r'ECOG[^0-9]*(\d)', text, re.IGNORECASE)
        if ecog_match:
            return int(ecog_match.group(1))

        # Infer from clinical descriptors
        text_lower = text.lower()
        if "bedbound" in text_lower or "bed >50%" in text_lower:
            return 3
        elif "in bed" in text_lower and "50%" in text_lower:
            return 3
        elif "in bed" in text_lower:
            return 2
        elif "ambulatory" in text_lower and ("symptomatic" in text_lower or "dyspnea" in text_lower):
            return 1
        elif "ambulatory" in text_lower:
            return 0

    # Default: return 1 if symptomatic with dyspnea (common in MPE)
    return 1


def parse_tumor_type(diag_rows: list) -> str:
    """Parse tumor type from diagnostic records for LENT scoring."""
    for row in diag_rows:
        diag_name = ""
        if isinstance(row, dict):
            diag_name = str(row.get("diagnosis_name", "")).lower()
        elif isinstance(row, (list, tuple)) and len(row) >= 1:
            diag_name = str(row[0]).lower()
        else:
            continue

        # Check for mesothelioma
        if "mesothelioma" in diag_name:
            return "Mesothelioma"
        # Check for hematologic malignancy
        if any(term in diag_name for term in ["lymphoma", "leukemia", "myeloma", "hematologic"]):
            return "Hematologic"
        # Check for breast cancer
        if "breast" in diag_name:
            return "Breast"
        # Check for gynecologic cancers
        if any(term in diag_name for term in ["ovarian", "endometrial", "cervical", "gynecologic"]):
            return "Gynecologic"
        # Check for renal cell carcinoma
        if "renal" in diag_name and ("carcinoma" in diag_name or "cancer" in diag_name):
            return "Renal"
        # Check for lung cancer
        if "lung" in diag_name and any(term in diag_name for term in ["cancer", "carcinoma", "adenocarcinoma", "malignan"]):
            return "Lung"

    # Default: Other cancer type
    return "Other"


def calculate_lent_score(pf_ldh: float, ecog: int, nlr: float, tumor_type: str) -> dict:
    """Calculate the LENT prognostic score."""
    # Pleural fluid LDH scoring
    if pf_ldh >= 1500:
        ldh_points = 1
    else:
        ldh_points = 0

    # ECOG Performance Status scoring
    if ecog == 0:
        ecog_points = 0
    elif ecog == 1:
        ecog_points = 1
    elif ecog == 2:
        ecog_points = 2
    else:  # ECOG 3-4
        ecog_points = 3

    # Neutrophil-to-Lymphocyte Ratio scoring
    if nlr >= 9:
        nlr_points = 1
    else:
        nlr_points = 0

    # Tumor type scoring
    if tumor_type in ["Mesothelioma", "Hematologic"]:
        tumor_points = 0
    elif tumor_type in ["Breast", "Gynecologic", "Renal"]:
        tumor_points = 1
    else:  # Lung or any other cancer
        tumor_points = 2

    # Total LENT score
    total_score = ldh_points + ecog_points + nlr_points + tumor_points

    # Risk stratification
    if total_score <= 1:
        risk_category = "Low risk"
        median_survival = "319 days"
    elif total_score <= 4:
        risk_category = "Moderate risk"
        median_survival = "135 days"
    else:  # score 5-7
        risk_category = "High risk"
        median_survival = "54 days"

    return {
        "lent_score": total_score,
        "risk_category": risk_category,
        "median_survival": median_survival,
        "components": {
            "pleural_fluid_ldh": {"value": pf_ldh, "points": ldh_points},
            "ecog_status": {"value": ecog, "points": ecog_points},
            "nlr": {"value": nlr, "points": nlr_points},
            "tumor_type": {"value": tumor_type, "points": tumor_points}
        }
    }


async def main(patient_id: str):
    """Main function to calculate LENT score for a given patient."""
    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Parse laboratory values
    lab_parsed = parse_lab_data(data["labs"])
    pf_ldh = lab_parsed["pf_ldh"]
    nlr = lab_parsed["nlr"]

    # Parse ECOG status
    ecog = parse_ecog(data["exams"], data.get("admission", []))

    # Parse tumor type
    tumor_type = parse_tumor_type(data["diagnoses"])

    # Calculate LENT score
    result = calculate_lent_score(pf_ldh, ecog, nlr, tumor_type)

    # Output results
    print(f"LENT Prognostic Score for Malignant Pleural Effusion")
    print(f"Patient ID: {patient_id}")
    print(f"---")
    print(f"Pleural Fluid LDH: {pf_ldh} U/L -> {result['components']['pleural_fluid_ldh']['points']} point(s)")
    print(f"ECOG Performance Status: {ecog} -> {result['components']['ecog_status']['points']} point(s)")
    print(f"Neutrophil-to-Lymphocyte Ratio: {nlr} -> {result['components']['nlr']['points']} point(s)")
    print(f"Tumor Type: {tumor_type} -> {result['components']['tumor_type']['points']} point(s)")
    print(f"---")
    print(f"Total LENT Score: {result['lent_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Median Survival: {result['median_survival']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate LENT Prognostic Score for Malignant Pleural Effusion")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
