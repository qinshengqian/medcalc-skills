#!/usr/bin/env python3
"""
ORBIT Bleeding Risk Score for Atrial Fibrillation Calculator

Estimates major bleeding risk in patients with atrial fibrillation.
Components: Age ≥75, Reduced Hemoglobin, Bleeding History,
            Insufficient Kidney Function, Antiplatelet Treatment
"""

import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def extract_sql_result(raw_result):
    """Extract the inner result list from the SQL query response."""
    rows = json.loads(raw_result)
    if not rows or len(rows) == 0:
        return []
    inner = rows[0].get("result", []) if isinstance(rows[0], dict) else rows
    return inner if isinstance(inner, list) else []


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient data needed for ORBIT score."""
    import re
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id, "gender": None, "age": None}

    # First try patient_information table
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date,
                   EXTRACT(YEAR FROM age(CURRENT_DATE, birth_date)) as age
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    inner_result = extract_sql_result(result)
    if inner_result and len(inner_result) > 0:
        row = inner_result[0]
        data["gender"] = row.get("gender", None)
        age_val = row.get("age", None)
        if age_val is not None:
            try:
                data["age"] = float(age_val)
            except (ValueError, TypeError):
                data["age"] = None

    # If age is still None, try extracting from admission_record document_content
    if data["age"] is None:
        result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                AND document_content ILIKE '%year-old%'
                LIMIT 1
                """
            }
        )
        inner_result2 = extract_sql_result(result2)
        if inner_result2 and len(inner_result2) > 0:
            doc = inner_result2[0].get("document_content", "")
            # Try patterns like "78-year-old" or "78 year old" or "age 78"
            match = re.search(r'(\d+)\s*-?\s*year\s*-?\s*old', doc, re.IGNORECASE)
            if match:
                try:
                    data["age"] = float(match.group(1))
                except (ValueError, TypeError):
                    pass

    await manager.cleanup()
    return data


async def query_lab_data(patient_id: str) -> dict:
    """Query laboratory results for hemoglobin, creatinine, eGFR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    lab_data = {"hemoglobin": None, "hemoglobin_unit": None,
                "hematocrit": None, "hematocrit_unit": None,
                "creatinine": None, "creatinine_unit": None,
                "egfr": None, "egfr_unit": None}

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%hemoglobin%'
                 OR test_item_name ILIKE '%hgb%'
                 OR test_item_name ILIKE '%hb%'
                 OR test_item_name ILIKE '%hematocrit%'
                 OR test_item_name ILIKE '%hct%'
                 OR test_item_name ILIKE '%creatinine%'
                 OR test_item_name ILIKE '%eGFR%'
                 OR test_item_name ILIKE '%egfr%'
                 OR test_item_name ILIKE '%glomerular%')
            ORDER BY report_time DESC
            """
        }
    )
    inner_result = extract_sql_result(result)
    for row in inner_result:
        if isinstance(row, dict):
            name = row.get("test_item_name", "").lower()
            val = row.get("test_result", None)
            unit = row.get("unit", "")
            if name and "hemoglobin" in name and lab_data["hemoglobin"] is None:
                try:
                    lab_data["hemoglobin"] = float(val)
                    lab_data["hemoglobin_unit"] = unit
                except (ValueError, TypeError):
                    pass
            elif name and "hematocrit" in name and lab_data["hematocrit"] is None:
                try:
                    lab_data["hematocrit"] = float(val)
                    lab_data["hematocrit_unit"] = unit
                except (ValueError, TypeError):
                    pass
            elif name and "hct" in name and lab_data["hematocrit"] is None:
                try:
                    lab_data["hematocrit"] = float(val)
                    lab_data["hematocrit_unit"] = unit
                except (ValueError, TypeError):
                    pass
            elif name and ("hgb" in name or ("hb" in name and "a1c" not in name)) and lab_data["hemoglobin"] is None:
                try:
                    lab_data["hemoglobin"] = float(val)
                    lab_data["hemoglobin_unit"] = unit
                except (ValueError, TypeError):
                    pass
            elif name and "creatinine" in name and lab_data["creatinine"] is None:
                try:
                    lab_data["creatinine"] = float(val)
                    lab_data["creatinine_unit"] = unit
                except (ValueError, TypeError):
                    pass
            elif name and ("egfr" in name or "glomerular" in name) and lab_data["egfr"] is None:
                try:
                    lab_data["egfr"] = float(val)
                    lab_data["egfr_unit"] = unit
                except (ValueError, TypeError):
                    pass
    await manager.cleanup()
    return lab_data


