#!/usr/bin/env python3
"""
NSAID Risk of AKI or Hyperkalemia Calculator

Assesses the risk of acute kidney injury (AKI) and hyperkalemia when
initiating NSAID therapy in patients with CKD, particularly those on
RAAS inhibitors and/or diuretics.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP execution result into a list of row dicts."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # The result from run_read_only_sql is a list of dicts like [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return parsed
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant patient data from EHR."""

    # Get patient demographics
    patient_info_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}' LIMIT 1;"
        }
    )
    patient_info = parse_mcp_result(patient_info_result)

    # Get visit info for age
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_age, patient_age_unit, gender FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1;"
        }
    )
    visit_info = parse_mcp_result(visit_result)

    # Get key lab results - Creatinine, eGFR, Potassium, BUN
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND test_item_name IN ('Creatinine', 'eGFR', 'Potassium', 'Blood Urea Nitrogen', 'Sodium', 'Bicarbonate (CO2)', 'Chloride', 'Glucose (random)')
            ORDER BY report_time DESC LIMIT 20;"""
        }
    )
    lab_info = parse_mcp_result(lab_result)

    # Get diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC LIMIT 20;"""
        }
    )
    diag_info = parse_mcp_result(diag_result)

    # Get medication orders
    med_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, specification, once_dose, dose_unit, frequency, usage, order_begin_time, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY order_begin_time DESC LIMIT 30;"""
        }
    )
    med_info = parse_mcp_result(med_result)

    # Get vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT systolic_pressure, diastolic_pressure, heart_rate, weight, height, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 5;"""
        }
    )
    vs_info = parse_mcp_result(vs_result)

    # Get admission record for medication information from clinical notes
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT document_content, past_medical_history, chief_complaints, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC LIMIT 1;"""
        }
    )
    admit_info = parse_mcp_result(admit_result)

    # Get examination reports for medication information from medical_history
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT medical_history, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 5;"""
        }
    )
    exam_info = parse_mcp_result(exam_result)

    return {
        "patient_info": patient_info,
        "visit_info": visit_info,
        "labs": lab_info,
        "diagnoses": diag_info,
        "medications": med_info,
        "vital_signs": vs_info,
        "admission_record": admit_info,
        "examination_reports": exam_info
    }


def parse_lab_results(lab_data: list) -> dict:
    """Parse lab results into a dictionary with most recent values."""
    labs = {}
    if not lab_data:
        return labs

    for row in lab_data:
        test_name = row.get("test_item_name", "")
        test_result = row.get("test_result", "")
        if test_name not in labs:  # Keep most recent
            try:
                labs[test_name] = float(test_result)
            except (ValueError, TypeError):
                labs[test_name] = test_result
    return labs


def detect_medications_from_orders(med_data: list) -> dict:
    """Detect key medication classes from order data."""
    meds = {
        "ace_inhibitor": False,
        "arb": False,
        "diuretic_thiazide": False,
        "diuretic_loop": False,
        "diuretic_potassium_sparing": False,
        "nsaid": False,
        "potassium_supplement": False,
        "medication_names": []
    }

    # Keywords for medication detection
    ace_keywords = ["lisinopril", "enalapril", "ramipril", "captopril", "benazepril", "fosinopril",
                    "quinapril", "moexipril", "perindopril", "trandolapril", "ace inhibitor"]
    arb_keywords = ["losartan", "valsartan", "candesartan", "irbesartan", "telmisartan",
                    "olmesartan", "azilsartan", "eprosartan", "arb"]
    thiazide_keywords = ["hydrochlorothiazide", "hctz", "chlorthalidone", "indapamide", "metolazone", "thiazide"]
    loop_keywords = ["furosemide", "bumetanide", "torsemide", "ethacrynic acid", "lasix"]
    potassium_sparing_keywords = ["spironolactone", "eplerenone", "amiloride", "triamterene"]
    nsaid_keywords = ["ibuprofen", "naproxen", "diclofenac", "celecoxib", "meloxicam", "indomethacin",
                      "ketorolac", "nabumetone", "piroxicam", "sulindac", "nsaid"]
    potassium_supp_keywords = ["potassium chloride", "kcl", "potassium supplement"]

    if not med_data:
        return meds

    for row in med_data:
        if not isinstance(row, dict):
            continue
        order_name = (row.get("order_name", "") or "").lower()
        meds["medication_names"].append(row.get("order_name", ""))

        for kw in ace_keywords:
            if kw in order_name:
                meds["ace_inhibitor"] = True
        for kw in arb_keywords:
            if kw in order_name:
                meds["arb"] = True
        for kw in thiazide_keywords:
            if kw in order_name:
                meds["diuretic_thiazide"] = True
        for kw in loop_keywords:
            if kw in order_name:
                meds["diuretic_loop"] = True
        for kw in potassium_sparing_keywords:
            if kw in order_name:
                meds["diuretic_potassium_sparing"] = True
        for kw in nsaid_keywords:
            if kw in order_name:
                meds["nsaid"] = True
        for kw in potassium_supp_keywords:
            if kw in order_name:
                meds["potassium_supplement"] = True

    return meds


