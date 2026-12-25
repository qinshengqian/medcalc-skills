#!/usr/bin/env python3
"""
Maternal-Fetal Hemorrhage Rh(D) Immune Globulin Dosage Calculator

Calculates the volume of fetomaternal hemorrhage from Kleihauer-Betke stain
results and determines whether additional Rho(D) immune globulin doses are
needed beyond the standard 300 mcg vial for Rh-negative mothers.
"""

import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL result from MCP execute, handling nested format.

    Expected format: [{"sql_id": 0, "result": [{"col": "val", ...}]}]
    Also handles raw string output that needs parsing.
    Returns the list of row dicts, or empty list on failure.
    """
    try:
        if isinstance(raw_result, dict):
            data = raw_result
        elif isinstance(raw_result, str):
            data = json.loads(raw_result)
        else:
            return []
        # Handle nested format: [{"sql_id": 0, "result": [...]}]
        if isinstance(data, list) and len(data) > 0:
            first = data[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
        # Handle flat format: [{"col": "val", ...}]
        if isinstance(data, list):
            return data
        return []
    except (json.JSONDecodeError, KeyError, TypeError, IndexError):
        return []


def safe_get_float(row, key, default=None):
    """Safely get a float value from a dict row."""
    if not isinstance(row, dict):
        return default
    val = row.get(key)
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def safe_get_str(row, key, default=None):
    """Safely get a string value from a dict row."""
    if not isinstance(row, dict):
        return default
    return row.get(key, default)


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient blood type
    result_blood = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT rh_blood_type, abo_blood_type FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )
    blood_data = parse_sql_result(result_blood)
    rh_type = None
    if blood_data and isinstance(blood_data[0], dict):
        rh_type = blood_data[0].get("rh_blood_type") or blood_data[0].get("abo_blood_type")

    # Query patient weight from vital_signs
    result_weight = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT weight FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL ORDER BY measure_time DESC LIMIT 1"
        }
    )
    weight_data = parse_sql_result(result_weight)
    weight_kg = None
    if weight_data and isinstance(weight_data[0], dict):
        weight_kg = safe_get_float(weight_data[0], "weight")

    # Also try anesthesia_record for weight
    if weight_kg is None:
        result_anes = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT weight FROM anethesia_record WHERE patient_id = '{patient_id}' AND weight IS NOT NULL LIMIT 1"
            }
        )
        anes_data = parse_sql_result(result_anes)
        if anes_data and isinstance(anes_data[0], dict):
            weight_kg = safe_get_float(anes_data[0], "weight")

    # Query Kleihauer-Betke / fetal hemoglobin results
    result_kb = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, reference_range
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (test_item_name ILIKE '%kleihauer%'
                     OR test_item_name ILIKE '%fetal hemoglobin%'
                     OR test_item_name ILIKE '%fetomaternal%'
                     OR test_item_name ILIKE '%FMH%'
                     OR test_item_name ILIKE '%HbF%'
                     OR test_item_name ILIKE '%fetal%cell%'
                     OR test_item_name ILIKE '%fetal rbc%')
                ORDER BY report_time DESC LIMIT 5"""
        }
    )
    kb_data = parse_sql_result(result_kb)
    fetal_cell_pct = None
    kb_reference = None
    fmh_volume_reported = None
    for row in kb_data:
        if not isinstance(row, dict):
            continue
        name = row.get("test_item_name", "").lower()
        if "rbc" in name or "cell" in name or "kleihauer" in name or "hbf" in name:
            val = safe_get_float(row, "test_result")
            if val is not None:
                fetal_cell_pct = val
                kb_reference = row.get("reference_range")
        if "hemorrhage" in name or "fmh" in name:
            val = safe_get_float(row, "test_result")
            if val is not None:
                fmh_volume_reported = val

    # Fallback: query admission_record for missing data
    if weight_kg is None or rh_type is None or fetal_cell_pct is None:
        result_doc = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT document_content FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
            }
        )
        doc_data = parse_sql_result(result_doc)
        if doc_data and isinstance(doc_data[0], dict) and doc_data[0].get("document_content"):
            doc_text = doc_data[0]["document_content"]
            if weight_kg is None:
                bmi_match = re.search(r'BMI\s*(\d+(?:\.\d+)?)', doc_text, re.IGNORECASE)
                bmi_val = float(bmi_match.group(1)) if bmi_match else None
                if bmi_val:
                    height_m = 1.65
                    weight_kg = round(bmi_val * height_m * height_m, 1)
            if rh_type is None:
                if re.search(r'Rh[^a-zA-Z]*negative', doc_text, re.IGNORECASE):
                    rh_type = "Negative"
                elif re.search(r'Rh[^a-zA-Z]*positive', doc_text, re.IGNORECASE):
                    rh_type = "Positive"
                if rh_type is None and re.search(r'Rh\s+immune\s+globulin', doc_text, re.IGNORECASE):
                    rh_type = "Negative (inferred from RhIG administration)"
            if fetal_cell_pct is None:
                frc_match = re.search(r'fetal RBCs\s*(\d+(?:\.\d+)?)\s*%', doc_text, re.IGNORECASE)
                if frc_match:
                    fetal_cell_pct = float(frc_match.group(1))
            if fmh_volume_reported is None:
                fmh_match = re.search(r'FMH\s*[~~]?\s*(\d+(?:\.\d+)?)\s*mL', doc_text, re.IGNORECASE)
                if fmh_match:
                    fmh_volume_reported = float(fmh_match.group(1))

    await manager.cleanup()

    return {
        "rh_blood_type": rh_type,
        "weight_kg": weight_kg,
        "fetal_cell_pct": fetal_cell_pct,
        "kb_reference": kb_reference,
        "fmh_volume_reported": fmh_volume_reported,
    }


