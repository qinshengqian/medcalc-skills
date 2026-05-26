#!/usr/bin/env python3
"""
HAS-BLED Score for Major Bleeding Risk Calculator

Assesses risk of major bleeding in patients on anticoagulation for atrial fibrillation.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def _parse_mcp_result(result) -> list:
    """Parse MCP manager result, which returns JSON string with wrapper [{"sql_id": N, "result": [...]}]."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Extract the 'result' array from the wrapper structure
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            return inner["result"]
    return parsed if isinstance(parsed, list) else []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant patient data from the EHR database."""

    # Get patient demographics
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
    patient_rows = _parse_mcp_result(patient_result)
    patient_info = patient_rows[0] if patient_rows else {}

    # Get patient age from examination_report
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT DISTINCT patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL
            ORDER BY patient_age DESC
            LIMIT 5
            """
        }
    )
    age_rows = _parse_mcp_result(age_result)

    # Get vital signs for blood pressure
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true AND systolic_pressure IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 10
            """
        }
    )
    vitals_rows = _parse_mcp_result(vitals_result)

    # Get laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%eGFR%'
                   OR test_item_name ILIKE '%egfr%' OR test_item_name ILIKE '%hemoglobin%'
                   OR test_item_name ILIKE '%Hb%' OR test_item_name ILIKE '%HB%'
                   OR test_item_name ILIKE '%ALT%' OR test_item_name ILIKE '%AST%'
                   OR test_item_name ILIKE '%bilirubin%' OR test_item_name ILIKE '%INR%'
                   OR test_item_name ILIKE '%prothrombin%' OR test_item_name ILIKE '%platelet%')
            ORDER BY report_time DESC
            """
        }
    )
    lab_rows = _parse_mcp_result(lab_result)

    # Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )
    diag_rows = _parse_mcp_result(diag_result)

    # Get admission record for medical history
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, personal_history
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            LIMIT 3
            """
        }
    )
    admit_rows = _parse_mcp_result(admit_result)

    # Get medication orders
    med_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, drug_flag
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )
    med_rows = _parse_mcp_result(med_result)

    return {
        "patient_info": patient_info,
        "age_rows": age_rows,
        "vitals": vitals_rows,
        "labs": lab_rows,
        "diagnoses": diag_rows,
        "admission": admit_rows,
        "medications": med_rows
    }


def _is_denied(text: str, keyword: str) -> bool:
    """Check if a keyword appears in a denial context in the text."""
    denial_patterns = [
        r'den(?:y|ies|ied|ying)\b.{0,300}' + re.escape(keyword),
        r'no\b.{0,300}' + re.escape(keyword),
        r'negative\s+for\b.{0,200}' + re.escape(keyword),
        r'without\b.{0,200}' + re.escape(keyword),
        r'never\s+(?:had\s+)?(?:a\s+)?' + re.escape(keyword),
    ]
    for pattern in denial_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def determine_age(patient_info: dict, age_rows: list) -> int:
    """Determine patient age."""
    # Try examination_report age
    for row in age_rows:
        age_val = row.get("patient_age")
        age_unit = str(row.get("patient_age_unit", "")).lower()
        if age_val is not None and "year" in age_unit:
            return int(age_val)

    # Try birth_date
    birth_date = patient_info.get("birth_date")
    if birth_date:
        try:
            if isinstance(birth_date, str):
                birth = datetime.strptime(birth_date, "%Y-%m-%d").date()
            else:
                birth = birth_date
            return (datetime.now().date() - birth).days // 365
        except (ValueError, TypeError):
            pass

    return None


def parse_labs(labs: list) -> dict:
    """Parse laboratory results into a structured dict."""
    parsed = {}
    for lab in labs:
        test_name = lab.get("test_item_name", "")
        test_result = lab.get("test_result", "")
        normal_low = lab.get("normal_low")
        normal_high = lab.get("normal_high")
        unit = lab.get("unit", "")
        try:
            val = float(test_result)
        except (ValueError, TypeError):
            val = None
        try:
            n_low = float(normal_low) if normal_low is not None else None
        except (ValueError, TypeError):
            n_low = None
        try:
            n_high = float(normal_high) if normal_high is not None else None
        except (ValueError, TypeError):
            n_high = None
        parsed[test_name] = {"value": val, "unit": unit, "normal_low": n_low, "normal_high": n_high}
    return parsed


def calculate_has_bled(data: dict) -> dict:
    """Calculate the HAS-BLED score."""
    patient_info = data["patient_info"]
    age = determine_age(patient_info, data["age_rows"])
    vitals = data["vitals"]
    labs = parse_labs(data["labs"])
    diagnoses = data["diagnoses"]
    admission_rows = data["admission"]
    medications = data["medications"]

    # Combine admission histories
    pmh_text = " ".join(
        str(row.get("past_medical_history", "") or "") for row in admission_rows
    ).lower()
    ph_text = " ".join(
        str(row.get("personal_history", "") or "") for row in admission_rows
    ).lower()

    components = {
        "H_Hypertension": {"met": False, "detail": ""},
        "A_Abnormal_Renal": {"met": False, "detail": ""},
        "A_Abnormal_Liver": {"met": False, "detail": ""},
        "S_Stroke": {"met": False, "detail": ""},
        "B_Bleeding": {"met": False, "detail": ""},
        "L_Labile_INR": {"met": False, "detail": ""},
        "E_Elderly": {"met": False, "detail": ""},
        "D_Drugs": {"met": False, "detail": ""},
        "D_Drinks": {"met": False, "detail": ""},
    }

    # === H: Hypertension (SBP >160 mmHg) ===
    max_sbp = 0
    bp_readings = []
    for row in vitals:
        sbp_str = str(row.get("systolic_pressure", ""))
        sbp_match = re.search(r'(\d+)', sbp_str)
        if sbp_match:
            sbp_val = int(sbp_match.group(1))
            max_sbp = max(max_sbp, sbp_val)
            dbp_str = str(row.get("diastolic_pressure", ""))
            dbp_match = re.search(r'(\d+)', dbp_str)
            dbp_val = int(dbp_match.group(1)) if dbp_match else 0
            bp_readings.append(f"{sbp_val}/{dbp_val}")

    if max_sbp > 160:
        components["H_Hypertension"]["met"] = True
        components["H_Hypertension"]["detail"] = f"Systolic BP >160 mmHg (max SBP: {max_sbp} mmHg)"
    else:
        components["H_Hypertension"]["detail"] = f"No SBP >160 mmHg (max SBP: {max_sbp} mmHg; readings: {', '.join(bp_readings)})"

    # === A: Abnormal Renal Function ===
    # Criteria: dialysis, renal transplant, or creatinine >= 2.26 mg/dL (200 umol/L)
    creatinine_data = labs.get("Creatinine", {})
    egfr_data = labs.get("eGFR (CKD-EPI)", labs.get("eGFR", {}))
    creatinine_val = creatinine_data.get("value")
    egfr_val = egfr_data.get("value")

    renal_detail_parts = []
    if creatinine_val is not None:
        renal_detail_parts.append(f"Creatinine: {creatinine_val} {creatinine_data.get('unit', '')}")
    if egfr_val is not None:
        renal_detail_parts.append(f"eGFR: {egfr_val} {egfr_data.get('unit', '')}")

    if creatinine_val is not None and creatinine_val >= 2.26:
        components["A_Abnormal_Renal"]["met"] = True
        components["A_Abnormal_Renal"]["detail"] = f"Creatinine >= 2.26 mg/dL ({creatinine_val} mg/dL)"
    elif any(kw in pmh_text for kw in ["dialysis", "renal transplant"]):
        components["A_Abnormal_Renal"]["met"] = True
        components["A_Abnormal_Renal"]["detail"] = "Dialysis or renal transplant in history"
    else:
        detail = "; ".join(renal_detail_parts) if renal_detail_parts else "No renal data"
        components["A_Abnormal_Renal"]["detail"] = f"Renal function not severely impaired ({detail})"

    # === A: Abnormal Liver Function ===
    # Criteria: cirrhosis OR bilirubin >2x ULN with AST/ALT >3x ULN
    ast_data = labs.get("AST", {})
    alt_data = labs.get("ALT", {})
    bilirubin_data = labs.get("Total bilirubin", labs.get("Bilirubin", {}))

    ast_val = ast_data.get("value")
    ast_high = ast_data.get("normal_high")
    alt_val = alt_data.get("value")
    alt_high = alt_data.get("normal_high")
    bilirubin_val = bilirubin_data.get("value")
    bilirubin_high = bilirubin_data.get("normal_high")

    liver_detail_parts = []
    if alt_val is not None:
        liver_detail_parts.append(f"ALT: {alt_val} {alt_data.get('unit', '')}")
    if ast_val is not None:
        liver_detail_parts.append(f"AST: {ast_val} {ast_data.get('unit', '')}")
    if bilirubin_val is not None:
        liver_detail_parts.append(f"Bilirubin: {bilirubin_val} {bilirubin_data.get('unit', '')}")

    liver_abnormal = False
    liver_reasons = []

    # Check for cirrhosis in diagnoses or history
    for diag in diagnoses:
        dname = str(diag.get("diagnosis_name", "")).lower()
        if any(kw in dname for kw in ["cirrhosis", "hepatic failure"]):
            liver_abnormal = True
            liver_reasons.append(f"Cirrhosis/liver disease diagnosis: {diag.get('diagnosis_name', '')}")
        elif "liver disease" in dname and not _is_denied(dname, "liver disease"):
            liver_abnormal = True
            liver_reasons.append(f"Liver disease diagnosis: {diag.get('diagnosis_name', '')}")

    for kw in ["cirrhosis", "hepatic failure"]:
        if kw in pmh_text and not _is_denied(pmh_text, kw):
            liver_abnormal = True
            liver_reasons.append(f"{kw.title()} in history")

    if "liver disease" in pmh_text and not _is_denied(pmh_text, "liver disease"):
        liver_abnormal = True
        liver_reasons.append("Liver disease in history")

    # Check lab criteria: bilirubin >2x ULN AND (AST >3x ULN OR ALT >3x ULN)
    bilirubin_2x = False
    enzymes_3x = False

    if bilirubin_val is not None and bilirubin_high is not None and bilirubin_high > 0:
        if bilirubin_val > 2 * bilirubin_high:
            bilirubin_2x = True
            liver_reasons.append(f"Bilirubin >2x ULN ({bilirubin_val} vs ULN {bilirubin_high})")

    for val, high, name in [(ast_val, ast_high, "AST"), (alt_val, alt_high, "ALT")]:
        if val is not None and high is not None and high > 0:
            if val > 3 * high:
                enzymes_3x = True
                liver_reasons.append(f"{name} >3x ULN ({val} vs ULN {high})")

    if bilirubin_2x and enzymes_3x:
        liver_abnormal = True

    if liver_abnormal:
        components["A_Abnormal_Liver"]["met"] = True
        components["A_Abnormal_Liver"]["detail"] = "; ".join(liver_reasons)
    else:
        detail = "; ".join(liver_detail_parts) if liver_detail_parts else "No liver data"
        components["A_Abnormal_Liver"]["detail"] = f"Liver function not severely impaired ({detail})"

    # === S: Stroke (prior stroke, TIA, or systemic embolism) ===
    stroke_found = False
    stroke_details = []
    for diag in diagnoses:
        dname = str(diag.get("diagnosis_name", "")).lower()
        if re.search(r'\bstroke\b', dname) or re.search(r'\btia\b', dname) or "transient ischemic" in dname or re.search(r'\bembolism\b', dname):
            stroke_found = True
            stroke_details.append(diag.get("diagnosis_name", ""))

    if not stroke_found:
        for kw in ["stroke", "tia", "transient ischemic", "embolism"]:
            if re.search(r'\b' + re.escape(kw) + r'\b', pmh_text):
                if not _is_denied(pmh_text, kw):
                    stroke_found = True
                    stroke_details.append("Stroke/TIA in history")

    if stroke_found:
        components["S_Stroke"]["met"] = True
        components["S_Stroke"]["detail"] = f"Prior stroke/TIA/embolism: {', '.join(stroke_details)}"
    else:
        components["S_Stroke"]["detail"] = "No history of stroke, TIA, or systemic embolism"

    # === B: Bleeding (prior major bleeding or predisposition) ===
    # Per HAS-BLED: "Bleeding" = prior major bleeding OR predisposition to bleeding (anemia)
    bleeding_found = False
    bleeding_details = []
    anemia_found = False
    anemia_details = []

    for diag in diagnoses:
        dname = str(diag.get("diagnosis_name", "")).lower()
        if any(kw in dname for kw in ["bleeding", "hemorrhage", "haemorrhage"]):
            bleeding_found = True
            bleeding_details.append(diag.get("diagnosis_name", ""))
        if any(kw in dname for kw in ["anemia", "anaemia"]):
            anemia_found = True
            anemia_details.append(diag.get("diagnosis_name", ""))

    if not bleeding_found and any(kw in pmh_text for kw in ["bleeding", "hemorrhage", "haemorrhage"]):
        if not _is_denied(pmh_text, "bleeding") and not _is_denied(pmh_text, "hemorrhage"):
            bleeding_found = True
            bleeding_details.append("Bleeding in history")

    # Check for anemia as predisposition to bleeding
    if not anemia_found and any(kw in pmh_text for kw in ["anemia", "anaemia"]):
        if not _is_denied(pmh_text, "anemia") and not _is_denied(pmh_text, "anaemia"):
            anemia_found = True
            anemia_details.append("Anemia in history")

    # Check hemoglobin level for anemia (male <13, female <12 per WHO)
    hb_data = labs.get("Hemoglobin", labs.get("Hb", {}))
    hb_val = hb_data.get("value")
    hb_low = hb_data.get("normal_low")
    gender = patient_info.get("gender", "").lower() if patient_info.get("gender") else ""
    if hb_val is not None and not anemia_found:
        hb_threshold = 13.0 if "male" in gender or gender == "m" else 12.0
        if hb_val < hb_threshold:
            anemia_found = True
            anemia_details.append(f"Hemoglobin {hb_val} g/dL (<{hb_threshold} threshold for {'male' if 'male' in gender or gender == 'm' else 'female'})")
        elif hb_low is not None and hb_val < hb_low:
            anemia_found = True
            anemia_details.append(f"Hemoglobin {hb_val} g/dL (below normal low {hb_low})")

    if bleeding_found:
        components["B_Bleeding"]["met"] = True
        components["B_Bleeding"]["detail"] = f"Prior major bleeding: {', '.join(bleeding_details)}"
    elif anemia_found:
        components["B_Bleeding"]["met"] = True
        components["B_Bleeding"]["detail"] = f"Anemia/predisposition to bleeding: {', '.join(anemia_details)}"
    else:
        components["B_Bleeding"]["detail"] = "No prior major bleeding or anemia identified"

    # === L: Labile INR (only for warfarin users) ===
    warfarin_use = False
    for med in medications:
        med_name = str(med.get("order_name", "")).lower()
        if any(kw in med_name for kw in ["warfarin", "coumadin"]):
            warfarin_use = True

    if "warfarin" in ph_text and not _is_denied(ph_text, "warfarin"):
        warfarin_use = True

    if warfarin_use:
        components["L_Labile_INR"]["detail"] = "On warfarin - INR stability data needs manual review"
    else:
        components["L_Labile_INR"]["detail"] = "Not on warfarin; labile INR criterion not applicable"

    # === E: Elderly (age >65) ===
    if age is not None and age > 65:
        components["E_Elderly"]["met"] = True
        components["E_Elderly"]["detail"] = f"Age {age} (>65 years)"
    elif age is not None:
        components["E_Elderly"]["detail"] = f"Age {age} (<=65 years)"
    else:
        components["E_Elderly"]["detail"] = "Age data not available"

    # === D: Drugs (antiplatelet agents or NSAIDs) ===
    drugs_found = []
    for med in medications:
        med_name = str(med.get("order_name", "")).lower()
        if any(kw in med_name for kw in ["aspirin", "clopidogrel", "ibuprofen", "naproxen",
                                           "diclofenac", "celecoxib", "meloxicam", "ticagrelor",
                                           "prasugrel", "nsaid", "nonsteroidal"]):
            drugs_found.append(med.get("order_name", ""))

    # Check diagnoses for NSAID use
    for diag in diagnoses:
        dname = str(diag.get("diagnosis_name", "")).lower()
        if any(kw in dname for kw in ["nsaid", "nonsteroidal", "non-steroidal"]):
            drugs_found.append(f"NSAID use (diagnosis: {diag.get('diagnosis_name', '')})")

    # Check personal history for NSAID/antiplatelet use
    for kw in ["ibuprofen", "naproxen", "nsaid", "nonsteroidal", "non-steroidal"]:
        if kw in ph_text and not _is_denied(ph_text, kw):
            drugs_found.append(f"NSAID use (from history)")
            break

    for kw in ["aspirin", "clopidogrel"]:
        if kw in ph_text and not _is_denied(ph_text, kw):
            drugs_found.append(f"Antiplatelet use (from history)")
            break

    # Also check for 'antiplatelet' keyword with denial awareness
    if "antiplatelet" in ph_text and not _is_denied(ph_text, "antiplatelet"):
        drugs_found.append(f"Antiplatelet use (from history)")

    if drugs_found:
        components["D_Drugs"]["met"] = True
        # Deduplicate
        unique_drugs = list(dict.fromkeys(drugs_found))
        components["D_Drugs"]["detail"] = f"Concomitant antiplatelet/NSAID use: {', '.join(unique_drugs)}"
    else:
        components["D_Drugs"]["detail"] = "No concomitant antiplatelet or NSAID use identified"

    # === D: Drinks (alcohol >=8 drinks/week) ===
    drinks_per_week = None
    drinks_match = re.search(r'(\d+)\s*drinks?\s*/\s*week', ph_text)
    if drinks_match:
        drinks_per_week = int(drinks_match.group(1))

    if drinks_per_week is not None and drinks_per_week >= 8:
        components["D_Drinks"]["met"] = True
        components["D_Drinks"]["detail"] = f"Alcohol >=8 drinks/week ({drinks_per_week} drinks/week)"
    elif any(kw in ph_text for kw in ["alcohol abuse", "alcoholism", "heavy alcohol"]):
        components["D_Drinks"]["met"] = True
        components["D_Drinks"]["detail"] = "Alcohol abuse/heavy use in history"
    else:
        if drinks_per_week is not None:
            components["D_Drinks"]["detail"] = f"Alcohol <8 drinks/week ({drinks_per_week} drinks/week)"
        elif "alcohol" in ph_text:
            components["D_Drinks"]["detail"] = "Alcohol use mentioned but <8 drinks/week"
        else:
            components["D_Drinks"]["detail"] = "No significant alcohol use identified"

    # === Calculate Total Score ===
    total_score = sum(1 for v in components.values() if v["met"])

    # Determine risk category
    if total_score <= 1:
        risk_category = "Low"
    elif total_score == 2:
        risk_category = "Moderate"
    else:
        risk_category = "High"

    # Identify modifiable factors
    modifiable = []
    if components["H_Hypertension"]["met"]:
        modifiable.append("Hypertension - better BP control")
    if components["D_Drugs"]["met"]:
        modifiable.append("Drugs (NSAIDs/antiplatelets) - consider discontinuing NSAIDs")
    if components["D_Drinks"]["met"]:
        modifiable.append("Alcohol - reduce intake to <8 drinks/week")
    if components["B_Bleeding"]["met"]:
        modifiable.append("Bleeding/Anemia - investigate and treat underlying cause of anemia")
    if components["L_Labile_INR"]["met"]:
        modifiable.append("Labile INR - improve INR control or switch to DOAC")

    # Interpretation
    if risk_category == "Low":
        interpretation = "Low bleeding risk (score 0-1). Anticoagulation generally safe."
    elif risk_category == "Moderate":
        interpretation = "Moderate bleeding risk (score 2). Address modifiable factors; anticoagulation still indicated with caution."
    else:
        interpretation = "High bleeding risk (score >=3). Review and correct modifiable risk factors; do NOT withhold anticoagulation solely based on HAS-BLED score, but optimize modifiable factors before and during anticoagulation."

    return {
        "patient_id": data["patient_info"].get("patient_id", ""),
        "age": age,
        "HAS_BLED_score": total_score,
        "risk_category": risk_category,
        "components": {k: {"met": v["met"], "detail": v["detail"]} for k, v in components.items()},
        "modifiable_factors": modifiable,
        "interpretation": interpretation
    }


async def main(patient_id: str):
    """Main function to compute HAS-BLED score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(patient_id, manager)
        result = calculate_has_bled(data)

        print(f"HAS-BLED Score for patient {patient_id}:")
        print(f"  Age: {result['age']}")
        print()
        print("  Component Breakdown:")
        component_labels = {
            "H_Hypertension": "H - Hypertension (SBP >160 mmHg)",
            "A_Abnormal_Renal": "A - Abnormal Renal Function",
            "A_Abnormal_Liver": "A - Abnormal Liver Function",
            "S_Stroke": "S - Stroke",
            "B_Bleeding": "B - Bleeding",
            "L_Labile_INR": "L - Labile INR",
            "E_Elderly": "E - Elderly (>65 years)",
            "D_Drugs": "D - Drugs (antiplatelet/NSAID)",
            "D_Drinks": "D - Drinks (alcohol >=8/week)",
        }
        for key, label in component_labels.items():
            comp = result["components"][key]
            met_str = "YES (+1)" if comp["met"] else "NO (0)"
            print(f"    {label}: {met_str}")
            print(f"      {comp['detail']}")
        print()
        print(f"  HAS-BLED Score = {result['HAS_BLED_score']} ({result['risk_category']} risk)")
        print()
        if result["modifiable_factors"]:
            print("  Modifiable Risk Factors:")
            for factor in result["modifiable_factors"]:
                print(f"    - {factor}")
            print()
        print(f"  Interpretation: {result['interpretation']}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HAS-BLED Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