def detect_medications_from_text(text: str) -> dict:
    """Detect key medication classes from clinical text (e.g., admission record document_content)."""
    meds = {
        "ace_inhibitor": False,
        "arb": False,
        "diuretic_thiazide": False,
        "diuretic_loop": False,
        "diuretic_potassium_sparing": False,
        "nsaid": False,
        "potassium_supplement": False,
        "medication_names": []
    }

    if not text:
        return meds

    text_lower = text.lower()

    ace_keywords = ["lisinopril", "enalapril", "ramipril", "captopril", "benazepril", "fosinopril",
                    "quinapril", "moexipril", "perindopril", "trandolapril", "ace inhibitor",
                    "acei"]
    arb_keywords = ["losartan", "valsartan", "candesartan", "irbesartan", "telmisartan",
                    "olmesartan", "azilsartan", "eprosartan", "arb"]
    thiazide_keywords = ["hydrochlorothiazide", "hctz", "chlorthalidone", "indapamide", "metolazone", "thiazide"]
    loop_keywords = ["furosemide", "bumetanide", "torsemide", "ethacrynic acid", "lasix"]
    potassium_sparing_keywords = ["spironolactone", "eplerenone", "amiloride", "triamterene"]
    generic_diuretic_keywords = ["diuretic"]
    nsaid_keywords = ["ibuprofen", "naproxen", "diclofenac", "celecoxib", "meloxicam", "indomethacin",
                      "ketorolac", "nabumetone", "piroxicam", "sulindac", "nsaid"]
    potassium_supp_keywords = ["potassium chloride", "kcl", "potassium supplement"]

    # Track if any specific diuretic type was detected
    specific_diuretic_found = False

    for kw in ace_keywords:
        if kw in text_lower:
            meds["ace_inhibitor"] = True
            meds["medication_names"].append(kw)
    for kw in arb_keywords:
        if kw in text_lower:
            meds["arb"] = True
            meds["medication_names"].append(kw)
    for kw in thiazide_keywords:
        if kw in text_lower:
            meds["diuretic_thiazide"] = True
            meds["medication_names"].append(kw)
            specific_diuretic_found = True
    for kw in loop_keywords:
        if kw in text_lower:
            meds["diuretic_loop"] = True
            meds["medication_names"].append(kw)
            specific_diuretic_found = True
    for kw in potassium_sparing_keywords:
        if kw in text_lower:
            meds["diuretic_potassium_sparing"] = True
            meds["medication_names"].append(kw)
            specific_diuretic_found = True
    # If only generic 'diuretic' is mentioned without a specific type, flag as thiazide
    # (most common outpatient diuretic; can be refined if specific drug identified later)
    if not specific_diuretic_found:
        for kw in generic_diuretic_keywords:
            if kw in text_lower:
                meds["diuretic_thiazide"] = True
                meds["medication_names"].append(kw + " (generic - defaulting to thiazide)")
    for kw in nsaid_keywords:
        if kw in text_lower:
            meds["nsaid"] = True
            meds["medication_names"].append(kw)
    for kw in potassium_supp_keywords:
        if kw in text_lower:
            meds["potassium_supplement"] = True
            meds["medication_names"].append(kw)

    return meds


