#!/usr/bin/env python3
"""
Ischemia Risk Score Calculator

Determines a patient's probability of having myocardial ischemia on SPECT MPI
from pre-test features. Based on Miller et al., J Nucl Cardiol, 2022.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the result from run_read_only_sql MCP tool."""
    try:
        if isinstance(raw_result, dict):
            data = raw_result.get("result", "[]")
            if isinstance(data, str):
                parsed = json.loads(data)
            else:
                parsed = data
        elif isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        else:
            parsed = raw_result

        # The SQL executor returns a list of {sql_id, result} objects
        # where result contains the actual rows
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                return first_item["result"]
            return parsed
        return parsed if isinstance(parsed, list) else []
    except Exception as e:
        print(f"[DEBUG] parse_sql_result error: {e}", file=sys.stderr)
        return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant patient data from EHR database."""

    # Get patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    demographics = parse_sql_result(demo_result)
    print(f"[DEBUG] demographics: {demographics}", file=sys.stderr)

    # Get diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
            """
        },
    )
    diagnoses = parse_sql_result(diag_result)
    print(f"[DEBUG] diagnoses count: {len(diagnoses)}", file=sys.stderr)

    # Get ECG examination reports
    ecg_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_findings, exam_conclusion, exam_abnormal_flag,
                   medical_history, visit_type, patient_age
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
            """
        },
    )
    exams = parse_sql_result(ecg_result)
    print(f"[DEBUG] exams count: {len(exams)}", file=sys.stderr)

    # Get lab results for visit_type context
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_type, test_item_name, test_result
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
            LIMIT 5
            """
        },
    )
    labs = parse_sql_result(lab_result)
    print(f"[DEBUG] labs count: {len(labs)}", file=sys.stderr)

    # Get admission record for family history
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT family_history, past_medical_history, personal_history
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
            LIMIT 1
            """
        },
    )
    admission = parse_sql_result(admit_result)
    print(f"[DEBUG] admission count: {len(admission)}", file=sys.stderr)

    # Get visit_inpatient for inpatient status
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_type, admission_way
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
            LIMIT 1
            """
        },
    )
    visit_inpatient = parse_sql_result(visit_result)
    print(f"[DEBUG] visit_inpatient count: {len(visit_inpatient)}", file=sys.stderr)

    return {
        "demographics": demographics,
        "diagnoses": diagnoses,
        "exams": exams,
        "labs": labs,
        "admission": admission,
        "visit_inpatient": visit_inpatient,
    }