def calculate_fmh_rhogam(weight_kg: float, fetal_cell_pct: float) -> dict:
    """Calculate FMH volume and Rho(D) dosage from weight and KB percentage."""
    BLOOD_VOLUME_ML_PER_KG = 85
    STANDARD_VIAL_MCG = 300
    ML_COVERED_PER_VIAL = 30

    maternal_blood_volume_ml = weight_kg * BLOOD_VOLUME_ML_PER_KG
    fmh_volume_ml = (fetal_cell_pct / 100) * maternal_blood_volume_ml
    mcg_per_ml_fetal_blood = STANDARD_VIAL_MCG / ML_COVERED_PER_VIAL
    min_rhogam_mcg = fmh_volume_ml * mcg_per_ml_fetal_blood
    total_vials = math.ceil(fmh_volume_ml / ML_COVERED_PER_VIAL)
    total_vials = max(total_vials, 1)

    if fmh_volume_ml <= ML_COVERED_PER_VIAL:
        additional_vials = 0
        coverage_status = "ADEQUATE - standard single 300 mcg vial provides sufficient coverage"
    else:
        additional_vials = total_vials - 1
        coverage_status = f"INSUFFICIENT - {additional_vials} additional vial(s) required beyond standard dose"

    total_rhogam_mcg = total_vials * STANDARD_VIAL_MCG

    return {
        "maternal_blood_volume_ml": round(maternal_blood_volume_ml, 1),
        "fmh_volume_ml": round(fmh_volume_ml, 1),
        "min_rhogam_mcg": round(min_rhogam_mcg, 2),
        "total_vials": total_vials,
        "additional_vials_needed": additional_vials,
        "total_rhogam_mcg": total_rhogam_mcg,
        "coverage_status": coverage_status,
        "standard_vial_coverage_ml": ML_COVERED_PER_VIAL,
        "blood_volume_per_kg": BLOOD_VOLUME_ML_PER_KG,
    }


