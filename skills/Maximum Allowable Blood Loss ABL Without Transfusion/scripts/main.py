#!/usr/bin/env python3
"""
Maximum Allowable Blood Loss (ABL) Without Transfusion Calculator

Calculates the maximum allowable blood loss before transfusion is required
using either the Gross formula (hematocrit-based) or the Bourke-Smith formula
(hemoglobin-based), based on estimated blood volume, initial/current values,
and a transfusion threshold.
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient data from EHR database."""

    # Get gender from patient_information
    gender_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )
    gender_data = json.loads(gender_result)
    gender = gender_data[0]["result"][0]["gender"] if gender_data[0]["result"] else None

    # Get vital signs (height, weight)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT height, weight FROM vital_signs WHERE patient_id = '{patient_id}' LIMIT 1"
        }
    )
    vs_data = json.loads(vs_result)
    vs_row = vs_data[0]["result"][0] if vs_data[0]["result"] else {}

    # Parse height
    height_str = vs_row.get("height", "")
    height_match = re.search(r'([\d.]+)', height_str)
    height_cm = float(height_match.group(1)) if height_match else None

    # Parse weight
    weight_str = vs_row.get("weight", "")
    weight_match = re.search(r'([\d.]+)', weight_str)
    weight_kg = float(weight_match.group(1)) if weight_match else None

    # Get hemoglobin values from laboratory_result
    hb_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result, report_time FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND test_item_name ILIKE '%hemoglobin%'
                ORDER BY report_time NULLS LAST"""
        }
    )
    hb_data = json.loads(hb_result)
    hb_rows = hb_data[0]["result"] if hb_data[0]["result"] else []

    # Extract hemoglobin values - first is initial, last is current
    hb_values = []
    for row in hb_rows:
        try:
            hb_values.append(float(row["test_result"]))
        except (ValueError, TypeError):
            continue

    initial_hb = hb_values[0] if len(hb_values) >= 1 else None
    current_hb = hb_values[-1] if len(hb_values) >= 2 else initial_hb

    # Get hematocrit values from laboratory_result
    hct_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result, report_time FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND test_item_name ILIKE '%hematocrit%'
                ORDER BY report_time NULLS LAST"""
        }
    )
    hct_data = json.loads(hct_result)
    hct_rows = hct_data[0]["result"] if hct_data[0]["result"] else []

    # Extract hematocrit values - first is initial, last is current
    hct_values = []
    for row in hct_rows:
        try:
            hct_values.append(float(row["test_result"]))
        except (ValueError, TypeError):
            continue

    initial_hct = hct_values[0] if len(hct_values) >= 1 else None
    current_hct = hct_values[-1] if len(hct_values) >= 2 else initial_hct

    return {
        "gender": gender,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "initial_hb": initial_hb,
        "current_hb": current_hb,
        "initial_hct": initial_hct,
        "current_hct": current_hct,
    }


def get_obesity_adjusted_ebv(gender: str, weight_kg: float, height_cm: float = None) -> tuple:
    """
    Calculate Estimated Blood Volume using the Nadler formula (preferred when height available)
    or simple weight-based formula (fallback).

    Nadler formula (more accurate, especially for obese patients):
    - Males:   TBV (L) = 0.3669 × H³ + 0.03219 × W + 0.6041
    - Females: TBV (L) = 0.3561 × H³ + 0.03308 × W + 0.1833
    where H = height in meters, W = weight in kg

    Simple weight-based (fallback when height unavailable):
    - Males: 70 mL/kg, Females: 65 mL/kg

    Returns:
        (ebv_ml, ebv_coeff_effective, bmi, formula_name) tuple
    """
    bmi = None
    if height_cm:
        height_m = height_cm / 100.0
        bmi = weight_kg / (height_m ** 2)

    # Use Nadler formula when height is available (preferred, more accurate for obese)
    if height_cm:
        height_m = height_cm / 100.0
        if gender and gender.lower() == "male":
            ebv_l = 0.3669 * (height_m ** 3) + 0.03219 * weight_kg + 0.6041
        else:
            ebv_l = 0.3561 * (height_m ** 3) + 0.03308 * weight_kg + 0.1833
        ebv_ml = ebv_l * 1000
        ebv_coeff_effective = round(ebv_ml / weight_kg, 1)
        return ebv_ml, ebv_coeff_effective, bmi, "Nadler"
    else:
        # Fallback to simple weight-based formula
        if gender and gender.lower() == "male":
            ebv_coeff = 70
        else:
            ebv_coeff = 65
        ebv_ml = weight_kg * ebv_coeff
        return ebv_ml, ebv_coeff, None, "Simple (weight-based)"


