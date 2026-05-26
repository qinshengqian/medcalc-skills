#!/usr/bin/env python3
"""
Blood Volume Calculation with Obesity Adjustment and MABL.

Retrieves patient sex, height, weight, and lab results from the EHR database.
Calculates:
  - Total blood volume (Nadler formula, with Lemmens BSA-based obesity adjustment if BMI >= 30)
  - RBC volume and plasma volume using actual hematocrit
  - Maximum Allowable Blood Loss (MABL) using the Bourke logarithmic formula

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool result into a list of row dicts."""
    parsed = result
    if isinstance(result, str):
        parsed = json.loads(result)
    if isinstance(parsed, list) and len(parsed) > 0:
        item = parsed[0]
        if isinstance(item, dict) and "result" in item:
            rows = item["result"]
        else:
            rows = parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            rows = parsed["result"]
        else:
            rows = [parsed]
    else:
        rows = parsed
    if isinstance(rows, str):
        rows = json.loads(rows)
    return rows


async def get_patient_vitals(patient_id: str) -> dict:
    """Retrieve sex, height, and weight from the EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = """
    SELECT vs.patient_id, vs.height, vs.weight, pi.gender
    FROM vital_signs vs
    JOIN patient_information pi ON vs.patient_id = pi.patient_id
    WHERE vs.patient_id = '{patient_id}'
      AND vs.height IS NOT NULL
      AND vs.weight IS NOT NULL
    ORDER BY vs.measure_time DESC
    LIMIT 1
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    rows = parse_mcp_result(result)
    if not rows:
        raise ValueError(f"No height/weight data found for patient {patient_id}")

    row = rows[0] if isinstance(rows, list) else rows

    height_str = str(row["height"]).strip()
    weight_str = str(row["weight"]).strip()
    height_val = float(re.sub(r'[^0-9.\-]', '', height_str))
    weight_val = float(re.sub(r'[^0-9.\-]', '', weight_str))

    return {
        "gender": row["gender"],
        "height_cm": height_val,
        "weight_kg": weight_val
    }


async def get_patient_labs(patient_id: str) -> dict:
    """Retrieve the most recent hemoglobin and hematocrit from lab results."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = """
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%hemoglobin%'
        OR test_item_name ILIKE '%hgb%'
        OR test_item_name ILIKE '%hematocrit%'
        OR test_item_name ILIKE '%hct%'
      )
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    LIMIT 20
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    rows = parse_mcp_result(result)
    if not rows:
        return {"hemoglobin": None, "hematocrit": None, "hb_unit": None, "hct_unit": None}

    hemoglobin = None
    hematocrit = None
    hb_unit = None
    hct_unit = None

    for row in rows:
        name = str(row.get("test_item_name", "")).lower().strip()
        val_str = str(row.get("test_result", "")).strip()
        unit = str(row.get("unit", "")).strip()

        try:
            val = float(re.sub(r'[^0-9.\-]', '', val_str))
        except (ValueError, TypeError):
            continue

        if "hematocrit" in name or name == "hct":
            if hematocrit is None:
                hematocrit = val
                hct_unit = unit
        elif "hemoglobin" in name or name in ("hgb", "hb"):
            if hemoglobin is None:
                hemoglobin = val
                hb_unit = unit

    return {"hemoglobin": hemoglobin, "hematocrit": hematocrit, "hb_unit": hb_unit, "hct_unit": hct_unit}


def calculate_blood_volume_nadler(sex: str, height_cm: float, weight_kg: float) -> float:
    """
    Calculate blood volume using the Nadler formula (total body weight).
    Returns TBV in mL.
    """
    height_m = height_cm / 100.0
    if sex.lower() in ["male", "m"]:
        tbv_l = (0.3669 * (height_m ** 3)) + (0.03219 * weight_kg) + 0.6041
    elif sex.lower() in ["female", "f"]:
        tbv_l = (0.3561 * (height_m ** 3)) + (0.03308 * weight_kg) + 0.1833
    else:
        raise ValueError(f"Unknown sex: {sex}")
    return tbv_l * 1000  # Convert L to mL


def calculate_bsa_du_bois(height_cm: float, weight_kg: float) -> float:
    """
    Calculate Body Surface Area using the Du Bois formula.
    BSA (m^2) = 0.007184 * height^0.725 * weight^0.425
    """
    return 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)