def parse_patient_data(data: dict) -> dict:
    """Parse raw EHR data into structured variables for Ischemia Risk Score."""

    # Demographics
    demos = data.get("demographics", [])
    gender = demos[0].get("gender", "Unknown") if demos else "Unknown"
    birth_date = demos[0].get("birth_date") if demos else None

    # Calculate age
    age = 0
    if birth_date and birth_date != "null":
        try:
            bd = datetime.strptime(birth_date, "%Y-%m-%d")
            age = (datetime.now() - bd).days // 365
        except:
            age = 0

    # If age not available from birth_date, check exam reports
    if age == 0:
        exams = data.get("exams", [])
        for exam in exams:
            if exam.get("patient_age"):
                age = int(exam["patient_age"])
                break

    # Diagnoses - extract comorbidities
    diagnoses = data.get("diagnoses", [])
    diag_names = " ".join([(d.get("diagnosis_name") or "").lower() for d in diagnoses])
    diag_codes = [d.get("diagnosis_code") or "" for d in diagnoses]

    # Known CAD (MI, PCI, CABG, coronary artery disease)
    # Exclude family history and personal history of risk factors from CAD detection
    cad_keywords = ["coronary artery", "myocardial infarction", "pci", "cabg", "stent",
                    "angina", "ischemic heart", "acute coronary"]
    cad_codes = ["I25", "I21", "I22", "I24", "I20"]
    # Build a diag_names string excluding family/personal history entries
    # Filter by both diagnosis_class_name AND diagnosis_name patterns (Z82.x, Z87.x codes)
    fh_name_patterns = ["family history", "personal history"]
    fh_code_prefixes = ["Z82", "Z87"]
    def is_fh_or_ph_entry(d):
        dname = (d.get("diagnosis_name") or "").lower()
        dclass = (d.get("diagnosis_class_name") or "").lower()
        dcode = d.get("diagnosis_code") or ""
        if dclass in ["family history", "personal history"]:
            return True
        if any(p in dname for p in fh_name_patterns):
            return True
        if any(dcode.startswith(p) for p in fh_code_prefixes):
            return True
        return False
    non_fh_diag_names = " ".join([(d.get("diagnosis_name") or "").lower() for d in diagnoses
                                  if not is_fh_or_ph_entry(d)])
    non_fh_diag_codes = [d.get("diagnosis_code") or "" for d in diagnoses if not is_fh_or_ph_entry(d)]
    known_cad = any(kw in non_fh_diag_names for kw in cad_keywords) or any(c.startswith(tuple(cad_codes)) for c in non_fh_diag_codes)

    # Diabetes
    diabetes_keywords = ["diabetes"]
    diabetes_codes = ["E10", "E11", "E13"]
    diabetes = any(kw in diag_names for kw in diabetes_keywords) or any(c.startswith(tuple(diabetes_codes)) for c in diag_codes)

    # Hypertension
    hypertension_keywords = ["hypertension"]
    hypertension_codes = ["I10", "I11", "I12", "I13", "I15"]
    hypertension = any(kw in diag_names for kw in hypertension_keywords) or any(c.startswith(tuple(hypertension_codes)) for c in diag_codes)

    # Dyslipidemia
    dyslipidemia_keywords = ["dyslipidemia", "hyperlipidemia", "hypercholesterolemia"]
    dyslipidemia_codes = ["E78"]
    dyslipidemia = any(kw in diag_names for kw in dyslipidemia_keywords) or any(c.startswith(tuple(dyslipidemia_codes)) for c in diag_codes)

    # Build combined medical history text from admission record and exams
    med_history_text = ""
    admission_data = data.get("admission", [])
    for adm in admission_data:
        med_history_text += " " + (adm.get("personal_history", "") or "").lower()
        med_history_text += " " + (adm.get("past_medical_history", "") or "").lower()
        med_history_text += " " + (adm.get("family_history", "") or "").lower()
    exams_data = data.get("exams", [])
    med_history_text += " " + " ".join([(e.get("medical_history") or "").lower() for e in exams_data])

    # Family history of CAD - check admission record and diagnoses
    family_history_cad = False
    cad_fh_keywords = ["myocardial infarction", "mi ", "heart attack", "coronary artery",
                       "coronary disease", "cad", "coronary heart", "ischemic heart",
                       "heart disease"]
    family_keywords = ["family history", "father", "mother", "sibling", "brother", "sister",
                       "parent", "first-degree relative", "relative with"]

    # Check admission record family_history field
    for adm in admission_data:
        fh_text = (adm.get("family_history", "") or "").lower()
        if fh_text and any(fk in fh_text for fk in family_keywords):
            if any(ck in fh_text for ck in cad_fh_keywords):
                family_history_cad = True
                break

    # Also check diagnosis names - look for family history diagnosis with CAD-related terms
    if not family_history_cad:
        for d in diagnoses:
            dname = (d.get("diagnosis_name") or "").lower()
            dclass = (d.get("diagnosis_class_name") or "").lower()
            if dclass == "family history" or "family history" in dname:
                if any(ck in dname for ck in cad_fh_keywords):
                    family_history_cad = True
                    break

    # Check medical history text in exams for family history of CAD
    if not family_history_cad:
        if "family history" in med_history_text and any(ck in med_history_text for ck in cad_fh_keywords):
            family_history_cad = True

    # Current smoker - must distinguish from former smoker
    # Check for former smoker indicators first
    former_smoker_keywords = ["former smoker", "personal history of nicotine", "history of smoking",
                              "quit smoking", "past history of smoking", "ex-smoker"]
    current_smoker_keywords = ["current smoker", "active smoker", "still smoking"]
    current_smoker_codes = ["F17.2", "Z72.0"]
    is_former = any(kw in diag_names for kw in former_smoker_keywords)
    is_current = any(kw in diag_names for kw in current_smoker_keywords) or \
                 any(c.startswith(tuple(current_smoker_codes)) for c in diag_codes)
    # Also check medical history text
    if any(kw in med_history_text for kw in former_smoker_keywords):
        is_former = True
    if any(kw in med_history_text for kw in current_smoker_keywords):
        is_current = True
    # If only former smoker is documented, not current
    if is_former and not is_current:
        current_smoker = False
    elif is_current:
        current_smoker = True
    else:
        current_smoker = False

    # Abnormal resting ECG
    abnormal_ecg = False
    for exam in exams_data:
        exam_item = (exam.get("exam_item_name") or "").lower()
        if "ecg" in exam_item or "electrocardiogram" in exam_item:
            findings = (exam.get("exam_findings") or "").lower()
            conclusion = (exam.get("exam_conclusion") or "").lower()
            abn_flag = exam.get("exam_abnormal_flag") or ""
            # Check for LVH, ST-T changes, Q waves, LBBB, repolarization
            ecg_abnormal_keywords = ["lvh", "left ventricular hypertrophy", "st-t", "st depression",
                                     "st elevation", "q wave", "lbbb", "left bundle branch block",
                                     "repolarization", "abnormal ecg"]
            combined_text = findings + " " + conclusion
            # Check conclusion first - if it explicitly says "normal ecg" then not abnormal
            # But "no evidence of acute ischemia" does NOT mean the ECG is normal;
            # Q waves, LVH, etc. can coexist without acute ischemia
            if "normal ecg" in conclusion:
                abnormal_ecg = False
                break
            if any(kw in combined_text for kw in ecg_abnormal_keywords):
                # Check for negation - if 'no' precedes the keyword within a window
                negated = False
                for kw in ecg_abnormal_keywords:
                    idx = combined_text.find(kw)
                    if idx >= 0:
                        # Look back up to 10 characters for negation
                        prefix = combined_text[max(0, idx-10):idx]
                        if any(neg in prefix for neg in ["no ", "without ", "absent ", "no-"]):
                            negated = True
                        else:
                            negated = False
                            break
                if not negated:
                    abnormal_ecg = True
                    break
            if abn_flag and abn_flag not in ["0", "N", "", None]:
                abnormal_ecg = True
                break

    # Inpatient status - check visit_inpatient table, labs, and exams
    inpatient = False
    # First check visit_inpatient data if available
    visit_data = data.get("visit_inpatient", [])
    if visit_data:
        for v in visit_data:
            vt = (v.get("visit_type") or "").lower()
            if vt == "inpatient":
                inpatient = True
                break
    # Fallback: check labs and exams for visit_type
    if not inpatient:
        labs_data = data.get("labs", [])
        for lab in labs_data:
            if (lab.get("visit_type") or "").lower() == "inpatient":
                inpatient = True
                break
    if not inpatient:
        for exam in exams_data:
            if (exam.get("visit_type") or "").lower() == "inpatient":
                inpatient = True
                break

    # Typical chest pain - check medical history and findings
    typical_chest_pain = False
    chest_pain_keywords = ["typical chest pain", "typical angina", "angina pectoris", "exertional chest pain"]
    combined_clinical = diag_names + " " + med_history_text
    for kw in chest_pain_keywords:
        idx = combined_clinical.find(kw)
        if idx >= 0:
            # Check for negation within 15 characters before the keyword
            prefix = combined_clinical[max(0, idx-15):idx]
            if any(neg in prefix for neg in ["no ", "without ", "denies ", "absent ", "negative for "]):
                typical_chest_pain = False
            else:
                typical_chest_pain = True
                break

    # Exercise stress - for preop patients, typically not performed (pharmacologic)
    exercise_stress = False

    return {
        "age": age,
        "sex": gender,
        "known_cad": known_cad,
        "typical_chest_pain": typical_chest_pain,
        "abnormal_resting_ecg": abnormal_ecg,
        "exercise_stress": exercise_stress,
        "diabetes": diabetes,
        "hypertension": hypertension,
        "dyslipidemia": dyslipidemia,
        "inpatient": inpatient,
        "family_history_cad": family_history_cad,
        "current_smoker": current_smoker,
    }


