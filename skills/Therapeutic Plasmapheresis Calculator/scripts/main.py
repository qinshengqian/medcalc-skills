#!/usr/bin/env python3
"""
Therapeutic Plasmapheresis Calculator

Calculates plasma volume, exchange volume, and replacement fluid requirements
for therapeutic plasmapheresis based on patient-specific data from the EHR.
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP result into a list of row dicts.
    
    The MCP result format is typically:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    We need to extract the rows from the inner "result" key.
    """
    if result is None:
        return []
    # If result is a string, try to parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
        # Recursively handle the parsed object
        return parse_mcp_result(parsed)
    # If result is a list, it may be the outer wrapper with sql_id/result
    if isinstance(result, list):
        if len(result) == 0:
            return []
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            # This is the outer wrapper: [{"sql_id": N, "result": [...]}]
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
        # Maybe it's already a list of row dicts
        return result
    # If result is a dict with "result" key
    if isinstance(result, dict):
        inner = result.get("result")
        if isinstance(inner, list):
            return inner
        if isinstance(inner, str):
            try:
                return json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        return []
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get weight and height from vital signs
    weight_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, height
            FROM vital_signs vs
            WHERE vs.patient_id = '{patient_id}' AND vs.is_valid = true AND vs.weight IS NOT NULL
            ORDER BY vs.measure_time DESC
            LIMIT 1
            """
        }
    )

    weight_kg = None
    height_cm = None
    weight_rows = parse_mcp_result(weight_raw)
    if weight_rows and len(weight_rows) > 0:
        row = weight_rows[0]
        if isinstance(row, dict):
            w = row.get("weight")
            h = row.get("height")
            if w:
                try:
                    weight_kg = float(w)
                except (ValueError, TypeError):
                    pass
            if h:
                try:
                    height_cm = float(h)
                except (ValueError, TypeError):
                    pass

    # Get gender and age from patient_information / visit_inpatient
    gender_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.gender, vi.patient_age
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}' AND vi.is_valid = true
            LIMIT 1
            """
        }
    )

    gender = "male"  # default based on clinical context
    age = None
    gender_rows = parse_mcp_result(gender_raw)
    if gender_rows and len(gender_rows) > 0:
        row = gender_rows[0]
        if isinstance(row, dict):
            db_gender = row.get("gender", "")
            if db_gender and db_gender.lower() in ["female", "f"]:
                gender = "female"
            age_val = row.get("patient_age")
            if age_val:
                try:
                    age = int(age_val)
                except (ValueError, TypeError):
                    pass

    # Get hematocrit and hemoglobin
    hct_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%hematocrit%'
                 OR test_item_name ILIKE '%HCT%'
                 OR test_item_name ILIKE '%hemoglobin%'
                 OR test_item_name ILIKE '%HGB%')
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    hematocrit = None
    hemoglobin = None
    hct_rows = parse_mcp_result(hct_raw)
    for row in hct_rows:
        if isinstance(row, dict):
            item_name = (row.get("test_item_name", "")).lower()
            val = row.get("test_result")
            if val is None:
                continue
            try:
                val_float = float(val)
            except (ValueError, TypeError):
                continue
            if "hematocrit" in item_name or "hct" in item_name:
                if val_float > 1:
                    hematocrit = val_float / 100.0
                else:
                    hematocrit = val_float
                break
            elif "hemoglobin" in item_name or "hgb" in item_name:
                hemoglobin = val_float

    # If no hematocrit but hemoglobin available, estimate Hct
    if hematocrit is None and hemoglobin is not None:
        hematocrit = (hemoglobin * 3) / 100.0

    # Get relevant lab values
    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND test_item_name IN ('INR', 'Fibrinogen', 'Platelets', 'Albumin', 'Creatinine', 'Total Bilirubin', 'Prothrombin Time (PT)', 'D-dimer')
            ORDER BY report_time DESC
            """
        }
    )

    lab_values = {}
    lab_rows = parse_mcp_result(lab_raw)
    for row in lab_rows:
        if isinstance(row, dict):
            item = row.get("test_item_name")
            val = row.get("test_result")
            if item and val:
                lab_values[item] = {"value": val, "unit": row.get("unit", "")}

    # Get diagnosis
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT major_diagnosis FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1
            """
        }
    )

    diagnosis = ""
    diag_rows = parse_mcp_result(diag_raw)
    if diag_rows and len(diag_rows) > 0:
        row = diag_rows[0]
        if isinstance(row, dict):
            diagnosis = row.get("major_diagnosis", "")

    await manager.cleanup()

    return {
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "gender": gender,
        "age": age,
        "hematocrit": hematocrit,
        "hemoglobin": hemoglobin,
        "lab_values": lab_values,
        "diagnosis": diagnosis,
    }


