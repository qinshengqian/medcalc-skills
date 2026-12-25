#!/usr/bin/env python3
"""
PERC Rule for Pulmonary Embolism Calculator

The Pulmonary Embolism Rule-Out Criteria (PERC) is a clinical decision rule
used to identify patients at low pretest probability for PE who can safely
have PE ruled out without further diagnostic imaging.

PERC Criteria (8 items per the original Kline et al. 2004 publication):
1. Age >= 50 years
2. Heart rate >= 100 bpm
3. Oxygen saturation < 95% on room air
4. Hemoptysis
5. Recent surgery or immobilization (within 4 weeks)
6. Previous PE or DVT
7. Exogenous estrogen use (oral contraceptives or hormone replacement therapy)
8. Unilateral leg swelling

If ALL 8 criteria are negative -> PERC Negative -> PE can be safely excluded.
If ANY criterion is positive -> PERC Positive -> Further workup needed.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_query_result(raw_result) -> list:
    """Parse the raw query result into a list of row dicts.

    The MCP manager returns a JSON string like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    We need to extract the actual rows from parsed[0]["result"].
    """
    parsed = None
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, list):
        parsed = raw_result
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_val = first_item["result"]
            # If the result is a list of row dicts, return it
            if isinstance(result_val, list):
                return result_val
            # If the result is a string (e.g., "Query executed successfully..."), return empty list
            return []
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient data relevant to PERC Rule."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, pi.birth_date,
                   EXTRACT(YEAR FROM age(CURRENT_DATE, pi.birth_date)) as age
            FROM patient_information pi
            WHERE pi.patient_id = '{patient_id}';
            """
        }
    )
    demographics = parse_query_result(demo_result)

    # Query examination report for age fallback
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT er.patient_age, er.patient_age_unit
            FROM examination_report er
            WHERE er.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )
    exam_report = parse_query_result(exam_result)

    # Query vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vs.heart_rate, vs.pulse, vs.systolic_pressure, vs.diastolic_pressure,
                   vs.temperature, vs.breathe, vs.height, vs.weight
            FROM vital_signs vs
            WHERE vs.patient_id = '{patient_id}'
            ORDER BY vs.measure_time DESC
            LIMIT 1;
            """
        }
    )
    vital_signs = parse_query_result(vs_result)

    # Query admission record
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT ar.chief_complaints, ar.present_illness, ar.past_medical_history,
                   ar.personal_history, ar.physical_examination, ar.admission_diagnosis
            FROM admission_record ar
            WHERE ar.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )
    admission = parse_query_result(admit_result)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT dr.diagnosis_name, dr.diagnosis_class_name
            FROM diagnostic_record dr
            WHERE dr.patient_id = '{patient_id}'
            ORDER BY dr.diagnosis_time DESC
            LIMIT 10;
            """
        }
    )
    diagnostics = parse_query_result(diag_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "exam_report": exam_report,
        "vital_signs": vital_signs,
        "admission": admission,
        "diagnostics": diagnostics
    }