async def query_bleeding_history(patient_id: str) -> bool:
    """Check diagnostic records for prior bleeding history."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND (diagnosis_name ILIKE '%bleed%'
                 OR diagnosis_name ILIKE '%hemorrhage%'
                 OR diagnosis_name ILIKE '%haemorrhage%'
                 OR diagnosis_name ILIKE '%gastrointestinal%'
                 OR diagnosis_name ILIKE '%intracranial%'
                 OR diagnosis_name ILIKE '%cerebral%'
                 OR diagnosis_name ILIKE '%melena%'
                 OR diagnosis_name ILIKE '%hematemesis%'
                 OR diagnosis_name ILIKE '%epistaxis%'
                 OR diagnosis_name ILIKE '%hematuria%')
            """
        }
    )
    inner_result = extract_sql_result(result)
    has_bleeding = len(inner_result) > 0
    await manager.cleanup()
    return has_bleeding


async def query_antiplatelet_use(patient_id: str) -> bool:
    """Check medication orders for antiplatelet agents."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND (order_name ILIKE '%aspirin%'
                 OR order_name ILIKE '%clopidogrel%'
                 OR order_name ILIKE '%plavix%'
                 OR order_name ILIKE '%ticagrelor%'
                 OR order_name ILIKE '%prasugrel%'
                 OR order_name ILIKE '%dipyridamole%'
                 OR order_name ILIKE '%antiplatelet%'
                 OR order_name ILIKE '%ticlopidine%')
            """
        }
    )
    inner_result = extract_sql_result(result)
    has_antiplatelet = len(inner_result) > 0
    await manager.cleanup()
    return has_antiplatelet


def calculate_orbit_score(age, gender, hemoglobin, hemoglobin_unit,
                          hematocrit, hematocrit_unit,
                          creatinine, creatinine_unit, egfr,
                          has_bleeding_history, on_antiplatelet) -> dict:
    """
    Calculate ORBIT Bleeding Risk Score.

    Components:
    - Age ≥75 years: 2 points
    - Reduced Hemoglobin (Hb <13 g/dL men, <12 g/dL women) OR Hematocrit <36%: 2 points
    - Bleeding History: 2 points
    - Insufficient Kidney Function (eGFR <60 or Cr >2.0): 1 point
    - Treatment with Antiplatelet: 1 point
    """
    score = 0
    details = []

    # Age ≥75
    if age is not None and age >= 75:
        score += 2
        details.append("Age ≥75 years: +2 points")
    elif age is not None:
        details.append(f"Age {int(float(age))} <75 years: +0 points")
    else:
        details.append("Age: data unavailable")

    # Reduced Hemoglobin OR Hematocrit <36%
    anemia_criterion_met = False
    anemia_detail_parts = []
    if hemoglobin is not None:
        if gender and str(gender).lower() == "male":
            hb_threshold = 13.0
        else:
            hb_threshold = 12.0
        if hemoglobin < hb_threshold:
            anemia_criterion_met = True
            anemia_detail_parts.append(f"Hb {hemoglobin} < {hb_threshold} g/dL")
        else:
            anemia_detail_parts.append(f"Hb {hemoglobin} ≥ {hb_threshold} g/dL")
    else:
        anemia_detail_parts.append("Hb: data unavailable")

    if hematocrit is not None:
        if hematocrit < 36:
            anemia_criterion_met = True
            anemia_detail_parts.append(f"Hct {hematocrit}% < 36%")
        else:
            anemia_detail_parts.append(f"Hct {hematocrit}% ≥ 36%")
    else:
        anemia_detail_parts.append("Hct: data unavailable")

    if anemia_criterion_met:
        score += 2
        details.append(f"Reduced Hemoglobin/Hematocrit ({'; '.join(anemia_detail_parts)}): +2 points")
    else:
        details.append(f"No Reduced Hemoglobin/Hematocrit ({'; '.join(anemia_detail_parts)}): +0 points")

    # Bleeding History
    if has_bleeding_history:
        score += 2
        details.append("Bleeding History: +2 points")
    else:
        details.append("No Bleeding History: +0 points")

    # Insufficient Kidney Function (eGFR <60 or Cr >2.0)
    kidney_insufficient = False
    if egfr is not None and egfr < 60:
        kidney_insufficient = True
    if creatinine is not None and creatinine > 2.0:
        kidney_insufficient = True
    if kidney_insufficient:
        score += 1
        kidney_detail = []
        if egfr is not None:
            kidney_detail.append(f"eGFR {egfr}")
        if creatinine is not None:
            kidney_detail.append(f"Cr {creatinine}")
        details.append(f"Insufficient Kidney Function ({', '.join(kidney_detail)}): +1 point")
    else:
        kidney_detail = []
        if egfr is not None:
            kidney_detail.append(f"eGFR {egfr}")
        if creatinine is not None:
            kidney_detail.append(f"Cr {creatinine}")
        if kidney_detail:
            details.append(f"Adequate Kidney Function ({', '.join(kidney_detail)}): +0 points")
        else:
            details.append("Adequate Kidney Function: +0 points")

    # Antiplatelet Treatment
    if on_antiplatelet:
        score += 1
        details.append("Treatment with Antiplatelet: +1 point")
    else:
        details.append("No Antiplatelet Treatment: +0 points")

    # Determine risk category
    if score <= 2:
        risk_category = "Low"
        annual_risk = "~1.5%"
    elif score == 3:
        risk_category = "Intermediate"
        annual_risk = "~3.2%"
    else:
        risk_category = "High"
        annual_risk = "~5.7%"

    return {
        "orbit_score": score,
        "risk_category": risk_category,
        "annual_bleeding_risk": annual_risk,
        "component_details": details
    }


