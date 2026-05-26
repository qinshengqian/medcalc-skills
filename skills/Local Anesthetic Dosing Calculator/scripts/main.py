#!/usr/bin/env python3
"""
Local Anesthetic Dosing Calculator

Calculates the maximum safe dose of local anesthetics for peripheral nerve blocks,
accounting for patient-specific factors including weight, age, renal function,
and hepatic function.

Usage:
    python main.py --patient_id <PATIENT_ID>
    python main.py --patient_id <PATIENT_ID> --anesthetic_type ropivacaine --concentration 0.5
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


# Standard weight-based dosing (mg/kg)
STANDARD_DOSE = {
    "ropivacaine": {"no_epinephrine": 3.0, "with_epinephrine": 3.5},
    "bupivacaine": {"no_epinephrine": 2.0, "with_epinephrine": 2.5},
    "lidocaine": {"no_epinephrine": 4.5, "with_epinephrine": 7.0},
}

# Absolute maximum dose caps (mg)
ABSOLUTE_CAP = {
    "ropivacaine": {"no_epinephrine": 200, "with_epinephrine": 250},
    "bupivacaine": {"no_epinephrine": 150, "with_epinephrine": 200},
    "lidocaine": {"no_epinephrine": 300, "with_epinephrine": 500},
}


def extract_rows(result):
    """Robustly extract SQL result rows from MCP response."""
    # result can be: string, list, or dict
    data = result
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(data, list):
        # Could be the outer wrapper: [{"sql_id": 0, "result": <rows_or_str>}]
        if len(data) > 0 and isinstance(data[0], dict):
            inner = data[0].get("result")
            if inner is None:
                return []
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    return parsed if isinstance(parsed, list) else []
                except (json.JSONDecodeError, TypeError):
                    return []
            # inner could be some other type
            return []
        # Could already be the rows list
        return data

    if isinstance(data, dict):
        inner = data.get("result")
        if inner is None:
            return []
        if isinstance(inner, list):
            return inner
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
                return parsed if isinstance(parsed, list) else []
            except (json.JSONDecodeError, TypeError):
                return []

    return []


def get_age_reduction_factor(age):
    """Apply age-based dose reduction for elderly patients."""
    if age is None or age < 65:
        return 1.0, "No reduction (age < 65)"
    elif 65 <= age <= 74:
        return 0.80, "20% reduction (age 65-74)"
    elif 75 <= age <= 84:
        return 0.70, "30% reduction (age 75-84)"
    else:  # age >= 85
        return 0.60, "40% reduction (age >= 85)"


def get_renal_reduction_factor(egfr):
    """Apply renal impairment dose reduction based on eGFR."""
    if egfr is None:
        return 1.0, "No reduction (eGFR not available, assumed normal)"
    elif egfr >= 60:
        return 1.0, "No reduction (eGFR >= 60)"
    elif 45 <= egfr < 60:
        return 0.85, "15% reduction (eGFR 45-59, CKD Stage 3a)"
    elif 30 <= egfr < 45:
        return 0.75, "25% reduction (eGFR 30-44, CKD Stage 3b)"
    elif 15 <= egfr < 30:
        return 0.65, "35% reduction (eGFR 15-29, CKD Stage 4)"
    else:  # egfr < 15
        return 0.50, "50% reduction (eGFR < 15, CKD Stage 5)"


def get_hepatic_reduction_factor(hepatic_status):
    """Apply hepatic impairment dose reduction."""
    hepatic_lower = hepatic_status.lower() if hepatic_status else "normal"
    if hepatic_lower == "normal" or hepatic_lower == "none":
        return 1.0, "No reduction (normal hepatic function)"
    elif hepatic_lower == "mild":
        return 0.75, "25% reduction (mild hepatic impairment)"
    elif hepatic_lower == "moderate":
        return 0.60, "40% reduction (moderate hepatic impairment)"
    elif hepatic_lower == "severe":
        return 0.50, "50% reduction (severe hepatic impairment)"
    else:
        return 1.0, f"No reduction (unrecognized status: {hepatic_status})"


def calculate_dose(weight_kg, age, egfr, hepatic_status, anesthetic_type, concentration_percent, with_epinephrine):
    """Calculate the maximum safe dose of local anesthetic."""
    anesthetic_key = anesthetic_type.lower()
    if anesthetic_key not in STANDARD_DOSE:
        raise ValueError(f"Unknown anesthetic type: {anesthetic_type}. Must be one of: {list(STANDARD_DOSE.keys())}")

    epi_key = "with_epinephrine" if with_epinephrine else "no_epinephrine"

    # Step 1: Standard weight-based dose
    dose_per_kg = STANDARD_DOSE[anesthetic_key][epi_key]
    standard_max_dose = weight_kg * dose_per_kg

    # Step 2: Apply absolute maximum cap
    absolute_cap = ABSOLUTE_CAP[anesthetic_key][epi_key]
    capped_dose = min(standard_max_dose, absolute_cap)

    # Step 3: Age reduction
    age_factor, age_reason = get_age_reduction_factor(age)

    # Step 4: Renal reduction
    renal_factor, renal_reason = get_renal_reduction_factor(egfr)

    # Step 5: Hepatic reduction
    hepatic_factor, hepatic_reason = get_hepatic_reduction_factor(hepatic_status)

    # Step 6: Calculate adjusted maximum dose
    adjusted_max_dose = capped_dose * age_factor * renal_factor * hepatic_factor

    # Step 7: Calculate maximum volume
    mg_per_ml = concentration_percent * 10  # e.g., 0.5% = 5 mg/mL
    max_volume_ml = adjusted_max_dose / mg_per_ml

    return {
        "anesthetic_type": anesthetic_type,
        "concentration_percent": concentration_percent,
        "with_epinephrine": with_epinephrine,
        "weight_kg": weight_kg,
        "age": age,
        "egfr": egfr,
        "hepatic_status": hepatic_status,
        "dose_per_kg_mg_kg": dose_per_kg,
        "standard_max_dose_mg": round(standard_max_dose, 1),
        "absolute_cap_mg": absolute_cap,
        "capped_dose_mg": round(capped_dose, 1),
        "age_reduction_factor": age_factor,
        "age_reduction_reason": age_reason,
        "renal_reduction_factor": renal_factor,
        "renal_reduction_reason": renal_reason,
        "hepatic_reduction_factor": hepatic_factor,
        "hepatic_reduction_reason": hepatic_reason,
        "adjusted_max_dose_mg": round(adjusted_max_dose, 1),
        "concentration_mg_per_ml": mg_per_ml,
        "max_volume_ml": round(max_volume_ml, 1),
    }


async def get_patient_data(patient_id):
    """Retrieve patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get weight from vital_signs
        weight_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT weight FROM vital_signs 
                    WHERE patient_id = '{patient_id}' 
                    AND weight IS NOT NULL AND weight != '' 
                    ORDER BY measure_time DESC LIMIT 1"""
            }
        )
        weight_rows = extract_rows(weight_result)
        weight_kg = None
        if weight_rows and len(weight_rows) > 0:
            try:
                weight_kg = float(weight_rows[0].get("weight", 0))
            except (ValueError, TypeError):
                pass

        # Get age from examination_report
        age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_age FROM examination_report 
                    WHERE patient_id = '{patient_id}' 
                    AND patient_age IS NOT NULL 
                    ORDER BY report_time DESC LIMIT 1"""
            }
        )
        age_rows = extract_rows(age_result)
        age = None
        if age_rows and len(age_rows) > 0:
            try:
                age = int(age_rows[0].get("patient_age", 0))
            except (ValueError, TypeError):
                pass

        # Get eGFR from laboratory_result
        egfr_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT test_result FROM laboratory_result 
                    WHERE patient_id = '{patient_id}' 
                    AND (test_item_name ILIKE '%eGFR%' OR test_item_name ILIKE '%GFR%')
                    AND is_valid IS NOT FALSE
                    ORDER BY report_time DESC LIMIT 1"""
            }
        )
        egfr_rows = extract_rows(egfr_result)
        egfr = None
        if egfr_rows and len(egfr_rows) > 0:
            try:
                egfr = float(egfr_rows[0].get("test_result", 0))
            except (ValueError, TypeError):
                pass

        # Check for hepatic impairment in diagnostic records
        hepatic_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT diagnosis_name FROM diagnostic_record 
                    WHERE patient_id = '{patient_id}' 
                    AND (diagnosis_name ILIKE '%liver%' OR diagnosis_name ILIKE '%hepatic%' OR diagnosis_name ILIKE '%cirrhosis%')
                    AND is_valid IS NOT FALSE
                    LIMIT 1"""
            }
        )
        hepatic_rows = extract_rows(hepatic_result)
        hepatic_status = "normal"
        if hepatic_rows and len(hepatic_rows) > 0:
            hepatic_status = "mild"  # Default to mild if any liver diagnosis present

        return {
            "weight_kg": weight_kg,
            "age": age,
            "egfr": egfr,
            "hepatic_status": hepatic_status,
        }
    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Local Anesthetic Dosing Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient identifier")
    parser.add_argument("--anesthetic_type", default="ropivacaine", 
                        choices=["ropivacaine", "bupivacaine", "lidocaine"],
                        help="Type of local anesthetic (default: ropivacaine)")
    parser.add_argument("--concentration", type=float, default=0.5,
                        help="Concentration in percent (default: 0.5)")
    parser.add_argument("--with_epinephrine", type=str, default="false",
                        help="Whether epinephrine is added (true/false, default: false)")
    args = parser.parse_args()

    with_epinephrine = args.with_epinephrine.lower() in ("true", "yes", "1")

    # Get patient data
    patient_data = asyncio.run(get_patient_data(args.patient_id))

    if patient_data["weight_kg"] is None:
        print(f"ERROR: Could not retrieve patient weight from EHR for patient {args.patient_id}.")
        sys.exit(1)

    # Calculate dose
    result = calculate_dose(
        weight_kg=patient_data["weight_kg"],
        age=patient_data["age"],
        egfr=patient_data["egfr"],
        hepatic_status=patient_data["hepatic_status"],
        anesthetic_type=args.anesthetic_type,
        concentration_percent=args.concentration,
        with_epinephrine=with_epinephrine,
    )

    # Print results
    print("=" * 60)
    print("LOCAL ANESTHETIC DOSING CALCULATOR")
    print("=" * 60)
    print(f"\nPatient ID: {args.patient_id}")
    print(f"Anesthetic: {result['anesthetic_type'].capitalize()} {result['concentration_percent']}%")
    print(f"With Epinephrine: {result['with_epinephrine']}")
    print(f"\n--- Patient Parameters ---")
    print(f"Weight: {result['weight_kg']} kg")
    print(f"Age: {result['age']} years" if result['age'] else "Age: Not available")
    print(f"eGFR: {result['egfr']} mL/min/1.73m²" if result['egfr'] else "eGFR: Not available")
    print(f"Hepatic Status: {result['hepatic_status'].capitalize()}")
    print(f"\n--- Dose Calculation ---")
    print(f"Step 1: Standard dose = {result['dose_per_kg_mg_kg']} mg/kg × {result['weight_kg']} kg = {result['standard_max_dose_mg']} mg")
    print(f"Step 2: Absolute maximum cap = {result['absolute_cap_mg']} mg")
    print(f"        Capped dose = min({result['standard_max_dose_mg']}, {result['absolute_cap_mg']}) = {result['capped_dose_mg']} mg")
    print(f"\n--- Reduction Factors ---")
    print(f"Step 3: Age reduction: ×{result['age_reduction_factor']} ({result['age_reduction_reason']})")
    print(f"Step 4: Renal reduction: ×{result['renal_reduction_factor']} ({result['renal_reduction_reason']})")
    print(f"Step 5: Hepatic reduction: ×{result['hepatic_reduction_factor']} ({result['hepatic_reduction_reason']})")
    print(f"\n--- Final Result ---")
    print(f"Step 6: Adjusted max dose = {result['capped_dose_mg']} × {result['age_reduction_factor']} × {result['renal_reduction_factor']} × {result['hepatic_reduction_factor']} = {result['adjusted_max_dose_mg']} mg")
    print(f"Step 7: Max volume = {result['adjusted_max_dose_mg']} mg ÷ {result['concentration_mg_per_ml']} mg/mL = {result['max_volume_ml']} mL")
    print(f"\n{'=' * 60}")
    print(f"RESULT: Maximum safe volume of {result['anesthetic_type'].capitalize()} {result['concentration_percent']}% = {result['max_volume_ml']} mL ({result['adjusted_max_dose_mg']} mg)")
    print(f"{'=' * 60}")
    print(f"\n--- Safety Notes ---")
    print("- Monitor for signs of LAST (perioral numbness, metallic taste, tinnitus, seizures)")
    print("- Have lipid emulsion (Intralipid 20%) readily available")
    print("- Start with lowest effective dose and titrate up")


if __name__ == "__main__":
    main()