def evaluate_perc_criteria(data: dict) -> dict:
    """
    Evaluate each PERC criterion based on the patient data.

    Returns a dictionary with each criterion, whether it's met, and the overall result.
    """
    criteria = {}

    # ---- Parse demographics ----
    demo_rows = data.get("demographics", [])
    age = None
    gender = None
    if demo_rows and len(demo_rows) > 0:
        age_val = demo_rows[0].get("age")
        if age_val is not None:
            try:
                age = int(float(age_val))
            except (ValueError, TypeError):
                age = None
        gender = demo_rows[0].get("gender", "").lower() if demo_rows[0].get("gender") else None

    # Fallback: try examination_report for age
    if age is None:
        exam_rows = data.get("exam_report", [])
        if exam_rows and len(exam_rows) > 0:
            age_val = exam_rows[0].get("patient_age")
            age_unit = exam_rows[0].get("patient_age_unit", "")
            if age_val is not None:
                try:
                    age_num = int(float(age_val))
                    if age_unit and "year" in age_unit.lower():
                        age = age_num
                except (ValueError, TypeError):
                    pass

    # ---- Parse vital signs ----
    vs_rows = data.get("vital_signs", [])
    heart_rate = None
    if vs_rows and len(vs_rows) > 0:
        hr_val = vs_rows[0].get("heart_rate")
        if hr_val is not None:
            try:
                heart_rate = int(float(hr_val))
            except (ValueError, TypeError):
                heart_rate = None

    # ---- Parse admission record ----
    admit_rows = data.get("admission", [])
    present_illness = ""
    past_medical_history = ""
    physical_examination = ""
    personal_history = ""
    chief_complaints = ""
    if admit_rows and len(admit_rows) > 0:
        present_illness = admit_rows[0].get("present_illness", "") or ""
        past_medical_history = admit_rows[0].get("past_medical_history", "") or ""
        physical_examination = admit_rows[0].get("physical_examination", "") or ""
        personal_history = admit_rows[0].get("personal_history", "") or ""
        chief_complaints = admit_rows[0].get("chief_complaints", "") or ""

    # Combine all text fields for keyword searching
    all_text = f"{chief_complaints} {present_illness} {past_medical_history} {physical_examination} {personal_history}".lower()

    # ===== PERC CRITERIA EVALUATION =====

    # ---- Criterion 1: Age >= 50 ----
    criteria["age_ge_50"] = {
        "description": "Age >= 50 years",
        "value": age,
        "met": age is not None and age >= 50
    }

    # ---- Criterion 2: Heart rate >= 100 bpm ----
    criteria["heart_rate_ge_100"] = {
        "description": "Heart rate >= 100 bpm",
        "value": heart_rate,
        "met": heart_rate is not None and heart_rate >= 100
    }

    # ---- Criterion 3: Oxygen saturation < 95% ----
    oxygen_saturation = None
    spo2_match = re.search(r'spo[₂2]\s*(\d+)', all_text)
    if spo2_match:
        oxygen_saturation = int(spo2_match.group(1))
    else:
        spo2_match2 = re.search(r'o2\s*sat\s*(\d+)', all_text)
        if spo2_match2:
            oxygen_saturation = int(spo2_match2.group(1))
        else:
            spo2_match3 = re.search(r'saturation\s*(\d+)', all_text)
            if spo2_match3:
                oxygen_saturation = int(spo2_match3.group(1))

    criteria["oxygen_sat_lt_95"] = {
        "description": "Oxygen saturation < 95% on room air",
        "value": oxygen_saturation,
        "met": oxygen_saturation is not None and oxygen_saturation < 95
    }

    # ---- Criterion 4: Hemoptysis ----
    hemoptysis_present = False
    if re.search(r'hemoptysis', all_text):
        # Check if hemoptysis is explicitly denied
        # Allow up to 5 words (with optional punctuation) between negation and 'hemoptysis'
        # e.g., "no syncope, hemoptysis" or "no cough or hemoptysis"
        denies_hemoptysis = bool(re.search(r'(denies|deny|no|without)\s+([\w,;]+\s+){0,5}hemoptysis', all_text))
        if not denies_hemoptysis:
            hemoptysis_present = True

    criteria["hemoptysis"] = {
        "description": "Hemoptysis (coughing up blood)",
        "value": hemoptysis_present,
        "met": hemoptysis_present
    }

    # ---- Criterion 5: Recent surgery or immobilization ----
    surgery_present = False
    if re.search(r'surgery|immobili[sz]ation|operation', all_text):
        # Check if surgery/immobilization is explicitly denied
        # Allow up to 8 words between negation and keyword
        # e.g., "denies hemoptysis, recent surgery" or "no recent surgery or immobilization"
        denies_surgery = bool(re.search(
            r'(no|denies|deny|without)\s+([\w,;]+\s+){0,8}(recent\s+)?(surgery|immobili[sz]ation|operation)',
            all_text
        ))
        if not denies_surgery:
            surgery_present = True

    criteria["recent_surgery_or_immobilization"] = {
        "description": "Recent surgery or immobilization (within 4 weeks)",
        "value": surgery_present,
        "met": surgery_present
    }

    # ---- Criterion 6: Previous PE or DVT ----
    vte_present = False
    # Look for explicit prior VTE history (not current admission diagnosis)
    if re.search(r'(prior|previous|history\s+of)\s*(pe|pulmonary\s+embol|dvt|deep\s+vein|vte|venous\s+thromboembol|blood\s+clot|thromboembol)', all_text):
        vte_present = True
    # Check for explicit denial of prior VTE
    # Allow multiple negation words and allow intervening words
    # e.g., "denies...prior vte", "no prior venous thromboembolism", "no history of pe/dvt"
    if re.search(r'(no|denies|deny|without)\s+([\w,;]+\s+){0,8}(prior\s+|history\s+of\s+)?(pe|dvt|vte|venous\s+thromboembol|blood\s+clot|thromboembol)', all_text):
        vte_present = False

    criteria["previous_pe_or_dvt"] = {
        "description": "Previous PE or DVT",
        "value": vte_present,
        "met": vte_present
    }

    # ---- Criterion 7: Exogenous estrogen ----
    estrogen_use = False
    # Check for estrogen, oral contraceptive, hormone replacement, transdermal estrogen
    if re.search(r'estrogen|oral\s+contracept|hormone\s+replacement|hrt|transdermal\s+estrogen|oestrogen', all_text):
        estrogen_use = True
    # Note: Exogenous estrogen criterion only applies to females; for males, this should be False
    if gender and (gender == "male" or gender.startswith("male")):
        estrogen_use = False

    criteria["exogenous_estrogen"] = {
        "description": "Exogenous estrogen use (oral contraceptives or HRT)",
        "value": estrogen_use,
        "met": estrogen_use
    }

    # ---- Criterion 8: Unilateral leg swelling ----
    leg_swelling = False
    if re.search(r'unilateral.*?(leg|calf|lower\s+extremit|limb)', all_text):
        leg_swelling = True
    elif re.search(r'(left|right)\s*(calf|leg|lower\s+extremit|limb).{0,30}(swell|edema)', all_text):
        leg_swelling = True
    elif re.search(r'(calf|leg|lower\s+extremit).{0,30}(swell|edema)', all_text):
        leg_swelling = True
    elif re.search(r'pitting\s+edema', all_text):
        leg_swelling = True
    elif re.search(r'circumference\s+difference', all_text):
        leg_swelling = True
    # Denial checks - multiple patterns to catch various phrasings
    # Pattern 1: "no unilateral swelling" (handles the case where swelling appears before body part)
    if re.search(r'(no|denies|deny|without)\s+unilateral\s+(swell|edema)', all_text):
        leg_swelling = False
    # Pattern 2: negation + body part + swelling (standard order)
    if re.search(r'(no|denies|deny|without)\s+.{0,50}(leg|calf|lower\s+extremit).{0,30}(swell|edema)', all_text):
        leg_swelling = False
    # Pattern 3: negation + swelling + body part (reversed order, e.g. "no swelling of the leg")
    if re.search(r'(no|denies|deny|without)\s+.{0,30}(swell|edema).{0,50}(leg|calf|lower\s+extremit)', all_text):
        leg_swelling = False
    # Pattern 4: "no unilateral" followed by body part keywords (e.g. "no unilateral ... calf/leg")
    if re.search(r'(no|denies|deny|without)\s+unilateral.{0,50}(leg|calf|lower\s+extremit|limb)', all_text):
        leg_swelling = False

    criteria["unilateral_leg_swelling"] = {
        "description": "Unilateral leg swelling",
        "value": leg_swelling,
        "met": leg_swelling
    }

    return criteria


