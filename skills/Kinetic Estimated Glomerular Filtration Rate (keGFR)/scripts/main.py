#!/usr/bin/env python3
"""
Kinetic Estimated Glomerular Filtration Rate (keGFR) Calculator

Estimates true GFR in patients with acutely changing serum creatinine
using the Chen (2013) kinetic eGFR formula.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(raw):
    """Parse MCP tool execution result, handling multiple formats."""
    def safe_json_loads(val):
        if isinstance(val, str):
            try:
                return json.loads(val)
            except (json.JSONDecodeError, TypeError):
                return None
        return val

    raw = safe_json_loads(raw)
    if raw is None:
        return []

    # If it's a dict with a "result" key (direct MCP response wrapper)
    if isinstance(raw, dict) and "result" in raw:
        inner = safe_json_loads(raw["result"])
        if isinstance(inner, list) and len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
            return inner[0]["result"]
        if isinstance(inner, list):
            return inner
        return []

    # If it's a list with sql_id/result structure
    if isinstance(raw, list) and len(raw) > 0:
        first = raw[0]
        if isinstance(first, dict) and "result" in first:
            inner = safe_json_loads(first["result"])
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict):
                return [inner]
            return []
        # Otherwise it might already be the rows
        return raw

    # If it's a dict without "result" key, might be a single row
    if isinstance(raw, dict):
        return [raw]

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient demographics, serial creatinine values, and weight from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get creatinine values
        cr_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT
                    l.report_time,
                    l.test_result AS cr_value,
                    l.test_item_name,
                    l.comment
                FROM laboratory_result l
                WHERE l.patient_id = '{patient_id}'
                  AND (l.test_item_name ILIKE 'Creatinine' OR l.test_item_name ILIKE 'Creatinine, Serum' OR l.test_item_name ILIKE 'Creatinine, Plasma' OR l.test_item_name ILIKE 'Serum Creatinine')
                  AND l.test_item_name NOT ILIKE '%urine%'
                  AND l.test_item_name NOT ILIKE '%Urine%'
                  AND l.is_valid = true
                ORDER BY l.report_time ASC;
                """
            }
        )

        # Get patient demographics
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, gender, birth_date, ethnicity
                FROM patient_information
                WHERE patient_id = '{patient_id}';
                """
            }
        )

        # Get weight from vitals
        vital_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT weight, height, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                ORDER BY measure_time DESC
                LIMIT 1;
                """
            }
        )

        return {
            "demographics": demo_result,
            "creatinine_series": cr_result,
            "vitals": vital_result
        }

    finally:
        await manager.cleanup()


