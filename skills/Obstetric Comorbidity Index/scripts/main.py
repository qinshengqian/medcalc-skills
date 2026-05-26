#!/usr/bin/env python3
"""
Obstetric Comorbidity Index (OB-CMI) Calculator

Calculates the Obstetric Comorbidity Index score for a given patient
based on EHR data including diagnoses, vital signs, and demographics.

Reference:
  Easter SR, Bateman BT, et al. A comorbidity-based screening tool to predict
  severe maternal morbidity at the time of delivery.
  Am J Obstet Gynecol. 2019;221(3):271.e1-271.e10.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL query result and extract rows from the nested structure."""
    if raw_result is None:
        return []
    # The result may be a string or an object with a .result attribute
    result_str = raw_result if isinstance(raw_result, str) else (
        raw_result.result if hasattr(raw_result, 'result') else str(raw_result)
    )
    if not result_str:
        return []
    parsed = json.loads(result_str)
    # SQL results come as [{'sql_id': 0, 'result': [rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and 'result' in first:
            res = first['result']
            # If result is a list of dicts (actual data rows), return it
            if isinstance(res, list):
                return res
            # If result is a string (e.g., "No results returned"), return empty list
            return []
    return parsed if isinstance(parsed, list) else []


async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant patient data from the EHR database."""

    # Query diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = TRUE)
            ORDER BY diagnosis_time DESC
            """
        }
    )
    diagnoses = parse_sql_result(diag_result)

    # Query vital signs (for height, weight, BP)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight, systolic_pressure, diastolic_pressure, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = TRUE)
              AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )
    vitals = parse_sql_result(vitals_result)

    # Query patient demographics (for birth_date / age)
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, birth_date, gender
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    patient_info = parse_sql_result(patient_result)

    # Query examination reports (for medical history, multiple gestation, fetal status, age)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT medical_history, exam_findings, exam_conclusion, clinic_diag_name, patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = TRUE)
            ORDER BY report_time DESC
            """
        }
    )
    exams = parse_sql_result(exam_result)

    return {
        "diagnoses": diagnoses,
        "vitals": vitals,
        "patient_info": patient_info,
        "exams": exams,
    }


def calculate_obcmi(data: dict) -> dict:
    """
    Calculate the Obstetric Comorbidity Index score.

    The OB-CMI assigns 1 point for each of 21 comorbidities present.
    """

    # ---- Extract diagnosis information ----
    diag_names = [d.get("diagnosis_name", "").lower() for d in data.get("diagnoses", [])]
    diag_codes = [d.get("diagnosis_code", "") for d in data.get("diagnoses", [])]

    # ---- Extract vitals ----
    vitals = data.get("vitals", [])
    bmi = None
    if vitals:
        v = vitals[0]
        # Handle case where v might be a string instead of dict
        if isinstance(v, dict):
            try:
                height_cm = float(v.get("height", 0))
                weight_kg = float(v.get("weight", 0))
                if height_cm > 0 and weight_kg > 0:
                    height_m = height_cm / 100
                    bmi = round(weight_kg / (height_m ** 2), 1)
            except (ValueError, TypeError, ZeroDivisionError):
                bmi = None

    # Fallback: try to extract BMI from examination report medical history
    if bmi is None:
        import re
        for exam in data.get("exams", []):
            mh = exam.get("medical_history", "") if isinstance(exam, dict) else ""
            bmi_match = re.search(r"BMI\s*(\d+(?:\.\d+)?)", mh, re.IGNORECASE)
            if bmi_match:
                try:
                    bmi = float(bmi_match.group(1))
                    break
                except (ValueError, TypeError):
                    pass

    # ---- Extract maternal age ----
    maternal_age = None
    patient_info = data.get("patient_info", [])
    if patient_info and isinstance(patient_info[0], dict):
        birth_date_str = patient_info[0].get("birth_date")
        if birth_date_str:
            try:
                birth_date = datetime.strptime(str(birth_date_str), "%Y-%m-%d").date()
                maternal_age = (date.today() - birth_date).days // 365
            except (ValueError, TypeError):
                maternal_age = None

    # Fallback: try to get age from examination report
    if maternal_age is None:
        exams = data.get("exams", [])
        for exam in exams:
            if not isinstance(exam, dict):
                continue
            age_val = exam.get("patient_age")
            age_unit = (exam.get("patient_age_unit") or "").lower()
            if age_val and "year" in age_unit:
                try:
                    maternal_age = int(age_val)
                    break
                except (ValueError, TypeError):
                    pass

    # ---- Helper function for ICD-10 code matching ----
    def has_icd10_prefix(codes, prefixes):
        for code in codes:
            for prefix in prefixes:
                if code and code.startswith(prefix):
                    return True
        return False

    # ---- Assess each comorbidity ----
    score = 0
    components = []

    # 1. Preeclampsia with severe features or eclampsia
    # Note: 'eclampsia' should NOT match as a substring of 'preeclampsia'
    diag_names_joined = " ".join(diag_names)
    present = has_icd10_prefix(diag_codes, ["O14.1", "O14.2", "O15"]) or \
              any(kw in diag_names_joined for kw in ["severe preeclampsia", "preeclampsia with severe"]) or \
              ("eclampsia" in diag_names_joined and "preeclampsia" not in diag_names_joined) or \
              any("eclampsia" in name and "preeclampsia" not in name for name in diag_names)
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Preeclampsia with severe features or eclampsia", "present": present, "points": pts})

    # 2. Preeclampsia, gestational or chronic hypertension
    # Note: R03.0 (elevated BP reading without diagnosis of hypertension) does NOT qualify
    # Also: if preeclampsia WITH severe features was already counted in #1, it should NOT be double-counted here
    # This condition covers: preeclampsia WITHOUT severe features, gestational HTN, chronic HTN
    severe_preterm_present = has_icd10_prefix(diag_codes, ["O14.1", "O14.2", "O15"]) or \
              any(kw in diag_names_joined for kw in ["severe preeclampsia", "preeclampsia with severe"]) or \
              ("eclampsia" in diag_names_joined and "preeclampsia" not in diag_names_joined) or \
              any("eclampsia" in name and "preeclampsia" not in name for name in diag_names)
    present = (has_icd10_prefix(diag_codes, ["O11", "O13", "O14.0", "I10", "I11", "I12", "I13"]) or \
              any(kw in diag_names_joined for kw in ["preeclampsia without severe features", "gestational hypertension", "chronic hypertension"])) and \
              not severe_preterm_present
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Preeclampsia, gestational or chronic hypertension", "present": present, "points": pts})

    # 3. Congestive heart failure
    present = has_icd10_prefix(diag_codes, ["I50"]) or \
              any(kw in " ".join(diag_names) for kw in ["congestive heart failure", "heart failure"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Congestive heart failure", "present": present, "points": pts})

    # 4. Pulmonary hypertension
    present = has_icd10_prefix(diag_codes, ["I27"]) or \
              "pulmonary hypertension" in " ".join(diag_names)
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Pulmonary hypertension", "present": present, "points": pts})

    # 5. Ischemic heart disease or cardiac arrhythmia
    present = has_icd10_prefix(diag_codes, ["I20", "I21", "I22", "I23", "I24", "I25", "I44", "I45", "I46", "I47", "I48", "I49"]) or \
              any(kw in " ".join(diag_names) for kw in ["ischemic heart", "cardiac arrhythmia", "arrhythmia"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Ischemic heart disease or cardiac arrhythmia", "present": present, "points": pts})

    # 6. Congenital heart and/or valvular disease
    present = has_icd10_prefix(diag_codes, ["Q20", "Q21", "Q22", "Q23", "Q24", "Q25", "Q26", "Q27", "Q28", "I05", "I06", "I07", "I08", "I09", "I34", "I35", "I36", "I37", "I38", "I39"]) or \
              any(kw in " ".join(diag_names) for kw in ["congenital heart", "valvular disease", "valvular heart"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Congenital heart and/or valvular disease", "present": present, "points": pts})

    # 7. Multiple gestation
    present = has_icd10_prefix(diag_codes, ["O30"]) or \
              any(kw in " ".join(diag_names) for kw in ["multiple gestation", "twin", "triplet"]) or \
              any(kw in " ".join([e.get("exam_findings", "").lower() for e in data.get("exams", [])]) for kw in ["twin", "multiple gestation"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Multiple gestation", "present": present, "points": pts})

    # 8. Fetal death
    present = has_icd10_prefix(diag_codes, ["O36.4", "Z37.1", "Z37.2", "Z37.3", "Z37.4"]) or \
              any(kw in " ".join(diag_names) for kw in ["fetal death", "fetal demise", "stillbirth", "intrauterine fetal demise"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Fetal death", "present": present, "points": pts})

    # 9. Placenta previa, accreta spectrum, or abruption
    present = has_icd10_prefix(diag_codes, ["O43", "O44", "O45"]) or \
              any(kw in " ".join(diag_names) for kw in ["placenta previa", "accreta", "increta", "percreta", "abruption", "placental abruption"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Placenta previa, accreta spectrum, or abruption", "present": present, "points": pts})

    # 10. Previous cesarean delivery or myomectomy
    present = has_icd10_prefix(diag_codes, ["O34.2", "Z98.891"]) or \
              any(kw in " ".join(diag_names) for kw in ["cesarean", "myomectomy", "uterine scar"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Previous cesarean delivery or myomectomy", "present": present, "points": pts})

    # 11. Autoimmune disease or lupus
    present = has_icd10_prefix(diag_codes, ["M05", "M06", "M32", "M33", "M34", "M35", "M45", "L10"]) or \
              any(kw in " ".join(diag_names) for kw in ["lupus", "autoimmune", "rheumatoid arthritis", "scleroderma", "sle"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Autoimmune disease or lupus", "present": present, "points": pts})

    # 12. HIV/AIDS
    present = has_icd10_prefix(diag_codes, ["B20", "B21", "B22", "B23", "B24"]) or \
              any(kw in " ".join(diag_names) for kw in ["hiv", "aids"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "HIV/AIDS", "present": present, "points": pts})

    # 13. Sickle cell disease, bleeding disorder, coagulopathy, or anticoagulation
    present = has_icd10_prefix(diag_codes, ["D55", "D56", "D57", "D58", "D65", "D66", "D67", "D68", "D69", "Z79.01"]) or \
              any(kw in " ".join(diag_names) for kw in ["sickle cell", "coagulopathy", "bleeding disorder", "anticoagulation", "von willebrand", "hemophilia"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Sickle cell, bleeding disorder, coagulopathy, or anticoagulation", "present": present, "points": pts})

    # 14. Epilepsy, cerebrovascular accident, or neuromuscular disorder
    present = has_icd10_prefix(diag_codes, ["G40", "G41", "I60", "I61", "I62", "I63", "I64", "I65", "I66", "I67", "I68", "I69", "G70", "G71", "G72", "G73"]) or \
              any(kw in " ".join(diag_names) for kw in ["epilepsy", "seizure", "cerebrovascular", "neuromuscular", "myasthenia"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Epilepsy, CVA, or neuromuscular disorder", "present": present, "points": pts})

    # 15. Chronic renal disease
    present = has_icd10_prefix(diag_codes, ["N18"]) or \
              any(kw in " ".join(diag_names) for kw in ["chronic renal", "chronic kidney", "ckd"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Chronic renal disease", "present": present, "points": pts})

    # 16. Asthma
    present = has_icd10_prefix(diag_codes, ["J45"]) or \
              "asthma" in " ".join(diag_names)
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Asthma", "present": present, "points": pts})

    # 17. Diabetes mellitus with insulin therapy
    present = has_icd10_prefix(diag_codes, ["O24.0", "O24.3"]) or \
              any(kw in " ".join(diag_names) for kw in ["diabetes with insulin", "insulin-dependent diabetes", "diabetes mellitus with insulin"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Diabetes mellitus with insulin therapy", "present": present, "points": pts})

    # 18. Maternal age >= 40 years
    present = maternal_age is not None and maternal_age >= 40
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Maternal age >= 40 years", "present": present, "points": pts, "detail": f"Age: {maternal_age}"})

    # 19. Substance use disorder
    present = has_icd10_prefix(diag_codes, ["F11", "F12", "F13", "F14", "F15", "F16", "F17", "F18", "F19"]) or \
              any(kw in " ".join(diag_names) for kw in ["substance use", "substance abuse", "drug use", "opioid use"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Substance use disorder", "present": present, "points": pts})

    # 20. Alcohol abuse
    present = has_icd10_prefix(diag_codes, ["F10"]) or \
              any(kw in " ".join(diag_names) for kw in ["alcohol abuse", "alcohol dependence", "alcohol use disorder"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "Alcohol abuse", "present": present, "points": pts})

    # 21. BMI >= 30 kg/m2 (from calculated BMI, obesity diagnosis E66.x, or BMI code Z68.3x-Z68.4x)
    present = (bmi is not None and bmi >= 30) or has_icd10_prefix(diag_codes, ["E66", "Z68.3", "Z68.4"])
    pts = 1 if present else 0
    score += pts
    components.append({"comorbidity": "BMI >= 30 kg/m^2", "present": present, "points": pts, "detail": f"BMI: {bmi}"})

    return {
        "obcmi_score": score,
        "bmi": bmi,
        "maternal_age": maternal_age,
        "components": components,
    }


def interpret_score(score: int) -> str:
    """Provide clinical interpretation of the OBCMI score."""
    if score == 0:
        return "Low risk - Standard monitoring appropriate"
    elif score <= 2:
        return "Low-moderate risk - Enhanced awareness recommended"
    elif score <= 4:
        return "Moderate risk - Increased surveillance and lower threshold for intervention warranted"
    else:
        return "High risk - Intensive monitoring and proactive intervention planning recommended"


async def main(patient_id: str):
    """Main function to calculate the Obstetric Comorbidity Index."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(manager, patient_id)

        # Calculate OBCMI
        result = calculate_obcmi(data)

        # Print results
        print(f"Patient ID: {patient_id}")
        print(f"Maternal Age: {result['maternal_age']} years")
        print(f"BMI: {result['bmi']} kg/m^2")
        print()
        print("Comorbidity Assessment:")
        for comp in result["components"]:
            status = "YES" if comp["present"] else "No"
            detail = f" ({comp['detail']})" if "detail" in comp else ""
            print(f"  [{status}] {comp['comorbidity']}{detail} (+{comp['points']})")
        print()
        print(f"Obstetric Comorbidity Index (OB-CMI) Score: {result['obcmi_score']}")
        print(f"Interpretation: {interpret_score(result['obcmi_score'])}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Obstetric Comorbidity Index Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