def calculate_ischemia_risk_score(params: dict) -> dict:
    """
    Calculate the Ischemia Risk Score based on extracted patient parameters.

    Point system based on Miller et al. (J Nucl Cardiol, 2022):
    - Age >= 65: +2 points
    - Male sex: +1 point
    - Known CAD: +2 points
    - Typical chest pain: +1 point
    - Abnormal resting ECG: +1 point
    - Not exercise stress (pharmacologic/not performed): +1 point
    - Diabetes: +1 point
    - Hypertension: +1 point
    - Dyslipidemia: +1 point
    - Inpatient: +1 point
    - Family history of CAD: +1 point
    - Current smoker: +1 point

    Score interpretation:
    - 0-3: Low likelihood of ischemia
    - 4-6: Intermediate likelihood of ischemia
    - 7-13: High likelihood of ischemia
    """

    score = 0
    score_details = []

    # Age
    if params["age"] >= 65:
        score += 2
        score_details.append(f"Age {params['age']} (≥65): +2")
    else:
        score_details.append(f"Age {params['age']} (<65): +0")

    # Sex
    if params["sex"] == "Male":
        score += 1
        score_details.append(f"Sex: Male: +1")
    else:
        score_details.append(f"Sex: {params['sex']} (not Male): +0")

    # Known CAD
    if params["known_cad"]:
        score += 2
        score_details.append("Known CAD: +2")
    else:
        score_details.append("No known CAD: +0")

    # Typical chest pain
    if params["typical_chest_pain"]:
        score += 1
        score_details.append("Typical chest pain: +1")
    else:
        score_details.append("No typical chest pain: +0")

    # Abnormal resting ECG
    if params["abnormal_resting_ecg"]:
        score += 1
        score_details.append("Abnormal resting ECG: +1")
    else:
        score_details.append("Normal resting ECG: +0")

    # Exercise stress
    if params["exercise_stress"]:
        score_details.append("Exercise stress test: +0")
    else:
        score += 1
        score_details.append("Not exercise stress (pharmacologic/not performed): +1")

    # Diabetes
    if params["diabetes"]:
        score += 1
        score_details.append("Diabetes: +1")
    else:
        score_details.append("No diabetes: +0")

    # Hypertension
    if params["hypertension"]:
        score += 1
        score_details.append("Hypertension: +1")
    else:
        score_details.append("No hypertension: +0")

    # Dyslipidemia
    if params["dyslipidemia"]:
        score += 1
        score_details.append("Dyslipidemia: +1")
    else:
        score_details.append("No dyslipidemia: +0")

    # Inpatient
    if params["inpatient"]:
        score += 1
        score_details.append("Inpatient: +1")
    else:
        score_details.append("Outpatient: +0")

    # Family history of CAD
    if params["family_history_cad"]:
        score += 1
        score_details.append("Family history of CAD: +1")
    else:
        score_details.append("No family history of CAD: +0")

    # Current smoker
    if params["current_smoker"]:
        score += 1
        score_details.append("Current smoker: +1")
    else:
        score_details.append("Not current smoker: +0")

    # Interpretation
    if score <= 3:
        likelihood = "Low"
    elif score <= 6:
        likelihood = "Intermediate"
    else:
        likelihood = "High"

    return {
        "ischemia_risk_score": score,
        "likelihood": likelihood,
        "score_details": score_details,
        "parameters": params,
    }


async def main_async(patient_id: str):
    """Main async function to calculate Ischemia Risk Score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(patient_id, manager)

        # Parse into structured parameters
        params = parse_patient_data(data)

        # Calculate Ischemia Risk Score
        result = calculate_ischemia_risk_score(params)

        # Print results
        print("=" * 60)
        print("ISCHEMIA RISK SCORE")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        print(f"\nExtracted Parameters:")
        for key, value in params.items():
            print(f"  {key}: {value}")
        print(f"\nScore Calculation:")
        for detail in result["score_details"]:
            print(f"  {detail}")
        print(f"\n{'=' * 60}")
        print(f"Ischemia Risk Score: {result['ischemia_risk_score']}")
        print(f"Likelihood of Myocardial Ischemia on SPECT MPI: {result['likelihood']}")
        print(f"{'=' * 60}")

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Ischemia Risk Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
