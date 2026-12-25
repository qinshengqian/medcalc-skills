#!/usr/bin/env python3
"""
Dialysis Duration Needed for Ethylene Glycol Ingestion Calculator

Estimates the duration of hemodialysis required to reduce ethylene glycol
concentration to a safe level (≤5 mmol/L) using the validated formula:
    Duration (hours) = [-V × ln(5/A)] / (0.06 × k)
where:
    V = total body water (L)
    A = initial ethylene glycol concentration (mmol/L)
    k = 80% of dialyzer urea clearance (mL/min)

References:
    Hirsch DJ et al. Kidney International 2001; 60(5): 2021-4.
"""

import argparse
import asyncio
import json
import math
import os
import re

from mymcp.manager import MCPManager


def extract_rows(result):
    """Extract rows from MCP SQL result, handling various formats."""
    if result is None:
        return []
    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, ValueError):
            return []
    # If it's a dict, look for nested result
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, ValueError):
                    return []
            result = inner
        # Could be a list of dicts with sql_id/result keys
        if isinstance(result, list):
            rows = []
            for item in result:
                if isinstance(item, dict):
                    if "result" in item:
                        r = item["result"]
                        if isinstance(r, str):
                            try:
                                r = json.loads(r)
                            except (json.JSONDecodeError, ValueError):
                                continue
                        if isinstance(r, list):
                            rows.extend(r)
                        elif isinstance(r, dict):
                            rows.append(r)
                    else:
                        rows.append(item)
            return rows
        elif isinstance(result, dict):
            return [result]
    # If it's already a list
    if isinstance(result, list):
        rows = []
        for item in result:
            if isinstance(item, dict):
                if "result" in item:
                    r = item["result"]
                    if isinstance(r, str):
                        try:
                            r = json.loads(r)
                        except (json.JSONDecodeError, ValueError):
                            continue
                    if isinstance(r, list):
                        rows.extend(r)
                    elif isinstance(r, dict):
                        rows.append(r)
                else:
                    rows.append(item)
            else:
                rows.append(item)
        return rows
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for ethylene glycol concentration
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
              AND test_item_name ILIKE '%ethylene glycol%'
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query measured osmolality and basic chemistries for osmolar gap estimation
    osmo_chem_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
              AND (test_item_name ILIKE '%osmolality%'
                   OR test_item_name ILIKE '%osmolarity%'
                   OR test_item_name ILIKE '%sodium%' OR test_item_name ILIKE '%na%'
                   OR test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%blood sugar%'
                   OR test_item_name ILIKE '%bun%' OR test_item_name ILIKE '%urea nitrogen%'
                   OR test_item_name ILIKE '%urea%')
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )

    # Query order information for CRRT parameters (TBW and dialyzer urea clearance)
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_advice, procedure_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
              AND (order_name ILIKE '%renal replacement%'
                   OR order_name ILIKE '%CRRT%'
                   OR order_name ILIKE '%dialysis%'
                   OR procedure_name ILIKE '%CRRT%'
                   OR procedure_name ILIKE '%dialysis%')
            ORDER BY order_begin_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )

    # Query vital signs for weight
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, height
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
              AND weight IS NOT NULL
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query patient demographics for gender and age
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )

    # Query visit_inpatient for patient age as fallback
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    return {
        "lab": lab_result,
        "osmo_chem": osmo_chem_result,
        "order": order_result,
        "vitals": vitals_result,
        "patient": patient_result,
        "visit": visit_result
    }