async def calculate_perc(patient_id: str) -> dict:
    """
    Main function to calculate PERC Rule for a given patient.

    Args:
        patient_id: The patient identifier in the EHR system.

    Returns:
        Dictionary with PERC criteria, score, and interpretation.
    """
    # Get patient data from EHR
    data = await get_patient_data(patient_id)

    # Evaluate PERC criteria
    criteria = evaluate_perc_criteria(data)

    # Calculate score
    score = sum(1 for c in criteria.values() if c["met"])

    # Determine result
    perc_negative = score == 0
    if perc_negative:
        interpretation = (
            "PERC NEGATIVE: All 8 PERC criteria are negative. "
            "PE can be safely excluded without further diagnostic imaging. "
            "The probability of PE is <2%."
        )
    else:
        met_criteria = [c["description"] for c in criteria.values() if c["met"]]
        interpretation = (
            f"PERC POSITIVE: {score} of 8 criteria met ({', '.join(met_criteria)}). "
            "PE cannot be safely excluded. Further diagnostic workup is recommended "
            "(e.g., D-dimer, CT pulmonary angiography, or V/Q scan)."
        )

    return {
        "patient_id": patient_id,
        "criteria": criteria,
        "score": score,
        "perc_negative": perc_negative,
        "interpretation": interpretation
    }


def main():
    parser = argparse.ArgumentParser(
        description="PERC Rule for Pulmonary Embolism Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_perc(args.patient_id))

    print("=" * 60)
    print("PERC Rule for Pulmonary Embolism")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print()
    print("Criteria Evaluation:")
    print("-" * 40)
    for key, c in result["criteria"].items():
        status = "POSITIVE" if c["met"] else "Negative"
        print(f"  {c['description']}: {status} (value: {c['value']})")
    print()
    print(f"PERC Score: {result['score']} of 8 criteria met")
    print(f"Result: {'PERC NEGATIVE' if result['perc_negative'] else 'PERC POSITIVE'}")
    print()
    print("Interpretation:")
    print(result["interpretation"])


if __name__ == "__main__":
    main()