def calculate_abl_hct(gender: str, weight_kg: float, initial_hct: float,
                      current_hct: float, target_hct: float, height_cm: float = None) -> dict:
    """
    Calculate Maximum Allowable Blood Loss using the Gross formula (hematocrit-based).

    Gross Formula: ABL = EBV × ln(Initial Hct / Target Hct)

    Parameters:
        gender: 'Male' or 'Female'
        weight_kg: Patient weight in kg
        initial_hct: Initial (baseline) hematocrit in %
        current_hct: Current hematocrit in % (if available, otherwise same as initial)
        target_hct: Target Hct threshold for transfusion in %
        height_cm: Patient height in cm (for obesity adjustment)

    Returns:
        Dictionary with ABL calculation results
    """

    # Step 1: Calculate Estimated Blood Volume (EBV) with obesity adjustment
    ebv_ml, ebv_coeff, bmi, ebv_formula = get_obesity_adjusted_ebv(gender, weight_kg, height_cm)

    # Convert Hct percentages to fractions for calculation
    hi = initial_hct / 100.0
    hc = current_hct / 100.0
    ht = target_hct / 100.0

    # Step 2: Calculate Total ABL from Initial Hct to Target Hct
    # Gross formula: ABL = EBV × ln(Hi / Ht)
    total_abl_ml = ebv_ml * math.log(hi / ht)

    # Step 3: Estimate Blood Loss Already Sustained (if current Hct differs from initial)
    if hc < hi:
        ebl_so_far_ml = ebv_ml * math.log(hi / hc)
    else:
        ebl_so_far_ml = 0.0

    # Step 4: Calculate Remaining Allowable Blood Loss
    if hc > ht:
        remaining_abl_ml = ebv_ml * math.log(hc / ht)
    else:
        remaining_abl_ml = 0.0

    # Step 5: Calculate Percentages
    percent_blood_loss = (ebl_so_far_ml / ebv_ml) * 100
    percent_abl_remaining = (remaining_abl_ml / total_abl_ml) * 100 if total_abl_ml > 0 else 0.0
    percent_abl_of_ebv = (total_abl_ml / ebv_ml) * 100

    # Clinical interpretation
    if remaining_abl_ml < 500 or percent_abl_remaining < 30:
        risk_level = "CRITICAL - Transfusion imminent"
    elif remaining_abl_ml < 1000 or percent_abl_remaining < 50:
        risk_level = "HIGH - Very limited safety margin"
    elif total_abl_ml < 1500:
        risk_level = "MODERATE - Close monitoring required"
    else:
        risk_level = "LOW - Larger safety margin"

    return {
        "mode": "hct",
        "formula": "Gross (hematocrit-based)",
        "gender": gender,
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "bmi": round(bmi, 1) if bmi else None,
        "ebv_formula": ebv_formula,
        "ebv_effective_coefficient_ml_kg": ebv_coeff,
        "ebv_ml": round(ebv_ml, 1),
        "initial_hct_pct": initial_hct,
        "current_hct_pct": current_hct,
        "target_hct_pct": target_hct,
        "total_abl_ml": round(total_abl_ml, 1),
        "ebl_so_far_ml": round(ebl_so_far_ml, 1),
        "remaining_abl_ml": round(remaining_abl_ml, 1),
        "percent_blood_loss": round(percent_blood_loss, 1),
        "percent_abl_remaining": round(percent_abl_remaining, 1),
        "percent_abl_of_ebv": round(percent_abl_of_ebv, 1),
        "risk_level": risk_level,
    }