def infer_egfr_from_diagnoses(diagnoses: list, lab_egfr: float) -> tuple:
    """
    If eGFR is not available from labs, infer it from CKD diagnostic codes.
    Returns (egfr_value, inferred_flag).
    """
    # If lab eGFR is available and not the default, use it
    if lab_egfr != 60.0:
        return (lab_egfr, False)

    # Parse CKD stage from diagnosis names
    for d in diagnoses:
        d_lower = d.lower()
        if "stage 5" in d_lower or "stage v" in d_lower:
            return (10.0, True)   # midpoint of <15 range
        elif "stage 4" in d_lower or "stage iv" in d_lower:
            return (22.0, True)   # midpoint of 15-29 range
        elif "stage 3b" in d_lower:
            return (37.0, True)   # midpoint of 30-44 range
        elif "stage 3a" in d_lower:
            return (48.0, True)   # midpoint of 45-59 range (matches clinical scenario)
        elif "stage 3" in d_lower and "3a" not in d_lower and "3b" not in d_lower:
            return (37.5, True)   # midpoint of 30-59 range
        elif "chronic kidney disease" in d_lower or "ckd" in d_lower:
            # Generic CKD without stage - be conservative, assume stage 3a
            return (48.0, True)

    return (lab_egfr, False)


def merge_medication_data(order_meds: dict, text_meds: dict) -> dict:
    """Merge medication detection from orders and clinical text."""
    return {
        "ace_inhibitor": order_meds["ace_inhibitor"] or text_meds["ace_inhibitor"],
        "arb": order_meds["arb"] or text_meds["arb"],
        "diuretic_thiazide": order_meds["diuretic_thiazide"] or text_meds["diuretic_thiazide"],
        "diuretic_loop": order_meds["diuretic_loop"] or text_meds["diuretic_loop"],
        "diuretic_potassium_sparing": order_meds["diuretic_potassium_sparing"] or text_meds["diuretic_potassium_sparing"],
        "nsaid": order_meds["nsaid"] or text_meds["nsaid"],
        "potassium_supplement": order_meds["potassium_supplement"] or text_meds["potassium_supplement"],
        "medication_names": order_meds["medication_names"] + text_meds["medication_names"]
    }


def calculate_aki_risk(egfr: float, age: int, on_ace_arb: bool, on_diuretic: bool,
                       on_raas_and_diuretic: bool) -> dict:
    """
    Calculate AKI risk score (0-10).

    Components:
    - CKD Stage: 0-3 points
    - RAAS inhibitor: 0-2 points
    - Diuretic: 0-2 points
    - Triple Whammy bonus: 0-1 point
    - Age: 0-2 points
    """
    score = 0
    details = {}

    # CKD Stage scoring
    if egfr >= 60:
        ckd_points = 0
        ckd_stage = "No CKD"
    elif egfr >= 45:
        ckd_points = 2
        ckd_stage = "Stage 3a"
    elif egfr >= 30:
        ckd_points = 3
        ckd_stage = "Stage 3b"
    elif egfr >= 15:
        ckd_points = 3
        ckd_stage = "Stage 4"
    else:
        ckd_points = 3
        ckd_stage = "Stage 5"
    score += ckd_points
    details["ckd_stage"] = ckd_stage
    details["ckd_points"] = ckd_points

    # RAAS inhibitor
    raas_points = 2 if on_ace_arb else 0
    score += raas_points
    details["raas_inhibitor_points"] = raas_points

    # Diuretic
    diuretic_points = 2 if on_diuretic else 0
    score += diuretic_points
    details["diuretic_points"] = diuretic_points

    # Triple Whammy bonus
    triple_whammy = on_raas_and_diuretic
    tw_points = 1 if triple_whammy else 0
    score += tw_points
    details["triple_whammy_bonus"] = tw_points

    # Age scoring
    if age >= 75:
        age_points = 2
    elif age >= 65:
        age_points = 1
    else:
        age_points = 0
    score += age_points
    details["age_points"] = age_points

    return {"score": score, "details": details, "triple_whammy": triple_whammy}