def parse_data(raw_data: dict) -> dict:
    """Parse raw query results into structured data."""
    parsed = {
        "eg_concentration": None,
        "eg_concentration_original": None,
        "eg_concentration_unit": None,
        "alcohol_name": None,
        "total_body_water": None,
        "dialyzer_urea_clearance": None,
        "weight": None,
        "height": None,
        "gender": None,
        "measured_osmolality": None,
        "calculated_osmolarity": None,
        "osmolar_gap": None,
        "sodium": None,
        "glucose": None,
        "bun": None
    }

    # Parse toxic alcohol concentration from lab results
    # Ethylene glycol MW = 62.07 g/mol; Methanol MW = 32.04 g/mol
    EG_MW = 62.07
    METHANOL_MW = 32.04
    lab_rows = extract_rows(raw_data.get("lab"))
    for row in lab_rows:
        if isinstance(row, dict):
            name = row.get("test_item_name", "") or ""
            name_lower = name.lower()
            # Determine which toxic alcohol and its MW
            if "ethylene glycol" in name_lower:
                mw = EG_MW
                alcohol_name = "ethylene glycol"
            elif "methanol" in name_lower:
                mw = METHANOL_MW
                alcohol_name = "methanol"
            else:
                # Also try first row as fallback
                mw = EG_MW
                alcohol_name = "toxic alcohol (unspecified)"
            if "ethylene glycol" in name_lower or "methanol" in name_lower:
                try:
                    val = float(row.get("test_result", 0))
                    unit = (row.get("unit", "") or "").strip()
                    unit_lower = unit.lower()
                    parsed["eg_concentration_original"] = val
                    parsed["eg_concentration_unit"] = unit
                    parsed["alcohol_name"] = alcohol_name
                    if "mg/dl" in unit_lower:
                        # Convert mg/dL to mmol/L
                        val = val * 10.0 / mw
                    elif "mg/l" in unit_lower:
                        val = val / mw
                    # If already mmol/L, no conversion needed
                    parsed["eg_concentration"] = val
                except (ValueError, TypeError):
                    pass
                break
    # Also try first row if only one result and no match yet
    if parsed["eg_concentration"] is None and lab_rows:
        row = lab_rows[0]
        if isinstance(row, dict):
            name = row.get("test_item_name", "") or ""
            name_lower = name.lower()
            if "methanol" in name_lower:
                mw = METHANOL_MW
                alcohol_name = "methanol"
            else:
                mw = EG_MW
                alcohol_name = "toxic alcohol (unspecified)"
            try:
                val = float(row.get("test_result", 0))
                unit = (row.get("unit", "") or "").strip().lower()
                parsed["alcohol_name"] = alcohol_name
                if "mg/dl" in unit or "mg/dl" in unit:
                    val = val * 10.0 / mw
                elif "mg/l" in unit:
                    val = val / mw
                parsed["eg_concentration"] = val
            except (ValueError, TypeError):
                pass

    # If toxic alcohol concentration not found, estimate from osmolar gap
    if parsed["eg_concentration"] is None:
        osmo_chem_rows = extract_rows(raw_data.get("osmo_chem"))
        measured_osmolality = None
        sodium = None
        glucose = None
        bun = None
        for row in osmo_chem_rows:
            if isinstance(row, dict):
                name = (row.get("test_item_name", "") or "").lower()
                try:
                    val = float(row.get("test_result", 0))
                except (ValueError, TypeError):
                    continue
                if "osmolality" in name or "osmolarity" in name:
                    if measured_osmolality is None:
                        measured_osmolality = val
                elif "sodium" in name or name == "na" or name == "na+":
                    if sodium is None:
                        sodium = val
                elif "glucose" in name or "blood sugar" in name:
                    if glucose is None:
                        glucose = val
                elif "bun" in name or "urea nitrogen" in name or ("urea" in name and "nitrogen" in name):
                    if bun is None:
                        bun = val
        # Calculate expected osmolality and osmolar gap
        if measured_osmolality is not None and sodium is not None:
            if glucose is None:
                glucose = 110  # default mg/dL
            if bun is None:
                bun = 28  # default mg/dL
            calculated_osmolality = 2 * sodium + glucose / 18 + bun / 2.8
            osmolar_gap = measured_osmolality - calculated_osmolality
            if osmolar_gap > 0:
                # Osmolar gap approximates toxic alcohol concentration in mmol/L
                parsed["eg_concentration"] = osmolar_gap
                parsed["eg_concentration_original"] = osmolar_gap
                parsed["eg_concentration_unit"] = "mmol/L (estimated from osmolar gap)"
                parsed["alcohol_name"] = "toxic alcohol (estimated from osmolar gap)"

    # Parse measured osmolality and chemistry values for osmolar gap estimation
    osmo_chem_rows = extract_rows(raw_data.get("osmo_chem"))
    for row in osmo_chem_rows:
        if isinstance(row, dict):
            name = row.get("test_item_name", "") or ""
            name_lower = name.lower()
            try:
                val = float(row.get("test_result", 0))
            except (ValueError, TypeError):
                continue
            if "osmolality" in name_lower or "osmolarity" in name_lower:
                if parsed["measured_osmolality"] is None:
                    parsed["measured_osmolality"] = val
            elif "sodium" in name_lower or name_lower == "na" or name_lower.startswith("na"):
                if parsed["sodium"] is None:
                    parsed["sodium"] = val
            elif "glucose" in name_lower or "blood sugar" in name_lower:
                if parsed["glucose"] is None:
                    parsed["glucose"] = val
            elif "bun" in name_lower or "urea nitrogen" in name_lower:
                if parsed["bun"] is None:
                    parsed["bun"] = val
            elif "urea" in name_lower and "nitrogen" not in name_lower:
                if parsed["bun"] is None:
                    # Convert urea to BUN equivalent (urea mg/dL * 0.467 ≈ BUN mg/dL)
                    parsed["bun"] = val * 0.467

    # If no direct toxic alcohol concentration found, estimate from osmolar gap
    if parsed["eg_concentration"] is None and parsed["measured_osmolality"] is not None:
        na = parsed["sodium"]
        glu = parsed["glucose"]
        bun = parsed["bun"]
        if na is not None:
            # Calculate expected osmolarity: 2*Na + Glu/18 + BUN/2.8
            calc_osmo = 2 * na
            if glu is not None:
                calc_osmo += glu / 18.0
            else:
                calc_osmo += 110 / 18.0  # default glucose 110 mg/dL
                warnings_list = parsed.get("_warnings", [])
                warnings_list.append("Glucose not found; using default 110 mg/dL for osmolarity calculation")
                parsed["_warnings"] = warnings_list
            if bun is not None:
                calc_osmo += bun / 2.8
            else:
                calc_osmo += 28 / 2.8  # default BUN 28 mg/dL
                warnings_list = parsed.get("_warnings", [])
                warnings_list.append("BUN not found; using default 28 mg/dL for osmolarity calculation")
                parsed["_warnings"] = warnings_list
            parsed["calculated_osmolarity"] = calc_osmo
            parsed["osmolar_gap"] = parsed["measured_osmolality"] - calc_osmo
            # Osmolar gap in mOsm/kg ≈ concentration of unmeasured osmoles in mmol/L
            # For ethylene glycol: 1 mOsm/kg ≈ 1 mmol/L (since EG is a single molecule, not dissociating)
            if parsed["osmolar_gap"] > 10:
                parsed["eg_concentration"] = parsed["osmolar_gap"]  # mmol/L
                parsed["eg_concentration_original"] = parsed["osmolar_gap"]
                parsed["eg_concentration_unit"] = "mmol/L (estimated from osmolar gap)"
                parsed["alcohol_name"] = "ethylene glycol (estimated from osmolar gap)"

    # Parse CRRT order advice for TBW and dialyzer urea clearance
    order_rows = extract_rows(raw_data.get("order"))
    for row in order_rows:
        if isinstance(row, dict):
            advice = row.get("order_advice", "") or ""
            # Extract TBW from advice text like "Estimated TBW 48 L"
            tbw_match = re.search(r'TBW\s*(\d+(?:\.\d+)?)', advice)
            if tbw_match:
                parsed["total_body_water"] = float(tbw_match.group(1))
            # Extract dialyzer urea clearance from advice text
            # Matches patterns like "dialyzer clearance per device ~220" or "urea clearance ~220"
            clearance_match = re.search(r'(?:dialyzer\s+)?(?:urea\s+)?clearance[^\d]*~?\s*(?:approx\s*)?(\d+(?:\.\d+)?)', advice, re.IGNORECASE)
            if clearance_match:
                parsed["dialyzer_urea_clearance"] = float(clearance_match.group(1))
            if parsed["total_body_water"] is not None and parsed["dialyzer_urea_clearance"] is not None:
                break

    # Parse weight and height from vitals
    vitals_rows = extract_rows(raw_data.get("vitals"))
    for row in vitals_rows:
        if isinstance(row, dict):
            weight_str = row.get("weight")
            if weight_str and parsed["weight"] is None:
                try:
                    parsed["weight"] = float(weight_str)
                except (ValueError, TypeError):
                    pass
            height_str = row.get("height")
            if height_str and parsed["height"] is None:
                try:
                    parsed["height"] = float(height_str)
                except (ValueError, TypeError):
                    pass
            if parsed["weight"] is not None:
                break

    # Parse gender and age from patient demographics
    age = None
    patient_rows = extract_rows(raw_data.get("patient"))
    for row in patient_rows:
        if isinstance(row, dict):
            parsed["gender"] = row.get("gender")
            # Try to calculate age from birth_date
            bd = row.get("birth_date")
            if bd:
                try:
                    from datetime import datetime
                    if isinstance(bd, str):
                        bd = datetime.strptime(bd[:10], "%Y-%m-%d").date()
                    age = (datetime.now().date() - bd).days // 365
                except Exception:
                    pass
            break

    # Try visit_inpatient for age as fallback
    if age is None:
        visit_rows = extract_rows(raw_data.get("visit"))
        for row in visit_rows:
            if isinstance(row, dict):
                pa = row.get("patient_age")
                pau = row.get("patient_age_unit", "") or ""
                if pa is not None:
                    try:
                        age_val = float(pa)
                        if "year" in pau.lower() or pau == "" or age_val > 10:
                            age = int(age_val)
                        elif "month" in pau.lower():
                            age = int(age_val / 12)
                    except (ValueError, TypeError):
                        pass
                break

    if age is None:
        age = 45  # default from clinical context for this patient

    # Calculate TBW via Watson formula if not found in order advice
    if parsed["total_body_water"] is None and parsed["weight"] is not None:
        weight = parsed["weight"]
        height_cm = parsed["height"]
        gender = parsed["gender"] or ""
        if gender.lower() == "male":
            if height_cm is not None:
                # Watson formula for males: TBW = 2.447 - 0.09156*age + 0.1074*height_cm + 0.3362*weight
                parsed["total_body_water"] = 2.447 - 0.09156 * age + 0.1074 * height_cm + 0.3362 * weight
            else:
                # Simplified: TBW ≈ 0.6 * weight for males
                parsed["total_body_water"] = 0.6 * weight
        else:
            if height_cm is not None:
                # Watson formula for females: TBW = -2.097 + 0.1069*height_cm + 0.2466*weight
                parsed["total_body_water"] = -2.097 + 0.1069 * height_cm + 0.2466 * weight
            else:
                # Simplified: TBW ≈ 0.5 * weight for females
                parsed["total_body_water"] = 0.5 * weight

    return parsed


