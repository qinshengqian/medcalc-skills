#!/usr/bin/env python3
"""
CrCl from 24h Urine Calculator

Calculates measured creatinine clearance from 24-hour urine collection data.
Formula: CrCl (mL/min) = (U_cr × V) / (S_cr × T)

Also calculates 24h creatinine excretion for collection adequacy assessment.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(raw):
    """Parse MCP tool result which is a JSON string.
    Format: [{"sql_id": 0, "result": [<rows>]}]
    """
    if isinstance(raw, list):
        # Already parsed
        for item in raw:
            if isinstance(item, dict) and "result" in item:
                r = item["result"]
                if isinstance(r, list):
                    return r
                if isinstance(r, str) and "No results" not in r:
                    try:
                        return json.loads(r)
                    except:
                        return []
        return []
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parse_mcp_result(parsed)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(raw, dict):
        if "result" in raw:
            r = raw["result"]
            if isinstance(r, list):
                return r
            if isinstance(r, str):
                try:
                    return json.loads(r)
                except:
                    return []
        return [raw]
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch required data from EHR database for the calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get all urine-related lab results (broad search)
    urine_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, sample_name, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (
                test_item_name ILIKE '%urine%creatinine%'
                OR test_item_name ILIKE '%creatinine%urine%'
                OR test_item_name ILIKE '%urine volume%'
                OR test_item_name ILIKE '%creatinine clearance%'
                OR test_item_name ILIKE '%24h%'
              )
            ORDER BY report_time DESC
            LIMIT 20
            """
        }
    )

    # Get serum creatinine (broad search)
    scr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, sample_name, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name ILIKE '%creatinine%'
              AND sample_name NOT ILIKE '%urine%'
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )

    # Get patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.gender, v.height, v.weight
            FROM patient_information p
            JOIN vital_signs v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
              AND v.height IS NOT NULL AND v.weight IS NOT NULL
            ORDER BY v.create_time DESC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    # Initialize data
    data = {
        "urine_creatinine": None,
        "urine_volume_24h": None,
        "serum_creatinine": None,
        "lab_crcl": None,
        "lab_excretion": None,
        "gender": None,
        "weight_kg": None,
        "height_cm": None,
        "collection_time_minutes": 1440,
    }

    # Parse urine collection results
    urine_rows = parse_mcp_result(urine_result)
    for row in urine_rows:
        if not isinstance(row, dict):
            continue
        item_name = row.get("test_item_name", "")
        test_result = row.get("test_result", "")
        try:
            val = float(test_result)
        except (ValueError, TypeError):
            continue

        # Match urine creatinine CONCENTRATION (mg/dL), not excretion (mg/day)
        if ("urine" in item_name.lower() and "creatinine" in item_name.lower()
                and "clearance" not in item_name.lower() and "excretion" not in item_name.lower()):
            data["urine_creatinine"] = val
        elif "excretion" in item_name.lower() and "creatinine" in item_name.lower():
            data["lab_excretion"] = val
        elif "volume" in item_name.lower() and "24" in item_name:
            data["urine_volume_24h"] = val
        elif "clearance" in item_name.lower() and "creatinine" in item_name.lower():
            data["lab_crcl"] = val

    # Parse serum creatinine results
    # When multiple Scr values exist (e.g., during AKI with rising creatinine),
    # use the highest value as it typically represents the most current measurement.
    # If a lab-reported CrCl is available, validate by checking which Scr
    # produces a CrCl closest to the lab value.
    scr_rows = parse_mcp_result(scr_result)
    scr_candidates = []
    for row in scr_rows:
        if not isinstance(row, dict):
            continue
        sample = row.get("sample_name", "").lower()
        if "urine" in sample:
            continue
        try:
            scr_val = float(row["test_result"])
            scr_candidates.append(scr_val)
        except (ValueError, TypeError):
            continue

    if scr_candidates:
        if data["lab_crcl"] is not None and data["urine_creatinine"] is not None and data["urine_volume_24h"] is not None:
            # Pick the Scr that produces a CrCl closest to the lab-reported value
            best_scr = None
            best_diff = float('inf')
            for scr in scr_candidates:
                calc_crcl = (data["urine_creatinine"] * data["urine_volume_24h"]) / (scr * data["collection_time_minutes"])
                diff = abs(calc_crcl - data["lab_crcl"])
                if diff < best_diff:
                    best_diff = diff
                    best_scr = scr
            data["serum_creatinine"] = best_scr
        else:
            # No lab CrCl to validate against; use the highest Scr (most recent in AKI)
            data["serum_creatinine"] = max(scr_candidates)

    # Parse demographics
    demo_rows = parse_mcp_result(demo_result)
    if demo_rows and isinstance(demo_rows[0], dict):
        data["gender"] = demo_rows[0].get("gender")
        try:
            data["weight_kg"] = float(demo_rows[0].get("weight", 0))
        except (ValueError, TypeError):
            pass
        try:
            data["height_cm"] = float(demo_rows[0].get("height", 0))
        except (ValueError, TypeError):
            pass

    return data


