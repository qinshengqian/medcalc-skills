#!/usr/bin/env python3
"""
VTE-BLEED Score Calculator

Assesses risk of bleeding while on anticoagulation for venous thromboembolism.

Scoring criteria:
- Age >= 60 years: +1.5
- Active cancer: +2
- Male with uncontrolled hypertension (systolic >= 140 mmHg): +1
- Anemia: +1.5
- History of bleeding: +1.5
- Renal dysfunction (CrCl 30-60 mL/min): +1.5

Interpretation:
- Score < 2: Low bleeding risk
- Score >= 2: Elevated bleeding risk
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse the MCP manager result into a list of row dicts."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # MCP returns: [{"sql_id": 0, "result": [{...rows...}]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            # Handle case where result is a string (e.g., "Query executed successfully. No results returned.")
            if isinstance(inner, str):
                return []
            if isinstance(inner, list):
                return inner
            return []
    return parsed


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all required patient data from the EHR database."""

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
        },
    )
    patient_data = parse_mcp_result(patient_result)

    # Fallback: get age from visit_inpatient if birth_date is null
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_age, patient_age_unit
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        },
    )
    visit_data = parse_mcp_result(visit_result)

    # Query vital signs (blood pressure, weight)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, systolic_pressure, diastolic_pressure, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 5
            """
        },
    )
    vitals_data = parse_mcp_result(vitals_result)

    # Query laboratory results (hemoglobin, creatinine)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, normal_low, normal_high,
                   abnormal_flag, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%hemoglobin%'
                   OR test_item_name ILIKE '%hgb%'
                   OR test_item_name ILIKE '%hb %'
                   OR test_item_name ILIKE '%creatinine%'
                   OR test_item_name ILIKE '%creatinine clearance%'
                   OR test_item_name ILIKE '%crcl%'
                   OR test_item_name ILIKE '%egfr%'
                   OR test_item_name ILIKE '%gfr%')
            ORDER BY report_time DESC
            """
        },
    )
    labs_data = parse_mcp_result(labs_result)

    # Query diagnostic records (cancer, bleeding, hypertension, anemia)
    diagnoses_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_code, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    diagnoses_data = parse_mcp_result(diagnoses_result)

    # Query admission record (past medical history for bleeding history)
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, past_medical_history, admission_time
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        },
    )
    admission_data = parse_mcp_result(admission_result)

    return {
        "patient": patient_data,
        "vitals": vitals_data,
        "labs": labs_data,
        "diagnoses": diagnoses_data,
        "admission": admission_data,
        "visit": visit_data,
    }


def estimate_crcl(creatinine_mg_dl: float, age: int, weight_kg: float, gender: str) -> float:
    """Estimate creatinine clearance using Cockcroft-Gault equation."""
    if gender.lower() == "male":
        factor = 1.0
    else:
        factor = 0.85
    crcl = ((140 - age) * weight_kg * factor) / (72 * creatinine_mg_dl)
    return round(crcl, 1)