def calculate_blood_volume_lemmens_bsa(sex: str, height_cm: float, weight_kg: float) -> float:
    """
    Calculate blood volume using the Lemmens-Bernstein-Brodsky BSA-based formula.
    BV (mL) = BSA * k
    where k = 2530 for males, 2370 for females (Lemmens et al. 2006)
    BSA calculated using the Du Bois formula.
    Returns TBV in mL.
    """
    bsa = calculate_bsa_du_bois(height_cm, weight_kg)
    if sex.lower() in ["male", "m"]:
        k = 2530
    else:
        k = 2370
    return bsa * k


def calculate_mabl(ebv_ml: float, hct_initial: float, hct_target: float) -> dict:
    """
    Calculate Maximum Allowable Blood Loss.

    Bourke logarithmic formula (accounts for hemodilution):
      MABL = EBV * ln(Hct_i / Hct_f)

    Simple linear formula (overestimates in practice):
      MABL_simple = EBV * (Hct_i - Hct_f) / Hct_i

    Returns dict with both values in mL.
    """
    mabl_bourke = ebv_ml * math.log(hct_initial / hct_target)
    mabl_simple = ebv_ml * (hct_initial - hct_target) / hct_initial
    return {
        "mabl_bourke_ml": round(mabl_bourke, 1),
        "mabl_simple_ml": round(mabl_simple, 1)
    }