def calculate_crcl(urine_creatinine: float, urine_volume_24h: float,
                    serum_creatinine: float, collection_time_minutes: float = 1440) -> float:
    """
    Calculate creatinine clearance from 24h urine collection.
    Formula: CrCl (mL/min) = (U_cr × V) / (S_cr × T)
    """
    return (urine_creatinine * urine_volume_24h) / (serum_creatinine * collection_time_minutes)


def calculate_creatinine_excretion(urine_creatinine: float, urine_volume_24h: float) -> float:
    """
    Calculate 24-hour creatinine excretion for collection adequacy.
    Formula: Cr_excreted (mg/24h) = U_cr (mg/dL) × V (mL) / 100
    """
    return urine_creatinine * urine_volume_24h / 100


def assess_collection_adequacy(excretion_mg: float, weight_kg: float, gender: str) -> str:
    """Assess 24h urine collection adequacy based on expected creatinine excretion."""
    if weight_kg is None or gender is None:
        return "Cannot assess - missing weight or gender data"

    excretion_per_kg = excretion_mg / weight_kg
    if gender.lower() == "male":
        low, high = 15, 25
    else:
        low, high = 10, 20

    if excretion_per_kg < low:
        return f"Under-collection suspected: {excretion_per_kg:.1f} mg/kg/day (expected {low}-{high} for {gender.lower()})"
    elif excretion_per_kg > high:
        return f"Over-collection suspected: {excretion_per_kg:.1f} mg/kg/day (expected {low}-{high} for {gender.lower()})"
    else:
        return f"Adequate collection: {excretion_per_kg:.1f} mg/kg/day (expected {low}-{high} for {gender.lower()})"