async def main(patient_id: str, age_override=None, gender_override=None,
               hemoglobin_override=None, hematocrit_override=None,
               creatinine_override=None,
               egfr_override=None, bleeding_history_override=None,
               antiplatelet_override=None):
    """Main function to calculate ORBIT score for a given patient."""
    print(f"=== ORBIT Bleeding Risk Score for Atrial Fibrillation ===")
    print(f"Patient ID: {patient_id}\n")

    # Query all required data from EHR
    patient_data = await query_patient_data(patient_id)
    lab_data = await query_lab_data(patient_id)
    has_bleeding = await query_bleeding_history(patient_id)
    on_antiplatelet = await query_antiplatelet_use(patient_id)

    # Apply overrides if provided (clinical scenario data takes precedence)
    age = age_override if age_override is not None else patient_data.get("age")
    gender = gender_override if gender_override is not None else patient_data.get("gender")
    hemoglobin = hemoglobin_override if hemoglobin_override is not None else lab_data.get("hemoglobin")
    hemoglobin_unit = lab_data.get("hemoglobin_unit")
    hematocrit = hematocrit_override if hematocrit_override is not None else lab_data.get("hematocrit")
    hematocrit_unit = lab_data.get("hematocrit_unit")
    creatinine = creatinine_override if creatinine_override is not None else lab_data.get("creatinine")
    creatinine_unit = lab_data.get("creatinine_unit")
    egfr = egfr_override if egfr_override is not None else lab_data.get("egfr")
    egfr_unit = lab_data.get("egfr_unit")

    if bleeding_history_override is not None:
        has_bleeding = bleeding_history_override.lower() == "yes"
    if antiplatelet_override is not None:
        on_antiplatelet = antiplatelet_override.lower() == "yes"

    print("--- Patient Data ---")
    print(f"Age: {age}")
    print(f"Gender: {gender}")
    print(f"Hemoglobin: {hemoglobin} {hemoglobin_unit or ''}")
    print(f"Hematocrit: {hematocrit} {hematocrit_unit or ''}")
    print(f"Creatinine: {creatinine} {creatinine_unit or ''}")
    print(f"eGFR: {egfr} {egfr_unit or ''}")
    print(f"Bleeding History: {'Yes' if has_bleeding else 'No'}")
    print(f"Antiplatelet Use: {'Yes' if on_antiplatelet else 'No'}")

    # Calculate ORBIT score
    result = calculate_orbit_score(
        age=age,
        gender=gender,
        hemoglobin=hemoglobin,
        hemoglobin_unit=hemoglobin_unit,
        hematocrit=hematocrit,
        hematocrit_unit=hematocrit_unit,
        creatinine=creatinine,
        creatinine_unit=creatinine_unit,
        egfr=egfr,
        has_bleeding_history=has_bleeding,
        on_antiplatelet=on_antiplatelet
    )

    print("\n--- ORBIT Score Calculation ---")
    for detail in result["component_details"]:
        print(f"  {detail}")

    print(f"\n--- Result ---")
    print(f"ORBIT Score: {result['orbit_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Estimated Annual Major Bleeding Risk: {result['annual_bleeding_risk']}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ORBIT Bleeding Risk Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--age", type=float, default=None, help="Override age (if not in DB)")
    parser.add_argument("--gender", type=str, default=None, help="Override gender (if not in DB)")
    parser.add_argument("--hemoglobin", type=float, default=None, help="Override hemoglobin g/dL")
    parser.add_argument("--hematocrit", type=float, default=None, help="Override hematocrit %")
    parser.add_argument("--creatinine", type=float, default=None, help="Override creatinine mg/dL")
    parser.add_argument("--egfr", type=float, default=None, help="Override eGFR mL/min/1.73m2")
    parser.add_argument("--bleeding_history", type=str, default=None, choices=["yes", "no"], help="Override bleeding history")
    parser.add_argument("--antiplatelet", type=str, default=None, choices=["yes", "no"], help="Override antiplatelet use")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id, age_override=args.age,
                               gender_override=args.gender,
                               hemoglobin_override=args.hemoglobin,
                               hematocrit_override=args.hematocrit,
                               creatinine_override=args.creatinine,
                               egfr_override=args.egfr,
                               bleeding_history_override=args.bleeding_history,
                               antiplatelet_override=args.antiplatelet))