def calculate_kegfr(age: int, sex: str, cr1: float, cr2: float,
                    delta_t_hours: float, weight_kg: float,
                    is_black: bool = False) -> dict:
    """
    Calculate the Kinetic Estimated GFR (keGFR) using the Chen (2013) formula.

    Parameters:
        age: Patient age in years
        sex: 'Male' or 'Female'
        cr1: First (earlier) serum creatinine in mg/dL
        cr2: Second (later) serum creatinine in mg/dL
        delta_t_hours: Time interval between Cr1 and Cr2 in hours
        weight_kg: Patient weight in kg
        is_black: Whether patient is Black race (MDRD adjustment)

    Returns:
        Dictionary with keGFR and all intermediate calculations
    """
    # Step 1: Calculate static eGFR using MDRD at each creatinine
    sex_factor = 0.742 if sex.lower() == 'female' else 1.0
    race_factor = 1.212 if is_black else 1.0

    eGFR_cr1 = 175 * (cr1 ** -1.154) * (age ** -0.203) * sex_factor * race_factor
    eGFR_cr2 = 175 * (cr2 ** -1.154) * (age ** -0.203) * sex_factor * race_factor
    eGFR_avg = (eGFR_cr1 + eGFR_cr2) / 2

    # Step 2: Calculate volume of distribution
    # Males: 0.6 L/kg, Females: 0.55 L/kg
    vd_factor = 0.6 if sex.lower() == 'male' else 0.55
    Vd_L = vd_factor * weight_kg
    Vd_dL = Vd_L * 10  # Convert to dL for unit consistency

    # Step 3: Average creatinine
    Cr_avg = (cr1 + cr2) / 2

    # Step 4: Calculate creatinine change rate
    delta_t_days = delta_t_hours / 24.0
    dCr_per_day = (cr2 - cr1) / delta_t_days  # mg/dL/day

    # Step 5: Calculate steady-state creatinine generation rate
    # G_ss = eGFR_avg * Cr_avg * 14.4 (mg/day)
    # Derivation: eGFR (mL/min) * Cr (mg/dL) * (1 dL/100 mL) * (1440 min/day)
    #           = eGFR * Cr * 14.4
    G_ss = eGFR_avg * Cr_avg * 14.4  # mg/day

    # Step 6: Calculate accumulation rate
    # Accumulation = Vd(dL) * dCr/dt (mg/dL/day) = mg/day
    accumulation_rate = Vd_dL * dCr_per_day  # mg/day

    # Step 7: Calculate keGFR
    # keGFR = eGFR_avg * (1 - accumulation_rate / G_ss)
    if G_ss == 0:
        keGFR = 0
    else:
        keGFR = eGFR_avg * (1 - accumulation_rate / G_ss)

    # Handle keGFR interpretation
    raw_keGFR = keGFR
    if keGFR < 0:
        interpretation = ("RISING creatinine - Accumulation rate EXCEEDS generation rate, meaning Cr is rising "
                         "faster than expected even with zero GFR. This suggests near-zero or absent "
                         "renal filtration, possibly with additional Cr sources (e.g., rhabdomyolysis, "
                         "reduced Vd). Effective GFR is essentially ZERO. Urgent RRT consideration warranted.")
        keGFR = 0.0  # Kidney cannot have negative filtration
    elif cr2 > cr1:
        interpretation = ("RISING creatinine - True GFR is WORSE than static eGFR suggests. "
                         "Active AKI/worsening function. Use keGFR for medication dosing decisions.")
    elif cr2 < cr1:
        interpretation = ("FALLING creatinine - True GFR is BETTER than static eGFR suggests. "
                         "Renal recovery underway. Use keGFR as more accurate reflection of improving function.")
    else:
        interpretation = "STABLE creatinine - Static eGFR is reliable. keGFR approximates static eGFR."

    return {
        "keGFR": round(keGFR, 1),
        "raw_keGFR": round(raw_keGFR, 2),
        "static_eGFR_Cr1": round(eGFR_cr1, 1),
        "static_eGFR_Cr2": round(eGFR_cr2, 1),
        "eGFR_average": round(eGFR_avg, 1),
        "Cr1": cr1,
        "Cr2": cr2,
        "Cr_average": round(Cr_avg, 2),
        "delta_Cr_per_day": round(dCr_per_day, 2),
        "time_interval_hours": delta_t_hours,
        "volume_of_distribution_L": round(Vd_L, 1),
        "volume_of_distribution_dL": round(Vd_dL, 1),
        "creatinine_generation_rate_mg_day": round(G_ss, 1),
        "accumulation_rate_mg_day": round(accumulation_rate, 1),
        "accumulation_exceeds_generation": accumulation_rate > G_ss,
        "interpretation": interpretation
    }


