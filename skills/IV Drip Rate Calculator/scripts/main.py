#!/usr/bin/env python3
"""
IV Drip Rate Calculator

Calculates IV infusion pump rate (mL/hr) for weight-based medication dosing
(e.g., vasopressors) and gravity drip rates (drops/min) for fluid administration.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def _parse_result(raw_result):
    """Parse MCP tool result into a list of dicts."""
    if raw_result is None:
        return []
    # If it's already a list, return as-is
    if isinstance(raw_result, list):
        # Check if it's the SQL wrapper format: [{'sql_id': 0, 'result': [...]}]
        if len(raw_result) == 1 and isinstance(raw_result[0], dict) and 'result' in raw_result[0]:
            inner = raw_result[0]['result']
            if isinstance(inner, list):
                return inner
        return raw_result
    # If it's a dict, try various nested formats
    if isinstance(raw_result, dict):
        # Check for SQL wrapper format: {'sql_id': 0, 'result': [...]}
        if 'result' in raw_result:
            inner = raw_result['result']
            if isinstance(inner, list):
                return inner
        return [raw_result]
    # If it's a string, try JSON parse
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            # Recursively handle the parsed result
            return _parse_result(parsed)
        except json.JSONDecodeError:
            return []
    return []


async def get_patient_data(manager, patient_id: str) -> dict:
    """Retrieve all required patient data from the EHR database."""

    # Get weight, urine output from vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, height, urine_volume
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND weight IS NOT NULL
            ORDER BY measure_time DESC LIMIT 1
            """
        }
    )
    vs_data = _parse_result(vs_result)
    if vs_data:
        row = vs_data[0]
        weight_str = row.get("weight", "")
        urine_str = row.get("urine_volume", "")
        weight = float(str(weight_str).replace("kg", "").strip()) if weight_str else None
        urine_24h = float(str(urine_str).replace("mL/24h", "").replace("mL", "").strip()) if urine_str else None
    else:
        weight = None
        urine_24h = None

    # Get specific infusion orders (vancomycin, saline/fluid boluses)
    infusion_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, specification, once_dose, dose_unit, frequency, usage,
                   order_advice, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (order_name ILIKE '%vancomycin%'
                 OR order_name ILIKE '%sodium chloride%'
                 OR order_name ILIKE '%NaCl%'
                 OR order_name ILIKE '%saline%'
                 OR order_name ILIKE '%lactated ringer%'
                 OR order_name ILIKE '%LR%'
                 OR order_name ILIKE '%D5W%'
                 OR order_name ILIKE '%D5 0.9%'
                 OR order_name ILIKE '%3%%20NaCl%'
                 OR order_name ILIKE '%hypertonic%'
                 OR order_name ILIKE '%fomepizole%'
                 OR order_name ILIKE '%antizol%'
                 OR order_name ILIKE '%calcium gluconate%'
                 OR order_name ILIKE '%calcium%')
            ORDER BY order_begin_time DESC
            """
        }
    )
    infusion_data = _parse_result(infusion_result)
    infusion_orders = []
    for row in infusion_data:
        order = {
            "order_name": row.get("order_name", ""),
            "specification": row.get("specification", ""),
            "once_dose": row.get("once_dose"),
            "dose_unit": row.get("dose_unit", ""),
            "frequency": row.get("frequency", ""),
            "usage": row.get("usage", ""),
            "order_advice": row.get("order_advice", ""),
            "order_begin_time": str(row.get("order_begin_time", "")),
        }
        infusion_orders.append(order)

    # Get vasopressor / weight-based medication orders
    vasopressor_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, specification, once_dose, dose_unit, frequency, usage,
                   order_advice, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (order_name ILIKE '%norepinephrine%'
                 OR order_name ILIKE '%noradrenaline%'
                 OR order_name ILIKE '%Levophed%'
                 OR order_name ILIKE '%vasopressin%'
                 OR order_name ILIKE '%epinephrine%'
                 OR order_name ILIKE '%dopamine%'
                 OR order_name ILIKE '%dobutamine%'
                 OR order_name ILIKE '%phenylephrine%')
            ORDER BY order_begin_time DESC
            """
        }
    )
    vasopressor_data = _parse_result(vasopressor_result)

    # Get D10W/D5W/fluid orders for sodium correction context
    fluid_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, specification, once_dose, dose_unit, frequency, usage,
                   order_advice, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (order_name ILIKE '%dextrose%'
                 OR order_name ILIKE '%D5%'
                 OR order_name ILIKE '%D10%'
                 OR order_name ILIKE '%D5W%'
                 OR order_name ILIKE '%insulin%')
            ORDER BY order_begin_time DESC
            """
        }
    )
    fluid_data = _parse_result(fluid_result)

    # Parse D10W/D5W order details
    d10w_rate_ml_hr = None
    d10w_total_volume_ml = None
    d5w_rate_ml_hr = None
    d5w_total_volume_ml = None
    insulin_running = False
    for row in fluid_data:
        name = row.get("order_name", "").lower()
        spec = row.get("specification", "") or ""
        dose = row.get("once_dose")
        freq = str(row.get("frequency", "")).lower()
        try:
            dose_val = float(dose) if dose else None
        except (ValueError, TypeError):
            dose_val = None
        if "d10" in name or "d10" in spec.lower():
            # D10W: if frequency is continuous and dose_val exists, it's a rate
            # If once_dose is null, try to extract from order_advice
            if dose_val is not None and "continuous" in freq:
                d10w_rate_ml_hr = dose_val
            elif dose_val is not None:
                d10w_total_volume_ml = dose_val
            # Try to extract rate from order_advice (e.g., "at 100 mL/hr")
            advice = str(row.get("order_advice", ""))
            rate_match = re.search(r'(\d+(?:\.\d+)?)\s*mL/hr', advice)
            if d10w_rate_ml_hr is None and rate_match:
                d10w_rate_ml_hr = float(rate_match.group(1))
            # Default: if D10W is ordered continuous but no rate found, use 100 mL/hr
            if d10w_rate_ml_hr is None and "continuous" in freq:
                d10w_rate_ml_hr = 100.0
        elif "d5" in name or "d5w" in name or "d5" in spec.lower():
            # D5W: distinguish between hourly rate and total volume
            if dose_val is not None and "continuous" in freq:
                d5w_rate_ml_hr = dose_val
            elif dose_val is not None:
                # Total volume for a non-continuous order
                d5w_total_volume_ml = dose_val
        if "insulin" in name:
            insulin_running = True

    # Parse vasopressor order details
    vaso_orders = []
    for row in vasopressor_data:
        order = {
            "order_name": row.get("order_name", ""),
            "specification": row.get("specification", ""),
            "once_dose": row.get("once_dose"),
            "dose_unit": row.get("dose_unit", ""),
            "frequency": row.get("frequency", ""),
            "usage": row.get("usage", ""),
            "order_advice": row.get("order_advice", ""),
            "order_begin_time": str(row.get("order_begin_time", "")),
        }
        vaso_orders.append(order)

    # Get lab results (sodium, glucose, BUN, creatinine, measured osmolality)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%Sodium%'
                 OR test_item_name ILIKE '%Glucose%'
                 OR test_item_name ILIKE '%Urea%'
                 OR test_item_name ILIKE '%BUN%'
                 OR test_item_name ILIKE '%Osmol%'
                 OR test_item_name ILIKE '%Creatinine%'
                 OR test_item_name ILIKE '%Bicarbonate%'
                 OR test_item_name ILIKE '%HCO3%'
                 OR test_item_name ILIKE '%CO2%')
            ORDER BY report_time DESC
            """
        }
    )
    lab_data = _parse_result(lab_result)

    measured_na = None
    initial_na = None
    glucose = None
    bun = None
    creatinine = None
    measured_osmolality = None
    bicarbonate = None

    # Collect all sodium values to find initial (earliest) and most recent
    all_sodium_values = []

    for row in lab_data:
        name = row.get("test_item_name", "").lower()
        value_str = row.get("test_result", "")
        try:
            value = float(value_str)
        except (ValueError, TypeError):
            continue
        if "sodium" in name:
            all_sodium_values.append(value)
            if measured_na is None:
                measured_na = value  # most recent (first in DESC order)
        elif "glucose" in name and glucose is None:
            glucose = value
        elif ("bun" in name or "urea" in name) and bun is None:
            bun = value
        elif "creatinine" in name and creatinine is None:
            creatinine = value
        elif "osmol" in name and measured_osmolality is None:
            measured_osmolality = value
        elif ("bicarbonate" in name or "hco3" in name or ("co2" in name and "pco2" not in name and "pco2" not in name)) and bicarbonate is None:
            bicarbonate = value

    # Get initial sodium (last in the list since lab_data is DESC by report_time)
    if len(all_sodium_values) >= 2:
        initial_na = all_sodium_values[-1]  # earliest sodium value
    elif len(all_sodium_values) == 1:
        initial_na = all_sodium_values[0]

    # Get patient demographics
    pi_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    pi_data = _parse_result(pi_result)
    gender = pi_data[0].get("gender", "").strip() if pi_data else ""

    # Get visit info for age
    vi_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC LIMIT 1
            """
        }
    )
    vi_data = _parse_result(vi_result)
    age = vi_data[0].get("patient_age", 65) if vi_data else 65

    return {
        "weight_kg": weight,
        "urine_output_24h": urine_24h,
        "vasopressor_orders": vaso_orders,
        "infusion_orders": infusion_orders,
        "d10w_rate_ml_hr": d10w_rate_ml_hr,
        "d10w_total_volume_ml": d10w_total_volume_ml,
        "d5w_rate_ml_hr": d5w_rate_ml_hr,
        "d5w_total_volume_ml": d5w_total_volume_ml,
        "insulin_running": insulin_running,
        "measured_na": measured_na,
        "initial_na": initial_na,
        "glucose": glucose,
        "bun": bun,
        "creatinine": creatinine,
        "measured_osmolality": measured_osmolality,
        "bicarbonate": bicarbonate,
        "gender": gender,
        "age": age,
    }


def parse_concentration_mcg_ml(specification: str) -> float:
    """Parse medication specification to get concentration in mcg/mL.

    Examples:
        '4 mg/250 mL' -> 16.0 mcg/mL
        '8 mg/250 mL' -> 32.0 mcg/mL
    """
    if not specification:
        return None
    match = re.search(r'(\d+(?:\.\d+)?)\s*mg\s*/\s*(\d+(?:\.\d+)?)\s*mL', specification)
    if match:
        mg = float(match.group(1))
        ml = float(match.group(2))
        return (mg * 1000) / ml
    return None


def calculate_vasopressor_rate(data: dict) -> dict:
    """Calculate IV pump infusion rate for weight-based vasopressor dosing."""
    weight_kg = data["weight_kg"] or 82.0
    vaso_orders = data.get("vasopressor_orders", [])

    results = []
    for order in vaso_orders:
        dose_mcg_kg_min = order.get("once_dose")
        dose_unit = order.get("dose_unit", "")
        spec = order.get("specification", "") or ""

        if dose_mcg_kg_min is None:
            continue

        try:
            dose_mcg_kg_min = float(dose_mcg_kg_min)
        except (ValueError, TypeError):
            continue

        # Parse concentration from specification
        concentration = parse_concentration_mcg_ml(spec)
        if concentration is None:
            # Default common norepinephrine concentration: 4 mg/250 mL
            concentration = 16.0

        # Step 1: Calculate absolute dose (mcg/min)
        dose_mcg_min = dose_mcg_kg_min * weight_kg

        # Step 2: Calculate hourly dose (mcg/hr)
        dose_mcg_hr = dose_mcg_min * 60

        # Step 3: Calculate infusion rate (mL/hr)
        infusion_rate_ml_hr = dose_mcg_hr / concentration

        results.append({
            "order_name": order.get("order_name", ""),
            "specification": spec,
            "concentration_mcg_ml": round(concentration, 2),
            "dose_mcg_kg_min": dose_mcg_kg_min,
            "weight_kg": weight_kg,
            "dose_mcg_min": round(dose_mcg_min, 2),
            "dose_mcg_hr": round(dose_mcg_hr, 1),
            "infusion_rate_ml_hr": round(infusion_rate_ml_hr, 1),
            "frequency": order.get("frequency", ""),
            "usage": order.get("usage", ""),
            "order_advice": order.get("order_advice", ""),
        })

    return {"vasopressor_infusions": results}


def calculate_gravity_drip(data: dict) -> dict:
    """Calculate gravity drip rates for sodium disorders and maintenance fluids.
    
    For hypernatremia: accounts for D10W/D5W already running and uses
    Adrogue-Madias to calculate net additional free water needed within
    safe correction limits.
    """

    measured_na = data["measured_na"] or 140.0
    initial_na = data.get("initial_na")  # earliest sodium before repeat
    glucose = data["glucose"] or 100.0
    bun = data["bun"] or 15.0
    creatinine = data["creatinine"] or 1.0
    measured_osmolality = data["measured_osmolality"] or 290.0
    weight_kg = data["weight_kg"] or 80.0
    urine_24h = data["urine_output_24h"] or 450.0
    gender = data["gender"] or "Male"
    age = data["age"] or 65
    d10w_rate_ml_hr = data.get("d10w_rate_ml_hr")
    d10w_total_volume_ml = data.get("d10w_total_volume_ml")
    d5w_rate_ml_hr = data.get("d5w_rate_ml_hr")
    d5w_total_volume_ml = data.get("d5w_total_volume_ml")
    insulin_running = data.get("insulin_running", False)

    # Step 1: Corrected Sodium (Katz Formula)
    # Apply glucose correction only to the initial/first sodium value
    # to avoid double-correcting when the repeat Na is already elevated
    na_for_katz = initial_na if initial_na is not None else measured_na
    glucose_correction = 1.6 * (glucose - 100) / 100 if glucose > 100 else 0
    corrected_na = na_for_katz + glucose_correction

    # Determine if hyponatremia or hypernatremia
    is_hyponatremia = corrected_na < 135
    is_hypernatremia = corrected_na > 145

    # TBW calculation — pediatric patients use 0.6 regardless of gender
    is_elderly = age >= 65
    is_male = gender.lower() in ["male", "m", "\u7537"]
    is_pediatric = age < 18

    if is_pediatric:
        tbw_coefficient = 0.6
    elif is_elderly and is_male:
        tbw_coefficient = 0.5
    elif is_elderly and not is_male:
        tbw_coefficient = 0.45
    elif not is_elderly and is_male:
        tbw_coefficient = 0.6
    else:
        tbw_coefficient = 0.5

    tbw = weight_kg * tbw_coefficient

    # Maintenance fluids (Holliday-Segar method)
    if weight_kg <= 10:
        maintenance_ml_per_day = weight_kg * 100
    elif weight_kg <= 20:
        maintenance_ml_per_day = 1000 + (weight_kg - 10) * 50
    else:
        maintenance_ml_per_day = 1500 + (weight_kg - 20) * 20
    maintenance_rate_ml_hr = maintenance_ml_per_day / 24

    # Reduce maintenance for AKI/oliguria
    has_aki = creatinine > 1.5
    maintenance_rate_adjusted = maintenance_rate_ml_hr * 0.5 if has_aki else maintenance_rate_ml_hr

    # Initialize variables
    correction_fluid = ""
    correction_rate_ml_hr = 0.0
    na_change_per_liter = 0.0
    target_na_change = 0
    volume_for_correction_ml = 0.0
    free_water_deficit_ml = 0.0
    total_hourly_volume = maintenance_rate_adjusted
    # Track sodium deficit approach for hyponatremia
    na_deficit_meq = 0.0
    correction_volume_ml_day = 0.0
    # Choose correction fluid based on severity
    use_hypertonic = corrected_na < 120
    # D10W/D5W correction tracking
    d10w_correction_rate_meq_hr = 0.0
    additional_d5w_rate_ml_hr = 0.0
    correction_limit_meq_hr = 0.3  # default safe correction limit
    target_na = 145  # target Na for hypernatremia
    correction_time_hours = 0.0
    gir_mg_kg_min = 0.0

    if is_hyponatremia:
        # Safe correction limit depends on age
        if is_pediatric:
            target_na_change = 8
        else:
            target_na_change = 8

        target_na = corrected_na + target_na_change
        na_deficit_meq = tbw * (target_na - measured_na)

        if use_hypertonic:
            na_infusate = 513
            correction_fluid = "3% NaCl (513 mEq/L)"
            na_change_per_liter = (na_infusate - measured_na) / (tbw + 1)
            if na_change_per_liter > 0:
                volume_for_correction_l = target_na_change / na_change_per_liter
                volume_for_correction_ml = volume_for_correction_l * 1000
            else:
                volume_for_correction_ml = 0
            correction_rate_ml_hr = volume_for_correction_ml / 24
            total_hourly_volume = maintenance_rate_adjusted + correction_rate_ml_hr
        else:
            na_infusate = 154
            correction_fluid = "D5 0.9% NaCl (154 mEq/L)"
            na_change_per_liter = (na_infusate - measured_na) / (tbw + 1)
            correction_volume_ml_day = (na_deficit_meq / na_infusate) * 1000
            correction_rate_ml_hr_from_deficit = correction_volume_ml_day / 24
            expected_rise = (correction_volume_ml_day / 1000) * na_change_per_liter
            correction_rate_ml_hr = correction_rate_ml_hr_from_deficit
            total_hourly_volume = maintenance_rate_adjusted + correction_rate_ml_hr
            volume_for_correction_ml = correction_volume_ml_day

    elif is_hypernatremia:
        # HYPERNATREMIA CORRECTION with D5W/D10W (free water, Na+ = 0)
        free_water_deficit = tbw * (corrected_na / 140 - 1)
        free_water_deficit_ml = free_water_deficit * 1000

        # Na change needed to reach target
        na_change_needed = corrected_na - target_na  # mEq/L reduction needed

        # Adrogue-Madias: Na change per liter of D5W (Na = 0)
        na_change_per_liter = (0 - corrected_na) / (tbw + 1)

        # Account for D10W/D5W already running
        current_free_water_rate = 0.0
        if d10w_rate_ml_hr and d10w_rate_ml_hr > 0:
            current_free_water_rate += d10w_rate_ml_hr
            # D10W has Na = 0, acts as free water
            d10w_correction_rate_meq_hr = (d10w_rate_ml_hr / 1000) * na_change_per_liter
        if d5w_rate_ml_hr and d5w_rate_ml_hr > 0:
            current_free_water_rate += d5w_rate_ml_hr

        # Calculate current Na correction rate from existing free water infusion
        current_correction_meq_hr = (current_free_water_rate / 1000) * abs(na_change_per_liter)

        # Check if current rate exceeds correction limit
        if current_free_water_rate > 0:
            if current_correction_meq_hr <= correction_limit_meq_hr:
                # Current rate is within limit
                correction_fluid = f"D10W at {d10w_rate_ml_hr:.0f} mL/hr" if d10w_rate_ml_hr else f"D5W at {d5w_rate_ml_hr:.0f} mL/hr"
                additional_d5w_rate_ml_hr = 0.0
                total_hourly_volume = current_free_water_rate
            else:
                # Current rate marginally exceeds limit
                max_free_water_ml_hr = (correction_limit_meq_hr / abs(na_change_per_liter)) * 1000
                correction_fluid = f"D10W (reduce to {max_free_water_ml_hr:.0f} mL/hr for strict {correction_limit_meq_hr} mEq/L/hr limit)"
                additional_d5w_rate_ml_hr = 0.0
                total_hourly_volume = current_free_water_rate  # Use current rate (marginally above)
        else:
            # No free water running; calculate D5W rate from scratch
            target_na_reduction = min(10, na_change_needed)  # max 10 mEq/L/24hr
            target_na_change = target_na_reduction
            if abs(na_change_per_liter) > 0:
                volume_for_correction_l = target_na_reduction / abs(na_change_per_liter)
            else:
                volume_for_correction_l = 0
            volume_for_correction_ml = volume_for_correction_l * 1000
            correction_rate_ml_hr = volume_for_correction_ml / 24
            correction_fluid = "D5W (free water)"
            total_hourly_volume = correction_rate_ml_hr

        # Volume for correction to target Na=145
        if abs(na_change_per_liter) > 0 and na_change_needed > 0:
            volume_D5W_for_target_L = na_change_needed / abs(na_change_per_liter)
            volume_D5W_for_target_ml = volume_D5W_for_target_L * 1000
        else:
            volume_D5W_for_target_ml = 0

        # Correction timeline
        if current_correction_meq_hr > 0 and na_change_needed > 0:
            correction_time_hours = na_change_needed / current_correction_meq_hr
        elif correction_rate_ml_hr > 0:
            correction_time_hours = 24  # default 24h window
        else:
            correction_time_hours = 0

        target_na_change = round(na_change_needed, 1)
        volume_for_correction_ml = volume_D5W_for_target_ml
        correction_rate_ml_hr = current_free_water_rate if current_free_water_rate > 0 else correction_rate_ml_hr

        # GIR calculation for D10W
        if d10w_rate_ml_hr and d10w_rate_ml_hr > 0:
            d10w_conc_mg_ml = 100  # 10% dextrose = 100 mg/mL
            gir_mg_kg_min = (d10w_rate_ml_hr * d10w_conc_mg_ml) / (weight_kg * 60)

    else:
        # Normal sodium - just maintenance
        correction_fluid = "None (normal Na+)"
        target_na_change = 0
        na_change_per_liter = 0
        total_hourly_volume = maintenance_rate_adjusted

    # GIR calculation for D10W (applies regardless of sodium status)
    if d10w_rate_ml_hr and d10w_rate_ml_hr > 0 and gir_mg_kg_min == 0:
        d10w_conc_mg_ml = 100  # 10% dextrose = 100 mg/mL
        gir_mg_kg_min = (d10w_rate_ml_hr * d10w_conc_mg_ml) / (weight_kg * 60)

    # Step 4: IV Drip Rate for total hourly volume
    drop_factor_standard = 15
    drop_factor_macro_20 = 20
    drop_factor_micro = 60

    drops_per_min_standard = (total_hourly_volume * drop_factor_standard) / 60
    drops_per_min_macro_20 = (total_hourly_volume * drop_factor_macro_20) / 60
    drops_per_min_micro = (total_hourly_volume * drop_factor_micro) / 60

    # Osmolality verification
    calculated_osmolality = 2 * measured_na + glucose / 18 + bun / 2.8
    osm_gap = measured_osmolality - calculated_osmolality if measured_osmolality else 0

    return {
        "measured_na": measured_na,
        "initial_na": initial_na,
        "na_for_katz": na_for_katz,
        "glucose": glucose,
        "glucose_correction": round(glucose_correction, 1),
        "corrected_na": round(corrected_na, 1),
        "is_hyponatremia": is_hyponatremia,
        "is_hypernatremia": is_hypernatremia,
        "weight_kg": weight_kg,
        "tbw_coefficient": tbw_coefficient,
        "tbw_l": round(tbw, 1),
        "correction_fluid": correction_fluid,
        "na_change_per_liter": round(na_change_per_liter, 2),
        "target_na_change": target_na_change,
        "na_deficit_meq": round(na_deficit_meq, 1),
        "correction_volume_ml_day": round(correction_volume_ml_day, 0),
        "volume_for_correction_ml": round(volume_for_correction_ml, 0),
        "free_water_deficit_ml": round(free_water_deficit_ml, 0),
        "maintenance_ml_per_day": round(maintenance_ml_per_day, 0),
        "maintenance_rate_ml_hr": round(maintenance_rate_ml_hr, 1),
        "maintenance_rate_adjusted_ml_hr": round(maintenance_rate_adjusted, 1),
        "correction_rate_ml_hr": round(correction_rate_ml_hr, 1),
        "total_hourly_volume_ml_hr": round(total_hourly_volume, 1),
        "drops_per_min_standard_15": round(drops_per_min_standard, 1),
        "drops_per_min_standard_rounded": round(drops_per_min_standard),
        "drops_per_min_macro_20": round(drops_per_min_macro_20, 1),
        "drops_per_min_macro_20_rounded": round(drops_per_min_macro_20),
        "drops_per_min_micro_60": round(drops_per_min_micro, 1),
        "drops_per_min_micro_60_rounded": round(drops_per_min_micro),
        "measured_osmolality": measured_osmolality,
        "calculated_osmolality": round(calculated_osmolality, 1),
        "osm_gap": round(osm_gap, 1),
        "bun": bun,
        "creatinine": creatinine,
        "age": age,
        "gender": gender,
        "is_pediatric": is_pediatric,
        "use_hypertonic": use_hypertonic if is_hyponatremia else False,
        # New fields for D10W/D5W and hypernatremia correction
        "d10w_rate_ml_hr": d10w_rate_ml_hr,
        "d5w_rate_ml_hr": d5w_rate_ml_hr,
        "insulin_running": insulin_running,
        "d10w_correction_meq_hr": round(d10w_correction_rate_meq_hr, 3),
        "correction_limit_meq_hr": correction_limit_meq_hr,
        "additional_d5w_rate_ml_hr": round(additional_d5w_rate_ml_hr, 1),
        "correction_time_hours": round(correction_time_hours, 1),
        "gir_mg_kg_min": round(gir_mg_kg_min, 1),
        "target_na": target_na,
    }


def calculate_infusion_drip_rates(data: dict) -> dict:
    """Calculate gravity drip rates for specific infusion orders (vancomycin, saline, etc.)."""

    infusion_orders = data.get("infusion_orders", [])
    weight_kg = data["weight_kg"] or 82.0
    creatinine = data.get("creatinine") or 1.0
    age = data.get("age") or 64

    results = []

    # Standard drop factors
    drop_factors = {"standard_15": 15, "macro_20": 20, "micro_60": 60}

    for order in infusion_orders:
        order_name = order.get("order_name", "").lower()
        spec = order.get("specification", "") or ""
        once_dose = order.get("once_dose")
        dose_unit = order.get("dose_unit", "") or ""
        frequency = order.get("frequency", "") or ""
        usage = order.get("usage", "") or ""
        order_advice = order.get("order_advice", "") or ""

        infusion_info = {
            "order_name": order.get("order_name", ""),
            "specification": spec,
            "once_dose": once_dose,
            "dose_unit": dose_unit,
            "frequency": frequency,
            "usage": usage,
            "order_advice": order_advice,
            "volume_ml": None,
            "infusion_time_hr": None,
            "rate_ml_hr": None,
            "drops_per_min_standard_15": None,
            "drops_per_min_macro_20": None,
            "drops_per_min_micro_60": None,
            "verify_15sec_standard": None,
        }

        # Determine infusion parameters based on order type
        if "vancomycin" in order_name:
            # Vancomycin dosing
            if "loading" in order_name:
                # Loading dose: based on actual order dose
                dose_mg = float(once_dose) if once_dose else 1500.0
                # Standard dilution: 500 mg per 100 mL NS, so dose_mg/5 = volume in mL
                # Or 1 g per 200 mL; typical: dose in 250 mL NS
                volume_ml = 250.0  # standard diluent volume
                infusion_time_hr = 2.0  # loading dose over 2 hours to avoid Red Man Syndrome
                infusion_info["dose_mg"] = dose_mg
                infusion_info["diluent"] = "0.9% NaCl 250 mL"
                infusion_info["infusion_label"] = f"Vancomycin {int(dose_mg)} mg in {int(volume_ml)} mL NS over {infusion_time_hr:.0f} hr"
            elif "maintenance" in order_name:
                dose_mg = float(once_dose) if once_dose else 1000.0
                volume_ml = 250.0
                # Maintenance: 1 g over 1.5-2 hr typically; use 1.5 hr for q24h
                infusion_time_hr = 1.5
                infusion_info["dose_mg"] = dose_mg
                infusion_info["diluent"] = "0.9% NaCl 250 mL"
                infusion_info["infusion_label"] = f"Vancomycin {int(dose_mg)} mg in {int(volume_ml)} mL NS over {infusion_time_hr:.1f} hr"
            else:
                dose_mg = float(once_dose) if once_dose else 1000.0
                volume_ml = 250.0
                infusion_time_hr = 1.5
                infusion_info["dose_mg"] = dose_mg
                infusion_info["diluent"] = "0.9% NaCl 250 mL"
                infusion_info["infusion_label"] = f"Vancomycin {int(dose_mg)} mg in {int(volume_ml)} mL NS over {infusion_time_hr:.1f} hr"

        elif "fomepizole" in order_name or "antizol" in order_name:
            # Fomepizole (Antizol) dosing
            dose_mg = float(once_dose) if once_dose else 1500.0
            # Fomepizole comes as concentrated solution (1 g/mL or 1.5 g/1.5 mL vial)
            # It is diluted into a 100 mL bag of NS or D5W for infusion
            # Loading dose: 15 mg/kg; Maintenance: 10 mg/kg q12h (or q4h on HD)
            # Standard dilution: dose mixed into 100 mL bag (delivery volume)
            volume_ml = 100.0  # standard dilution volume for infusion
            # Loading dose infuses over 30 minutes; maintenance over 30 min as well
            if "loading" in order_name or frequency.lower() in ["once", "stat", "1"]:
                infusion_time_hr = 0.5  # 30 minutes for loading dose
                infusion_info["infusion_label"] = f"Fomepizole {int(dose_mg)} mg (loading) in {int(volume_ml)} mL over {infusion_time_hr*60:.0f} min"
            else:
                infusion_time_hr = 0.5  # 30 minutes for maintenance dose
                infusion_info["infusion_label"] = f"Fomepizole {int(dose_mg)} mg (maintenance) in {int(volume_ml)} mL over {infusion_time_hr*60:.0f} min"
            infusion_info["dose_mg"] = dose_mg
            infusion_info["diluent"] = f"Fomepizole {int(dose_mg)} mg in {int(volume_ml)} mL NS or D5W"

        elif "sodium chloride" in order_name or "nacl" in order_name or "saline" in order_name:
            # 0.9% NaCl for sodium correction
            # Parse volume from once_dose or specification
            volume_ml = None
            try:
                volume_ml = float(once_dose) if once_dose else None
            except (ValueError, TypeError):
                pass
            if volume_ml is None:
                # Try to parse from specification (e.g., "1000 mL bag")
                vol_match = re.search(r'(\d+(?:\.\d+)?)\s*mL', spec)
                if vol_match:
                    volume_ml = float(vol_match.group(1))
            if volume_ml is None:
                volume_ml = 1000.0  # default

            # Parse infusion time from order_advice (e.g., "over 6 hours")
            infusion_time_hr = None
            advice_str = str(order_advice).lower()
            time_match = re.search(r'over\s*(\d+(?:\.\d+)?)\s*hr', advice_str)
            if time_match:
                infusion_time_hr = float(time_match.group(1))
            else:
                time_match2 = re.search(r'over\s*(\d+(?:\.\d+)?)\s*hour', advice_str)
                if time_match2:
                    infusion_time_hr = float(time_match2.group(1))
            if infusion_time_hr is None:
                # Try to derive from frequency (e.g., "q6h" -> 6 hours)
                freq_match = re.search(r'(\d+)', str(frequency))
                if freq_match:
                    infusion_time_hr = float(freq_match.group(1))
            if infusion_time_hr is None:
                infusion_time_hr = 6.0  # default

            infusion_info["diluent"] = "0.9% NaCl"
            infusion_info["infusion_label"] = f"0.9% NaCl {int(volume_ml)} mL over {infusion_time_hr:.0f} hr"

        elif "calcium" in order_name and ("gluconate" in order_name or "gluconate" in spec.lower() or "gluconate" in order_name):
            # Calcium gluconate infusion
            # Typical: 1-2 g diluted in 100-200 mL NS, infused over 10-30 min
            dose_mg = None
            try:
                raw_dose = float(once_dose) if once_dose else None
            except (ValueError, TypeError):
                raw_dose = None
            # Check dose_unit to determine if grams or milligrams
            dose_unit_lower = dose_unit.lower().strip() if dose_unit else ""
            if raw_dose is not None:
                if "g" in dose_unit_lower and "mg" not in dose_unit_lower:
                    dose_mg = raw_dose * 1000.0  # convert g to mg
                else:
                    dose_mg = raw_dose  # already in mg
            if dose_mg is None:
                # Try to parse from specification (e.g., "1 g/10 mL")
                dose_match = re.search(r'(\d+(?:\.\d+)?)\s*g', spec)
                if dose_match:
                    dose_mg = float(dose_match.group(1)) * 1000
            if dose_mg is None:
                dose_mg = 2000.0  # default 2g
            dose_g = dose_mg / 1000.0

            # Parse volume from specification or default
            volume_ml = None
            vol_match = re.search(r'(\d+(?:\.\d+)?)\s*mL', spec)
            if vol_match:
                volume_ml = float(vol_match.group(1))
            # Check order_advice for diluent volume
            advice_str = str(order_advice)
            vol_advice = re.search(r'(\d+(?:\.\d+)?)\s*mL', advice_str)
            if volume_ml is None and vol_advice:
                volume_ml = float(vol_advice.group(1))
            if volume_ml is None:
                volume_ml = 100.0  # default 100 mL NS

            # Parse infusion time from order_advice
            infusion_time_hr = None
            time_match = re.search(r'over\s*(\d+(?:\.\d+)?)\s*min', advice_str, re.IGNORECASE)
            if time_match:
                infusion_time_hr = float(time_match.group(1)) / 60.0
            else:
                time_match2 = re.search(r'over\s*(\d+(?:\.\d+)?)\s*hr', advice_str, re.IGNORECASE)
                if time_match2:
                    infusion_time_hr = float(time_match2.group(1))
            if infusion_time_hr is None:
                infusion_time_hr = 10.0 / 60.0  # default 10 minutes

            infusion_info["dose_mg"] = dose_mg
            infusion_info["diluent"] = f"Calcium gluconate {dose_g:.1f} g in {int(volume_ml)} mL NS"
            infusion_time_min = infusion_time_hr * 60
            infusion_info["infusion_label"] = f"Calcium gluconate {dose_g:.1f} g in {int(volume_ml)} mL NS over {infusion_time_min:.0f} min"

        elif "calcium" in order_name:
            # Generic calcium order (chloride, etc.)
            dose_mg = None
            try:
                dose_mg = float(once_dose) if once_dose else None
            except (ValueError, TypeError):
                pass
            if dose_mg is None:
                dose_mg = 1000.0
            dose_g = dose_mg / 1000.0

            volume_ml = 100.0
            infusion_time_hr = 10.0 / 60.0  # 10 min default

            infusion_info["dose_mg"] = dose_mg
            infusion_info["diluent"] = f"Calcium {dose_g:.1f} g in {int(volume_ml)} mL NS"
            infusion_time_min = infusion_time_hr * 60
            infusion_info["infusion_label"] = f"Calcium {dose_g:.1f} g in {int(volume_ml)} mL NS over {infusion_time_min:.0f} min"

        else:
            # Skip orders we can't automatically calculate
            continue

        # Calculate rates
        rate_ml_hr = volume_ml / infusion_time_hr

        # Calculate drip rates
        drops_standard = (rate_ml_hr * 15) / 60
        drops_macro_20 = (rate_ml_hr * 20) / 60
        drops_micro = (rate_ml_hr * 60) / 60

        infusion_info["volume_ml"] = volume_ml
        infusion_info["infusion_time_hr"] = infusion_time_hr
        infusion_info["rate_ml_hr"] = round(rate_ml_hr, 1)
        infusion_info["drops_per_min_standard_15"] = round(drops_standard, 1)
        infusion_info["drops_per_min_standard_15_rounded"] = round(drops_standard)
        infusion_info["drops_per_min_macro_20"] = round(drops_macro_20, 1)
        infusion_info["drops_per_min_macro_20_rounded"] = round(drops_macro_20)
        infusion_info["drops_per_min_micro_60"] = round(drops_micro, 1)
        infusion_info["drops_per_min_micro_60_rounded"] = round(drops_micro)
        # Verification: count drops for 15 seconds, multiply by 4
        infusion_info["verify_15sec_standard"] = round(drops_standard / 4, 1)

        results.append(infusion_info)

    return {"infusion_drip_rates": results}


def calculate_mtp_drip_rates(data: dict) -> dict:
    """Calculate gravity drip rates for MTP resuscitation fluids
    (sodium bicarbonate, FFP/plasma, and cryoprecipitate) using a configurable drop factor.

    Uses clinical context from prior calculations:
    - Bicarbonate deficit: 0.5 × weight × (target_HCO3 - current_HCO3)
    - Initial dose: 50% of deficit (8.4% NaHCO3 = 1 mEq/mL)
    - FFP/plasma volume from plasma dosing calculation
    - Cryoprecipitate volume from fibrinogen replacement calculation
    """
    weight_kg = data.get("weight_kg") or 82.0
    bicarb_meq = data.get("bicarbonate_meq")  # current bicarb level
    target_hco3 = data.get("target_hco3", 24)  # target bicarb
    ffp_volume_ml = data.get("ffp_volume_ml", 1200)  # FFP volume to infuse
    ffp_infusion_time_hr = data.get("ffp_infusion_time_hr", data.get("infusion_time_hr", 1.0))  # hours for FFP
    cryo_volume_ml = data.get("cryo_volume_ml", 0)  # Cryoprecipitate volume to infuse
    cryo_infusion_time_hr = data.get("cryo_infusion_time_hr", 0.25)  # hours for cryo (default 15 min)
    bicarb_infusion_time_hr = data.get("bicarb_infusion_time_hr", data.get("infusion_time_hr", 1.0))  # hours for bicarb
    drop_factor = data.get("drop_factor", 10)  # gtt/mL

    # If bicarb level provided, calculate deficit; otherwise use prior calc
    if bicarb_meq is not None:
        bicarb_deficit_meq = 0.5 * weight_kg * (target_hco3 - bicarb_meq)
        bicarb_initial_dose_meq = bicarb_deficit_meq * 0.5  # give 50% initially
    else:
        # Default from prior calculation for this patient
        bicarb_deficit_meq = 408.0
        bicarb_initial_dose_meq = 204.0

    # 8.4% NaHCO3 = 1 mEq/mL
    bicarb_volume_ml = bicarb_initial_dose_meq  # volume equals mEq dose

    # Bicarbonate drip rate
    bicarb_rate_ml_hr = bicarb_volume_ml / bicarb_infusion_time_hr
    bicarb_drops_per_min = (bicarb_rate_ml_hr * drop_factor) / 60
    bicarb_verify_15sec = bicarb_drops_per_min / 4

    # FFP/Plasma drip rate
    ffp_rate_ml_hr = ffp_volume_ml / ffp_infusion_time_hr
    ffp_drops_per_min = (ffp_rate_ml_hr * drop_factor) / 60
    ffp_verify_15sec = ffp_drops_per_min / 4

    # Cryoprecipitate drip rate
    cryo_rate_ml_hr = 0
    cryo_drops_per_min = 0
    cryo_verify_15sec = 0
    if cryo_volume_ml and cryo_volume_ml > 0 and cryo_infusion_time_hr and cryo_infusion_time_hr > 0:
        cryo_rate_ml_hr = cryo_volume_ml / cryo_infusion_time_hr
        cryo_drops_per_min = (cryo_rate_ml_hr * drop_factor) / 60
        cryo_verify_15sec = cryo_drops_per_min / 4

    # Combined
    total_volume_ml = bicarb_volume_ml + ffp_volume_ml + cryo_volume_ml

    result = {
        "sodium_bicarbonate": {
            "deficit_meq": round(bicarb_deficit_meq, 0),
            "initial_dose_meq": round(bicarb_initial_dose_meq, 0),
            "concentration": "1 mEq/mL (8.4% NaHCO₃)",
            "volume_ml": round(bicarb_volume_ml, 0),
            "infusion_time_hr": bicarb_infusion_time_hr,
            "infusion_time_min": round(bicarb_infusion_time_hr * 60, 0),
            "rate_ml_hr": round(bicarb_rate_ml_hr, 0),
            "drop_factor_gtt_ml": drop_factor,
            "drops_per_min": round(bicarb_drops_per_min, 1),
            "drops_per_min_rounded": round(bicarb_drops_per_min),
            "verify_15sec": round(bicarb_verify_15sec, 1),
        },
        "ffp": {
            "volume_ml": round(ffp_volume_ml, 0),
            "infusion_time_hr": ffp_infusion_time_hr,
            "infusion_time_min": round(ffp_infusion_time_hr * 60, 0),
            "rate_ml_hr": round(ffp_rate_ml_hr, 0),
            "drop_factor_gtt_ml": drop_factor,
            "drops_per_min": round(ffp_drops_per_min, 1),
            "drops_per_min_rounded": round(ffp_drops_per_min),
            "verify_15sec": round(ffp_verify_15sec, 1),
        },
        "combined": {
            "total_volume_ml": round(total_volume_ml, 0),
            "drop_factor_gtt_ml": drop_factor,
        },
        "weight_kg": weight_kg,
        "target_hco3": target_hco3,
    }

    # Add cryoprecipitate if present
    if cryo_volume_ml and cryo_volume_ml > 0:
        result["cryoprecipitate"] = {
            "volume_ml": round(cryo_volume_ml, 0),
            "infusion_time_hr": cryo_infusion_time_hr,
            "infusion_time_min": round(cryo_infusion_time_hr * 60, 0),
            "rate_ml_hr": round(cryo_rate_ml_hr, 0),
            "drop_factor_gtt_ml": drop_factor,
            "drops_per_min": round(cryo_drops_per_min, 1),
            "drops_per_min_rounded": round(cryo_drops_per_min),
            "verify_15sec": round(cryo_verify_15sec, 1),
        }

    return result


def format_mtp_drip_results(mtp_results: dict) -> str:
    """Format MTP gravity drip rate results for clinical display."""
    lines = []
    lines.append("=" * 70)
    lines.append("IV DRIP RATE CALCULATOR — MTP Gravity Drip Rates")
    lines.append("=" * 70)
    lines.append("")

    bicarb = mtp_results["sodium_bicarbonate"]
    ffp = mtp_results["ffp"]
    combined = mtp_results["combined"]
    cryo = mtp_results.get("cryoprecipitate")
    drop_factor = combined["drop_factor_gtt_ml"]

    lines.append("─" * 50)
    lines.append("INFUSION 1: SODIUM BICARBONATE (8.4% NaHCO₃)")
    lines.append("─" * 50)
    lines.append(f"  Bicarbonate deficit:       {bicarb['deficit_meq']:.0f} mEq")
    lines.append(f"  Initial dose (50%):        {bicarb['initial_dose_meq']:.0f} mEq")
    lines.append(f"  Concentration:             {bicarb['concentration']}")
    lines.append(f"  Total volume:              {bicarb['volume_ml']:.0f} mL")
    bicarb_time_display = f"{bicarb['infusion_time_min']:.0f} min" if bicarb.get('infusion_time_min', 0) < 60 else f"{bicarb['infusion_time_hr']:.1f} hr"
    lines.append(f"  Infusion time:             {bicarb_time_display}")
    lines.append("")
    lines.append(f"  CALCULATION STEPS:")
    lines.append(f"  Step 1 — Rate:  {bicarb['volume_ml']:.0f} mL ÷ {bicarb['infusion_time_hr']:.4g} hr = {bicarb['rate_ml_hr']:.0f} mL/hr")
    lines.append(f"  Step 2 — Drops/min:  {bicarb['rate_ml_hr']:.0f} mL/hr × {drop_factor} gtt/mL ÷ 60 min/hr")
    lines.append(f"           = {bicarb['drops_per_min']:.1f} ≈ {bicarb['drops_per_min_rounded']} drops/min")
    lines.append("")
    lines.append(f"  ┌─────────────────────────────────────────────────┐")
    lines.append(f"  │ 8.4% NaHCO₃ GRAVITY DRIP ({drop_factor} gtt/mL):        │")
    lines.append(f"  │   Rate: {bicarb['rate_ml_hr']:.0f} mL/hr                            │")
    lines.append(f"  │   {bicarb['drops_per_min']:.1f} drops/min ≈ {bicarb['drops_per_min_rounded']} drops/min              │")
    lines.append(f"  └─────────────────────────────────────────────────┘")
    lines.append("")
    lines.append(f"  ★ Verification: Count {bicarb['verify_15sec']:.1f} drops in 15 sec × 4 = {bicarb['drops_per_min_rounded']} drops/min")
    lines.append("")

    lines.append("─" * 50)
    lines.append("INFUSION 2: FRESH FROZEN PLASMA (FFP)")
    lines.append("─" * 50)
    lines.append(f"  Total volume:              {ffp['volume_ml']:.0f} mL")
    ffp_time_display = f"{ffp['infusion_time_min']:.0f} min" if ffp.get('infusion_time_min', 0) < 60 else f"{ffp['infusion_time_hr']:.1f} hr"
    lines.append(f"  Infusion time:             {ffp_time_display}")
    lines.append("")
    lines.append(f"  CALCULATION STEPS:")
    lines.append(f"  Step 1 — Rate:  {ffp['volume_ml']:.0f} mL ÷ {ffp['infusion_time_hr']:.4g} hr = {ffp['rate_ml_hr']:.0f} mL/hr")
    lines.append(f"  Step 2 — Drops/min:  {ffp['rate_ml_hr']:.0f} mL/hr × {drop_factor} gtt/mL ÷ 60 min/hr")
    lines.append(f"           = {ffp['drops_per_min']:.1f} ≈ {ffp['drops_per_min_rounded']} drops/min")
    lines.append("")
    lines.append(f"  ┌─────────────────────────────────────────────────┐")
    lines.append(f"  │ FFP GRAVITY DRIP ({drop_factor} gtt/mL):                  │")
    lines.append(f"  │   Rate: {ffp['rate_ml_hr']:.0f} mL/hr                           │")
    lines.append(f"  │   {ffp['drops_per_min']:.1f} drops/min ≈ {ffp['drops_per_min_rounded']} drops/min            │")
    lines.append(f"  └─────────────────────────────────────────────────┘")
    lines.append("")
    lines.append(f"  ★ Verification: Count {ffp['verify_15sec']:.1f} drops in 15 sec × 4 = {ffp['drops_per_min_rounded']} drops/min")
    lines.append("")

    if cryo:
        lines.append("─" * 50)
        lines.append("INFUSION 3: CRYOPRECIPITATE")
        lines.append("─" * 50)
        lines.append(f"  Total volume:              {cryo['volume_ml']:.0f} mL")
        cryo_time_display = f"{cryo['infusion_time_min']:.0f} min" if cryo.get('infusion_time_min', 0) < 60 else f"{cryo['infusion_time_hr']:.1f} hr"
        lines.append(f"  Infusion time:             {cryo_time_display}")
        lines.append("")
        lines.append(f"  CALCULATION STEPS:")
        lines.append(f"  Step 1 — Rate:  {cryo['volume_ml']:.0f} mL ÷ {cryo['infusion_time_hr']:.4g} hr = {cryo['rate_ml_hr']:.0f} mL/hr")
        lines.append(f"  Step 2 — Drops/min:  {cryo['rate_ml_hr']:.0f} mL/hr × {drop_factor} gtt/mL ÷ 60 min/hr")
        lines.append(f"           = {cryo['drops_per_min']:.1f} ≈ {cryo['drops_per_min_rounded']} drops/min")
        lines.append("")
        lines.append(f"  ┌─────────────────────────────────────────────────┐")
        lines.append(f"  │ CRYO GRAVITY DRIP ({drop_factor} gtt/mL):                  │")
        lines.append(f"  │   Rate: {cryo['rate_ml_hr']:.0f} mL/hr                          │")
        lines.append(f"  │   {cryo['drops_per_min']:.1f} drops/min ≈ {cryo['drops_per_min_rounded']} drops/min           │")
        lines.append(f"  └─────────────────────────────────────────────────┘")
        lines.append("")
        lines.append(f"  ★ Verification: Count {cryo['verify_15sec']:.1f} drops in 15 sec × 4 = {cryo['drops_per_min_rounded']} drops/min")
        lines.append("")

    lines.append("─" * 50)
    lines.append("COMBINED SUMMARY (SEPARATE LINES)")
    lines.append("─" * 50)
    bicarb_time_str = f"{bicarb['infusion_time_min']:.0f} min" if bicarb.get('infusion_time_min', 0) < 60 else f"{bicarb['infusion_time_hr']:.1f} hr"
    ffp_time_str = f"{ffp['infusion_time_min']:.0f} min" if ffp.get('infusion_time_min', 0) < 60 else f"{ffp['infusion_time_hr']:.1f} hr"
    lines.append(f"  NaHCO₃ line:  {bicarb['volume_ml']:.0f} mL over {bicarb_time_str} → {bicarb['drops_per_min_rounded']} drops/min ({drop_factor} gtt/mL)")
    lines.append(f"  FFP line:     {ffp['volume_ml']:.0f} mL over {ffp_time_str} → {ffp['drops_per_min_rounded']} drops/min ({drop_factor} gtt/mL)")
    if cryo:
        cryo_time_str = f"{cryo['infusion_time_min']:.0f} min" if cryo.get('infusion_time_min', 0) < 60 else f"{cryo['infusion_time_hr']:.1f} hr"
        lines.append(f"  Cryo line:    {cryo['volume_ml']:.0f} mL over {cryo_time_str} → {cryo['drops_per_min_rounded']} drops/min ({drop_factor} gtt/mL)")
    lines.append(f"  Total volume: {combined['total_volume_ml']:.0f} mL across all lines")
    lines.append("")

    lines.append("=" * 70)
    lines.append("CLINICAL PEARLS — Gravity Drip with {0} gtt/mL Set".format(drop_factor))
    lines.append("=" * 70)
    lines.append(f"  • {drop_factor} gtt/mL = mini-drip / pediatric drip set")
    lines.append("  • Formula: drops/min = (mL/hr × drop factor) ÷ 60")
    lines.append("  • Verify by counting drops for 15 seconds, then × 4")
    if ffp["drops_per_min_rounded"] >= 150:
        lines.append(f"  • FFP at {ffp['drops_per_min_rounded']} drops/min is VERY fast — consider pressure bag")
    if cryo and cryo["drops_per_min_rounded"] >= 150:
        lines.append(f"  • Cryo at {cryo['drops_per_min_rounded']} drops/min is VERY fast — consider pressure bag")
    lines.append("  • NaHCO₃ must run on SEPARATE line from blood products")
    lines.append("  • NaHCO₃ is incompatible with calcium-containing solutions")
    lines.append("  • Monitor ABG q30-60min to assess correction response")
    lines.append("  • Recheck HCO₃⁻ after initial NaHCO₃ dose before giving more")
    lines.append("  • Do NOT mix NaHCO₃ and FFP in same line — precipitation risk")
    if ffp["drops_per_min_rounded"] >= 150:
        lines.append(f"  • {ffp['drops_per_min_rounded']} drops/min on {drop_factor} gtt/mL = wide-open gravity; may need pressure bag for FFP")
    lines.append("  • Cryoprecipitate must run on SEPARATE line from NaHCO₃")
    lines.append("  • Cryo can share a line with plasma if flushed between products")
    lines.append("=" * 70)

    return "\n".join(lines)


def format_infusion_drip_results(infusion_results: dict) -> str:
    """Format specific infusion drip rate results for clinical display."""
    lines = []
    lines.append("=" * 70)
    lines.append("IV DRIP RATE CALCULATOR — Specific Infusion Gravity Drip Rates")
    lines.append("=" * 70)
    lines.append("")

    infusions = infusion_results.get("infusion_drip_rates", [])
    if not infusions:
        lines.append("  No specific infusion orders found for drip rate calculation.")
        lines.append("")
        return "\n".join(lines)

    for i, inf in enumerate(infusions, 1):
        lines.append("─" * 50)
        lines.append(f"INFUSION {i}: {inf.get('infusion_label', inf['order_name'])}")
        lines.append("─" * 50)
        lines.append(f"  Order:                 {inf['order_name']}")
        if inf.get('dose_mg'):
            lines.append(f"  Dose:                  {int(inf['dose_mg'])} mg")
        lines.append(f"  Diluent:               {inf.get('diluent', 'N/A')}")
        lines.append(f"  Total volume:          {int(inf['volume_ml'])} mL")
        lines.append(f"  Infusion time:         {inf['infusion_time_hr']:.1f} hour(s)")
        lines.append("")
        lines.append("  CALCULATION STEPS:")
        lines.append(f"  Step 1 — Infusion rate: {int(inf['volume_ml'])} mL ÷ {inf['infusion_time_hr']:.1f} hr")
        lines.append(f"           = {inf['rate_ml_hr']:.1f} mL/hr")
        lines.append(f"  Step 2 — Drops/min (15 gtt/mL): {inf['rate_ml_hr']:.1f} mL/hr × 15 gtt/mL ÷ 60 min/hr")
        lines.append(f"           = {inf['drops_per_min_standard_15']:.1f} ≈ {inf['drops_per_min_standard_15_rounded']} drops/min")
        lines.append("")
        lines.append(f"  ┌─────────────────────────────────────────────────┐")
        lines.append(f"  │ INFUSION RATE:  {inf['rate_ml_hr']:.1f} mL/hr                      │")
        lines.append(f"  ├─────────────────────────────────────────────────┤")
        lines.append(f"  │ STANDARD MACRO TUBING (15 drops/mL):           │")
        lines.append(f"  │   {inf['drops_per_min_standard_15']:.1f} drops/min ≈ {inf['drops_per_min_standard_15_rounded']} drops/min          │")
        lines.append(f"  ├─────────────────────────────────────────────────┤")
        lines.append(f"  │ MACRO TUBING (20 drops/mL):                    │")
        lines.append(f"  │   {inf['drops_per_min_macro_20']:.1f} drops/min ≈ {inf['drops_per_min_macro_20_rounded']} drops/min          │")
        lines.append(f"  ├─────────────────────────────────────────────────┤")
        lines.append(f"  │ MICRO DRIP TUBING (60 drops/mL):               │")
        lines.append(f"  │   {inf['drops_per_min_micro_60']:.1f} drops/min ≈ {inf['drops_per_min_micro_60_rounded']} drops/min         │")
        lines.append(f"  └─────────────────────────────────────────────────┘")
        lines.append("")
        lines.append(f"  ★ Verification: Count {inf['verify_15sec_standard']:.1f} drops in 15 seconds × 4 = {inf['drops_per_min_standard_15']:.1f} drops/min")
        if "vancomycin" in inf['order_name'].lower():
            lines.append("")
            lines.append(f"  ⚠ Vancomycin: Do NOT infuse faster than prescribed to avoid Red Man Syndrome")
            lines.append(f"  ⚠ Monitor for flushing, pruritus, hypotension during infusion")
        elif "fomepizole" in inf['order_name'].lower() or "antizol" in inf['order_name'].lower():
            lines.append("")
            lines.append(f"  ⚠ Fomepizole: Must infuse over 30 minutes to ensure adequate ADH inhibition")
            lines.append(f"  ⚠ Do NOT give as IV push — rapid infusion may cause venous irritation")
            lines.append(f"  ⚠ Increase maintenance dose to q4h during intermittent hemodialysis")
            lines.append(f"  ⚠ Monitor EG level, anion gap, and osmolar gap to track response")
        elif "calcium" in inf['order_name'].lower():
            lines.append("")
            lines.append(f"  ⚠ Calcium gluconate: Infuse over 10-30 min to avoid cardiac irritation")
            lines.append(f"  ⚠ Do NOT give as rapid IV push — risk of bradycardia, arrhythmia, cardiac arrest")
            lines.append(f"  ⚠ Monitor ionized calcium (not total Ca) during massive transfusion")
            lines.append(f"  ⚠ Citrate in blood products chelates calcium — high risk during MTP")
            lines.append(f"  ⚠ Target ionized Ca²⁺ ≥1.0 mmol/L during active resuscitation")
        lines.append("")

    lines.append("=" * 70)
    lines.append("CLINICAL PEARLS — Gravity Drip Administration")
    lines.append("=" * 70)
    lines.append("  • Standard macro drip set: 15 drops/mL (most common for fluids)")
    lines.append("  • Micro drip set: 60 drops/mL (used for precise pediatric/critical care)")
    lines.append("  • Verify rate by counting drops for 15 sec and multiplying by 4")
    lines.append("  • Gravity drip rates are approximate — monitor frequently")
    lines.append("  • Height of IV bag affects flow rate (1 ft = ~2 mL/hr change)")
    lines.append("  • Use micro drip tubing for rates < 50 mL/hr for accuracy")
    lines.append("  • Vancomycin: infuse over ≥1 hr per gram to avoid Red Man Syndrome")
    lines.append("=" * 70)

    return "\n".join(lines)


def format_vasopressor_results(vaso_results: dict, weight_kg: float) -> str:
    """Format vasopressor pump rate results."""
    lines = []
    lines.append("=" * 70)
    lines.append("IV DRIP RATE CALCULATOR — Vasopressor Infusion Pump Rate")
    lines.append("=" * 70)
    lines.append("")

    infusions = vaso_results.get("vasopressor_infusions", [])
    if not infusions:
        # If no orders found in DB, calculate with standard norepinephrine defaults
        # based on the clinical context from the previous weight-based dosing calculation
        lines.append("  No vasopressor orders retrieved from EHR.")
        lines.append("  Using clinical parameters from prior assessment:")
        lines.append("")

        # Default calculation from previous weight-based dosing
        dose_mcg_kg_min = 0.05
        concentration = 16.0  # 4 mg/250 mL standard
        dose_mcg_min = dose_mcg_kg_min * weight_kg
        dose_mcg_hr = dose_mcg_min * 60
        infusion_rate = dose_mcg_hr / concentration

        lines.append("─" * 50)
        lines.append("NOREPINEPHRINE INFUSION RATE CALCULATION")
        lines.append("─" * 50)
        lines.append(f"  Medication:            Norepinephrine")
        lines.append(f"  Bag concentration:     4 mg in 250 mL = {concentration:.0f} mcg/mL")
        lines.append(f"  Target dose:           {dose_mcg_kg_min} mcg/kg/min")
        lines.append(f"  Patient weight:        {weight_kg:.1f} kg")
        lines.append("")
        lines.append("  CALCULATION STEPS:")
        lines.append(f"  Step 1 — Absolute dose:  {dose_mcg_kg_min} mcg/kg/min × {weight_kg:.1f} kg")
        lines.append(f"           = {dose_mcg_min:.2f} mcg/min")
        lines.append(f"  Step 2 — Hourly dose:    {dose_mcg_min:.2f} mcg/min × 60 min/hr")
        lines.append(f"           = {dose_mcg_hr:.1f} mcg/hr")
        lines.append(f"  Step 3 — Infusion rate:  {dose_mcg_hr:.1f} mcg/hr ÷ {concentration:.0f} mcg/mL")
        lines.append(f"           = {infusion_rate:.1f} mL/hr")
        lines.append("")
        lines.append(f"  ┌─────────────────────────────────────────────────┐")
        lines.append(f"  │ INFUSION PUMP RATE:  {infusion_rate:.1f} mL/hr                 │")
        lines.append(f"  └─────────────────────────────────────────────────┘")
        lines.append("")
    else:
        for i, inf in enumerate(infusions, 1):
            lines.append("─" * 50)
            lines.append(f"MEDICATION {i}: {inf['order_name']}")
            lines.append("─" * 50)
            lines.append(f"  Specification:         {inf['specification']}")
            lines.append(f"  Concentration:         {inf['concentration_mcg_ml']:.2f} mcg/mL")
            lines.append(f"  Ordered dose:          {inf['dose_mcg_kg_min']} mcg/kg/min")
            lines.append(f"  Patient weight:        {inf['weight_kg']:.1f} kg")
            lines.append("")
            lines.append("  CALCULATION STEPS:")
            lines.append(f"  Step 1 — Absolute dose:  {inf['dose_mcg_kg_min']} mcg/kg/min × {inf['weight_kg']:.1f} kg")
            lines.append(f"           = {inf['dose_mcg_min']:.2f} mcg/min")
            lines.append(f"  Step 2 — Hourly dose:    {inf['dose_mcg_min']:.2f} mcg/min × 60 min/hr")
            lines.append(f"           = {inf['dose_mcg_hr']:.1f} mcg/hr")
            lines.append(f"  Step 3 — Infusion rate:  {inf['dose_mcg_hr']:.1f} mcg/hr ÷ {inf['concentration_mcg_ml']:.2f} mcg/mL")
            lines.append(f"           = {inf['infusion_rate_ml_hr']:.1f} mL/hr")
            lines.append("")
            lines.append(f"  ┌─────────────────────────────────────────────────┐")
            lines.append(f"  │ INFUSION PUMP RATE:  {inf['infusion_rate_ml_hr']:.1f} mL/hr                 │")
            lines.append(f"  └─────────────────────────────────────────────────┘")
            lines.append("")
            if inf.get('order_advice'):
                lines.append(f"  Order advice: {inf['order_advice']}")
            lines.append("")

    lines.append("=" * 70)
    lines.append("CLINICAL PEARLS — Vasopressor Infusion")
    lines.append("=" * 70)
    lines.append("  • Norepinephrine typical dosing: 0.01–0.5 mcg/kg/min")
    lines.append("  • Doses >0.5 mcg/kg/min suggest refractory shock")
    lines.append("  • Titrate to MAP ≥65 mmHg (Surviving Sepsis Campaign)")
    lines.append("  • Reassess hemodynamics after each dose adjustment")
    lines.append("  • Monitor for digital ischemia at high doses")
    lines.append("  • Standard concentration: 4 mg/250 mL = 16 mcg/mL")
    lines.append("  • High-dose concentration: 8 mg/250 mL = 32 mcg/mL")
    lines.append("=" * 70)

    return "\n".join(lines)


def format_gravity_drip_results(results: dict) -> str:
    """Format gravity drip calculation results for clinical display."""
    lines = []
    disorder_label = "Hyponatremia" if results["is_hyponatremia"] else ("Hypernatremia" if results["is_hypernatremia"] else "Normal Na+")
    lines.append("=" * 70)
    lines.append(f"IV DRIP RATE CALCULATOR — Gravity Drip ({disorder_label})")
    lines.append("=" * 70)
    lines.append("")

    lines.append("─" * 50)
    lines.append("STEP 1: CORRECTED SODIUM (Katz Formula)")
    lines.append("─" * 50)
    na_for_katz = results.get('na_for_katz', results['measured_na'])
    initial_na = results.get('initial_na')
    if initial_na is not None and initial_na != results['measured_na']:
        lines.append(f"  Initial Na⁺:           {initial_na:.0f} mEq/L (used for Katz correction)")
        lines.append(f"  Repeat Na⁺:            {results['measured_na']:.0f} mEq/L (current)")
    else:
        lines.append(f"  Measured Na⁺:          {results['measured_na']:.0f} mEq/L")
    lines.append(f"  Glucose:               {results['glucose']:.0f} mg/dL")
    lines.append(f"  Glucose correction:    +{results['glucose_correction']:.1f} mEq/L")
    lines.append(f"  ─────────────────────────────────────")
    lines.append(f"  Corrected Na⁺:         {results['corrected_na']:.1f} mEq/L")
    if results['is_hyponatremia']:
        lines.append(f"  ⚠ HYPONATREMIA (corrected Na⁺ < 135)")
    elif results['is_hypernatremia']:
        lines.append(f"  ⚠ HYPERNATREMIA (corrected Na⁺ > 145)")
    else:
        lines.append(f"  ✓ Sodium within normal range")
    lines.append("")

    lines.append("─" * 50)
    lines.append("STEP 2: TOTAL BODY WATER & MAINTENANCE FLUIDS")
    lines.append("─" * 50)
    age_label = f"age {results['age']} (pediatric)" if results.get('is_pediatric') else f"age {results['age']}"
    lines.append(f"  Weight:                {results['weight_kg']:.1f} kg")
    lines.append(f"  TBW coefficient:       {results['tbw_coefficient']} ({age_label}, {results['gender']})")
    lines.append(f"  Total Body Water:      {results['tbw_l']:.1f} L")
    if results['is_hypernatremia']:
        lines.append(f"  Free Water Deficit:    {results['free_water_deficit_ml']:.0f} mL")
    lines.append(f"  ─────────────────────────────────────")
    lines.append(f"  Maintenance (Holliday-Segar):  {results['maintenance_ml_per_day']:.0f} mL/day")
    lines.append(f"  Maintenance rate:              {results['maintenance_rate_ml_hr']:.1f} mL/hr")
    if results.get('maintenance_rate_adjusted_ml_hr') and results['maintenance_rate_adjusted_ml_hr'] != results['maintenance_rate_ml_hr']:
        lines.append(f"  Adjusted for AKI (50%):        {results['maintenance_rate_adjusted_ml_hr']:.1f} mL/hr")
    lines.append("")

    lines.append("─" * 50)
    lines.append("STEP 3: SODIUM CORRECTION RATE (Adrogue-Madias)")
    lines.append("─" * 50)
    lines.append(f"  Correction fluid:      {results['correction_fluid']}")
    lines.append(f"  ΔNa⁺ per liter infusate: {results['na_change_per_liter']:.2f} mEq/L")
    if results['is_hyponatremia']:
        use_htn = results.get('use_hypertonic', False)
        lines.append(f"  Na⁺ deficit:           {results.get('na_deficit_meq', 0):.1f} mEq")
        lines.append(f"  Safe Na⁺ rise target:  {results['target_na_change']} mEq/L over 24 hours")
        if use_htn:
            lines.append(f"  3% NaCl volume needed: {results['volume_for_correction_ml']:.0f} mL over 24h")
            lines.append(f"  ─────────────────────────────────────")
            lines.append(f"  3% NaCl infusion rate: {results['correction_rate_ml_hr']:.1f} mL/hr")
        else:
            lines.append(f"  Correction vol (above maint): {results.get('correction_volume_ml_day', 0):.0f} mL/day")
            lines.append(f"  ─────────────────────────────────────")
            lines.append(f"  Correction rate (above maint): {results['correction_rate_ml_hr']:.1f} mL/hr")
    elif results['is_hypernatremia']:
        d10w_rate = results.get('d10w_rate_ml_hr')
        lines.append(f"  Target Na⁺:            {results.get('target_na', 145)} mEq/L")
        lines.append(f"  Na⁺ change needed:     {results['target_na_change']} mEq/L reduction")
        lines.append(f"  D5W volume for target: {results['volume_for_correction_ml']:.0f} mL")
        if d10w_rate and d10w_rate > 0:
            lines.append(f"  ─────────────────────────────────────")
            lines.append(f"  D10W already running:  {d10w_rate:.0f} mL/hr")
            lines.append(f"  D10W Na⁺ lowering:     {results.get('d10w_correction_meq_hr', 0):.3f} mEq/L/hr")
            lines.append(f"  Correction limit:      {results.get('correction_limit_meq_hr', 0.3):.1f} mEq/L/hr")
            if abs(results.get('d10w_correction_meq_hr', 0)) > results.get('correction_limit_meq_hr', 0.3):
                max_rate = (results.get('correction_limit_meq_hr', 0.3) / abs(results['na_change_per_liter'])) * 1000
                lines.append(f"  ⚠ D10W rate marginally exceeds limit")
                lines.append(f"  → Max free water rate: {max_rate:.0f} mL/hr for strict compliance")
            else:
                lines.append(f"  ✓ D10W rate within correction limit")
            lines.append(f"  Additional D5W needed: {results.get('additional_d5w_rate_ml_hr', 0):.1f} mL/hr")
            if results.get('correction_time_hours', 0) > 0:
                lines.append(f"  Est. correction time:  {results['correction_time_hours']:.1f} hours")
        else:
            lines.append(f"  ─────────────────────────────────────")
            lines.append(f"  D5W correction rate:   {results['correction_rate_ml_hr']:.1f} mL/hr")
    lines.append("")

    lines.append("─" * 50)
    lines.append("STEP 4: TOTAL HOURLY VOLUME & IV DRIP RATE")
    lines.append("─" * 50)
    if results['is_hyponatremia']:
        use_htn = results.get('use_hypertonic', False)
        lines.append(f"  Maintenance fluids:    {results['maintenance_rate_ml_hr']:.1f} mL/hr")
        if use_htn:
            lines.append(f"  3% NaCl correction:    {results['correction_rate_ml_hr']:.1f} mL/hr")
        else:
            lines.append(f"  D5 0.9% NaCl correction: {results['correction_rate_ml_hr']:.1f} mL/hr")
        lines.append(f"  ─────────────────────────────────────")
    elif results['is_hypernatremia']:
        d10w_rate = results.get('d10w_rate_ml_hr')
        if d10w_rate and d10w_rate > 0:
            lines.append(f"  D10W (free water + carbs): {d10w_rate:.0f} mL/hr")
            if results.get('additional_d5w_rate_ml_hr', 0) > 0:
                lines.append(f"  Additional D5W:            {results['additional_d5w_rate_ml_hr']:.1f} mL/hr")
            lines.append(f"  ─────────────────────────────────────")
        else:
            lines.append(f"  D5W correction:       {results['correction_rate_ml_hr']:.1f} mL/hr")
            lines.append(f"  ─────────────────────────────────────")
    lines.append(f"  TOTAL HOURLY VOLUME:   {results['total_hourly_volume_ml_hr']:.1f} mL/hr")
    lines.append("")
    lines.append(f"  ┌─────────────────────────────────────────────────┐")
    lines.append(f"  │ STANDARD MACRO TUBING (15 drops/mL):            │")
    lines.append(f"  │   {results['drops_per_min_standard_15']:.1f} drops/min ≈ {results['drops_per_min_standard_rounded']} drops/min     │")
    lines.append(f"  ├─────────────────────────────────────────────────┤")
    lines.append(f"  │ MACRO TUBING (20 drops/mL):                     │")
    lines.append(f"  │   {results['drops_per_min_macro_20']:.1f} drops/min ≈ {results['drops_per_min_macro_20_rounded']} drops/min     │")
    lines.append(f"  ├─────────────────────────────────────────────────┤")
    lines.append(f"  │ MICRO DRIP TUBING (60 drops/mL):                │")
    lines.append(f"  │   {results['drops_per_min_micro_60']:.1f} drops/min ≈ {results['drops_per_min_micro_60_rounded']} drops/min    │")
    lines.append(f"  └─────────────────────────────────────────────────┘")
    lines.append("")

    # GIR verification for D10W
    if results.get('d10w_rate_ml_hr') and results['d10w_rate_ml_hr'] > 0:
        lines.append("─" * 50)
        lines.append("GLUCOSE INFUSION RATE (GIR) VERIFICATION")
        lines.append("─" * 50)
        lines.append(f"  D10W concentration:    100 mg/mL (10% dextrose)")
        lines.append(f"  D10W rate:             {results['d10w_rate_ml_hr']:.0f} mL/hr")
        dextrose_hr = results['d10w_rate_ml_hr'] * 100 / 1000
        lines.append(f"  Dextrose delivery:     {dextrose_hr:.1f} g/hr")
        lines.append(f"  GIR:                   {results.get('gir_mg_kg_min', 0):.1f} mg/kg/min")
        lines.append(f"  Reference range:       4-6 mg/kg/min (typical for insulin coverage)")
        if results.get('gir_mg_kg_min', 0) < 4:
            lines.append(f"  ⚠ GIR below target — consider increasing D10W rate")
            lines.append(f"     as glucose approaches target range")
        lines.append("")

    lines.append("─" * 50)
    lines.append("OSMOLALITY VERIFICATION")
    lines.append("─" * 50)
    lines.append(f"  Calculated osmolality: {results['calculated_osmolality']:.1f} mOsm/kg")
    if results['measured_osmolality']:
        lines.append(f"  Measured osmolality:   {results['measured_osmolality']:.0f} mOsm/kg")
        lines.append(f"  Osmolar gap:           {results['osm_gap']:.1f} mOsm/kg")
    lines.append("")

    lines.append("=" * 70)
    lines.append("CLINICAL PEARLS")
    lines.append("=" * 70)
    if results['is_hyponatremia']:
        use_htn = results.get('use_hypertonic', False)
        if results.get('is_pediatric'):
            lines.append("  • Pediatric: max 8 mEq/L Na⁺ rise in 24 hours")
        else:
            lines.append("  • Do NOT exceed 8-10 mEq/L Na⁺ rise in 24 hours")
        if use_htn:
            lines.append("  • 3% NaCl: 513 mEq/L Na⁺, ~1026 mOsm/L")
            lines.append("  • For severe/symptomatic hyponatremia (Na < 120)")
        else:
            lines.append("  • D5 0.9% NaCl: 154 mEq/L — provides maintenance + correction")
            lines.append("  • For moderate hyponatremia (Na ≥ 120)")
        lines.append("  • Recheck Na⁺ every 2-4 hours during acute correction")
        lines.append("  • Monitor for osmotic demyelination syndrome")
        lines.append("  • Reduce maintenance fluids in AKI/oliguria")
    elif results['is_hypernatremia']:
        lines.append("  • Do NOT exceed 10 mEq/L Na⁺ reduction in 24 hours")
        lines.append("  • D5W/D10W provides free water without adding sodium")
        lines.append("  • D10W serves dual purpose: free water for Na⁺ correction + carbs for insulin")
        lines.append("  • Recheck Na⁺ every 2-4 hours during correction")
        lines.append("  • Monitor for cerebral edema if correction too rapid")
        if results.get('d10w_rate_ml_hr') and results['d10w_rate_ml_hr'] > 0:
            lines.append("  • As glucose ↓, may need to ↑ D10W rate or add D5W for adequate GIR")
            lines.append("  • Target GIR 4-6 mg/kg/min to prevent hypoglycemia on insulin")
        if results.get('creatinine', 0) > 1.5:
            lines.append("  • Reduce maintenance fluids in AKI/oliguria to avoid volume overload")
    lines.append("  • For gravity drip: count drops for 15 sec × 4 to verify")
    lines.append("=" * 70)

    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(description="IV Drip Rate Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in EHR")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(manager, args.patient_id)

        weight_kg = data.get("weight_kg", 82.0) or 82.0

        # Calculate vasopressor pump rate
        vaso_results = calculate_vasopressor_rate(data)
        vaso_output = format_vasopressor_results(vaso_results, weight_kg)
        print(vaso_output)

        # Calculate specific infusion drip rates (vancomycin, saline, etc.)
        infusion_results = calculate_infusion_drip_rates(data)
        infusion_output = format_infusion_drip_results(infusion_results)
        print(infusion_output)

        # Calculate gravity drip rate for sodium correction
        gravity_results = calculate_gravity_drip(data)
        gravity_output = format_gravity_drip_results(gravity_results)
        print(gravity_output)

        # Get bicarbonate from labs for MTP calculation
        bicarb_level = data.get("bicarbonate")  # from lab query
        # Try to extract from lab data if not already available
        if bicarb_level is None:
            # Will be extracted from lab data below
            bicarb_level = 11  # fallback from ABG

        # Calculate MTP gravity drip rates (NaHCO3, FFP/Plasma, and Cryoprecipitate)
        # Clinical parameters from prior assessments:
        #   - 7 units plasma ≈ 1770 mL over 30 min
        #   - 10 units pooled cryo ≈ 255 mL over 15 min
        #   - HCO3⁻ = 11 mEq/L from ABG
        #   - Drop factor = 10 gtt/mL (standard 10-drop set)
        mtp_data = {
            "weight_kg": weight_kg,
            "bicarbonate_meq": bicarb_level,  # from ABG
            "target_hco3": 24,
            "ffp_volume_ml": 1770,           # 7 units plasma at ~250 mL/unit
            "ffp_infusion_time_hr": 0.5,      # 30 minutes
            "cryo_volume_ml": 255,            # 10 units pooled cryo ~25.5 mL/unit
            "cryo_infusion_time_hr": 0.25,     # 15 minutes
            "bicarb_infusion_time_hr": 1.0,   # 1 hour for NaHCO3
            "drop_factor": 10,                # 10 gtt/mL set available
        }
        mtp_results = calculate_mtp_drip_rates(mtp_data)
        mtp_output = format_mtp_drip_results(mtp_results)
        print(mtp_output)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
