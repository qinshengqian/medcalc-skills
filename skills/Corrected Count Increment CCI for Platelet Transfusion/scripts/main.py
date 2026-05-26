#!/usr/bin/env python3
"""
Corrected Count Increment (CCI) for Platelet Transfusion Calculator

Calculates CCI to assess platelet transfusion response and detect platelet refractoriness.

CCI = (Platelet Increment × BSA) / Number of Apheresis Units

Interpretation:
  CCI >= 7,500 at 1 hour: Adequate response
  CCI < 7,500 at 1 hour: Suggestive of platelet refractoriness
"""

import argparse
import asyncio
import os
import json
import re
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager, pre_plt_override: float = None, post_plt_override: float = None) -> dict:
    """Retrieve patient demographics and platelet counts from EHR."""

    # Get gender from patient_information
    gender_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, gender FROM patient_information WHERE patient_id = '{patient_id}';"
        }
    )
    gender_data = json.loads(gender_result)
    gender = gender_data[0]["result"][0]["gender"] if gender_data[0]["result"] else None

    # Get height and weight from vital_signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, height, weight FROM vital_signs WHERE patient_id = '{patient_id}' AND height IS NOT NULL AND weight IS NOT NULL LIMIT 1;"
        }
    )
    vitals_data = json.loads(vitals_result)
    if vitals_data[0]["result"]:
        height_str = vitals_data[0]["result"][0]["height"]
        weight_str = vitals_data[0]["result"][0]["weight"]
        # Parse height - extract numeric value
        height_match = re.search(r'([\d.]+)', height_str)
        weight_match = re.search(r'([\d.]+)', weight_str)
        height_cm = float(height_match.group(1)) if height_match else None
        weight_kg = float(weight_match.group(1)) if weight_match else None
    else:
        height_cm = None
        weight_kg = None

    # Get platelet counts from laboratory_result
    plt_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, test_item_name, test_result, unit, report_time FROM laboratory_result WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%plt%') ORDER BY report_time DESC LIMIT 10;"
        }
    )
    plt_data = json.loads(plt_result)
    plt_results = plt_data[0]["result"] if plt_data[0]["result"] else []

    # Parse platelet counts
    pre_plt = None
    post_plt = None
    if len(plt_results) >= 2:
        # Check if report_times are available for reliable ordering
        has_valid_times = all(r.get("report_time") is not None for r in plt_results[:2])
        if has_valid_times:
            # Most recent = post-transfusion, earlier = pre-transfusion
            post_plt = float(plt_results[0]["test_result"])
            pre_plt = float(plt_results[1]["test_result"])
        else:
            # When timestamps are unavailable, assume lower count = pre-transfusion
            # (transfusion should increase platelet count)
            counts = [float(r["test_result"]) for r in plt_results[:2]]
            pre_plt = min(counts)
            post_plt = max(counts)
            print(f"Warning: report_time is null; assuming lower count ({pre_plt}) is pre-transfusion and higher ({post_plt}) is post-transfusion")
    elif len(plt_results) == 1:
        post_plt = float(plt_results[0]["test_result"])

    # Apply command-line overrides if provided
    if pre_plt_override is not None:
        pre_plt = pre_plt_override
    if post_plt_override is not None:
        post_plt = post_plt_override

    return {
        "patient_id": patient_id,
        "gender": gender,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "pre_transfusion_plt": pre_plt,
        "post_transfusion_plt": post_plt,
    }


def calculate_bsa(height_cm: float, weight_kg: float) -> float:
    """Calculate BSA using Du Bois formula."""
    return 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)


def calculate_cci(pre_plt: float, post_plt: float, bsa: float, apheresis_units: int = 1) -> dict:
    """Calculate Corrected Count Increment."""
    # Platelet increment in cells/uL
    increment_x1000 = post_plt - pre_plt  # in x10^3/uL
    increment_cells = increment_x1000 * 1000  # in cells/uL

    cci = (increment_cells * bsa) / apheresis_units

    return {
        "platelet_increment_x1000": increment_x1000,
        "platelet_increment_cells": increment_cells,
        "cci": cci,
        "apheresis_units": apheresis_units,
        "adequate_response": cci >= 7500,
        "threshold": 7500,
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate Corrected Count Increment (CCI) for Platelet Transfusion")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    parser.add_argument("--apheresis_units", type=int, default=1, help="Number of apheresis platelet units transfused (default: 1)")
    parser.add_argument("--pre_plt", type=float, default=None, help="Pre-transfusion platelet count in x10^3/uL (overrides DB value)")
    parser.add_argument("--post_plt", type=float, default=None, help="Post-transfusion platelet count in x10^3/uL (overrides DB value)")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data from EHR
        data = await get_patient_data(args.patient_id, manager, args.pre_plt, args.post_plt)

        print("=" * 60)
        print("CORRECTED COUNT INCREMENT (CCI) FOR PLATELET TRANSFUSION")
        print("=" * 60)

        # Display patient data
        print(f"\nPatient ID: {data['patient_id']}")
        print(f"Gender: {data['gender']}")
        print(f"Height: {data['height_cm']} cm" if data['height_cm'] else "Height: N/A")
        print(f"Weight: {data['weight_kg']} kg" if data['weight_kg'] else "Weight: N/A")
        print(f"Pre-transfusion PLT: {data['pre_transfusion_plt']} × 10³/µL" if data['pre_transfusion_plt'] else "Pre-transfusion PLT: N/A")
        print(f"Post-transfusion PLT: {data['post_transfusion_plt']} × 10³/µL" if data['post_transfusion_plt'] else "Post-transfusion PLT: N/A")
        print(f"Apheresis units: {args.apheresis_units}")

        # Validate required data
        if not all([data['height_cm'], data['weight_kg'], data['pre_transfusion_plt'], data['post_transfusion_plt']]):
            print("\nERROR: Missing required data for CCI calculation.")
            return

        # Calculate BSA
        bsa = calculate_bsa(data['height_cm'], data['weight_kg'])
        print(f"\n--- BSA Calculation (Du Bois) ---")
        print(f"BSA = 0.007184 × {data['height_cm']}^0.725 × {data['weight_kg']}^0.425")
        print(f"BSA = {bsa:.4f} m²")

        # Calculate CCI
        result = calculate_cci(
            data['pre_transfusion_plt'],
            data['post_transfusion_plt'],
            bsa,
            args.apheresis_units
        )

        print(f"\n--- CCI Calculation ---")
        print(f"Platelet Increment: {result['platelet_increment_x1000']:.0f} × 10³/µL ({result['platelet_increment_cells']:.0f} cells/µL)")
        print(f"CCI = ({result['platelet_increment_cells']:.0f} × {bsa:.4f}) / {result['apheresis_units']}")
        print(f"CCI = {result['cci']:.0f}")

        print(f"\n--- Interpretation ---")
        if result['adequate_response']:
            print(f"CCI {result['cci']:.0f} ≥ {result['threshold']:,}")
            print("ADEQUATE platelet response at 1 hour post-transfusion.")
            print("No evidence of platelet refractoriness.")
        else:
            print(f"CCI {result['cci']:.0f} < {result['threshold']:,}")
            print("INADEQUATE platelet response - SUGGESTIVE of platelet refractoriness.")
            print("Consider workup for immune-mediated (HLA/HPA antibodies) vs. non-immune causes.")

        print("\n" + "=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
