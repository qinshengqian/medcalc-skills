#!/usr/bin/env python3
"""
Reynolds Risk Score for Cardiovascular Risk in Women

Estimates 10-year cardiovascular risk in women aged >=45 years using
traditional risk factors plus hs-CRP and family history of premature MI.

Reference: Ridker PM et al. JAMA 2007;297(6):611-619.
"""

import argparse
import asyncio
import json
import math
import os

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool result into a list of row dicts."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    # Result may be a list directly, or wrapped in a dict with 'result' key
    if isinstance(result, dict):
        inner = result.get('result', result)
        if isinstance(inner, list) and len(inner) > 0:
            if isinstance(inner[0], dict) and 'result' in inner[0]:
                # Format: [{'sql_id': 0, 'result': [...rows...]}]
                return inner[0]['result']
            else:
                # Format: [...rows...]
                return inner
        elif isinstance(inner, list):
            return inner
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and 'result' in result[0]:
            return result[0]['result']
        return result
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient demographics
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, gender, birth_date,
                        EXTRACT(YEAR FROM CURRENT_DATE) - EXTRACT(YEAR FROM birth_date) AS age
                        FROM patient_information
                        WHERE patient_id = '{patient_id}'"""
            }
        )
        demographics = parse_mcp_result(demo_result)

        # Fetch vital signs (most recent)
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT systolic_pressure, diastolic_pressure,
                        height, weight
                        FROM vital_signs
                        WHERE patient_id = '{patient_id}'
                        ORDER BY measure_time DESC LIMIT 1"""
            }
        )
        vitals = parse_mcp_result(vitals_result)

        # Fetch laboratory results (lipid panel, hs-CRP)
        labs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT test_item_name, test_result, unit
                        FROM laboratory_result
                        WHERE patient_id = '{patient_id}'
                        AND test_item_name IN (
                            'Total Cholesterol', 'HDL Cholesterol',
                            'LDL Cholesterol (calculated)', 'Triglycerides',
                            'hsCRP', 'Hemoglobin A1c'
                        )
                        ORDER BY report_time DESC"""
            }
        )
        labs = parse_mcp_result(labs_result)

        # Fetch diagnostic records (diabetes, hypertension, family history)
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT diagnosis_code, diagnosis_name
                        FROM diagnostic_record
                        WHERE patient_id = '{patient_id}'
                        AND is_valid IS NOT FALSE"""
            }
        )
        diagnoses = parse_mcp_result(diag_result)

        # Fetch examination reports (for medical history / family history)
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT medical_history, exam_findings, exam_conclusion,
                        patient_age
                        FROM examination_report
                        WHERE patient_id = '{patient_id}'
                        ORDER BY report_time DESC"""
            }
        )
        exams = parse_mcp_result(exam_result)

        # Fetch visit_inpatient for age fallback and admission_record for family/smoking history
        visit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_age, patient_age_unit
                        FROM visit_inpatient
                        WHERE patient_id = '{patient_id}'
                        ORDER BY admission_time DESC LIMIT 1"""
            }
        )
        visits = parse_mcp_result(visit_result)

        # Fetch admission record for family history and personal history
        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT family_history, personal_history, past_medical_history
                        FROM admission_record
                        WHERE patient_id = '{patient_id}'
                        ORDER BY admission_time DESC LIMIT 1"""
            }
        )
        admissions = parse_mcp_result(admit_result)

        return {
            "demographics": demographics,
            "vitals": vitals,
            "labs": labs,
            "diagnoses": diagnoses,
            "exams": exams,
            "visits": visits,
            "admissions": admissions
        }

    finally:
        await manager.cleanup()


def parse_lab_value(labs_data: list, test_name: str) -> float:
    """Extract the most recent numeric value for a given lab test."""
    if isinstance(labs_data, list):
        for lab in labs_data:
            if isinstance(lab, dict) and lab.get("test_item_name") == test_name:
                try:
                    return float(lab.get("test_result"))
                except (ValueError, TypeError):
                    return None
    return None


def check_diagnosis(diagnoses_data: list, keywords: list) -> bool:
    """Check if any diagnosis matches given keywords."""
    if isinstance(diagnoses_data, list):
        for diag in diagnoses_data:
            if isinstance(diag, dict):
                diag_name = diag.get("diagnosis_name", "").lower()
                diag_code = diag.get("diagnosis_code", "")
                for kw in keywords:
                    if kw.lower() in diag_name or kw in diag_code:
                        return True
    return False


def check_family_history(exams_data: list, diagnoses_data: list, admissions_data: list = None) -> bool:
    """Check for family history of premature MI from exams, diagnoses, or admissions."""
    if isinstance(diagnoses_data, list):
        for diag in diagnoses_data:
            if isinstance(diag, dict):
                code = diag.get("diagnosis_code", "")
                name = diag.get("diagnosis_name", "").lower()
                if code.startswith("Z82") or (
                    "family history" in name and (
                        "heart" in name or "ischemic" in name
                    )
                ):
                    return True

    if isinstance(exams_data, list):
        for exam in exams_data:
            if isinstance(exam, dict):
                history = (exam.get("medical_history") or "").lower()
                if "family history" in history and (
                    "mi" in history or "myocardial" in history
                    or "premature" in history
                ):
                    return True

    # Also check admission_record family_history field
    if isinstance(admissions_data, list):
        for admit in admissions_data:
            if isinstance(admit, dict):
                fh = (admit.get("family_history") or "").lower()
                if "family history" in fh and (
                    "mi" in fh or "myocardial" in fh
                    or "premature" in fh or "heart" in fh
                ):
                    return True
                # Check for explicit denial of family history
                if "no parental mi" in fh or "no family history" in fh:
                    return False

    return False


def check_smoker(exams_data: list, diagnoses_data: list, admissions_data: list = None) -> bool:
    """Check smoking status from medical history."""
    # Check admission_record personal_history first (most reliable)
    if isinstance(admissions_data, list):
        for admit in admissions_data:
            if isinstance(admit, dict):
                ph = (admit.get("personal_history") or "").lower()
                if "never smoker" in ph or "nonsmoker" in ph or "non-smoker" in ph:
                    return False
                if "smoker" in ph or "smoking" in ph:
                    return True

    if isinstance(exams_data, list):
        for exam in exams_data:
            if isinstance(exam, dict):
                history = (exam.get("medical_history") or "").lower()
                if "nonsmoker" in history or "non-smoker" in history or "never smoker" in history:
                    return False
                if "smoker" in history or "smoking" in history:
                    return True
    return False


def calculate_reynolds_risk_score(
    age: int,
    systolic_bp: int,
    diabetes: bool,
    smoker: bool,
    hdl_cholesterol: float,
    total_cholesterol: float,
    hs_crp: float,
    family_history_mi: bool,
    treated_bp: bool = False
) -> dict:
    """
    Calculate the Reynolds Risk Score for 10-year cardiovascular risk in women.

    Based on: Ridker PM et al. JAMA 2007;297(6):611-619.
    """
    # Validate inputs
    if age < 45:
        return {
            "error": "Reynolds Risk Score is validated for women aged >=45 years.",
            "score": None
        }

    if total_cholesterol <= 0 or hdl_cholesterol <= 0 or hs_crp <= 0 or systolic_bp <= 0:
        return {
            "error": "All continuous variables must be positive.",
            "score": None
        }

    # Compute natural logarithms
    ln_age = math.log(age)
    ln_totchol = math.log(total_cholesterol)
    ln_hdl = math.log(hdl_cholesterol)
    ln_sbp = math.log(systolic_bp)
    ln_hs_crp = math.log(hs_crp)

    # Model coefficients (Reynolds Risk Score for Women)
    coefficients = {
        'ln_age': 25.57,
        'ln_totchol': 7.65,
        'ln_hdl': -6.75,
        'ln_sbp': 6.98,
        'ln_hs_crp': 0.63,
        'treated_bp': 1.10,
        'untreated_bp': 0.65,
        'diabetes': 1.84,
        'smoker': 1.35,
        'family_history': 1.14
    }

    # BP treatment term
    bp_term = coefficients['treated_bp'] if treated_bp else coefficients['untreated_bp']

    # Linear predictor
    linear_predictor = (
        coefficients['ln_age'] * ln_age +
        coefficients['ln_totchol'] * ln_totchol +
        coefficients['ln_hdl'] * ln_hdl +
        coefficients['ln_sbp'] * ln_sbp +
        coefficients['ln_hs_crp'] * ln_hs_crp +
        bp_term +
        (coefficients['diabetes'] if diabetes else 0) +
        (coefficients['smoker'] if smoker else 0) +
        (coefficients['family_history'] if family_history_mi else 0)
    )

    # Baseline survival and conversion to risk
    baseline_survival = 0.9392
    offset = 166.88
    risk = 1 - (baseline_survival ** math.exp(linear_predictor - offset))

    # Risk category classification
    risk_pct = risk * 100
    if risk_pct < 5:
        category = "Low risk"
    elif risk_pct < 10:
        category = "Intermediate risk"
    elif risk_pct < 20:
        category = "Moderate-high risk"
    else:
        category = "High risk"

    return {
        "reynolds_risk_score": round(risk_pct, 2),
        "risk_category": category,
        "inputs": {
            "age": age,
            "systolic_bp": systolic_bp,
            "diabetes": diabetes,
            "smoker": smoker,
            "hdl_cholesterol": hdl_cholesterol,
            "total_cholesterol": total_cholesterol,
            "hs_crp": hs_crp,
            "family_history_mi": family_history_mi,
            "treated_bp": treated_bp
        },
        "interpretation": (
            f"10-year cardiovascular risk: {risk_pct:.2f}% ({category}). "
            f"{'Strongly consider statin therapy and aggressive risk factor modification.' if risk_pct >= 10 else 'Consider statin therapy based on shared decision-making.' if risk_pct >= 5 else 'Lifestyle modifications recommended; statin therapy may not be indicated solely based on this score.'}"
        ),
        "note": "Originally developed in women without diabetes; diabetes-specific models (e.g., SCORE2-Diabetes) may provide more accurate estimates in diabetic patients."
    }


async def main_async(patient_id: str):
    """Main function to compute Reynolds Risk Score for a given patient."""

    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Parse demographics
    demos = data.get("demographics", [])
    demo = {}
    if isinstance(demos, list) and len(demos) > 0:
        demo = demos[0] if isinstance(demos[0], dict) else {}

    gender = demo.get("gender", "").lower() if isinstance(demo, dict) else ""
    if gender != "female":
        print(f"Warning: Reynolds Risk Score for Women is validated for female patients. Patient gender: {gender}")

    # Parse age from exam reports, demographics, or visit_inpatient
    age = None
    exams = data.get("exams", [])
    if isinstance(exams, list):
        for exam in exams:
            if isinstance(exam, dict) and exam.get("patient_age"):
                try:
                    age = int(exam["patient_age"])
                    break
                except (ValueError, TypeError):
                    pass

    if age is None and isinstance(demo, dict) and demo.get("age"):
        try:
            age = int(demo["age"])
        except (ValueError, TypeError):
            pass

    # Fallback: get age from visit_inpatient
    if age is None:
        visits = data.get("visits", [])
        if isinstance(visits, list) and len(visits) > 0:
            v = visits[0] if isinstance(visits[0], dict) else {}
            if v.get("patient_age"):
                try:
                    age = int(v["patient_age"])
                except (ValueError, TypeError):
                    pass

    # Parse vital signs
    vitals = data.get("vitals", [])
    systolic_bp = None
    if isinstance(vitals, list) and len(vitals) > 0:
        v = vitals[0] if isinstance(vitals[0], dict) else {}
        try:
            systolic_bp = int(v.get("systolic_pressure", 0))
        except (ValueError, TypeError):
            systolic_bp = None

    # Parse lab values
    labs = data.get("labs", [])
    total_cholesterol = parse_lab_value(labs, "Total Cholesterol")
    hdl_cholesterol = parse_lab_value(labs, "HDL Cholesterol")
    hs_crp = parse_lab_value(labs, "hsCRP")

    # Parse diagnoses
    diagnoses = data.get("diagnoses", [])
    admissions = data.get("admissions", [])
    diabetes = check_diagnosis(diagnoses, ["diabetes", "E11"])
    family_history_mi = check_family_history(exams, diagnoses, admissions)
    smoker = check_smoker(exams, diagnoses, admissions)
    treated_bp = check_diagnosis(diagnoses, ["hypertension", "I10"])

    # Validate required inputs
    missing = []
    if age is None:
        missing.append("age")
    if systolic_bp is None:
        missing.append("systolic_bp")
    if total_cholesterol is None:
        missing.append("total_cholesterol")
    if hdl_cholesterol is None:
        missing.append("hdl_cholesterol")
    if hs_crp is None:
        missing.append("hs_crp")

    if missing:
        print(f"Error: Missing required inputs: {', '.join(missing)}")
        print(f"Debug - Raw data keys: {list(data.keys())}")
        print(f"Debug - Demographics: {demos}")
        print(f"Debug - Vitals: {vitals}")
        print(f"Debug - Labs: {labs}")
        return

    # Calculate Reynolds Risk Score
    result = calculate_reynolds_risk_score(
        age=age,
        systolic_bp=systolic_bp,
        diabetes=diabetes,
        smoker=smoker,
        hdl_cholesterol=hdl_cholesterol,
        total_cholesterol=total_cholesterol,
        hs_crp=hs_crp,
        family_history_mi=family_history_mi,
        treated_bp=treated_bp
    )

    # Output result
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Reynolds Risk Score for Cardiovascular Risk in Women"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