def calculate_plasmapheresis(
    weight_kg: float,
    gender: str = "male",
    hematocrit: float = None,
    exchange_volumes: float = 1.5,
    replacement_ratio: float = 1.0,
    ffp_fraction: float = 0.5,
    albumin_fraction: float = 0.5,
    target_net_removal_ml: float = 0,
) -> dict:
    """Calculate therapeutic plasmapheresis parameters."""

    # Step 1: Estimate Total Blood Volume (TBV)
    if gender.lower() == "female":
        blood_volume_per_kg = 65
    else:
        blood_volume_per_kg = 70

    tbv_ml = blood_volume_per_kg * weight_kg

    # Step 2: Estimate Hematocrit if not provided
    hct_estimated = False
    if hematocrit is None:
        hematocrit = 0.30
        hct_estimated = True

    # Step 3: Calculate Plasma Volume
    plasma_volume_ml = tbv_ml * (1 - hematocrit)

    # Simple weight-based estimate
    pv_simple_ml = (40 if gender.lower() != "female" else 38) * weight_kg

    # Step 4: Calculate Exchange Volume
    total_exchange_volume_ml = plasma_volume_ml * exchange_volumes

    # Removal efficiency
    removal_efficiency = (1 - math.exp(-exchange_volumes)) * 100

    # Step 5: Calculate Replacement Fluids
    total_replacement_ml = total_exchange_volume_ml * replacement_ratio
    ffp_volume_ml = total_replacement_ml * ffp_fraction
    albumin_volume_ml = total_replacement_ml * albumin_fraction

    # FFP units (~250 mL per unit)
    ffp_units = math.ceil(ffp_volume_ml / 250)

    # Albumin bottles (500 mL bottles)
    albumin_bottles = math.ceil(albumin_volume_ml / 500)

    # Net fluid balance
    net_fluid_removal_ml = total_exchange_volume_ml - total_replacement_ml + target_net_removal_ml

    # Citrate anticoagulation
    total_blood_processed_ml = total_exchange_volume_ml / (1 - hematocrit) * 1.1
    citrate_volume_ml = total_blood_processed_ml / 15
    calcium_gluconate_ml = citrate_volume_ml / 1000 * 10

    # Procedure duration
    estimated_time_min_low = total_exchange_volume_ml / 50
    estimated_time_min_high = total_exchange_volume_ml / 35

    return {
        "weight_kg": weight_kg,
        "gender": gender,
        "hematocrit": round(hematocrit, 3),
        "hematocrit_estimated": hct_estimated,
        "blood_volume_per_kg_ml": blood_volume_per_kg,
        "total_blood_volume_ml": round(tbv_ml, 0),
        "plasma_volume_ml": round(plasma_volume_ml, 0),
        "plasma_volume_simple_estimate_ml": round(pv_simple_ml, 0),
        "exchange_volumes": exchange_volumes,
        "total_exchange_volume_ml": round(total_exchange_volume_ml, 0),
        "removal_efficiency_pct": round(removal_efficiency, 1),
        "replacement_ratio": replacement_ratio,
        "total_replacement_ml": round(total_replacement_ml, 0),
        "ffp_fraction": ffp_fraction,
        "ffp_volume_ml": round(ffp_volume_ml, 0),
        "ffp_units_needed": ffp_units,
        "albumin_fraction": albumin_fraction,
        "albumin_5pct_volume_ml": round(albumin_volume_ml, 0),
        "albumin_bottles_needed": albumin_bottles,
        "net_fluid_removal_ml": round(net_fluid_removal_ml, 0),
        "total_blood_processed_ml": round(total_blood_processed_ml, 0),
        "citrate_volume_ml": round(citrate_volume_ml, 0),
        "calcium_gluconate_10pct_ml": round(calcium_gluconate_ml, 1),
        "estimated_procedure_time_min_low": round(estimated_time_min_low, 0),
        "estimated_procedure_time_min_high": round(estimated_time_min_high, 0),
    }


