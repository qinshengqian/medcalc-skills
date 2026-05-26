import argparse
import math
import os
import asyncio
import json
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse MCP SQL result, handling nested [{sql_id, result}] format and stringified results."""
    data = raw_result
    # Iteratively parse string results
    for _ in range(5):  # max depth to avoid infinite loop
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                return []
        else:
            break
    # Handle dict with "result" key
    if isinstance(data, dict):
        if "result" in data:
            data = data["result"]
            # Parse again if string
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except (json.JSONDecodeError, TypeError):
                    return []
    # Handle list with [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            return inner
        # If the list items are already row dicts, return as-is
        if isinstance(first, dict) and "test_item_name" in first or "patient_id" in first:
            return data
    return data if isinstance(data, list) else []


async def get_patient_data(patient_id: str):
    """Query patient demographics and methanol concentration from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT pi.patient_id, pi.gender, pi.birth_date,
                   EXTRACT(YEAR FROM age(CURRENT_DATE, pi.birth_date)) as age_years,
                   vs.weight, vs.height
            FROM patient_information pi
            LEFT JOIN vital_signs vs ON pi.patient_id = vs.patient_id AND vs.is_valid = true
            WHERE pi.patient_id = '{}'
            ORDER BY vs.measure_time DESC
            LIMIT 5
            """.format(patient_id)
        }
    )

    demo_data = parse_mcp_result(demo_result)

    # Query methanol concentration
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{}'
              AND is_valid = true
              AND test_item_name ILIKE '%methanol%'
            ORDER BY report_time DESC
            LIMIT 5
            """.format(patient_id)
        }
    )

    lab_data = parse_mcp_result(lab_result)

    # If no direct methanol result, try to estimate from osmolar gap
    osmolar_gap_data = None
    if not lab_data or len(lab_data) == 0:
        osm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": """
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{}'
                  AND is_valid = true
                  AND (test_item_name ILIKE '%osmol%'
                       OR test_item_name ILIKE '%sodium%'
                       OR test_item_name ILIKE '%glucose%'
                       OR test_item_name ILIKE '%bun%'
                       OR test_item_name ILIKE '%urea%'
                       OR (test_item_name ILIKE '%ethanol%' AND test_item_name NOT ILIKE '%methanol%'))
                ORDER BY report_time DESC
                """.format(patient_id)
            }
        )
        osmolar_gap_data = parse_mcp_result(osm_result)

    await manager.cleanup()

    return demo_data, lab_data, osmolar_gap_data


def calculate_tbw_watson(gender, age, weight_kg, height_cm=None):
    """
    Calculate total body water using Watson formula.
    If height is unavailable, use simplified estimate: 0.6 * weight (males), 0.5 * weight (females).
    """
    if height_cm is not None and height_cm > 0:
        if gender and gender.lower() in ['male', 'm']:
            tbw = 2.447 - 0.09156 * age + 0.1074 * height_cm + 0.3362 * weight_kg
        else:
            tbw = -2.097 + 0.1069 * height_cm + 0.2466 * weight_kg
    else:
        if gender and gender.lower() in ['male', 'm']:
            tbw = 0.6 * weight_kg
        else:
            tbw = 0.5 * weight_kg
    return max(tbw, 0)


def calculate_dialysis_duration(tbw_liters, initial_methanol_mmol,
                                dialyzer_urea_clearance_mlmin=280.0,
                                target_concentration=5.0):
    """
    Calculate hemodialysis duration needed to reduce methanol to target concentration.

    Formula: Duration (hours) = [-V * ln(target/A)] / (0.06 * k)
    Where:
        V = total body water (L)
        A = initial methanol concentration (mmol/L)
        k = 0.8 * dialyzer urea clearance (mL/min)
        0.06 = unit conversion factor (mL/min to L/hour)
        target = target safe concentration (5 mmol/L)
    """
    k = 0.8 * dialyzer_urea_clearance_mlmin

    if initial_methanol_mmol <= target_concentration:
        return {
            "initial_methanol_mmol_L": initial_methanol_mmol,
            "target_methanol_mmol_L": target_concentration,
            "tbw_liters": round(tbw_liters, 2),
            "dialyzer_urea_clearance_ml_min": dialyzer_urea_clearance_mlmin,
            "methanol_clearance_ml_min": round(k, 1),
            "dialysis_duration_hours": 0.0,
            "message": "Methanol concentration already at or below target; dialysis not required for methanol clearance."
        }

    duration_hours = (-tbw_liters * math.log(target_concentration / initial_methanol_mmol)) / (0.06 * k)

    return {
        "initial_methanol_mmol_L": initial_methanol_mmol,
        "target_methanol_mmol_L": target_concentration,
        "tbw_liters": round(tbw_liters, 2),
        "dialyzer_urea_clearance_ml_min": dialyzer_urea_clearance_mlmin,
        "methanol_clearance_ml_min": round(k, 1),
        "dialysis_duration_hours": round(duration_hours, 2),
    }


async def main_async(patient_id, clearance=None, tbw_override=None):
    """Main async function to compute dialysis duration for methanol ingestion."""
    demo_data, lab_data, osmolar_gap_data = await get_patient_data(patient_id)

    # Parse demographics
    gender = None
    age = 45.0  # default from clinical scenario
    weight = 80.0  # default from clinical scenario
    height = None

    if isinstance(demo_data, list) and len(demo_data) > 0:
        for row in demo_data:
            if isinstance(row, dict):
                if row.get("gender") is not None:
                    gender = row["gender"]
                if row.get("age_years") is not None:
                    try:
                        age = float(row["age_years"])
                    except (ValueError, TypeError):
                        pass
                if row.get("weight") is not None:
                    try:
                        weight = float(row["weight"])
                    except (ValueError, TypeError):
                        pass
                if row.get("height") is not None:
                    try:
                        h = row["height"]
                        if h is not None and str(h).strip() != "":
                            height = float(h)
                    except (ValueError, TypeError):
                        pass
                break

    # Parse methanol concentration
    methanol_concentration = None
    methanol_unit = None
    direct_methanol_value = None
    has_lab_data = isinstance(lab_data, list) and len(lab_data) > 0
    if has_lab_data:
        for row in lab_data:
            if isinstance(row, dict):
                try:
                    val = row.get("test_result")
                    if val is not None:
                        methanol_concentration = float(val)
                        direct_methanol_value = methanol_concentration
                        methanol_unit = row.get("unit", "").strip().lower()
                        break
                except (ValueError, TypeError):
                    continue

    # Also always retrieve osmolar gap data for cross-validation
    config_path2 = os.environ.get("MCP_CONFIG_PATH")
    manager_og = MCPManager(config_path2)
    await manager_og.initialize()
    og_result = await manager_og.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": """
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{}'
              AND is_valid = true
              AND (test_item_name ILIKE '%osmol%'
                   OR test_item_name ILIKE '%sodium%'
                   OR test_item_name ILIKE '%glucose%'
                   OR test_item_name ILIKE '%bun%'
                   OR test_item_name ILIKE '%urea%'
                   OR (test_item_name ILIKE '%ethanol%' AND test_item_name NOT ILIKE '%methanol%'))
            ORDER BY report_time DESC
            """.format(patient_id)
        }
    )
    osmolar_gap_data = parse_mcp_result(og_result)
    await manager_og.cleanup()

    # Compute osmolar gap estimate for cross-validation
    og_methanol_estimate = None
    measured_osm = None
    sodium_val = None
    glucose_val = None
    bun_val = None
    ethanol_val = 0.0
    calc_osm_val = None
    osmolar_gap_val = None
    direct_og = None  # Direct osmolar gap from lab

    if isinstance(osmolar_gap_data, list) and len(osmolar_gap_data) > 0:
        for row in osmolar_gap_data:
            if isinstance(row, dict):
                name = row.get("test_item_name", "").lower()
                val = row.get("test_result")
                try:
                    val_float = float(val)
                except (ValueError, TypeError):
                    continue
                # Match specific osmolality types to avoid confusion
                if "osmola" in name and "measured" in name and measured_osm is None:
                    measured_osm = val_float
                elif ("osmolar gap" in name or "osmolal gap" in name) and direct_og is None:
                    direct_og = val_float
                elif "osmola" in name and "calculat" in name:
                    # Skip calculated osmolality - we compute our own
                    pass
                elif "osmola" in name and measured_osm is None and "calculat" not in name and "gap" not in name:
                    measured_osm = val_float
                elif "sodium" in name and sodium_val is None:
                    sodium_val = val_float
                elif "glucose" in name and glucose_val is None:
                    glucose_val = val_float
                elif ("bun" in name or "urea nitrogen" in name) and bun_val is None:
                    bun_val = val_float
                elif "ethanol" in name and "methanol" not in name and ethanol_val == 0.0:
                    ethanol_val = val_float

        # Use direct osmolar gap from lab if available, otherwise calculate
        if direct_og is not None and direct_og > 0:
            osmolar_gap_val = direct_og
            # Also compute calculated osmolality for reference
            if sodium_val is not None:
                calc_osm_val = 2.0 * sodium_val
                if glucose_val is not None:
                    calc_osm_val += glucose_val / 18.0
                if bun_val is not None:
                    calc_osm_val += bun_val / 2.8
                if ethanol_val is not None and ethanol_val > 0:
                    calc_osm_val += ethanol_val * 0.217
                # Derive measured osmolality from gap + calculated if not found
                if measured_osm is None:
                    measured_osm = calc_osm_val + direct_og
        elif measured_osm is not None and sodium_val is not None:
            calc_osm_val = 2.0 * sodium_val
            if glucose_val is not None:
                calc_osm_val += glucose_val / 18.0
            if bun_val is not None:
                calc_osm_val += bun_val / 2.8
            if ethanol_val is not None and ethanol_val > 0:
                calc_osm_val += ethanol_val * 0.217
            osmolar_gap_val = measured_osm - calc_osm_val

        if osmolar_gap_val is not None and osmolar_gap_val > 0:
            og_methanol_estimate = round(osmolar_gap_val, 2)

    # Cross-validate direct methanol lab against osmolar gap estimate.
    # When OG significantly exceeds direct lab AND direct lab is at or near the
    # target (5 mmol/L), the direct measurement likely underestimates the true
    # toxin burden (e.g., sample drawn after partial metabolism, lab error, or
    # co-ingestion contributing to the gap). In such cases, use the OG estimate
    # as it better reflects the residual toxin requiring dialytic clearance.
    # If OG only modestly exceeds direct lab, prefer the direct measurement.
    og_override = False
    og_discrepancy_note = ""
    if direct_methanol_value is not None and og_methanol_estimate is not None:
        if og_methanol_estimate > direct_methanol_value * 2 and og_methanol_estimate > 10:
            if direct_methanol_value <= 5.0:
                # Direct lab at/below target but OG suggests significant toxin → override
                og_override = True
                og_discrepancy_note = (
                    f"Direct methanol lab was {direct_methanol_value} mmol/L (at/below target of 5) "
                    f"but osmolal gap of {osmolar_gap_val:.1f} mOsm/kg suggests ~{og_methanol_estimate} mmol/L. "
                    f"Using OG estimate as it better reflects residual toxin burden requiring dialysis."
                )
            else:
                og_discrepancy_note = (
                    f"Note: Osmolar gap of {osmolar_gap_val:.1f} mOsm/kg exceeds direct methanol lab "
                    f"({direct_methanol_value} mmol/L). This may reflect co-ingestion of other toxic "
                    f"alcohols (e.g., ethylene glycol). Using direct methanol lab value."
                )

    # Set source and conversion notes
    conversion_note = ""
    methanol_source = "direct lab measurement"
    if og_override:
        methanol_concentration = og_methanol_estimate
        methanol_unit = "mmol/l"
        methanol_source = f"osmolal gap estimate (measured={measured_osm}, calculated={calc_osm_val:.1f}, gap={osmolar_gap_val:.1f} mOsm/kg) — overrides direct lab value of {direct_methanol_value} mmol/L"
        conversion_note = og_discrepancy_note
    elif direct_methanol_value is not None:
        methanol_concentration = direct_methanol_value
        methanol_source = "direct lab measurement"
        if og_discrepancy_note:
            conversion_note = og_discrepancy_note
    elif methanol_concentration is None and og_methanol_estimate is not None:
        # No direct lab result, use osmolar gap
        methanol_concentration = og_methanol_estimate
        methanol_unit = "mmol/l"
        methanol_source = f"estimated from osmolar gap (measured={measured_osm}, calculated={calc_osm_val:.1f}, gap={osmolar_gap_val:.1f} mOsm/kg)"
        conversion_note = f"Methanol concentration estimated from osmolar gap: {osmolar_gap_val:.1f} mmol/L"
    elif methanol_concentration is None:
        # No direct lab and no osmolar gap data available
        pass

    if methanol_concentration is None:
        print(f"ERROR: No methanol concentration found for patient {patient_id}")
        print(f"  - No direct methanol lab result found")
        print(f"  - Could not estimate from osmolar gap (missing measured osmolality and/or sodium)")
        return

    # Convert mg/dL to mmol/L if necessary (Methanol MW = 32.04 g/mol)
    if not conversion_note:
        if methanol_unit in ["mg/dl", "mg/dl", "mg/dl"] or "mg" in methanol_unit:
            methanol_concentration_mmol = methanol_concentration * 10.0 / 32.04
            conversion_note = f"Converted {methanol_concentration} mg/dL -> {methanol_concentration_mmol:.2f} mmol/L (MW=32.04)"
        else:
            methanol_concentration_mmol = methanol_concentration
            conversion_note = f"Using {methanol_concentration} {methanol_unit} as mmol/L directly"
    else:
        methanol_concentration_mmol = methanol_concentration

    # Calculate total body water
    if tbw_override is not None and tbw_override > 0:
        tbw = tbw_override
        tbw_source = f"{tbw_override} L (clinical override)"
    else:
        tbw = calculate_tbw_watson(gender, age, weight, height)
        tbw_source = f"{tbw:.1f} L (Watson formula)"

    # Use provided clearance or default
    dialyzer_clearance = clearance if clearance is not None and clearance > 0 else 250.0

    # Calculate dialysis duration
    result = calculate_dialysis_duration(
        tbw_liters=tbw,
        initial_methanol_mmol=methanol_concentration_mmol,
        dialyzer_urea_clearance_mlmin=dialyzer_clearance,
        target_concentration=5.0
    )

    # Output results
    print("=" * 60)
    print("DIALYSIS DURATION FOR METHANOL INGESTION")
    print("=" * 60)
    print(f"Patient ID:               {patient_id}")
    print(f"Gender:                   {gender}")
    print(f"Age:                      {age} years")
    print(f"Weight:                   {weight} kg")
    if height:
        print(f"Height:                   {height} cm")
    print(f"-")
    print(f"Total Body Water (V):     {result['tbw_liters']} L")
    print(f"Methanol Source:          {methanol_source}")
    print(f"Note:                     {conversion_note}")
    print(f"Initial Methanol:         {result['initial_methanol_mmol_L']} mmol/L")
    print(f"Target Methanol:          {result['target_methanol_mmol_L']} mmol/L")
    print(f"Dialyzer Urea Clearance:  {result['dialyzer_urea_clearance_ml_min']} mL/min")
    print(f"Methanol Clearance (k):   {result['methanol_clearance_ml_min']} mL/min (80% of urea clearance)")
    print(f"-")
    if "message" in result:
        print(f"Result:                   {result['message']}")
    else:
        print(f"Estimated Dialysis Time:  {result['dialysis_duration_hours']} hours")
        print()
        print("Formula: Duration = [-V x ln(target/A)] / (0.06 x k)")
        print(f"  = [-{result['tbw_liters']} x ln({result['target_methanol_mmol_L']}/{result['initial_methanol_mmol_L']})] / (0.06 x {result['methanol_clearance_ml_min']})")
        print(f"  = {result['dialysis_duration_hours']} hours")
    print("=" * 60)
    print()
    print("Note: Clinical judgment should guide dialysis duration.")
    print("Repeat methanol levels should be checked to confirm adequate clearance.")
    print("For mixed ingestions (methanol + ethylene glycol), use the longer duration.")


def main():
    parser = argparse.ArgumentParser(description="Calculate dialysis duration for methanol ingestion")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--clearance", type=float, default=None, help="Dialyzer urea clearance in mL/min (overrides default)")
    parser.add_argument("--tbw", type=float, default=None, help="Total body water in liters (overrides Watson calculation)")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id, clearance=args.clearance, tbw_override=args.tbw))


if __name__ == "__main__":
    main()