def calculate_abl_hb(gender: str, weight_kg: float, initial_hb: float,
                     current_hb: float, transfusion_threshold: float = 7.0,
                     height_cm: float = None) -> dict:
    """
    Calculate Maximum Allowable Blood Loss using Bourke-Smith formula (hemoglobin-based).

    Bourke-Smith Formula: ABL = EBV × (Hi - Ht) / Hi

    Parameters:
        gender: 'Male' or 'Female'
        weight_kg: Patient weight in kg
        initial_hb: Initial (baseline) hemoglobin in g/dL
        current_hb: Current hemoglobin in g/dL
        transfusion_threshold: Target Hb threshold for transfusion (default 7.0 g/dL)
        height_cm: Patient height in cm (for obesity adjustment)

    Returns:
        Dictionary with ABL calculation results
    """

    # Step 1: Calculate Estimated Blood Volume (EBV) with obesity adjustment
    ebv_ml, ebv_coeff, bmi, ebv_formula = get_obesity_adjusted_ebv(gender, weight_kg, height_cm)

    # Step 2: Calculate Total ABL from Initial Hb to Transfusion Threshold
    # Bourke-Smith formula: ABL = EBV × (Hi - Ht) / Hi
    total_abl_ml = ebv_ml * (initial_hb - transfusion_threshold) / initial_hb

    # Step 3: Estimate Blood Loss Already Sustained
    ebl_so_far_ml = ebv_ml * (initial_hb - current_hb) / initial_hb

    # Step 4: Calculate Remaining Allowable Blood Loss
    if current_hb > transfusion_threshold:
        remaining_abl_ml = ebv_ml * (current_hb - transfusion_threshold) / current_hb
    else:
        remaining_abl_ml = 0.0

    # Step 5: Calculate Percentages
    percent_blood_loss = (ebl_so_far_ml / ebv_ml) * 100
    percent_abl_remaining = (remaining_abl_ml / total_abl_ml) * 100 if total_abl_ml > 0 else 0.0
    percent_abl_of_ebv = (total_abl_ml / ebv_ml) * 100

    # Clinical interpretation
    if percent_abl_remaining < 30:
        risk_level = "CRITICAL - Transfusion imminent"
    elif percent_abl_remaining < 50:
        risk_level = "HIGH - Very limited safety margin"
    elif remaining_abl_ml < 500:
        risk_level = "MODERATE-HIGH - Safety margin < 500 mL"
    elif remaining_abl_ml < 1000:
        risk_level = "MODERATE - Close monitoring required"
    else:
        risk_level = "LOW - Larger safety margin"

    return {
        "mode": "hb",
        "formula": "Bourke-Smith (hemoglobin-based)",
        "gender": gender,
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "bmi": round(bmi, 1) if bmi else None,
        "ebv_formula": ebv_formula,
        "ebv_effective_coefficient_ml_kg": ebv_coeff,
        "ebv_ml": round(ebv_ml, 1),
        "initial_hb_g_dL": initial_hb,
        "current_hb_g_dL": current_hb,
        "transfusion_threshold_g_dL": transfusion_threshold,
        "total_abl_ml": round(total_abl_ml, 1),
        "ebl_so_far_ml": round(ebl_so_far_ml, 1),
        "remaining_abl_ml": round(remaining_abl_ml, 1),
        "percent_blood_loss": round(percent_blood_loss, 1),
        "percent_abl_remaining": round(percent_abl_remaining, 1),
        "percent_abl_of_ebv": round(percent_abl_of_ebv, 1),
        "risk_level": risk_level,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Maximum Allowable Blood Loss (ABL) Without Transfusion"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--mode", type=str, choices=["hct", "hb"], default="hct",
        help="Calculation mode: 'hct' for hematocrit-based (Gross formula), 'hb' for hemoglobin-based (Bourke-Smith). Default: hct"
    )
    parser.add_argument(
        "--target_hct", type=float, default=21.0,
        help="Target Hct threshold for transfusion in %% (default: 21.0, used in hct mode)"
    )
    parser.add_argument(
        "--transfusion_threshold", type=float, default=7.0,
        help="Target Hb threshold for transfusion in g/dL (default: 7.0, used in hb mode)"
    )
    args = parser.parse_args()

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        patient_data = await get_patient_data(args.patient_id, manager)

        if not patient_data["gender"]:
            print(f"ERROR: Could not retrieve gender for patient {args.patient_id}")
            sys.exit(1)
        if not patient_data["weight_kg"]:
            print(f"ERROR: Could not retrieve weight for patient {args.patient_id}")
            sys.exit(1)

        if args.mode == "hct":
            # Hematocrit-based calculation (Gross formula)
            if not patient_data["initial_hct"]:
                print(f"ERROR: Could not retrieve hematocrit values for patient {args.patient_id}")
                sys.exit(1)

            current_hct = patient_data["current_hct"] if patient_data["current_hct"] else patient_data["initial_hct"]

            results = calculate_abl_hct(
                gender=patient_data["gender"],
                weight_kg=patient_data["weight_kg"],
                initial_hct=patient_data["initial_hct"],
                current_hct=current_hct,
                target_hct=args.target_hct,
                height_cm=patient_data.get("height_cm"),
            )

            # Print results
            print("=" * 60)
            print("MAXIMUM ALLOWABLE BLOOD LOSS (ABL) - GROSS FORMULA (Hct)")
            print("=" * 60)
            print(f"Patient ID:               {args.patient_id}")
            print(f"Gender:                   {results['gender']}")
            print(f"Weight:                   {results['weight_kg']} kg")
            if results.get('height_cm'):
                print(f"Height:                   {results['height_cm']:.0f} cm")
            if results.get('bmi'):
                print(f"BMI:                      {results['bmi']:.1f}")
            if results.get('ebv_formula') and results['ebv_formula'] == "Nadler" and results.get('bmi') and results['bmi'] >= 30:
                print(f"Obesity-Adjusted EBV:     Yes (Nadler formula accounts for body habitus)")
            print(f"EBV Effective Coeff:      {results['ebv_effective_coefficient_ml_kg']} mL/kg")
            print(f"EBV Formula:              {results.get('ebv_formula', 'N/A')}")
            print(f"Estimated Blood Volume:   {results['ebv_ml']:.0f} mL")
            print("-" * 60)
            print(f"Initial Hematocrit:       {results['initial_hct_pct']:.1f}%")
            print(f"Current Hematocrit:       {results['current_hct_pct']:.1f}%")
            print(f"Target Hct Threshold:     {results['target_hct_pct']:.1f}%")
            print("-" * 60)
            print(f"Total ABL (to threshold): {results['total_abl_ml']:.0f} mL")
            print(f"EBL Sustained So Far:     {results['ebl_so_far_ml']:.0f} mL")
            print(f"Remaining ABL:            {results['remaining_abl_ml']:.0f} mL")
            print("-" * 60)
            print(f"% Blood Volume Lost:      {results['percent_blood_loss']:.1f}%")
            print(f"% ABL Remaining:          {results['percent_abl_remaining']:.1f}%")
            print(f"% ABL of EBV:             {results['percent_abl_of_ebv']:.1f}%")
            print("=" * 60)
            print(f"RISK LEVEL: {results['risk_level']}")
            print("=" * 60)

        else:
            # Hemoglobin-based calculation (Bourke-Smith formula)
            if not patient_data["initial_hb"]:
                print(f"ERROR: Could not retrieve hemoglobin values for patient {args.patient_id}")
                sys.exit(1)

            current_hb = patient_data["current_hb"] if patient_data["current_hb"] else patient_data["initial_hb"]

            results = calculate_abl_hb(
                gender=patient_data["gender"],
                weight_kg=patient_data["weight_kg"],
                initial_hb=patient_data["initial_hb"],
                current_hb=current_hb,
                transfusion_threshold=args.transfusion_threshold,
                height_cm=patient_data.get("height_cm"),
            )

            # Print results
            print("=" * 60)
            print("MAXIMUM ALLOWABLE BLOOD LOSS (ABL) - BOURKE-SMITH (Hb)")
            print("=" * 60)
            print(f"Patient ID:               {args.patient_id}")
            print(f"Gender:                   {results['gender']}")
            print(f"Weight:                   {results['weight_kg']} kg")
            if results.get('height_cm'):
                print(f"Height:                   {results['height_cm']:.0f} cm")
            if results.get('bmi'):
                print(f"BMI:                      {results['bmi']:.1f}")
            if results.get('ebv_formula') and results['ebv_formula'] == "Nadler" and results.get('bmi') and results['bmi'] >= 30:
                print(f"Obesity-Adjusted EBV:     Yes (Nadler formula accounts for body habitus)")
            print(f"EBV Effective Coeff:      {results['ebv_effective_coefficient_ml_kg']} mL/kg")
            print(f"EBV Formula:              {results.get('ebv_formula', 'N/A')}")
            print(f"Estimated Blood Volume:   {results['ebv_ml']:.0f} mL")
            print("-" * 60)
            print(f"Initial Hemoglobin:       {results['initial_hb_g_dL']:.1f} g/dL")
            print(f"Current Hemoglobin:       {results['current_hb_g_dL']:.1f} g/dL")
            print(f"Transfusion Threshold:    {results['transfusion_threshold_g_dL']:.1f} g/dL")
            print("-" * 60)
            print(f"Total ABL (to threshold): {results['total_abl_ml']:.0f} mL")
            print(f"EBL Sustained So Far:     {results['ebl_so_far_ml']:.0f} mL")
            print(f"Remaining ABL:            {results['remaining_abl_ml']:.0f} mL")
            print("-" * 60)
            print(f"% Blood Volume Lost:      {results['percent_blood_loss']:.1f}%")
            print(f"% ABL Remaining:          {results['percent_abl_remaining']:.1f}%")
            print(f"% ABL of EBV:             {results['percent_abl_of_ebv']:.1f}%")
            print("=" * 60)
            print(f"RISK LEVEL: {results['risk_level']}")
            print("=" * 60)

        # Print JSON output for programmatic use
        print("\nJSON_OUTPUT:")
        print(json.dumps(results, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())