def determine_replacement_strategy(diagnosis: str, lab_values: dict) -> dict:
    """Determine optimal replacement fluid strategy based on diagnosis and lab values."""
    diagnosis_lower = (diagnosis or "").lower()

    # Parse key lab values
    inr = None
    fibrinogen = None
    platelets = None
    albumin = None

    for key, val in lab_values.items():
        try:
            num_val = float(val["value"])
        except (ValueError, TypeError, KeyError):
            continue
        if "inr" in key.lower():
            inr = num_val
        elif "fibrinogen" in key.lower():
            fibrinogen = num_val
        elif "platelet" in key.lower():
            platelets = num_val
        elif "albumin" in key.lower():
            albumin = num_val

    # Determine strategy
    strategy = {
        "condition": "general",
        "ffp_fraction": 0.5,
        "albumin_fraction": 0.5,
        "rationale": "Standard 50:50 albumin:FFP replacement.",
    }

    if "ttp" in diagnosis_lower or "thrombotic thrombocytopenic" in diagnosis_lower:
        strategy = {
            "condition": "TTP",
            "ffp_fraction": 1.0,
            "albumin_fraction": 0.0,
            "rationale": "TTP requires 100% FFP replacement to supply ADAMTS13.",
        }
    elif "dic" in diagnosis_lower or "disseminated intravascular" in diagnosis_lower:
        if fibrinogen is not None and fibrinogen < 150:
            strategy = {
                "condition": "DIC with hypofibrinogenemia",
                "ffp_fraction": 1.0,
                "albumin_fraction": 0.0,
                "rationale": "Active DIC with low fibrinogen requires 100% FFP replacement to restore consumed coagulation factors and fibrinogen.",
            }
        elif inr is not None and inr > 1.5:
            strategy = {
                "condition": "DIC with coagulopathy",
                "ffp_fraction": 0.75,
                "albumin_fraction": 0.25,
                "rationale": "DIC with elevated INR requires predominantly FFP for factor replacement.",
            }
        else:
            strategy = {
                "condition": "DIC",
                "ffp_fraction": 0.5,
                "albumin_fraction": 0.5,
                "rationale": "DIC with moderate coagulopathy; balanced replacement.",
            }
    elif "guillain" in diagnosis_lower or "gbs" in diagnosis_lower:
        strategy = {
            "condition": "GBS",
            "ffp_fraction": 0.0,
            "albumin_fraction": 1.0,
            "rationale": "GBS: albumin 5% is standard replacement; FFP not required.",
        }
    elif "myasthenia" in diagnosis_lower:
        strategy = {
            "condition": "Myasthenia Gravis",
            "ffp_fraction": 0.0,
            "albumin_fraction": 1.0,
            "rationale": "Myasthenia gravis: albumin 5% is standard replacement.",
        }
    elif "hyperviscosity" in diagnosis_lower:
        strategy = {
            "condition": "Hyperviscosity",
            "ffp_fraction": 0.0,
            "albumin_fraction": 1.0,
            "rationale": "Hyperviscosity: albumin replacement to avoid re-introducing paraproteins.",
        }

    if albumin is not None and albumin < 2.5 and strategy["ffp_fraction"] < 1.0:
        strategy["rationale"] += f" Note: Albumin is low ({albumin} g/dL); consider increasing albumin fraction."

    return strategy