def calculate_fmh_rhogam_from_volume(fmh_volume_ml: float) -> dict:
    """Calculate Rho(D) dosage from a known/reported FMH volume."""
    STANDARD_VIAL_MCG = 300
    ML_COVERED_PER_VIAL = 30

    min_rhogam_mcg = fmh_volume_ml * (STANDARD_VIAL_MCG / ML_COVERED_PER_VIAL)
    total_vials = math.ceil(fmh_volume_ml / ML_COVERED_PER_VIAL)
    total_vials = max(total_vials, 1)

    if fmh_volume_ml <= ML_COVERED_PER_VIAL:
        additional_vials = 0
        coverage_status = "ADEQUATE - standard single 300 mcg vial provides sufficient coverage"
    else:
        additional_vials = total_vials - 1
        coverage_status = f"INSUFFICIENT - {additional_vials} additional vial(s) required beyond standard dose"

    total_rhogam_mcg = total_vials * STANDARD_VIAL_MCG

    return {
        "fmh_volume_ml": round(fmh_volume_ml, 1),
        "min_rhogam_mcg": round(min_rhogam_mcg, 2),
        "total_vials": total_vials,
        "additional_vials_needed": additional_vials,
        "total_rhogam_mcg": total_rhogam_mcg,
        "coverage_status": coverage_status,
        "standard_vial_coverage_ml": ML_COVERED_PER_VIAL,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate FMH volume and Rho(D) immune globulin dosage"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID"
    )
    args = parser.parse_args()

    patient_data = await get_patient_data(args.patient_id)

    rh_type = patient_data["rh_blood_type"]
    weight_kg = patient_data["weight_kg"]
    fetal_cell_pct = patient_data["fetal_cell_pct"]
    kb_reference = patient_data["kb_reference"]
    fmh_volume_reported = patient_data.get("fmh_volume_reported")

    print("=" * 60)
    print("Maternal-Fetal Hemorrhage Rho(D) Immune Globulin Dosage")
    print("=" * 60)

    # Validate Rh status
    if rh_type and "negative" not in rh_type.lower():
        print(f"\nPatient Rh status: {rh_type}")
        print("Rho(D) immune globulin is NOT indicated for Rh-positive patients.")
        return

    print(f"\nPatient ID: {args.patient_id}")
    print(f"Rh Status: {rh_type or 'Unknown (RhIG indicated per clinical context)'}")
    print(f"Weight: {weight_kg if weight_kg else 'Not available'} kg")
    if fetal_cell_pct is not None:
        kb_ref_str = f" (reference: {kb_reference})" if kb_reference else ""
        print(f"KB Stain Result: {fetal_cell_pct}% fetal RBCs{kb_ref_str}")
    if fmh_volume_reported is not None:
        print(f"Reported FMH Volume: {fmh_volume_reported} mL fetal whole blood")

    # Determine FMH volume and calculate dosage
    if weight_kg and fetal_cell_pct is not None:
        results = calculate_fmh_rhogam(weight_kg, fetal_cell_pct)
        print(f"\n--- Calculation Results (from maternal weight & KB %) ---")
        print(f"Maternal blood volume (term): {results['maternal_blood_volume_ml']} mL ({weight_kg} kg x {results['blood_volume_per_kg']} mL/kg)")
        print(f"Calculated FMH volume: {results['fmh_volume_ml']} mL fetal whole blood")
        if fmh_volume_reported:
            print(f"Lab-reported FMH volume: {fmh_volume_reported} mL (for comparison)")
    elif fmh_volume_reported is not None:
        results = calculate_fmh_rhogam_from_volume(fmh_volume_reported)
        print(f"\n--- Calculation Results (from reported FMH volume) ---")
        print(f"FMH volume: {results['fmh_volume_ml']} mL fetal whole blood")
    elif fetal_cell_pct is not None:
        print(f"\n--- Assessment ---")
        if fetal_cell_pct <= 0.1:
            print("KB stain result is within normal limits (<=0.1%).")
            print("Standard 300 mcg Rho(D) immune globulin is adequate.")
        else:
            print(f"KB stain shows {fetal_cell_pct}% fetal RBCs (above normal <=0.1%).")
            print("Weight unavailable for FMH volume calculation.")
            print("Recommend: standard 300 mcg dose + clinical correlation.")
        return
    else:
        print("\nInsufficient data: no KB stain results or FMH volume available.")
        return

    if fetal_cell_pct is not None and fetal_cell_pct <= 0.1:
        print(f"\nKB stain result is within normal limits (<=0.1%)")
        print("Standard 300 mcg Rho(D) immune globulin is adequate.")

    print(f"Minimum Rho(D) dose needed: {results['min_rhogam_mcg']} mcg")
    print(f"Standard vial coverage: up to {results['standard_vial_coverage_ml']} mL")
    print(f"\n--- Dosage Recommendation ---")
    print(f"Total vials needed: {results['total_vials']} ({results['total_rhogam_mcg']} mcg)")
    print(f"Additional vials beyond standard dose: {results['additional_vials_needed']}")
    print(f"Coverage status: {results['coverage_status']}")

    if results['additional_vials_needed'] > 0:
        print(f"\nNote: Repeat KB stain 24-48 hours after administration to confirm clearance.")

    print(f"\n--- Summary ---")
    kb_str = f"{fetal_cell_pct}%" if fetal_cell_pct is not None else "N/A"
    print(f"KB stain: {kb_str} | FMH: {results['fmh_volume_ml']} mL | Recommend: {results['total_vials']} vial(s) = {results['total_rhogam_mcg']} mcg Rho(D) IG")


if __name__ == "__main__":
    asyncio.run(main())