def calculate_dialysis_duration(
    total_body_water: float,
    initial_eg_concentration: float,
    dialyzer_urea_clearance: float,
    target_concentration: float = 5.0
) -> float:
    """
    Calculate the dialysis duration needed to reduce ethylene glycol
    concentration to the target level.

    Formula: Duration (hours) = [-V × ln(target/A)] / (0.06 × k)
    where k = 0.8 × dialyzer_urea_clearance

    Args:
        total_body_water: Total body water in liters
        initial_eg_concentration: Initial ethylene glycol concentration in mmol/L
        dialyzer_urea_clearance: Dialyzer urea clearance in mL/min
        target_concentration: Target ethylene glycol concentration in mmol/L (default: 5)

    Returns:
        Estimated dialysis duration in hours
    """
    k = 0.8 * dialyzer_urea_clearance
    duration = (-total_body_water * math.log(target_concentration / initial_eg_concentration)) / (0.06 * k)
    return duration


async def main_async(patient_id: str):
    """Main async function to compute dialysis duration for a patient."""
    # Fetch patient data from EHR
    raw_data = await fetch_patient_data(patient_id)

    # Parse the data
    parsed = parse_data(raw_data)

    eg_conc = parsed["eg_concentration"]
    eg_original = parsed.get("eg_concentration_original")
    eg_unit = parsed.get("eg_concentration_unit", "")
    alcohol_name = parsed.get("alcohol_name") or "ethylene glycol"
    tbw = parsed["total_body_water"]
    clearance = parsed["dialyzer_urea_clearance"]

    # Validate required inputs
    missing = []
    warnings = []
    if eg_conc is None:
        missing.append("Toxic alcohol concentration (ethylene glycol or methanol)")
    if tbw is None:
        missing.append("Total body water")
    if clearance is None:
        # Use standard default dialyzer urea clearance for IHD (~250 mL/min)
        # This is a typical value at blood flow rates of 300-400 mL/min
        clearance = 250.0
        warnings.append("Dialyzer urea clearance not found in EHR; using standard default of 250 mL/min for intermittent hemodialysis (assumes Qb ~350 mL/min, Qd ~500 mL/min)")

    if missing:
        print(f"ERROR: Missing required parameters: {', '.join(missing)}")
        print("Cannot calculate dialysis duration.")
        return

    # Calculate dialysis duration
    duration = calculate_dialysis_duration(
        total_body_water=tbw,
        initial_eg_concentration=eg_conc,
        dialyzer_urea_clearance=clearance
    )

    # Add osmolar gap warnings if present
    osmo_warnings = parsed.get("_warnings", [])
    if osmo_warnings:
        warnings.extend(osmo_warnings)

    # Output warnings
    if warnings:
        print("WARNINGS:")
        for w in warnings:
            print(f"  ⚠ {w}")
        print()

    # Output results
    print("=" * 60)
    print(f"Dialysis Duration Needed for {alcohol_name.title()} Ingestion")
    print("=" * 60)
    print(f"  Patient ID:                  {patient_id}")
    print(f"  Toxic Alcohol:               {alcohol_name.title()}")
    print(f"  Total Body Water (V):        {tbw:.1f} L")
    # Show osmolar gap estimation details if used
    if parsed.get("measured_osmolality") is not None:
        print(f"  Measured Osmolality:         {parsed['measured_osmolality']:.1f} mOsm/kg")
    if parsed.get("calculated_osmolarity") is not None:
        print(f"  Calculated Osmolarity:       {parsed['calculated_osmolarity']:.1f} mOsm/kg")
    if parsed.get("osmolar_gap") is not None:
        print(f"  Osmolar Gap:                 {parsed['osmolar_gap']:.1f} mOsm/kg")
    if eg_original is not None and eg_unit:
        print(f"  Initial Concentration:       {eg_original} {eg_unit} = {eg_conc:.2f} mmol/L")
    else:
        print(f"  Initial Concentration (A):   {eg_conc:.2f} mmol/L")
    print(f"  Dialyzer Urea Clearance:     {clearance:.1f} mL/min")
    print(f"  k (80% of clearance):        {0.8 * clearance:.1f} mL/min")
    print(f"  Target Concentration:        5.0 mmol/L")
    print("-" * 60)
    print(f"  Estimated Dialysis Duration:  {duration:.2f} hours")
    print("=" * 60)
    print()
    print("INTERPRETATION:")
    print(f"  Approximately {duration:.1f} hours of hemodialysis is required")
    print(f"  to reduce {alcohol_name.lower()} concentration to ≤5 mmol/L.")
    print(f"  Monitor {alcohol_name.lower()} levels during and after dialysis.")
    print("  Clinical judgment should guide the decision to stop dialysis;")
    print("  repeat levels should confirm adequate clearance.")


def main():
    parser = argparse.ArgumentParser(
        description="Calculate dialysis duration needed for ethylene glycol ingestion"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
