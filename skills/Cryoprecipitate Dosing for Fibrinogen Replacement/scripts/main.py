#!/usr/bin/env python3
"""
Cryoprecipitate Dosing for Fibrinogen Replacement Calculator

Estimates the number of cryoprecipitate units required to raise plasma
fibrinogen to a target level based on patient weight, current fibrinogen,
goal fibrinogen, and fibrinogen content per unit of cryoprecipitate.

Formula:
    Plasma Volume (dL) = Weight (kg) * 40 / 100
    Fibrinogen Deficit (mg/dL) = Goal Fibrinogen - Current Fibrinogen
    Total Fibrinogen Needed (mg) = Deficit * Plasma Volume (dL)
    Units of Cryoprecipitate = ceil(Total Needed / Fibrinogen per Unit)
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve weight and fibrinogen data from the EHR database."""

    # Get weight from vital_signs
    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT weight FROM vital_signs "
                f"WHERE patient_id = '{patient_id}' "
                "AND weight IS NOT NULL "
                "ORDER BY measure_time DESC LIMIT 1;"
            )
        },
    )
    weight_data = json.loads(weight_result) if isinstance(weight_result, str) else weight_result
    weight_kg = None
    if weight_data and len(weight_data) > 0 and "result" in weight_data[0]:
        rows = weight_data[0]["result"]
        if isinstance(rows, list) and len(rows) > 0 and isinstance(rows[0], dict):
            weight_str = str(rows[0].get("weight", "")).strip()
            if weight_str and weight_str.lower() not in ("null", "none", ""):
                weight_str = weight_str.replace('kg', '').replace('Kg', '').replace('KG', '').strip()
                weight_kg = float(weight_str)

    # Get fibrinogen from laboratory_result
    fib_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT test_result, unit FROM laboratory_result "
                f"WHERE patient_id = '{patient_id}' "
                "AND test_item_name ILIKE '%fibrinogen%' "
                "AND is_valid IS NOT FALSE "
                "ORDER BY report_time DESC LIMIT 1;"
            )
        },
    )
    fib_data = json.loads(fib_result) if isinstance(fib_result, str) else fib_result
    fibrinogen_current = None
    fibrinogen_unit = None
    if fib_data and len(fib_data) > 0 and "result" in fib_data[0]:
        rows = fib_data[0]["result"]
        if isinstance(rows, list) and len(rows) > 0 and isinstance(rows[0], dict):
            fib_str = str(rows[0].get("test_result", "")).strip()
            if fib_str and fib_str.lower() not in ("null", "none", ""):
                fibrinogen_current = float(fib_str)
                fibrinogen_unit = rows[0].get("unit", "mg/dL")

    # Convert to mg/dL if necessary (g/L -> mg/dL: multiply by 100)
    if fibrinogen_current is not None and fibrinogen_unit and "g/L" in fibrinogen_unit:
        fibrinogen_current = fibrinogen_current * 100
        fibrinogen_unit = "mg/dL"

    # Fallback: If weight not found in vital_signs, try admission_record for BMI
    if weight_kg is None:
        import re
        adm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT personal_history, physical_examination, document_content FROM admission_record "
                    f"WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE "
                    "ORDER BY record_time DESC LIMIT 1;"
                )
            },
        )
        adm_data = json.loads(adm_result) if isinstance(adm_result, str) else adm_result
        if adm_data and len(adm_data) > 0 and "result" in adm_data[0]:
            rows = adm_data[0]["result"]
            if isinstance(rows, list) and len(rows) > 0 and isinstance(rows[0], dict):
                for field in ["personal_history", "physical_examination", "document_content"]:
                    text = str(rows[0].get(field, ""))
                    bmi_match = re.search(r"BMI\s*(\d+\.?\d*)\s*kg/m2", text, re.IGNORECASE)
                    if not bmi_match:
                        bmi_match = re.search(r"BMI\s*(\d+\.?\d*)", text, re.IGNORECASE)
                    if bmi_match:
                        bmi = float(bmi_match.group(1))
                        # Also try to find height
                        height_result2 = await manager.execute(
                            server_name="postgres_executor",
                            tool_name="run_read_only_sql",
                            arguments={
                                "query": (
                                    "SELECT height FROM vital_signs "
                                    f"WHERE patient_id = '{patient_id}' "
                                    "AND height IS NOT NULL "
                                    "ORDER BY measure_time DESC LIMIT 1;"
                                )
                            },
                        )
                        h_data = json.loads(height_result2) if isinstance(height_result2, str) else height_result2
                        height_cm = None
                        if h_data and len(h_data) > 0 and "result" in h_data[0]:
                            h_rows = h_data[0]["result"]
                            if isinstance(h_rows, list) and len(h_rows) > 0 and isinstance(h_rows[0], dict):
                                h_str = str(h_rows[0].get("height", "")).strip()
                                if h_str and h_str.lower() not in ("null", "none", ""):
                                    height_cm = float(h_str.replace('cm', '').strip())
                        # If no height in DB, search admission text for height
                        if height_cm is None:
                            for f2 in ["personal_history", "physical_examination", "document_content"]:
                                txt = str(rows[0].get(f2, ""))
                                ht_match = re.search(r"(\d+\.?\d*)\s*cm", txt)
                                if not ht_match:
                                    ht_match = re.search(r"height\s*(\d+\.?\d*)", txt, re.IGNORECASE)
                                if ht_match:
                                    height_cm = float(ht_match.group(1))
                                    break
                        if height_cm is not None and height_cm > 0:
                            weight_kg = round(bmi * (height_cm / 100) ** 2, 1)
                        else:
                            # Use default height estimate: 170 cm for male, 160 cm for female
                            # Try to get gender from patient_information
                            gender_result = await manager.execute(
                                server_name="postgres_executor",
                                tool_name="run_read_only_sql",
                                arguments={
                                    "query": (
                                        "SELECT gender FROM patient_information "
                                        f"WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE LIMIT 1;"
                                    )
                                },
                            )
                            g_data = json.loads(gender_result) if isinstance(gender_result, str) else gender_result
                            default_height = 170  # male default
                            if g_data and len(g_data) > 0 and "result" in g_data[0]:
                                g_rows = g_data[0]["result"]
                                if isinstance(g_rows, list) and len(g_rows) > 0 and isinstance(g_rows[0], dict):
                                    gender_val = str(g_rows[0].get("gender", "")).strip().lower()
                                    if gender_val and "f" in gender_val:
                                        default_height = 160
                            weight_kg = round(bmi * (default_height / 100) ** 2, 1)
                        break

    return {
        "weight_kg": weight_kg,
        "fibrinogen_current_mg_dl": fibrinogen_current,
        "fibrinogen_unit": fibrinogen_unit,
    }


