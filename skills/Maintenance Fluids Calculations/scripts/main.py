#!/usr/bin/env python3
"""
Maintenance Fluids Calculations

Calculates maintenance fluid requirements using:
1. Holliday-Segar Method (daily volume)
2. 4-2-1 Rule (hourly rate)

For obese patients (BMI >= 30), uses Adjusted Body Weight (AdjBW) instead
of actual body weight to avoid fluid overload, per ICU obesity dosing strategy.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query the database for the patient's weight, height, and gender."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query weight from vital_signs (may have null height)
    weight_query = f"""
    SELECT v.weight, v.height
    FROM vital_signs v
    WHERE v.patient_id = '{patient_id}'
      AND v.weight IS NOT NULL
    ORDER BY v.measure_time DESC
    LIMIT 1
    """

    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": weight_query}
    )

    # Query gender from patient_information
    gender_query = f"""
    SELECT p.gender
    FROM patient_information p
    WHERE p.patient_id = '{patient_id}'
    LIMIT 1
    """

    gender_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": gender_query}
    )

    await manager.cleanup()

    def parse_rows(result):
        if isinstance(result, str):
            result_data = json.loads(result)
        else:
            result_data = result
        if isinstance(result_data, list) and len(result_data) > 0:
            first_item = result_data[0]
            if isinstance(first_item, dict) and 'result' in first_item:
                return first_item['result']
            else:
                return result_data
        elif isinstance(result_data, dict) and 'result' in result_data:
            return result_data['result']
        else:
            return []

    weight_rows = parse_rows(weight_result)
    if not weight_rows:
        raise ValueError(f"No weight found for patient {patient_id}")

    row = weight_rows[0]
    if isinstance(row, dict):
        weight_str = row.get("weight", None)
        height_str = row.get("height", None)
    else:
        raise ValueError(f"Unexpected row format for patient {patient_id}")

    if weight_str is None:
        raise ValueError(f"Weight is null for patient {patient_id}")

    # Strip any non-numeric suffix (e.g., ' kg', ' cm') before converting
    if isinstance(weight_str, str):
        weight_str = weight_str.strip().replace('kg', '').strip()
    weight = float(weight_str)

    height_cm = None
    if height_str is not None:
        if isinstance(height_str, str):
            height_str = height_str.strip().replace('cm', '').strip()
        height_cm = float(height_str)

    # Get gender
    gender_rows = parse_rows(gender_result)
    gender = None
    if gender_rows:
        g_row = gender_rows[0]
        if isinstance(g_row, dict):
            gender = g_row.get("gender", None)
        if gender is not None:
            gender = str(gender).strip()

    return {"weight": weight, "height_cm": height_cm, "gender": gender}


def determine_dosing_weight(weight_kg: float, height_cm: float, gender: str) -> dict:
    """
    Determine the appropriate dosing weight for fluid calculations.
    For obese patients (BMI >= 30), use Adjusted Body Weight.
    For non-obese patients, use actual body weight.
    If height is unavailable, use actual body weight (cannot assess obesity).
    """
    if height_cm is None or gender is None:
        return {
            "actual_weight": weight_kg,
            "height_cm": height_cm,
            "gender": gender,
            "bmi": None,
            "ibw_kg": None,
            "adjbw_kg": None,
            "dosing_weight": weight_kg,
            "weight_used": "Actual",
            "rationale": "Height or gender unavailable; cannot calculate BMI/AdjBW; using actual body weight"
        }

    height_m = height_cm / 100.0
    height_in = height_cm / 2.54
    bmi = weight_kg / (height_m ** 2)

    if bmi >= 30:
        # Obese: calculate IBW using Devine formula, then AdjBW
        if gender.lower() in ['male', 'm']:
            ibw = 50 + 2.3 * (height_in - 60)
        else:
            ibw = 45.5 + 2.3 * (height_in - 60)
        ibw = max(ibw, 0)  # Safety floor
        adjbw = ibw + 0.4 * (weight_kg - ibw)
        return {
            "actual_weight": weight_kg,
            "height_cm": height_cm,
            "gender": gender,
            "bmi": round(bmi, 1),
            "ibw_kg": round(ibw, 1),
            "adjbw_kg": round(adjbw, 1),
            "dosing_weight": round(adjbw, 1),
            "weight_used": "AdjBW",
            "rationale": f"BMI {bmi:.1f} >= 30 (obese); using AdjBW = IBW + 0.4 x (Actual Wt - IBW) = {ibw:.1f} + 0.4 x ({weight_kg:.1f} - {ibw:.1f}) = {adjbw:.1f} kg per ICU obesity dosing strategy"
        }
    else:
        return {
            "actual_weight": weight_kg,
            "height_cm": height_cm,
            "gender": gender,
            "bmi": round(bmi, 1),
            "ibw_kg": None,
            "adjbw_kg": None,
            "dosing_weight": weight_kg,
            "weight_used": "Actual",
            "rationale": f"BMI {bmi:.1f} < 30; using actual body weight"
        }


def calculate_maintenance_fluids(weight_kg: float) -> dict:
    """
    Calculate maintenance fluid requirements.

    Holliday-Segar Method (daily volume):
        - First 10 kg: 100 mL/kg/day
        - Next 10 kg (10-20 kg): 50 mL/kg/day
        - Above 20 kg: 20 mL/kg/day

    4-2-1 Rule (hourly rate):
        - First 10 kg: 4 mL/kg/hr
        - Next 10 kg (10-20 kg): 2 mL/kg/hr
        - Above 20 kg: 1 mL/kg/hr
    """
    # Holliday-Segar Method
    if weight_kg <= 10:
        daily_volume = weight_kg * 100
    elif weight_kg <= 20:
        daily_volume = 10 * 100 + (weight_kg - 10) * 50
    else:
        daily_volume = 10 * 100 + 10 * 50 + (weight_kg - 20) * 20

    daily_rate_ml_hr = daily_volume / 24

    # 4-2-1 Rule
    if weight_kg <= 10:
        hourly_rate = weight_kg * 4
    elif weight_kg <= 20:
        hourly_rate = 10 * 4 + (weight_kg - 10) * 2
    else:
        hourly_rate = 10 * 4 + 10 * 2 + (weight_kg - 20) * 1

    # Electrolyte estimates (standard maintenance)
    sodium_meq_per_liter = 30  # approximately 3 mEq/100 mL
    potassium_meq_per_liter = 20  # approximately 2 mEq/100 mL
    sodium_daily_meq = daily_volume / 1000 * sodium_meq_per_liter
    potassium_daily_meq = daily_volume / 1000 * potassium_meq_per_liter

    return {
        "weight_kg": weight_kg,
        "method": "Holliday-Segar / 4-2-1",
        "daily_volume_ml": round(daily_volume, 1),
        "daily_volume_liters": round(daily_volume / 1000, 2),
        "daily_rate_ml_hr": round(daily_rate_ml_hr, 1),
        "hourly_rate_421_ml_hr": round(hourly_rate, 1),
        "electrolytes": {
            "sodium_meq_day": round(sodium_daily_meq, 1),
            "potassium_meq_day": round(potassium_daily_meq, 1),
            "typical_solution": "D5 0.45% NaCl + 20 mEq/L KCl"
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="Maintenance Fluids Calculations")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Get patient data from database
    patient_data = await get_patient_data(args.patient_id)
    actual_weight = patient_data["weight"]
    height_cm = patient_data["height_cm"]
    gender = patient_data["gender"]

    print(f"Patient ID: {args.patient_id}")
    print(f"Actual Weight: {actual_weight} kg")
    print(f"Height: {height_cm if height_cm is not None else 'N/A'} cm")
    print(f"Gender: {gender if gender else 'N/A'}")
    print()

    # Determine dosing weight (AdjBW for obese, actual for non-obese)
    dosing_info = determine_dosing_weight(actual_weight, height_cm, gender)
    dosing_weight = dosing_info["dosing_weight"]

    print("--- Dosing Weight Determination ---")
    print(f"  BMI: {dosing_info['bmi']}")
    if dosing_info["weight_used"] == "AdjBW":
        print(f"  IBW (Devine): {dosing_info['ibw_kg']} kg")
        print(f"  AdjBW: {dosing_info['adjbw_kg']} kg")
    print(f"  Weight used for calculations: {dosing_weight} kg ({dosing_info['weight_used']})")
    print(f"  Rationale: {dosing_info['rationale']}")
    print()

    # Calculate maintenance fluids using dosing weight
    result = calculate_maintenance_fluids(dosing_weight)

    print("=" * 50)
    print("MAINTENANCE FLUIDS CALCULATION")
    print("=" * 50)
    print()
    print(f"Dosing Weight: {result['weight_kg']} kg ({dosing_info['weight_used']})")
    print()
    print("--- Holliday-Segar Method (Daily Volume) ---")
    if dosing_weight <= 10:
        print(f"  First {dosing_weight} kg x 100 mL/kg/day = {dosing_weight * 100:.0f} mL/day")
    elif dosing_weight <= 20:
        print(f"  First 10 kg x 100 mL/kg/day = 1000 mL/day")
        print(f"  Next {dosing_weight - 10:.0f} kg x 50 mL/kg/day = {(dosing_weight - 10) * 50:.0f} mL/day")
    else:
        print(f"  First 10 kg x 100 mL/kg/day = 1000 mL/day")
        print(f"  Next 10 kg x 50 mL/kg/day = 500 mL/day")
        print(f"  Next {dosing_weight - 20:.0f} kg x 20 mL/kg/day = {(dosing_weight - 20) * 20:.0f} mL/day")

    print(f"  Total daily volume: {result['daily_volume_ml']} mL ({result['daily_volume_liters']} L)")
    print(f"  Daily rate: {result['daily_rate_ml_hr']} mL/hr")
    print()
    print("--- 4-2-1 Rule (Hourly Rate) ---")
    if dosing_weight <= 10:
        print(f"  First {dosing_weight} kg x 4 mL/kg/hr = {dosing_weight * 4:.0f} mL/hr")
    elif dosing_weight <= 20:
        print(f"  First 10 kg x 4 mL/kg/hr = 40 mL/hr")
        print(f"  Next {dosing_weight - 10:.0f} kg x 2 mL/kg/hr = {(dosing_weight - 10) * 2:.0f} mL/hr")
    else:
        print(f"  First 10 kg x 4 mL/kg/hr = 40 mL/hr")
        print(f"  Next 10 kg x 2 mL/kg/hr = 20 mL/hr")
        print(f"  Next {dosing_weight - 20:.0f} kg x 1 mL/kg/hr = {(dosing_weight - 20) * 1:.0f} mL/hr")

    print(f"  Total hourly rate: {result['hourly_rate_421_ml_hr']} mL/hr")
    print()
    print("--- Electrolyte Requirements ---")
    print(f"  Sodium: ~{result['electrolytes']['sodium_meq_day']} mEq/day (~30 mEq/L)")
    print(f"  Potassium: ~{result['electrolytes']['potassium_meq_day']} mEq/day (~20 mEq/L)")
    print(f"  Typical solution: {result['electrolytes']['typical_solution']}")
    print()
    print("=" * 50)

    # Also output JSON for programmatic use
    print()
    print("JSON OUTPUT:")
    output = {
        **result,
        "dosing_weight_info": dosing_info,
        "actual_weight_kg": actual_weight
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
