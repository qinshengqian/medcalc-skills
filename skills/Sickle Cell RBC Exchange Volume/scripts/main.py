#!/usr/bin/env python3
"""
Sickle Cell RBC Exchange Volume Calculator

Estimates the volume of donor RBCs needed for automated RBC exchange
in patients with sickle cell disease.

Uses:
  - Nadler formula for total blood volume
  - Standard exchange fraction formula for HbS reduction

Usage:
    python main.py --patient_id P000604_5a6b11e7
    python main.py --patient_id P000604_5a6b11e7 --hbs_goal 30 --donor_hct 80
"""

import argparse
import asyncio
import json
import math
import os

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the SQL result from MCP executor into a list of row dicts."""
    data = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    # Handle wrapped format: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0 and "result" in data[0]:
        return data[0]["result"]
    return data


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch patient demographics, vitals, and lab data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch sex from patient_information
    sex_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}'"
        },
    )
    sex_rows = parse_sql_result(sex_result)
    sex = sex_rows[0]["gender"] if sex_rows else None

    # Fetch weight and height from vital_signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT weight, height FROM vital_signs
                WHERE patient_id = '{patient_id}'
                AND weight IS NOT NULL AND height IS NOT NULL
                ORDER BY measure_time DESC LIMIT 1"""
        },
    )
    vitals_rows = parse_sql_result(vitals_result)
    weight_kg = float(vitals_rows[0]["weight"]) if vitals_rows else None
    height_cm = float(vitals_rows[0]["height"]) if vitals_rows else None

    # Fetch hematocrit from laboratory_result
    hct_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND test_item_name ILIKE '%Hematocrit%'
                ORDER BY report_time DESC LIMIT 1"""
        },
    )
    hct_rows = parse_sql_result(hct_result)
    patient_hematocrit = float(hct_rows[0]["test_result"]) if hct_rows else None

    # Fetch HbS fraction from laboratory_result
    hbs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (test_item_name ILIKE '%Hemoglobin S%' OR test_item_name ILIKE '%HbS%')
                ORDER BY report_time DESC LIMIT 1"""
        },
    )
    hbs_rows = parse_sql_result(hbs_result)
    hbs_initial = float(hbs_rows[0]["test_result"]) if hbs_rows else None

    await manager.cleanup()

    return {
        "sex": sex,
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "patient_hematocrit": patient_hematocrit,
        "hbs_initial": hbs_initial,
    }


def calculate_exchange_volume(
    sex: str,
    weight_kg: float,
    height_cm: float,
    patient_hematocrit: float,
    hbs_initial: float,
    hbs_goal: float = 30.0,
    donor_rbc_hematocrit: float = 80.0,
) -> dict:
    """
    Calculate the donor RBC volume required for sickle cell RBC exchange.

    Parameters:
        sex: 'Male' or 'Female'
        weight_kg: Patient weight in kg
        height_cm: Patient height in cm
        patient_hematocrit: Current patient hematocrit (%)
        hbs_initial: Initial HbS fraction (%)
        hbs_goal: Target post-exchange HbS fraction (%) [default: 30]
        donor_rbc_hematocrit: Hematocrit of donor RBCs (%) [default: 80]

    Returns:
        Dictionary with calculated values
    """
    # Step 1: Total Blood Volume using Nadler formula (height in meters)
    height_m = height_cm / 100.0
    if sex == "Male":
        tbv_L = 0.3669 * (height_m ** 3) + 0.03219 * weight_kg + 0.6041
    else:  # Female
        tbv_L = 0.3561 * (height_m ** 3) + 0.03308 * weight_kg + 0.1833

    tbv_ml = tbv_L * 1000

    # Step 2: Patient RBC Volume
    rbcv_ml = tbv_ml * (patient_hematocrit / 100.0)

    # Step 3: Fraction of RBCs to replace
    fraction_replace = (hbs_initial - hbs_goal) / hbs_initial

    # Step 4: Donor RBC Volume Required
    donor_rbc_volume_ml = fraction_replace * rbcv_ml * (100.0 / donor_rbc_hematocrit)

    # Step 5: Estimated number of RBC units (each ~350 mL)
    estimated_units = math.ceil(donor_rbc_volume_ml / 350)

    return {
        "total_blood_volume_ml": round(tbv_ml, 0),
        "total_blood_volume_L": round(tbv_L, 2),
        "patient_rbc_volume_ml": round(rbcv_ml, 0),
        "fraction_replace_pct": round(fraction_replace * 100, 1),
        "donor_rbc_volume_ml": round(donor_rbc_volume_ml, 0),
        "estimated_units": estimated_units,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Sickle Cell RBC Exchange Volume Calculator"
    )
    parser.add_argument("--patient_id", required=True, help="Patient ID in EHR")
    parser.add_argument(
        "--hbs_goal", type=float, default=30.0,
        help="Target HbS percentage (default: 30)"
    )
    parser.add_argument(
        "--donor_hct", type=float, default=80.0,
        help="Hematocrit of donor RBCs (default: 80)"
    )
    args = parser.parse_args()

    # Fetch patient data
    data = await fetch_patient_data(args.patient_id)

    print("=" * 55)
    print("  Sickle Cell RBC Exchange Volume Calculator")
    print("=" * 55)

    # Display inputs
    print(f"\n--- Patient Data (from EHR) ---")
    print(f"  Patient ID:           {args.patient_id}")
    print(f"  Sex:                  {data['sex']}")
    print(f"  Weight:               {data['weight_kg']} kg")
    print(f"  Height:               {data['height_cm']} cm")
    print(f"  Hematocrit:           {data['patient_hematocrit']}%")
    print(f"  Initial HbS:          {data['hbs_initial']}%")
    print(f"  Goal HbS:             {args.hbs_goal}%")
    print(f"  Donor RBC Hematocrit: {args.donor_hct}%")

    # Validate
    missing = [k for k, v in data.items() if v is None]
    if missing:
        print(f"\nERROR: Missing required data: {', '.join(missing)}")
        print("Cannot perform calculation.")
        return

    # Calculate
    results = calculate_exchange_volume(
        sex=data["sex"],
        weight_kg=data["weight_kg"],
        height_cm=data["height_cm"],
        patient_hematocrit=data["patient_hematocrit"],
        hbs_initial=data["hbs_initial"],
        hbs_goal=args.hbs_goal,
        donor_rbc_hematocrit=args.donor_hct,
    )

    # Display results
    print(f"\n--- Calculation Results ---")
    print(f"  Total Blood Volume:       {results['total_blood_volume_L']} L ({results['total_blood_volume_ml']:.0f} mL)")
    print(f"  Patient RBC Volume:       {results['patient_rbc_volume_ml']:.0f} mL")
    print(f"  Fraction to Replace:      {results['fraction_replace_pct']}%")
    print(f"  Donor RBC Volume Needed:  {results['donor_rbc_volume_ml']:.0f} mL")
    print(f"  Estimated RBC Units:      {results['estimated_units']} units")
    print("=" * 55)


if __name__ == "__main__":
    asyncio.run(main())