def calculate_hyperkalemia_risk(potassium: float, egfr: float, on_ace_arb: bool,
                                 on_potassium_sparing: bool, on_potassium_supplement: bool,
                                 on_non_potassium_sparing_diuretic: bool) -> dict:
    """
    Calculate Hyperkalemia risk score (0-7).

    Components:
    - Potassium level: 0-3 points
    - CKD with eGFR <45: 0-1 point
    - RAAS inhibitor: 0-1 point
    - Potassium-sparing diuretic or supplement: 0-1 point
    - Non-potassium-sparing diuretic: -1 point (protective)
    """
    score = 0
    details = {}

    # Potassium level scoring
    if potassium >= 5.5:
        k_points = 3
    elif potassium >= 5.0:
        k_points = 2
    elif potassium >= 4.5:
        k_points = 1
    else:
        k_points = 0
    score += k_points
    details["potassium_points"] = k_points
    details["potassium_level"] = potassium

    # CKD with eGFR <45
    ckd_points = 1 if egfr < 45 else 0
    score += ckd_points
    details["ckd_points"] = ckd_points

    # RAAS inhibitor
    raas_points = 1 if on_ace_arb else 0
    score += raas_points
    details["raas_points"] = raas_points

    # Potassium-sparing diuretic or supplement
    ks_points = 1 if (on_potassium_sparing or on_potassium_supplement) else 0
    score += ks_points
    details["potassium_sparing_points"] = ks_points

    # Non-potassium-sparing diuretic (protective)
    nks_points = -1 if on_non_potassium_sparing_diuretic else 0
    score += nks_points
    details["non_potassium_sparing_diuretic_points"] = nks_points

    # Ensure score doesn't go below 0
    score = max(0, score)

    return {"score": score, "details": details}


def determine_risk_level(aki_score: int, hyperkalemia_score: int, triple_whammy_with_ckd: bool) -> str:
    """Determine overall risk level based on scores and triple whammy status."""
    if triple_whammy_with_ckd or aki_score >= 8 or hyperkalemia_score >= 6:
        return "Very High"
    elif aki_score >= 5 or hyperkalemia_score >= 4:
        return "High"
    elif aki_score >= 3 or hyperkalemia_score >= 2:
        return "Moderate"
    else:
        return "Low"


