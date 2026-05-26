#!/usr/bin/env python3
"""
Residual Kidney Function (RKF) Calculator

Calculates RKF as the average of 24-hour creatinine clearance and urea clearance,
providing a more accurate estimate of true GFR than either clearance alone.

Also incorporates lab-measured clearance values when available for comparison.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP execute result into a list of row dicts."""
    if result is None:
        return []

    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(parsed, list):
        if len(parsed) > 0 and isinstance(parsed[0], dict):
            if "result" in parsed[0]:
                inner = parsed[0]["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        return []
            return parsed
        return parsed

    if isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []

    return []


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve all necessary data from the EHR database for RKF calculation."""

    combined_query = f"""
    SELECT test_item_name, test_result, unit, report_time, sample_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%Urine Volume%'
        OR test_item_name ILIKE '%Creatinine, Urine%'
        OR test_item_name ILIKE '%Urea Nitrogen, Urine%'
        OR (test_item_name ILIKE '%Creatinine%' AND sample_name ILIKE '%Serum%')
        OR (test_item_name ILIKE '%Urea Nitrogen%' AND sample_name ILIKE '%Serum%')
        OR test_item_name ILIKE '%Creatinine Clearance%'
        OR test_item_name ILIKE '%Urea Clearance%'
      )
    ORDER BY report_time DESC
    LIMIT 30
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": combined_query}
    )

    rows = parse_mcp_result(result)

    data = {}
    serum_cr_values = []
    for row in rows:
        name = row.get("test_item_name", "")
        value = row.get("test_result", "")
        sample = row.get("sample_name", "")

        if "Urine Volume" in name:
            data["urine_volume_ml"] = float(value)
        elif "Creatinine" in name and "Urine" in name and "Ratio" not in name and "Clearance" not in name and "Albumin" not in name:
            data["urine_creatinine_mg_dl"] = float(value)
        elif "Urea" in name and "Urine" in name and "Clearance" not in name:
            data["urine_urea_nitrogen_mg_dl"] = float(value)
        elif "Creatinine" in name and "Serum" in sample and "Clearance" not in name and "Ratio" not in name:
            serum_cr_values.append(float(value))
        elif "Urea Nitrogen" in name and "Serum" in sample and "Clearance" not in name and "bun_mg_dl" not in data:
            data["bun_mg_dl"] = float(value)
        elif "Creatinine Clearance" in name and "24" in name:
            data["measured_crcl"] = float(value)
        elif "Urea Clearance" in name and "24" in name:
            data["measured_urea_cl"] = float(value)

    # Use the highest serum Cr value (most current in AKI context)
    if serum_cr_values:
        data["serum_creatinine_mg_dl"] = max(serum_cr_values)
        data["all_serum_cr_values"] = sorted(serum_cr_values, reverse=True)

    return data


def calculate_rkf(data: dict) -> dict:
    """
    Calculate Residual Kidney Function.

    RKF = (Creatinine Clearance + Urea Clearance) / 2

    Where:
        CrCl = (Urine_Cr x Urine_Volume) / (Serum_Cr x 1440)
        Urea_Cl = (Urine_Urea_N x Urine_Volume) / (BUN x 1440)

    Also incorporates lab-measured clearance values when available.
    """
    collection_time_min = 24 * 60  # 1440 minutes

    urine_volume = data.get("urine_volume_ml", 0)
    urine_creatinine = data.get("urine_creatinine_mg_dl", 0)
    urine_urea_nitrogen = data.get("urine_urea_nitrogen_mg_dl", 0)
    serum_creatinine = data.get("serum_creatinine_mg_dl", 0)
    bun = data.get("bun_mg_dl", 0)
    measured_crcl = data.get("measured_crcl")
    measured_urea_cl = data.get("measured_urea_cl")
    all_serum_cr = data.get("all_serum_cr_values", [])

    missing = []
    if not urine_volume:
        missing.append("24h urine volume")
    if not urine_creatinine:
        missing.append("urine creatinine")
    if not urine_urea_nitrogen:
        missing.append("urine urea nitrogen")
    if not serum_creatinine:
        missing.append("serum creatinine")
    if not bun:
        missing.append("BUN")

    if missing:
        return {"error": f"Missing required data: {', '.join(missing)}"}

    # Calculate Creatinine Clearance from urine/serum data
    crcl = (urine_creatinine * urine_volume) / (serum_creatinine * collection_time_min)

    # Calculate Urea Clearance from urine/serum data
    urea_cl = (urine_urea_nitrogen * urine_volume) / (bun * collection_time_min)

    # RKF from calculated values
    rkf_calculated = (crcl + urea_cl) / 2

    # Determine best RKF estimate (prefer measured clearances when available)
    best_crcl = measured_crcl if measured_crcl is not None else crcl
    best_urea_cl = measured_urea_cl if measured_urea_cl is not None else urea_cl
    rkf_best = (best_crcl + best_urea_cl) / 2

    # Interpret RKF based on best estimate
    if rkf_best < 15:
        interpretation = "Severely reduced residual function; dialysis planning should be actively discussed"
    elif rkf_best < 30:
        interpretation = "Significantly reduced function; close monitoring and medication adjustment essential"
    elif rkf_best < 60:
        interpretation = "Moderately reduced; medication dosing adjustments likely needed"
    else:
        interpretation = "Mildly reduced or preserved function"

    result = {
        "creatinine_clearance_mL_min": round(crcl, 2),
        "urea_clearance_mL_min": round(urea_cl, 2),
        "residual_kidney_function_mL_min": round(rkf_calculated, 2),
        "best_rkf_estimate_mL_min": round(rkf_best, 2),
        "interpretation": interpretation,
        "inputs": {
            "urine_volume_ml": urine_volume,
            "urine_creatinine_mg_dl": urine_creatinine,
            "urine_urea_nitrogen_mg_dl": urine_urea_nitrogen,
            "serum_creatinine_mg_dl": serum_creatinine,
            "all_serum_cr_values": all_serum_cr,
            "bun_mg_dl": bun
        }
    }

    if measured_crcl is not None:
        result["measured_crcl_mL_min"] = measured_crcl
    if measured_urea_cl is not None:
        result["measured_urea_cl_mL_min"] = measured_urea_cl
    if measured_crcl is not None and measured_urea_cl is not None:
        result["measured_rkf_mL_min"] = round((measured_crcl + measured_urea_cl) / 2, 2)

    return result