def calculate_vte_bleed_score(data: dict) -> dict:
    """Calculate the VTE-BLEED Score from the extracted patient data."""

    score = 0.0
    details = {}

    # Parse patient demographics
    patient_rows = data.get("patient", [])
    if not patient_rows:
        return {"error": "No patient data found"}
    patient = patient_rows[0]
    gender = patient.get("gender", "")
    birth_date_str = patient.get("birth_date", "")

    # Calculate age - first try birth_date, then fall back to visit_inpatient.patient_age
    age = None
    if birth_date_str:
        try:
            birth_date = datetime.strptime(birth_date_str, "%Y-%m-%d")
            age = (datetime.now() - birth_date).days // 365
        except ValueError:
            pass
    # Fallback: use patient_age from visit_inpatient
    if age is None:
        visit_rows = data.get("visit", [])
        if visit_rows:
            patient_age = visit_rows[0].get("patient_age")
            age_unit = (visit_rows[0].get("patient_age_unit", "") or "").lower()
            if patient_age is not None and "year" in age_unit:
                try:
                    age = int(patient_age)
                except (ValueError, TypeError):
                    pass
    details["age"] = age

    # 1. Age >= 60 years: +1.5
    age_criterion = age is not None and age >= 60
    if age_criterion:
        score += 1.5
    details["age_ge_60"] = age_criterion

    # 2. Active cancer: +2
    # Check diagnostic records for cancer-related diagnoses
    cancer_keywords = ["cancer", "carcinoma", "malignancy", "neoplasm", "tumor", "metasta", "lymphoma", "leukemia"]
    active_cancer = False
    diag_rows = data.get("diagnoses", [])
    for diag in diag_rows:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if any(kw in diag_name for kw in cancer_keywords):
            active_cancer = True
            break
    if active_cancer:
        score += 2
    details["active_cancer"] = active_cancer

    # 3. Male with uncontrolled hypertension (systolic >= 140): +1
    # Check if male, has hypertension diagnosis, and systolic >= 140
    has_hypertension = False
    for diag in diag_rows:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        diag_code = (diag.get("diagnosis_code", "") or "")
        if "hypertension" in diag_name or diag_code.startswith("I10"):
            has_hypertension = True
            break

    # Also check admission past medical history
    admission_rows = data.get("admission", [])
    pmh = ""
    if admission_rows:
        pmh = (admission_rows[0].get("past_medical_history", "") or "").lower()
    if "hypertension" in pmh:
        has_hypertension = True

    # Get most recent systolic blood pressure
    max_systolic = None
    vitals_rows = data.get("vitals", [])
    for v in vitals_rows:
        sp = v.get("systolic_pressure")
        if sp is not None:
            try:
                sp_val = float(sp)
                if max_systolic is None or sp_val > max_systolic:
                    max_systolic = sp_val
            except (ValueError, TypeError):
                pass

    uncontrolled_htn = gender.lower() == "male" and has_hypertension and max_systolic is not None and max_systolic >= 140
    if uncontrolled_htn:
        score += 1
    details["male_with_uncontrolled_hypertension"] = uncontrolled_htn
    details["has_hypertension_diagnosis"] = has_hypertension
    details["max_systolic_bp"] = max_systolic

    # 4. Anemia: +1.5
    # Check hemoglobin below normal range OR anemia diagnosis
    has_anemia = False
    hemoglobin_value = None
    hgb_normal_low = None

    lab_rows = data.get("labs", [])
    for lab in lab_rows:
        test_name = (lab.get("test_item_name", "") or "").lower()
        if "hemoglobin" in test_name:
            try:
                hemoglobin_value = float(lab.get("test_result", 0))
                hgb_normal_low = lab.get("normal_low")
                if hgb_normal_low is not None:
                    hgb_normal_low = float(hgb_normal_low)
            except (ValueError, TypeError):
                pass
            break

    # Check by lab value (below normal low)
    if hemoglobin_value is not None and hgb_normal_low is not None:
        if hemoglobin_value < hgb_normal_low:
            has_anemia = True

    # Also check diagnostic records for anemia
    for diag in diag_rows:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if "anemia" in diag_name:
            has_anemia = True
            break

    if has_anemia:
        score += 1.5
    details["anemia"] = has_anemia
    details["hemoglobin_value"] = hemoglobin_value
    details["hemoglobin_normal_low"] = hgb_normal_low

    # 5. History of bleeding: +1.5
    # Check past medical history and diagnostic records
    bleeding_keywords = ["bleeding", "hemorrhage", "haemorrhage", "hematoma", "gi bleed", "melena", "hematemesis"]
    negation_patterns = ["no bleeding", "no prior bleeding", "no history of bleeding", "no bleeding history", "no hemorrhage", "no haemorrhage", "no prior hemorrhage", "no prior major bleeding", "no major bleeding", "no history of major bleeding"]
    history_of_bleeding = False

    if pmh:
        # Check for negation first
        is_negated = any(neg in pmh for neg in negation_patterns)
        # Also check if "no history of" negates a list containing bleeding keywords
        if not is_negated and "no history of" in pmh:
            no_hist_pos = pmh.find("no history of")
            for kw in bleeding_keywords:
                kw_pos = pmh.find(kw)
                if kw_pos >= 0 and kw_pos > no_hist_pos:
                    is_negated = True
                    break
        # Similarly handle "no" preceding a list with bleeding keywords
        if not is_negated:
            for neg_prefix in ["no ", "denies ", "negative for "]:
                neg_pos = pmh.rfind(neg_prefix)
                if neg_pos >= 0:
                    for kw in bleeding_keywords:
                        kw_pos = pmh.find(kw)
                        if kw_pos >= 0 and kw_pos > neg_pos and kw_pos - neg_pos < 150:
                            is_negated = True
                            break
                if is_negated:
                    break
        if not is_negated:
            if any(kw in pmh for kw in bleeding_keywords):
                history_of_bleeding = True

    for diag in diag_rows:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if any(kw in diag_name for kw in bleeding_keywords):
            history_of_bleeding = True
            break

    if history_of_bleeding:
        score += 1.5
    details["history_of_bleeding"] = history_of_bleeding

    # 6. Renal dysfunction (CrCl 30-60 mL/min): +1.5
    # First check for directly reported CrCl or eGFR values
    creatinine_value = None
    direct_crcl = None

    for lab in lab_rows:
        test_name = (lab.get("test_item_name", "") or "").lower()
        # Check for directly reported CrCl or eGFR
        if "creatinine clearance" in test_name or "crcl" in test_name or "egfr" in test_name:
            try:
                val = float(lab.get("test_result", 0))
                if direct_crcl is None:
                    direct_crcl = val
            except (ValueError, TypeError):
                pass
        # Also get serum creatinine if available
        if "creatinine" in test_name and "clearance" not in test_name and "crcl" not in test_name:
            try:
                creatinine_value = float(lab.get("test_result", 0))
            except (ValueError, TypeError):
                pass

    renal_dysfunction = False
    crcl = None

    # Use directly reported CrCl/eGFR if available
    if direct_crcl is not None:
        crcl = direct_crcl
        if 30 <= crcl <= 60:
            renal_dysfunction = True
    # Otherwise estimate CrCl from serum creatinine using Cockcroft-Gault
    elif creatinine_value is not None and age is not None:
        weight_kg = None
        for v in vitals_rows:
            w = v.get("weight")
            if w is not None:
                try:
                    weight_kg = float(w)
                    break
                except (ValueError, TypeError):
                    pass

        if weight_kg is not None:
            crcl = estimate_crcl(creatinine_value, age, weight_kg, gender)
            if 30 <= crcl <= 60:
                renal_dysfunction = True
        else:
            # Fallback: estimate CrCl using ideal body weight when actual weight unavailable
            # For males: IBW = 50 + 0.9 * (height_cm - 152); use 70 kg as default if no height
            ibw = 70.0  # reasonable default for adult male
            if gender.lower() == "female":
                ibw = 57.0  # reasonable default for adult female
            crcl = estimate_crcl(creatinine_value, age, ibw, gender)
            if 30 <= crcl <= 60:
                renal_dysfunction = True

    if renal_dysfunction:
        score += 1.5
    details["renal_dysfunction"] = renal_dysfunction
    details["creatinine"] = creatinine_value
    details["estimated_crcl"] = crcl
    details["direct_crcl_reported"] = direct_crcl

    # Determine risk category
    if score >= 2:
        bleeding_risk = "Elevated"
    else:
        bleeding_risk = "Low"

    result = {
        "vte_bleed_score": score,
        "bleeding_risk": bleeding_risk,
        "details": details,
        "interpretation": (
            "Score >= 2: Elevated bleeding risk. Consider closer monitoring, "
            "careful medication selection, dose adjustment, shorter anticoagulation "
            "duration, managing modifiable risk factors, and evaluating "
            "non-anticoagulant strategies."
            if score >= 2
            else "Score < 2: Low bleeding risk. Pursue anticoagulation therapy "
            "as indicated with routine monitoring."
        ),
    }

    return result


async def main(patient_id: str):
    """Main function to calculate VTE-BLEED Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data from EHR
        data = await fetch_patient_data(patient_id, manager)

        # Calculate VTE-BLEED Score
        result = calculate_vte_bleed_score(data)

        # Output result
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VTE-BLEED Score Calculator")
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