def calculate_cryoprecipitate_dosing(
    weight_kg: float,
    fibrinogen_current_mg_dl: float,
    goal_fibrinogen_mg_dl: float = 150,
    fibrinogen_per_unit_mg: float = 250,
    plasma_volume_factor: float = 40,
) -> dict:
    """
    Calculate cryoprecipitate dosing for fibrinogen replacement.

    Parameters
    ----------
    weight_kg : float
        Patient weight in kilograms.
    fibrinogen_current_mg_dl : float
        Current fibrinogen level in mg/dL.
    goal_fibrinogen_mg_dl : float
        Target fibrinogen level in mg/dL (default 150 for active bleeding).
    fibrinogen_per_unit_mg : float
        Fibrinogen content per unit of cryoprecipitate in mg (default 250).
    plasma_volume_factor : float
        Plasma volume estimation factor in mL/kg (default 40).

    Returns
    -------
    dict with calculation results.
    """
    # Step 1: Estimate plasma volume
    plasma_volume_ml = weight_kg * plasma_volume_factor
    plasma_volume_dl = plasma_volume_ml / 100

    # Step 2: Calculate fibrinogen deficit
    fibrinogen_deficit = goal_fibrinogen_mg_dl - fibrinogen_current_mg_dl

    if fibrinogen_deficit <= 0:
        return {
            "weight_kg": weight_kg,
            "fibrinogen_current_mg_dl": fibrinogen_current_mg_dl,
            "goal_fibrinogen_mg_dl": goal_fibrinogen_mg_dl,
            "plasma_volume_dl": round(plasma_volume_dl, 1),
            "fibrinogen_deficit_mg_dl": round(fibrinogen_deficit, 1),
            "total_fibrinogen_needed_mg": 0,
            "fibrinogen_per_unit_mg": fibrinogen_per_unit_mg,
            "units_required": 0,
            "message": "Current fibrinogen already at or above target. No cryoprecipitate needed.",
        }

    # Step 3: Calculate total fibrinogen needed
    total_fibrinogen_needed_mg = fibrinogen_deficit * plasma_volume_dl

    # Step 4: Calculate units of cryoprecipitate
    units_exact = total_fibrinogen_needed_mg / fibrinogen_per_unit_mg
    units_required = math.ceil(units_exact)

    return {
        "weight_kg": weight_kg,
        "fibrinogen_current_mg_dl": fibrinogen_current_mg_dl,
        "goal_fibrinogen_mg_dl": goal_fibrinogen_mg_dl,
        "plasma_volume_dl": round(plasma_volume_dl, 1),
        "fibrinogen_deficit_mg_dl": round(fibrinogen_deficit, 1),
        "total_fibrinogen_needed_mg": round(total_fibrinogen_needed_mg, 1),
        "fibrinogen_per_unit_mg": fibrinogen_per_unit_mg,
        "units_required": units_required,
        "message": f"Administer {units_required} units of cryoprecipitate to raise fibrinogen from {fibrinogen_current_mg_dl} mg/dL to ≥{goal_fibrinogen_mg_dl} mg/dL.",
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Cryoprecipitate Dosing for Fibrinogen Replacement Calculator"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID"
    )
    parser.add_argument(
        "--goal_fibrinogen",
        type=float,
        default=150,
        help="Target fibrinogen level in mg/dL (default: 150)",
    )
    parser.add_argument(
        "--fibrinogen_per_unit",
        type=float,
        default=250,
        help="Fibrinogen content per cryo unit in mg (default: 250)",
    )
    parser.add_argument(
        "--weight",
        type=float,
        default=None,
        help="Patient weight in kg (overrides EHR value; used if EHR weight unavailable)",
    )
    args = parser.parse_args()

    # Initialize MCP manager for database access
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Retrieve patient data from EHR
        patient_data = await get_patient_data(args.patient_id, manager)

        weight_kg = args.weight if args.weight is not None else patient_data.get("weight_kg")
        fibrinogen_current = patient_data.get("fibrinogen_current_mg_dl")

        if weight_kg is None:
            print(f"ERROR: Could not retrieve weight for patient {args.patient_id} and no manual weight provided. Use --weight to specify.")
            sys.exit(1)
        if fibrinogen_current is None:
            print(f"ERROR: Could not retrieve fibrinogen for patient {args.patient_id}")
            sys.exit(1)

        # Perform calculation
        result = calculate_cryoprecipitate_dosing(
            weight_kg=weight_kg,
            fibrinogen_current_mg_dl=fibrinogen_current,
            goal_fibrinogen_mg_dl=args.goal_fibrinogen,
            fibrinogen_per_unit_mg=args.fibrinogen_per_unit,
        )

        # Output results
        print("\n" + "=" * 60)
        print("CRYOPRECIPITATE DOSING FOR FIBRINOGEN REPLACEMENT")
        print("=" * 60)
        print(f"Patient ID:                  {args.patient_id}")
        print(f"Patient Weight:              {result['weight_kg']} kg")
        print(f"Current Fibrinogen:          {result['fibrinogen_current_mg_dl']} mg/dL")
        print(f"Goal Fibrinogen:             {result['goal_fibrinogen_mg_dl']} mg/dL")
        print(f"Fibrinogen Deficit:          {result['fibrinogen_deficit_mg_dl']} mg/dL")
        print(f"Estimated Plasma Volume:     {result['plasma_volume_dl']} dL")
        print(f"Total Fibrinogen Needed:     {result['total_fibrinogen_needed_mg']} mg")
        print(f"Fibrinogen per Cryo Unit:    {result['fibrinogen_per_unit_mg']} mg")
        print(f"Cryoprecipitate Units:       {result['units_required']} units")
        print("-" * 60)
        print(f"RECOMMENDATION: {result['message']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