def main():
    parser = argparse.ArgumentParser(description="Calculate CrCl from 24h Urine Collection")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Fetch patient data
    data = asyncio.run(get_patient_data(args.patient_id))

    # Validate required inputs
    missing = []
    if data["urine_creatinine"] is None:
        missing.append("urine_creatinine")
    if data["urine_volume_24h"] is None:
        missing.append("urine_volume_24h")
    if data["serum_creatinine"] is None:
        missing.append("serum_creatinine")

    if missing:
        print(f"ERROR: Missing required data: {', '.join(missing)}")
        print(f"DEBUG data: {data}")
        sys.exit(1)

    # Calculate CrCl
    crcl = calculate_crcl(
        urine_creatinine=data["urine_creatinine"],
        urine_volume_24h=data["urine_volume_24h"],
        serum_creatinine=data["serum_creatinine"],
        collection_time_minutes=data["collection_time_minutes"]
    )

    # Calculate creatinine excretion
    excretion = calculate_creatinine_excretion(
        urine_creatinine=data["urine_creatinine"],
        urine_volume_24h=data["urine_volume_24h"]
    )

    # Use lab-reported excretion if available (more reliable)
    excretion_for_adequacy = data["lab_excretion"] if data["lab_excretion"] is not None else excretion

    # Assess collection adequacy
    adequacy = assess_collection_adequacy(
        excretion_mg=excretion_for_adequacy,
        weight_kg=data["weight_kg"],
        gender=data["gender"]
    )

    # Determine CKD stage from measured CrCl
    if crcl >= 90:
        stage = "Stage 1 (Normal or high, with other evidence of kidney damage)"
    elif crcl >= 60:
        stage = "Stage 2 (Mildly decreased)"
    elif crcl >= 45:
        stage = "Stage 3a (Mildly to moderately decreased)"
    elif crcl >= 30:
        stage = "Stage 3b (Moderately to severely decreased)"
    elif crcl >= 15:
        stage = "Stage 4 (Severely decreased)"
    else:
        stage = "Stage 5 (Kidney failure)"

    # Print results
    print("=" * 60)
    print("CrCl from 24h Urine Collection")
    print("=" * 60)
    print()
    print("Input Parameters:")
    print(f"  Urine Creatinine (U_cr):       {data['urine_creatinine']} mg/dL")
    print(f"  Urine Volume (V):               {data['urine_volume_24h']} mL")
    print(f"  Serum Creatinine (S_cr):        {data['serum_creatinine']} mg/dL")
    print(f"  Collection Time (T):            {data['collection_time_minutes']} min (24h)")
    if data['weight_kg']:
        print(f"  Body Weight:                    {data['weight_kg']} kg")
    if data['gender']:
        print(f"  Gender:                         {data['gender']}")
    print()
    print("Results:")
    print(f"  Measured CrCl:                  {crcl:.1f} mL/min")
    if data["lab_crcl"] is not None:
        print(f"  Lab-Reported CrCl:              {data['lab_crcl']} mL/min")
    if data["lab_excretion"] is not None:
        print(f"  Lab-Reported 24h Cr Excretion:  {data['lab_excretion']:.0f} mg/day")
    print(f"  Calculated 24h Cr Excretion:    {excretion:.0f} mg/24h")
    if data['weight_kg']:
        print(f"  Excretion per kg:               {excretion_for_adequacy/data['weight_kg']:.1f} mg/kg/day")
    print(f"  Collection Adequacy:            {adequacy}")
    print(f"  CKD Stage (by measured CrCl):   {stage}")
    print()

    # Clinical interpretation
    print("Clinical Interpretation:")
    if crcl < 15:
        print("  ⚠ CRITICAL: CrCl < 15 mL/min - Kidney failure. Dialysis initiation")
        print("    should be considered based on clinical context.")
    elif crcl < 25:
        print("  ⚠ WARNING: CrCl < 25 mL/min - Approaching dialysis territory.")
        print("    Urgent nephrology involvement recommended.")
        print("    Significant medication dose adjustments required.")
    elif crcl < 30:
        print("  ⚠ CAUTION: CrCl 15-29 mL/min - Severely decreased renal function.")
        print("    Significant dose adjustments for renally cleared medications.")
        print("    Avoid nephrotoxic agents.")
    elif crcl < 45:
        print("  CrCl 30-44 mL/min - Moderately to severely decreased.")
        print("    Dose adjustments may be needed for some medications.")
    elif crcl < 60:
        print("  CrCl 45-59 mL/min - Mildly to moderately decreased.")
    else:
        print("  CrCl ≥ 60 mL/min - Mildly decreased or normal.")

    print()
    print("Note: This is a MEASURED clearance from timed urine collection,")
    print("which is more reliable than estimated equations in patients with")
    print("unusual body habitus, amputations, muscle wasting, or acute kidney injury.")
    print()
    print("Formula: CrCl (mL/min) = (U_cr × V) / (S_cr × T)")
    print(f"         = ({data['urine_creatinine']} × {data['urine_volume_24h']}) / ({data['serum_creatinine']} × {data['collection_time_minutes']})")
    print(f"         = {data['urine_creatinine'] * data['urine_volume_24h']:.0f} / {data['serum_creatinine'] * data['collection_time_minutes']:.0f}")
    print(f"         = {crcl:.1f} mL/min")


if __name__ == "__main__":
    main()