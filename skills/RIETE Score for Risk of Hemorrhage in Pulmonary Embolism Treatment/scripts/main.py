#!/usr/bin/env python3
"""
RIETE Score for Risk of Hemorrhage in Pulmonary Embolism Treatment

Calculates the RIETE Score to predict the risk of major bleeding
during the first 3 months of anticoagulant therapy for pulmonary embolism.

Scoring Criteria:
- Recent major bleeding: +2 points
- Creatinine > 1.2 mg/dL: +1.5 points
- Anemia (Hgb <13 men, <12 women): +1.5 points
- Malignancy history: +1 point
- Clinically-overt PE: +1 point
- Age > 75: +1 point

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse SQL result from MCP executor into a list of row dicts."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    # MCP executor returns [{"sql_id": N, "result": [...]}]
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
    # Direct list of dicts
    if isinstance(result, list):
        return result
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all necessary patient data from the EHR database."""

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    patient_rows = parse_sql_result(patient_result)
    patient_info = patient_rows[0] if patient_rows else {}

    # Query laboratory results (hemoglobin, creatinine)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_id, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('Hemoglobin', 'Creatinine')
            ORDER BY report_time ASC
            """
        }
    )
    lab_data = parse_sql_result(lab_result)

    # Query diagnoses (malignancy, PE)
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    diag_data = parse_sql_result(diag_result)

    # Query admission record for bleeding history and PE context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, present_illness, admission_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    admit_data = parse_sql_result(admit_result)

    # Query examination reports for age
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit, exam_item_name, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    exam_data = parse_sql_result(exam_result)

    return {
        "patient": patient_info,
        "labs": lab_data,
        "diagnoses": diag_data,
        "admission": admit_data,
        "exams": exam_data
    }


def extract_riete_variables(data: dict) -> dict:
    """Extract RIETE Score variables from queried EHR data."""
    import re

    # --- Gender ---
    gender = data.get("patient", {}).get("gender", "")
    # Also try to get from admission record
    if not gender:
        for admit in data.get("admission", []):
            if admit.get("gender"):
                gender = admit["gender"]
                break
    # Also try exam reports
    if not gender:
        for exam in data.get("exams", []):
            if exam.get("gender"):
                gender = exam["gender"]
                break

    # --- Age ---
    # Try to get from examination reports first
    age = None
    for exam in data.get("exams", []):
        if (exam.get("patient_age_unit") or "").lower() == "years" and exam.get("patient_age"):
            try:
                age = int(exam["patient_age"])
                break
            except (ValueError, TypeError):
                continue
    if age is None:
        age = 0  # Default; should not happen with valid data

    # --- Laboratory values ---
    # Get the earliest hemoglobin and creatinine values (admission labs)
    hemoglobin = None
    creatinine = None
    for lab in data.get("labs", []):
        item_name = lab.get("test_item_name", "")
        try:
            value = float(lab.get("test_result", ""))
        except (ValueError, TypeError):
            continue

        if item_name == "Hemoglobin" and hemoglobin is None:
            hemoglobin = value
        elif item_name == "Creatinine" and creatinine is None:
            creatinine = value

    # --- Recent major bleeding ---
    # Check admission record and past medical history for bleeding mentions
    recent_major_bleeding = False
    for admit in data.get("admission", []):
        for field in ["past_medical_history", "present_illness", "document_content"]:
            text = (admit.get(field) or "").lower()
            if "recent bleeding" in text or "major bleeding" in text or "active bleeding" in text:
                # Look for negation patterns like "no recent bleeding"
                if re.search(r'no\s+(recent|active|major)\s+bleeding', text):
                    recent_major_bleeding = False
                else:
                    recent_major_bleeding = True

    # --- Malignancy history ---
    malignancy = False
    cancer_terms = ["cancer", "malignancy", "neoplasm", "carcinoma", "tumor", "lymphoma", "leukemia", "melanoma"]
    # Check diagnoses
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name") or "").lower()
        if any(term in diag_name for term in cancer_terms):
            malignancy = True
            break
    # Also check admission narratives for affirmative cancer mentions
    if not malignancy:
        for admit in data.get("admission", []):
            for field in ["past_medical_history", "document_content"]:
                text = (admit.get(field) or "").lower()
                for term in cancer_terms:
                    # Check if the term appears and is not negated
                    if term in text:
                        # Look for negation within 30 characters before the term
                        idx = text.find(term)
                        preceding = text[max(0, idx - 30):idx]
                        if not re.search(r'\bno\b|\bwithout\b|\bnot\b|\bnegative\b|\bdenies\b', preceding):
                            malignancy = True
                            break
                if malignancy:
                    break
            if malignancy:
                break

    # --- Clinically-overt PE ---
    # PE that was evaluated for (symptomatic), not incidental
    clinically_overt_pe = False
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name") or "").lower()
        if "pulmonary embolism" in diag_name and "incidental" not in diag_name:
            clinically_overt_pe = True
            break
    # Also check exam reports for PE evaluation
    if not clinically_overt_pe:
        for exam in data.get("exams", []):
            item = (exam.get("exam_item_name") or "").lower()
            conclusion = (exam.get("exam_conclusion") or "").lower()
            if "pulmonary angiography" in item or "pulmonary embolism" in conclusion:
                clinically_overt_pe = True
                break
    # Also check admission narratives
    if not clinically_overt_pe:
        for admit in data.get("admission", []):
            for field in ["admission_diagnosis", "initial_diagnosis", "document_content"]:
                text = (admit.get(field) or "").lower()
                if "pulmonary embolism" in text and "incidental" not in text:
                    clinically_overt_pe = True
                    break
            if clinically_overt_pe:
                break

    return {
        "recent_major_bleeding": recent_major_bleeding,
        "creatinine": creatinine,
        "hemoglobin": hemoglobin,
        "gender": gender,
        "malignancy": malignancy,
        "clinically_overt_pe": clinically_overt_pe,
        "age": age
    }


def calculate_riete_score(
    recent_major_bleeding: bool,
    creatinine: float,
    hemoglobin: float,
    gender: str,
    malignancy: bool,
    clinically_overt_pe: bool,
    age: int
) -> dict:
    """Calculate the RIETE Score."""

    score = 0.0
    details = []

    # Recent major bleeding: +2
    if recent_major_bleeding:
        score += 2
        details.append("Recent major bleeding: +2")
    else:
        details.append("Recent major bleeding: No (+0)")

    # Creatinine > 1.2 mg/dL: +1.5
    if creatinine is not None and creatinine > 1.2:
        score += 1.5
        details.append(f"Creatinine > 1.2 mg/dL ({creatinine} mg/dL): +1.5")
    else:
        details.append(f"Creatinine ≤ 1.2 mg/dL ({creatinine} mg/dL): +0")

    # Anemia: Hgb <13 for men, <12 for women: +1.5
    gender_lower = (gender or "").lower()
    if gender_lower in ["male", "m", "man"]:
        anemia_threshold = 13
    elif gender_lower in ["female", "f", "woman"]:
        anemia_threshold = 12
    else:
        # Unknown gender: use male threshold (13) as the more conservative/sensitive approach
        anemia_threshold = 13
    if hemoglobin is not None and hemoglobin < anemia_threshold:
        score += 1.5
        details.append(f"Anemia (Hgb {hemoglobin} < {anemia_threshold} g/dL for {gender or 'unknown gender, using male threshold'}): +1.5")
    else:
        details.append(f"No anemia (Hgb {hemoglobin} ≥ {anemia_threshold} g/dL for {gender or 'unknown gender'}): +0")

    # Malignancy history: +1
    if malignancy:
        score += 1
        details.append("Malignancy history: +1")
    else:
        details.append("No malignancy history: +0")

    # Clinically-overt PE: +1
    if clinically_overt_pe:
        score += 1
        details.append("Clinically-overt PE: +1")
    else:
        details.append("No clinically-overt PE: +0")

    # Age > 75: +1
    if age > 75:
        score += 1
        details.append(f"Age > 75 ({age}): +1")
    else:
        details.append(f"Age ≤ 75 ({age}): +0")

    # Determine risk category
    if score == 0:
        risk_category = "Low"
        bleeding_risk = "~0.1%"
    elif score <= 2:
        risk_category = "Low-Intermediate"
        bleeding_risk = "Low"
    elif score <= 4:
        risk_category = "Intermediate"
        bleeding_risk = "Moderate"
    elif score <= 6:
        risk_category = "High-Intermediate"
        bleeding_risk = "Elevated"
    else:
        risk_category = "High"
        bleeding_risk = "High"

    return {
        "riete_score": score,
        "risk_category": risk_category,
        "bleeding_risk": bleeding_risk,
        "details": details
    }


async def main(patient_id: str):
    """Main function to calculate RIETE Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Query patient data
        data = await query_patient_data(patient_id, manager)

        # Step 2: Extract RIETE variables
        variables = extract_riete_variables(data)

        # Step 3: Calculate RIETE Score
        result = calculate_riete_score(**variables)

        # Step 4: Output results
        print(f"\nRIETE Score for Patient {patient_id}")
        print("=" * 50)
        for detail in result["details"]:
            print(f"  {detail}")
        print(f"\nTotal RIETE Score: {result['riete_score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Bleeding Risk: {result['bleeding_risk']}")
        print("=" * 50)

        # Also output as JSON for programmatic use
        output = {
            "patient_id": patient_id,
            "riete_score": result["riete_score"],
            "risk_category": result["risk_category"],
            "bleeding_risk": result["bleeding_risk"],
            "details": result["details"],
            "variables": variables
        }
        print(f"\nJSON Output:\n{json.dumps(output, indent=2)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate RIETE Score for Risk of Hemorrhage in PE Treatment"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate the RIETE Score for"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