async def main_async(patient_id: str):
    """Main async function."""
    print("=" * 60)
    print("THERAPEUTIC PLASMAPHERESIS CALCULATOR")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Get patient data
    data = await get_patient_data(patient_id)

    weight_kg = data.get("weight_kg")
    gender = data.get("gender", "male")
    hematocrit = data.get("hematocrit")
    hemoglobin = data.get("hemoglobin")
    lab_values = data.get("lab_values", {})
    diagnosis = data.get("diagnosis", "")
    age = data.get("age")

    if weight_kg is None:
        print("ERROR: Patient weight not found in EHR. Cannot calculate.")
        sys.exit(1)

    print(f"\n--- Patient Data ---")
    print(f"Weight: {weight_kg} kg")
    print(f"Gender: {gender}")
    if age:
        print(f"Age: {age} years")
    if hematocrit is not None:
        print(f"Hematocrit: {hematocrit:.1%}")
    elif hemoglobin is not None:
        est_hct = hemoglobin * 3 / 100
        print(f"Hemoglobin: {hemoglobin} g/dL (Hct estimated: {est_hct:.1%})")
    else:
        print(f"Hematocrit: Not available (will estimate for cirrhotic/DIC patient)")
    if diagnosis:
        print(f"Diagnosis: {diagnosis}")

    print(f"\n--- Key Lab Values ---")
    for key, val in lab_values.items():
        print(f"  {key}: {val['value']} {val['unit']}")

    # Determine replacement strategy
    strategy = determine_replacement_strategy(diagnosis, lab_values)

    print(f"\n--- Replacement Strategy ---")
    print(f"Condition: {strategy['condition']}")
    print(f"FFP Fraction: {strategy['ffp_fraction']:.0%}")
    print(f"Albumin Fraction: {strategy['albumin_fraction']:.0%}")
    print(f"Rationale: {strategy['rationale']}")

    # Calculate plasmapheresis parameters
    exchange_volumes = 1.5

    result = calculate_plasmapheresis(
        weight_kg=weight_kg,
        gender=gender,
        hematocrit=hematocrit,
        exchange_volumes=exchange_volumes,
        replacement_ratio=1.0,
        ffp_fraction=strategy["ffp_fraction"],
        albumin_fraction=strategy["albumin_fraction"],
    )

    print(f"\n" + "=" * 60)
    print("PLASMAPHERESIS CALCULATION RESULTS")
    print("=" * 60)

    print(f"\n--- Volume Estimates ---")
    print(f"Blood Volume Factor: {result['blood_volume_per_kg_ml']} mL/kg ({gender})")
    print(f"Estimated Total Blood Volume: {result['total_blood_volume_ml']:.0f} mL")
    hct_note = "  (Hct estimated at {:.0%} for cirrhotic/DIC patient)".format(result['hematocrit']) if result['hematocrit_estimated'] else "  (using Hct = {:.0%})".format(result['hematocrit'])
    print(f"Estimated Plasma Volume: {result['plasma_volume_ml']:.0f} mL{hct_note}")
    print(f"Simple PV Estimate (weight-based): {result['plasma_volume_simple_estimate_ml']:.0f} mL")

    print(f"\n--- Exchange Parameters ---")
    print(f"Exchange Volume: {result['exchange_volumes']} x plasma volume")
    print(f"Total Exchange Volume: {result['total_exchange_volume_ml']:.0f} mL")
    print(f"Expected Removal Efficiency: {result['removal_efficiency_pct']:.1f}%")

    print(f"\n--- Replacement Fluids ---")
    print(f"Replacement Ratio: {result['replacement_ratio']:.0%}")
    print(f"Total Replacement Volume: {result['total_replacement_ml']:.0f} mL")
    print(f"FFP Volume: {result['ffp_volume_ml']:.0f} mL ({result['ffp_units_needed']} units @ ~250 mL/unit)")
    print(f"Albumin 5% Volume: {result['albumin_5pct_volume_ml']:.0f} mL ({result['albumin_bottles_needed']} x 500 mL bottles)")
    print(f"Net Fluid Removal: {result['net_fluid_removal_ml']:.0f} mL")

    print(f"\n--- Anticoagulation (Citrate ACD-A) ---")
    print(f"Total Blood Processed: {result['total_blood_processed_ml']:.0f} mL")
    print(f"Estimated Citrate Volume (1:15 ratio): {result['citrate_volume_ml']:.0f} mL")
    print(f"Calcium Gluconate 10% Prophylaxis: {result['calcium_gluconate_10pct_ml']:.1f} mL")

    print(f"\n--- Procedure Duration Estimate ---")
    print(f"Estimated Time: {result['estimated_procedure_time_min_low']:.0f}-{result['estimated_procedure_time_min_high']:.0f} minutes")
    print(f"               ({result['estimated_procedure_time_min_low']/60:.1f}-{result['estimated_procedure_time_min_high']/60:.1f} hours)")

    print(f"\n--- Clinical Considerations ---")
    if result["hematocrit_estimated"]:
        print("* Hematocrit was estimated; obtain actual Hct for precise PV calculation.")
    if "dic" in diagnosis.lower():
        print("* Active DIC: Monitor fibrinogen, D-dimer, and platelets before and after TPE.")
        print("* FFP replacement essential to replete consumed coagulation factors.")
        print("* Consider concurrent cryoprecipitate if fibrinogen remains <100 mg/dL post-TPE.")
    if "cirrhosis" in diagnosis.lower() or "liver" in diagnosis.lower():
        print("* Cirrhosis: Inherently low clotting factors; FFP preferred over albumin alone.")
        print("* Monitor for volume overload given potential hepatic cardiomyopathy.")
    print("* Central venous access required; assess bleeding risk before line placement.")
    print("* Monitor ionized calcium closely during procedure with citrate anticoagulation.")
    print("* Consider heparin anticoagulation alternative if citrate not tolerated.")

    # Alternative exchange volume scenarios
    print(f"\n--- Alternative Exchange Volume Scenarios ---")
    for ev in [1.0, 1.5, 2.0]:
        alt = calculate_plasmapheresis(
            weight_kg=weight_kg,
            gender=gender,
            hematocrit=hematocrit,
            exchange_volumes=ev,
            replacement_ratio=1.0,
            ffp_fraction=strategy["ffp_fraction"],
            albumin_fraction=strategy["albumin_fraction"],
        )
        removal = (1 - math.exp(-ev)) * 100
        print(f"  {ev:.1f} PV: {alt['total_exchange_volume_ml']:.0f} mL exchange | {removal:.0f}% removal | {alt['ffp_units_needed']} U FFP + {alt['albumin_bottles_needed']} bottles albumin")

    print(f"\n" + "=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Therapeutic Plasmapheresis Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for EHR data retrieval")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