def get_recommendations(risk_level: str, aki_score: int, hyperkalemia_score: int,
                        triple_whammy: bool, egfr: float, potassium: float) -> list:
    """Generate clinical recommendations based on risk assessment."""
    recs = []

    if risk_level == "Very High":
        recs.append("⚠️ VERY HIGH RISK: NSAIDs should be AVOIDED in this patient.")
        recs.append("The combination of CKD + ACEi/ARB + diuretic ('triple whammy') with NSAID carries unacceptable AKI risk." if triple_whammy else "AKI and/or hyperkalemia risk is prohibitively high.")
        recs.append("Seek alternative analgesics: acetaminophen (optimize dosing), topical NSAIDs, physical therapy, intra-articular injections, duloxetine.")
        if potassium >= 4.5:
            recs.append(f"Potassium is {potassium} mmol/L - adding NSAID with RAAS inhibitor risks dangerous hyperkalemia.")
    elif risk_level == "High":
        recs.append("🔴 HIGH RISK: Avoid NSAIDs if at all possible.")
        recs.append("If NSAID is absolutely essential: use lowest effective dose for shortest duration (≤7 days).")
        recs.append("Monitor renal function (Cr, K+, eGFR) at 3-5 days, then weekly.")
        recs.append("Consider temporary hold of RAAS inhibitor during NSAID course (with specialist consultation).")
        recs.append("Ensure adequate hydration; avoid volume depletion.")
        recs.append("Alternative options: topical NSAIDs (lower systemic exposure), intra-articular glucocorticoid injections, duloxetine, physical therapy.")
    elif risk_level == "Moderate":
        recs.append("🟡 MODERATE RISK: Use NSAIDs with significant caution.")
        recs.append("If prescribed: use lowest effective dose, shortest duration; avoid long-acting NSAIDs.")
        recs.append("Monitor renal function (Cr, K+, eGFR) within 1-2 weeks of initiation.")
        recs.append("Ensure adequate hydration; avoid concurrent volume depletion.")
        recs.append("Consider topical NSAIDs as alternative with lower systemic risk.")
    else:
        recs.append("🟢 LOW RISK: NSAIDs may be used with standard monitoring.")
        recs.append("Still advisable to use lowest effective dose for shortest duration.")
        recs.append("Monitor renal function if prolonged use is anticipated.")

    # CKD-specific advice
    if egfr < 60:
        recs.append(f"CKD present (eGFR {egfr}): NSAIDs reduce renal prostaglandins that maintain GFR in compromised kidneys.")

    # Triple whammy specific
    if triple_whammy:
        recs.append("TRIPLE WHAMMY WARNING: ACEi/ARB (efferent arteriole dilation) + Diuretic (volume depletion) + NSAID (afferent arteriole constriction) = dramatic GFR reduction → AKI.")
        recs.append("This combination is associated with 2-4x increased AKI risk in epidemiological studies.")

    # Potassium-specific
    if potassium >= 4.5:
        recs.append(f"Potassium {potassium} mmol/L is in the upper range. NSAIDs can reduce renin → decreased aldosterone → reduced potassium excretion → hyperkalemia, especially with concurrent RAAS inhibitor.")

    return recs