async def main_async(patient_id: str, age_override: int = None,
                      cr1_override: float = None, cr2_override: float = None,
                      delta_t_hours_override: float = None,
                      weight_override: float = None):
    """Main async function to retrieve data and calculate keGFR."""
    data = await get_patient_data(patient_id)

    # Parse demographics
    demo_rows = parse_mcp_result(data.get("demographics", "[]"))

    if not demo_rows:
        print(f"ERROR: No patient found with ID {patient_id}")
        return

    demo = demo_rows[0]
    sex = demo.get("gender", "Unknown")
    birth_date = demo.get("birth_date")
    ethnicity = demo.get("ethnicity", "")
    is_black = ethnicity.lower().strip() == "black" if ethnicity else False

    # Determine cr1, cr2, and delta_t_hours
    # Priority: override values > database values
    cr_rows = parse_mcp_result(data.get("creatinine_series", "[]"))

    if cr1_override is not None and cr2_override is not None:
        # Use override values provided via command-line
        cr1 = cr1_override
        cr2 = cr2_override
        delta_t_hours = delta_t_hours_override if delta_t_hours_override is not None else 24.0
        print(f"INFO: Using override creatinine values: Cr1={cr1}, Cr2={cr2}, Δt={delta_t_hours}h")
    elif len(cr_rows) >= 2:
        # Use the two most recent creatinine values from database
        cr1_row = cr_rows[-2]  # Earlier value
        cr2_row = cr_rows[-1]  # Later value

        cr1 = float(cr1_row.get("cr_value", cr1_row.get("test_result", 0)))
        cr2 = float(cr2_row.get("cr_value", cr2_row.get("test_result", 0)))

        # Parse timestamps
        time1_str = cr1_row.get("report_time", "")
        time2_str = cr2_row.get("report_time", "")

        if isinstance(time1_str, str) and time1_str:
            time1 = datetime.fromisoformat(time1_str.replace("Z", "+00:00"))
            time2 = datetime.fromisoformat(time2_str.replace("Z", "+00:00"))
            delta_t_hours = (time2 - time1).total_seconds() / 3600
        else:
            delta_t_hours = 24.0  # Default to 24 hours if timestamps unavailable
    else:
        print(f"ERROR: Need at least 2 creatinine measurements (found {len(cr_rows)}) "
              f"or provide --cr1, --cr2, and --delta_t_hours overrides")
        return

    # Parse vitals for weight
    vital_rows = parse_mcp_result(data.get("vitals", "[]"))

    weight_kg = 70.0  # Default
    if weight_override is not None:
        weight_kg = weight_override
        print(f"INFO: Using override weight: {weight_kg} kg")
    elif vital_rows:
        weight_str = vital_rows[0].get("weight", "70")
        try:
            weight_kg = float(weight_str)
        except (ValueError, TypeError):
            weight_kg = 70.0

    # Estimate age: prefer override, then birth_date, then default
    if age_override is not None:
        age = age_override
    elif birth_date:
        if isinstance(birth_date, str):
            birth = datetime.fromisoformat(birth_date.replace("Z", "+00:00"))
        else:
            birth = birth_date
        age = (datetime.now() - birth).days // 365
    else:
        age = 54  # Default; should be confirmed clinically
        print(f"WARNING: birth_date is NULL for patient {patient_id}. Using default age={age}. "
              f"This may significantly affect eGFR calculation. "
              f"Use --age override to provide the correct age."

    # Calculate keGFR
    results = calculate_kegfr(
        age=age,
        sex=sex,
        cr1=cr1,
        cr2=cr2,
        delta_t_hours=delta_t_hours,
        weight_kg=weight_kg,
        is_black=is_black
    )

    # Output results
    sep = "=" * 60
    print(sep)
    print("Kinetic Estimated Glomerular Filtration Rate (keGFR)")
    print(sep)
    print(f"Patient ID:           {patient_id}")
    print(f"Age:                  {age} years")
    print(f"Sex:                  {sex}")
    print(f"Weight:               {weight_kg} kg")
    print(f"Race/Ethnicity:       {ethnicity}")
    print("-" * 60)
    print(f"Cr1 (earlier):        {cr1} mg/dL")
    print(f"Cr2 (later):          {cr2} mg/dL")
    print(f"Time interval:        {delta_t_hours:.1f} hours")
    print(f"dCr/dt:               {results['delta_Cr_per_day']:.2f} mg/dL/day")
    print("-" * 60)
    print(f"Static eGFR at Cr1:   {results['static_eGFR_Cr1']} mL/min/1.73m2")
    print(f"Static eGFR at Cr2:   {results['static_eGFR_Cr2']} mL/min/1.73m2")
    print(f"Average static eGFR:  {results['eGFR_average']} mL/min/1.73m2")
    print("-" * 60)
    print(f"Volume of distribution: {results['volume_of_distribution_L']} L ({results['volume_of_distribution_dL']:.0f} dL)")
    print(f"Cr generation rate:   {results['creatinine_generation_rate_mg_day']} mg/day")
    print(f"Accumulation rate:    {results['accumulation_rate_mg_day']} mg/day")
    if results.get('accumulation_exceeds_generation'):
        print(f"*** ACCUMULATION EXCEEDS GENERATION RATE - Near-zero effective filtration ***")
    print(sep)
    print(f"keGFR:                {results['keGFR']} mL/min/1.73m2")
    if results['raw_keGFR'] < 0:
        print(f"Raw keGFR (uncapped): {results['raw_keGFR']} mL/min/1.73m2")
    print(sep)
    print(f"Interpretation: {results['interpretation']}")
    print()

    # JSON output for programmatic use
    print("JSON_OUTPUT:")
    print(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Kinetic Estimated GFR (keGFR) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    parser.add_argument(
        "--age",
        type=int,
        default=None,
        help="Override patient age in years (if birth_date unavailable or incorrect)"
    )
    parser.add_argument(
        "--cr1",
        type=float,
        default=None,
        help="Override earlier serum creatinine value (mg/dL)"
    )
    parser.add_argument(
        "--cr2",
        type=float,
        default=None,
        help="Override later serum creatinine value (mg/dL)"
    )
    parser.add_argument(
        "--delta_t_hours",
        type=float,
        default=None,
        help="Override time interval between Cr1 and Cr2 in hours"
    )
    parser.add_argument(
        "--weight",
        type=float,
        default=None,
        help="Override patient weight in kg (e.g., use Adjusted Body Weight for obese patients with BMI > 30)"
    )
    args = parser.parse_args()

    asyncio.run(main_async(
        args.patient_id,
        age_override=args.age,
        cr1_override=args.cr1,
        cr2_override=args.cr2,
        delta_t_hours_override=args.delta_t_hours,
        weight_override=args.weight
    ))


if __name__ == "__main__":
    main()