async def main(patient_id: str):
    """Main entry point for RKF calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(manager, patient_id)

        if not data:
            print(f"ERROR: No relevant laboratory data found for patient {patient_id}")
            return

        result = calculate_rkf(data)

        if "error" in result:
            print(f"ERROR: {result['error']}")
            return

        # Output results
        print("=" * 60)
        print("RESIDUAL KIDNEY FUNCTION (RKF) CALCULATION")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")

        print(f"\n--- Input Data (from 24-hour urine collection) ---")
        inputs = result["inputs"]
        print(f"  24h Urine Volume:          {inputs['urine_volume_ml']} mL")
        print(f"  Urine Creatinine:          {inputs['urine_creatinine_mg_dl']} mg/dL")
        print(f"  Urine Urea Nitrogen:       {inputs['urine_urea_nitrogen_mg_dl']} mg/dL")
        scr_display = f"{inputs['serum_creatinine_mg_dl']} mg/dL"
        if inputs.get('all_serum_cr_values') and len(inputs['all_serum_cr_values']) > 1:
            scr_display += f"  (highest of {inputs['all_serum_cr_values']}; used in AKI context)"
        print(f"  Serum Creatinine:          {scr_display}")
        print(f"  BUN:                       {inputs['bun_mg_dl']} mg/dL")

        if "measured_crcl_mL_min" in result:
            print(f"\n--- Measured 24h Clearance Values (lab-reported) ---")
            print(f"  Measured CrCl (24h):       {result['measured_crcl_mL_min']} mL/min")
        if "measured_urea_cl_mL_min" in result:
            print(f"  Measured Urea Cl (24h):    {result['measured_urea_cl_mL_min']} mL/min")
        if "measured_rkf_mL_min" in result:
            print(f"  Measured RKF:              {result['measured_rkf_mL_min']} mL/min")

        print(f"\n--- Calculated Clearances (from urine/serum data) ---")
        print(f"  Calculated CrCl (24h):     {result['creatinine_clearance_mL_min']} mL/min")
        print(f"  Calculated Urea Cl (24h):  {result['urea_clearance_mL_min']} mL/min")
        print(f"  Calculated RKF:            {result['residual_kidney_function_mL_min']} mL/min")

        print(f"\n--- Best RKF Estimate ---")
        print(f"  Residual Kidney Function:   {result['best_rkf_estimate_mL_min']} mL/min")
        print(f"  (Prefers measured clearances when available)")

        print(f"\n--- Interpretation ---")
        print(f"  {result['interpretation']}")
        print(f"\nNote: RKF is the average of CrCl and Urea Clearance.")
        print(f"CrCl overestimates GFR (tubular secretion of creatinine), while")
        print(f"Urea Clearance underestimates GFR (tubular reabsorption of urea).")
        print(f"The average provides the best estimate of true GFR.")

        if "measured_crcl_mL_min" in result:
            print(f"\nClinical Note: Measured clearances were used as the primary estimate")
            print(f"because they reflect the lab's validated result from the 24h collection.")
            print(f"Calculated CrCl ({result['creatinine_clearance_mL_min']}) vs Measured CrCl ({result['measured_crcl_mL_min']})")
            print(f"difference may reflect which serum Cr was paired with the urine collection.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Residual Kidney Function")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