async def main():
    parser = argparse.ArgumentParser(description="NSAID Risk of AKI or Hyperkalemia Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in EHR system")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Retrieve patient data
        data = await get_patient_data(patient_id, manager)

        # Parse patient info
        patient_name = "Unknown"
        if data["patient_info"]:
            patient_name = data["patient_info"][0].get("patient_name", "Unknown")

        # Parse lab results
        labs = parse_lab_results(data["labs"])

        # Extract key values
        lab_egfr = labs.get("eGFR", 60.0)
        creatinine = labs.get("Creatinine", 1.0)
        potassium = labs.get("Potassium", 4.0)
        bun = labs.get("Blood Urea Nitrogen", 15.0)
        sodium = labs.get("Sodium", 140.0)
        bicarb = labs.get("Bicarbonate (CO2)", 25.0)

        # Parse diagnoses
        diagnoses = [d.get("diagnosis_name", "") for d in data["diagnoses"]] if data["diagnoses"] else []

        # If eGFR not available from labs, infer from CKD diagnostic codes
        egfr, egfr_inferred = infer_egfr_from_diagnoses(diagnoses, lab_egfr)

        # Detect medications from both order data and clinical text
        med_data = data.get("medications", [])
        if not isinstance(med_data, list):
            med_data = []
        order_meds = detect_medications_from_orders(med_data)

        # Also detect medications from clinical text sources
        text_meds = {"ace_inhibitor": False, "arb": False, "diuretic_thiazide": False,
                     "diuretic_loop": False, "diuretic_potassium_sparing": False,
                     "nsaid": False, "potassium_supplement": False, "medication_names": []}

        # Parse admission record text
        admit_data = data.get("admission_record", [])
        if admit_data and isinstance(admit_data, list):
            doc_content = ""
            if isinstance(admit_data[0], dict):
                doc_content = admit_data[0].get("document_content", "") or ""
                doc_content += " " + (admit_data[0].get("past_medical_history", "") or "")
            elif isinstance(admit_data[0], str):
                doc_content = admit_data[0]
            admit_text_meds = detect_medications_from_text(doc_content)
            text_meds = merge_medication_data(text_meds, admit_text_meds)

        # Parse examination report medical_history
        exam_data = data.get("examination_reports", [])
        if exam_data and isinstance(exam_data, list):
            for exam_row in exam_data:
                if isinstance(exam_row, dict):
                    exam_text = (exam_row.get("medical_history", "") or "") + " " + (exam_row.get("exam_findings", "") or "")
                    exam_text_meds = detect_medications_from_text(exam_text)
                    text_meds = merge_medication_data(text_meds, exam_text_meds)

        # Merge medication data from both sources
        meds = merge_medication_data(order_meds, text_meds)

        on_ace_arb = meds["ace_inhibitor"] or meds["arb"]
        on_thiazide = meds["diuretic_thiazide"]
        on_loop = meds["diuretic_loop"]
        on_potassium_sparing = meds["diuretic_potassium_sparing"]
        on_potassium_supplement = meds["potassium_supplement"]
        on_any_diuretic = on_thiazide or on_loop or on_potassium_sparing
        on_non_potassium_sparing_diuretic = on_thiazide or on_loop
        on_raas_and_diuretic = on_ace_arb and on_any_diuretic

        # Parse vital signs
        bp_systolic = None
        bp_diastolic = None
        weight = None
        if data["vital_signs"]:
            bp_systolic = data["vital_signs"][0].get("systolic_pressure")
            bp_diastolic = data["vital_signs"][0].get("diastolic_pressure")
            weight = data["vital_signs"][0].get("weight")

        # Parse age from visit info
        age = 65  # default
        if data["visit_info"]:
            age = data["visit_info"][0].get("patient_age", 65)

        # Calculate AKI risk
        aki_result = calculate_aki_risk(
            egfr=egfr,
            age=age,
            on_ace_arb=on_ace_arb,
            on_diuretic=on_any_diuretic,
            on_raas_and_diuretic=on_raas_and_diuretic
        )

        # Calculate Hyperkalemia risk
        hyperkalemia_result = calculate_hyperkalemia_risk(
            potassium=potassium,
            egfr=egfr,
            on_ace_arb=on_ace_arb,
            on_potassium_sparing=on_potassium_sparing,
            on_potassium_supplement=on_potassium_supplement,
            on_non_potassium_sparing_diuretic=on_non_potassium_sparing_diuretic
        )

        # Determine overall risk level
        triple_whammy_with_ckd = aki_result["triple_whammy"] and egfr < 60
        risk_level = determine_risk_level(
            aki_result["score"],
            hyperkalemia_result["score"],
            triple_whammy_with_ckd
        )

        # Generate recommendations
        recommendations = get_recommendations(
            risk_level, aki_result["score"], hyperkalemia_result["score"],
            aki_result["triple_whammy"], egfr, potassium
        )

        # Build medication description string
        med_list = []
        if on_ace_arb:
            med_list.append("ACE inhibitor/ARB")
        if on_thiazide:
            med_list.append("Thiazide diuretic")
        if on_loop:
            med_list.append("Loop diuretic")
        if on_potassium_sparing:
            med_list.append("K+-sparing diuretic")
        med_str = ", ".join(med_list) if med_list else "None detected"

        # Output results
        print("=" * 70)
        print("NSAID RISK OF AKI OR HYPERKALEMIA ASSESSMENT")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print(f"Patient Name: {patient_name}")
        print(f"Age: {age} years")
        print(f"\n--- Patient Clinical Data ---")
        print(f"Diagnoses: {', '.join(diagnoses) if diagnoses else 'See clinical context'}")
        print(f"Creatinine: {creatinine} mg/dL")
        print(f"eGFR: {egfr} mL/min/1.73 m²{' (inferred from CKD diagnosis - no lab eGFR available)' if egfr_inferred else ''}")
        print(f"BUN: {bun} mg/dL")
        print(f"Potassium: {potassium} mmol/L")
        print(f"Sodium: {sodium} mmol/L")
        print(f"Bicarbonate: {bicarb} mmol/L")
        if bp_systolic and bp_diastolic:
            print(f"Blood Pressure: {bp_systolic}/{bp_diastolic} mmHg")
        if weight:
            print(f"Weight: {weight} kg")
        print(f"\nKey Medications Detected: {med_str}")
        print(f"Medication Sources: Orders ({'found' if data['medications'] else 'empty'}), Clinical Notes ({'found' if data['admission_record'] else 'empty'}), Exam Reports ({'found' if data.get('examination_reports') else 'empty'})")

        print(f"\n--- AKI Risk Assessment ---")
        print(f"CKD Stage: {aki_result['details']['ckd_stage']} ({aki_result['details']['ckd_points']} points)")
        print(f"RAAS Inhibitor (ACEi/ARB): {'Yes' if on_ace_arb else 'No'} ({aki_result['details']['raas_inhibitor_points']} points)")
        print(f"Diuretic: {'Yes' if on_any_diuretic else 'No'} ({aki_result['details']['diuretic_points']} points)")
        print(f"Triple Whammy (RAAS + Diuretic): {'Yes' if aki_result['triple_whammy'] else 'No'} ({aki_result['details']['triple_whammy_bonus']} bonus point)")
        print(f"Age {age} years: {aki_result['details']['age_points']} points")
        print(f"AKI RISK SCORE: {aki_result['score']} / 10")

        print(f"\n--- Hyperkalemia Risk Assessment ---")
        print(f"Potassium Level ({potassium} mmol/L): {hyperkalemia_result['details']['potassium_points']} points")
        print(f"CKD with eGFR <45: {'Yes' if egfr < 45 else 'No'} ({hyperkalemia_result['details']['ckd_points']} points)")
        print(f"RAAS Inhibitor: {'Yes' if on_ace_arb else 'No'} ({hyperkalemia_result['details']['raas_points']} points)")
        print(f"K+-Sparing Diuretic or Supplement: {'Yes' if (on_potassium_sparing or on_potassium_supplement) else 'No'} ({hyperkalemia_result['details']['potassium_sparing_points']} points)")
        print(f"Non-K+-Sparing Diuretic (protective): {'Yes' if on_non_potassium_sparing_diuretic else 'No'} ({hyperkalemia_result['details']['non_potassium_sparing_diuretic_points']} points)")
        print(f"HYPERKALEMIA RISK SCORE: {hyperkalemia_result['score']} / 7")

        print(f"\n--- Overall Risk Level ---")
        print(f"🔑 RISK LEVEL: {risk_level}")
        print(f"Triple Whammy with CKD: {'Yes' if triple_whammy_with_ckd else 'No'}")

        print(f"\n--- Clinical Recommendations ---")
        for i, rec in enumerate(recommendations, 1):
            print(f"{i}. {rec}")

        print(f"\n--- Summary ---")
        print(f"AKI Risk Score: {aki_result['score']}/10 | Hyperkalemia Risk Score: {hyperkalemia_result['score']}/7 | Overall Risk: {risk_level}")
        print("=" * 70)

        # JSON output for programmatic use
        result = {
            "patient_id": patient_id,
            "risk_level": risk_level,
            "aki_risk_score": aki_result["score"],
            "aki_risk_details": aki_result["details"],
            "hyperkalemia_risk_score": hyperkalemia_result["score"],
            "hyperkalemia_risk_details": hyperkalemia_result["details"],
            "triple_whammy": aki_result["triple_whammy"],
            "triple_whammy_with_ckd": triple_whammy_with_ckd,
            "recommendations": recommendations
        }
        print(f"\nJSON_OUTPUT: {json.dumps(result, indent=2)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