async def main():
    parser = argparse.ArgumentParser(description="Blood Volume Calculation with Obesity Adjustment and MABL")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    # Step 1: Retrieve patient vitals
    vitals = await get_patient_vitals(args.patient_id)
    sex = vitals["gender"]
    height_cm = vitals["height_cm"]
    weight_kg = vitals["weight_kg"]
    height_m = height_cm / 100.0

    # Step 2: Retrieve lab results
    labs = await get_patient_labs(args.patient_id)

    # Step 3: Calculate BMI and BSA
    bmi = weight_kg / (height_m ** 2)
    bsa = calculate_bsa_du_bois(height_cm, weight_kg)
    is_obese = bmi >= 30.0

    # Step 4: Calculate blood volumes
    # Nadler with total body weight (standard)
    nadler_tbv = calculate_blood_volume_nadler(sex, height_cm, weight_kg)

    # Choose preferred BV based on obesity status
    if is_obese:
        # Use Lemmens BSA-based formula for obese patients
        preferred_tbv = calculate_blood_volume_lemmens_bsa(sex, height_cm, weight_kg)
        method = "Lemmens-Bernstein-Brodsky (BSA-based, obesity-adjusted)"
    else:
        preferred_tbv = nadler_tbv
        method = "Nadler (standard)"

    bv_per_kg = preferred_tbv / weight_kg

    # Step 5: Determine hematocrit to use
    if labs["hematocrit"] is not None:
        hct_unit = labs.get("hct_unit", "")
        actual_hct = labs["hematocrit"]
        # If hematocrit is in %, convert to decimal
        if hct_unit and "%" in hct_unit and actual_hct > 1:
            actual_hct = actual_hct / 100.0
        elif actual_hct > 1:
            actual_hct = actual_hct / 100.0
        hct_source = f"lab result ({labs['hematocrit']}{'%' if labs['hematocrit'] > 1 else ''})"
    elif labs["hemoglobin"] is not None:
        # Estimate Hct from Hb: Hct ~ Hb (g/dL) * 3 / 100
        hb_val = labs["hemoglobin"]
        actual_hct = (hb_val * 3.0) / 100.0
        hct_source = f"estimated from Hb {hb_val} g/dL"
    else:
        if sex.lower() in ["male", "m"]:
            actual_hct = 0.45
        else:
            actual_hct = 0.40
        hct_source = "sex-specific average (no lab data)"

    # RBC and Plasma volumes using actual Hct
    rbc_volume = preferred_tbv * actual_hct
    plasma_volume = preferred_tbv * (1 - actual_hct)

    # Step 6: Calculate MABL
    target_hct = 0.21  # Transfusion trigger for unstable trauma patient
    if actual_hct > target_hct:
        mabl = calculate_mabl(preferred_tbv, actual_hct, target_hct)
    else:
        mabl = {"mabl_bourke_ml": 0, "mabl_simple_ml": 0}

    # Step 7: Output results
    print("=" * 65)
    print("BLOOD VOLUME CALCULATION WITH OBESITY ADJUSTMENT & MABL")
    print("=" * 65)
    print(f"Patient ID:                {args.patient_id}")
    print(f"Sex:                       {'Male' if sex.lower() in ['male','m'] else 'Female'}")
    print(f"Height:                    {height_cm:.1f} cm ({height_m:.2f} m)")
    print(f"Weight:                    {weight_kg:.1f} kg")
    print(f"BMI:                       {bmi:.1f} kg/m^2 ({'OBESE' if is_obese else 'Non-obese'})")
    print(f"BSA (Du Bois):             {bsa:.2f} m^2")
    print("-" * 65)

    print("\n--- Blood Volume Estimates ---")
    print(f"Nadler TBV (actual wt):    {nadler_tbv:.1f} mL ({nadler_tbv/1000:.2f} L)")
    print(f"                           [{nadler_tbv/weight_kg:.1f} mL/kg]")
    if is_obese:
        print(f"Lemmens TBV (BSA-based):   {preferred_tbv:.1f} mL ({preferred_tbv/1000:.2f} L)")
        k_val = 2530 if sex.lower() in ["male", "m"] else 2370
        print(f"                           [BSA {bsa:.2f} m^2 x {k_val}]")
        print(f"                           [{bv_per_kg:.1f} mL/kg effective]")
        overestimation = nadler_tbv - preferred_tbv
        if overestimation > 0:
            print(f"Nadler overestimates by:   {overestimation:.1f} mL ({overestimation/preferred_tbv*100:.1f}%)")
        else:
            print(f"Lemmens exceeds Nadler by: {-overestimation:.1f} mL")
    else:
        print(f"Preferred method:          {method}")
        print(f"                           [{bv_per_kg:.1f} mL/kg]")

    print(f"\n  Preferred TBV:           {preferred_tbv:.1f} mL ({preferred_tbv/1000:.2f} L)")
    print(f"  Method:                  {method}")
    print(f"  BV per kg (actual wt):   {bv_per_kg:.1f} mL/kg")

    print("\n--- Component Volumes (using actual Hct) ---")
    print(f"Hematocrit used:           {actual_hct:.2f} ({actual_hct*100:.0f}%) -- {hct_source}")
    print(f"RBC Volume:                {rbc_volume:.1f} mL ({rbc_volume/1000:.2f} L)")
    print(f"Plasma Volume:             {plasma_volume:.1f} mL ({plasma_volume/1000:.2f} L)")

    print("\n--- Maximum Allowable Blood Loss (MABL) ---")
    print(f"Target Hct (trigger):      {target_hct*100:.0f}%")
    print(f"Initial Hct:               {actual_hct*100:.0f}%")
    if actual_hct > target_hct:
        print(f"MABL (Bourke log):         {mabl['mabl_bourke_ml']:.1f} mL ({mabl['mabl_bourke_ml']/1000:.2f} L)")
        print(f"MABL (simple linear):      {mabl['mabl_simple_ml']:.1f} mL ({mabl['mabl_simple_ml']/1000:.2f} L)")
        print(f"\n  >> Recommended MABL:      {mabl['mabl_bourke_ml']:.1f} mL ({mabl['mabl_bourke_ml']/1000:.2f} L)")
        print(f"    (Bourke formula is more conservative and accounts for hemodilution)")
        pct_tbv = mabl['mabl_bourke_ml'] / preferred_tbv * 100
        print(f"    This represents {pct_tbv:.1f}% of total blood volume")
    else:
        print(f"  !! Current Hct ({actual_hct*100:.0f}%) is already at or below transfusion trigger ({target_hct*100:.0f}%)")
        print(f"  >> IMMEDIATE TRANSFUSION INDICATED")

    print("\n" + "=" * 65)
    print("Clinical Context (based on preferred TBV):")
    tbv = preferred_tbv
    print(f"  15% TBV loss (Class I):   {tbv * 0.15:.0f} mL  -- mild tachycardia")
    print(f"  30% TBV loss (Class II):  {tbv * 0.30:.0f} mL  -- tachycardia, narrowed pulse pressure")
    print(f"  40% TBV loss (Class III): {tbv * 0.40:.0f} mL  -- significant hypotension")
    print(f"  >40% TBV loss (Class IV): >{tbv * 0.40:.0f} mL  -- life-threatening hemorrhage")
    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())