#!/usr/bin/env python3
"""
Glucose Infusion Rate (GIR) Calculator for Critically Ill Patients

Calculates GIR from IV dextrose and enteral nutrition sources using
adjusted body weight for obese patients.

Formula:
  GIR (mg/kg/min) = (Infusion_rate [mL/hr] × Concentration [g/dL] × 10) / (Dosing_weight [kg] × 60)

The factor of 10 converts g/dL → mg/mL: g/dL × 1000 mg/g ÷ 100 mL/dL = 10 mg/mL
"""

import argparse
import asyncio
import json
import os
import sys
import re

from mymcp.manager import MCPManager


def parse_numeric(value) -> float:
    """Extract numeric value from a string that may include units (e.g., '175 cm', '120 kg')."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r'[\d.]+', str(value))
    if match:
        return float(match.group())
    return 0.0


def parse_mcp_result(result) -> list:
    """Parse MCP SQL executor result into a list of row dicts.

    MCP returns: [{"sql_id": 0, "result": [row1, row2, ...]}]
    """
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            if isinstance(rows, str):
                try:
                    return json.loads(rows)
                except:
                    return []
        return result
    if isinstance(result, dict) and "result" in result:
        rows = result["result"]
        if isinstance(rows, list):
            return rows
        if isinstance(rows, str):
            try:
                return json.loads(rows)
            except:
                return []
    return []


def parse_dextrose_concentration(order_name: str, specification: str) -> float:
    """Parse dextrose concentration in g/dL from order name or specification."""
    name_upper = order_name.upper()
    # Check D50 and D20 before D5/D10 to avoid partial matches
    if 'D50' in name_upper or '50%' in name_upper:
        return 50.0
    elif 'D20' in name_upper or '20%' in name_upper:
        return 20.0
    elif 'D10' in name_upper or '10%' in name_upper:
        return 10.0
    elif 'D5' in name_upper or '5%' in name_upper:
        return 5.0
    # Try specification
    if specification:
        # Try 'X g/dL' format first (e.g., '10.67 g/dL')
        match = re.search(r'(\d+(?:\.\d+)?)\s*g/dL', specification, re.IGNORECASE)
        if match:
            return float(match.group(1))
        # Try 'X g/L' format and convert
        match = re.search(r'(\d+(?:\.\d+)?)\s*g/L', specification, re.IGNORECASE)
        if match:
            return round(float(match.group(1)) / 10, 2)
        # Try percentage format
        match = re.search(r'(\d+(?:\.\d+)?)\s*%', specification)
        if match:
            return float(match.group(1))
    return 0.0


def parse_enteral_carb_concentration(order_name: str) -> float:
    """Estimate carbohydrate concentration for enteral nutrition in g/dL.

    Diabetes-specific formulas: ~8.5 g/dL (~85 g/L)
    Standard formulas: ~13-17 g/dL (~130-170 g/L)
    """
    name_lower = order_name.lower()
    if 'diabetes' in name_lower or 'diabetic' in name_lower or 'glucerna' in name_lower:
        return 8.5
    elif 'pulmonary' in name_lower or 'pulmocare' in name_lower:
        return 14.0
    elif 'high' in name_lower or 'impact' in name_lower:
        return 13.0
    else:
        return 15.0


def calculate_ibw(height_cm: float, gender: str) -> float:
    """Calculate Ideal Body Weight using Devine formula."""
    height_inches = height_cm / 2.54
    if gender.upper().startswith('M'):
        ibw = 50 + 2.3 * (height_inches - 60)
    else:
        ibw = 45.5 + 2.3 * (height_inches - 60)
    return max(ibw, 0)


def calculate_dosing_weight(actual_weight_kg: float, height_cm: float, gender: str, age_years: float = None) -> dict:
    """Calculate dosing weight. For pediatric patients (age <= 18), use actual BW directly."""
    # Pediatric: use actual body weight directly
    if age_years is not None and age_years <= 18:
        return {
            "ibw_kg": None,
            "actual_weight_kg": actual_weight_kg,
            "dosing_weight_kg": actual_weight_kg,
            "weight_type": f"Actual BW (pediatric, age {age_years} yr)",
            "percent_ibw": None
        }
    # Adult: use IBW-based adjustment
    ibw = calculate_ibw(height_cm, gender)
    if actual_weight_kg >= 1.3 * ibw:
        adj_bw = ibw + 0.4 * (actual_weight_kg - ibw)
        weight_type = "Adjusted BW (obese: actual >= 130% IBW)"
    else:
        adj_bw = actual_weight_kg
        weight_type = "Actual BW (actual < 130% IBW)"
    return {
        "ibw_kg": round(ibw, 1),
        "actual_weight_kg": actual_weight_kg,
        "dosing_weight_kg": round(adj_bw, 1),
        "weight_type": weight_type,
        "percent_ibw": round(actual_weight_kg / ibw * 100, 1) if ibw > 0 else None
    }


def calculate_gir(infusion_rate_ml_hr: float, concentration_g_dl: float, dosing_weight_kg: float) -> float:
    """Calculate GIR: (rate [mL/hr] × conc [g/dL] × 10) / (weight [kg] × 60)"""
    return (infusion_rate_ml_hr * concentration_g_dl * 10) / (dosing_weight_kg * 60)


def assess_safety(total_gir: float, is_hyperglycemic: bool, is_hyperosmolar: bool, is_pediatric: bool = False, weight_kg: float = 0) -> str:
    """Assess safety of total GIR, with pediatric-specific thresholds."""
    if is_pediatric:
        # Pediatric safe GIR range: 4-8 mg/kg/min
        # For sick/stressed children, aim for 4-6 mg/kg/min to avoid hyperglycemia
        if is_hyperosmolar or is_hyperglycemic:
            safe_limit = 4.0
            caution_limit = 6.0
        else:
            safe_limit = 6.0
            caution_limit = 8.0

        if total_gir < 4.0:
            return f"LOW GIR (< 4 mg/kg/min) - may need increased dextrose delivery to prevent hypoglycemia"
        elif total_gir <= safe_limit:
            return f"WITHIN SAFE LIMITS (4 - {safe_limit} mg/kg/min for pediatric patient)"
        elif total_gir <= caution_limit:
            return f"CAUTION - approaching upper limit (> {safe_limit} but <= {caution_limit} mg/kg/min for pediatric)"
        else:
            return f"EXCEEDS SAFE LIMITS (> {caution_limit} mg/kg/min for pediatric) - reduce dextrose/carbohydrate delivery"
    else:
        if is_hyperosmolar or is_hyperglycemic:
            safe_limit = 3.0
            caution_limit = 4.0
        else:
            safe_limit = 4.0
            caution_limit = 5.0

        if total_gir <= safe_limit:
            return f"WITHIN SAFE LIMITS (<= {safe_limit} mg/kg/min for this patient profile)"
        elif total_gir <= caution_limit:
            return f"CAUTION - approaching upper limit (> {safe_limit} but <= {caution_limit} mg/kg/min)"
        else:
            return f"EXCEEDS SAFE LIMITS (> {caution_limit} mg/kg/min) - reduce dextrose/carbohydrate delivery"


async def main():
    parser = argparse.ArgumentParser(description="Glucose Infusion Rate (GIR) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--iv_rates", type=str, default=None,
                        help='JSON dict mapping dextrose order names to infusion rates (mL/hr), e.g. \'{"D20W": 60}\'')
    parser.add_argument("--en_rates", type=str, default=None,
                        help='JSON dict mapping enteral nutrition order names to infusion rates (mL/hr), e.g. \'{"enteral": 50}\'')
    args = parser.parse_args()

    # Parse manual IV rate overrides
    manual_iv_rates = {}
    if args.iv_rates:
        try:
            manual_iv_rates = json.loads(args.iv_rates)
        except json.JSONDecodeError:
            print(f"WARNING: Could not parse iv_rates argument: {args.iv_rates}")
            manual_iv_rates = {}

    # Parse manual EN rate overrides
    manual_en_rates = {}
    if args.en_rates:
        try:
            manual_en_rates = json.loads(args.en_rates)
        except json.JSONDecodeError:
            print(f"WARNING: Could not parse en_rates argument: {args.en_rates}")
            manual_en_rates = {}

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ---- Step 1: Get weight & height ----
        # Try to get weight and height - weight is required, height is optional (especially for pediatrics)
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT height, weight, measure_time
                    FROM vital_signs
                    WHERE patient_id = '{args.patient_id}'
                      AND is_valid = true
                      AND weight IS NOT NULL
                    ORDER BY measure_time DESC LIMIT 1
                """
            }
        )
        vitals_rows = parse_mcp_result(vitals_result)
        if not vitals_rows:
            print("ERROR: No vital signs data found for patient.")
            return
        vitals = vitals_rows[0]
        height_cm = parse_numeric(vitals.get("height"))
        actual_weight_kg = parse_numeric(vitals["weight"])

        # ---- Step 2: Get gender and age ----
        patient_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT gender
                    FROM patient_information
                    WHERE patient_id = '{args.patient_id}'
                    LIMIT 1
                """
            }
        )
        patient_rows = parse_mcp_result(patient_result)
        gender = patient_rows[0]["gender"] if patient_rows else "Male"

        # Get age from visit_inpatient
        age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT patient_age, patient_age_unit
                    FROM visit_inpatient
                    WHERE patient_id = '{args.patient_id}'
                      AND is_valid = true
                    ORDER BY admission_time DESC LIMIT 1
                """
            }
        )
        age_rows = parse_mcp_result(age_result)
        age_years = None
        if age_rows:
            raw_age = age_rows[0].get("patient_age")
            age_unit = (age_rows[0].get("patient_age_unit") or "").lower()
            # Only set age_years if raw_age is not None/empty
            if raw_age is not None and str(raw_age).strip() != "":
                age_val = parse_numeric(raw_age)
                if age_val > 0:  # Guard against zero or invalid ages
                    if "year" in age_unit:
                        age_years = age_val
                    elif "month" in age_unit:
                        age_years = age_val / 12.0
                    elif "day" in age_unit:
                        age_years = age_val / 365.25

        is_pediatric_by_age = age_years is not None and age_years <= 18
        is_pediatric_by_weight = actual_weight_kg <= 20
        is_pediatric = is_pediatric_by_age or is_pediatric_by_weight

        # ---- Step 3: Calculate dosing weight ----
        # For pediatric patients (age <= 18 or weight <= 20 kg) or when height is unavailable, use actual weight directly
        if is_pediatric:
            age_label = f"age {age_years} yr" if age_years is not None else "weight-based (pediatric)"
            weight_info = {
                "ibw_kg": None,
                "actual_weight_kg": actual_weight_kg,
                "dosing_weight_kg": round(actual_weight_kg, 1),
                "weight_type": f"Actual BW (pediatric, {age_label})",
                "percent_ibw": None
            }
        elif height_cm <= 0:
            weight_info = {
                "ibw_kg": None,
                "actual_weight_kg": actual_weight_kg,
                "dosing_weight_kg": round(actual_weight_kg, 1),
                "weight_type": "Actual BW (adult, height unavailable - cannot calculate IBW)",
                "percent_ibw": None
            }
        else:
            weight_info = calculate_dosing_weight(actual_weight_kg, height_cm, gender)

        # ---- Step 4: Get dextrose IV orders ----
        iv_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT order_name, specification, once_dose, dose_unit,
                           quantity, quantity_unit,
                           frequency, usage, order_state_name
                    FROM order_inpatient
                    WHERE patient_id = '{args.patient_id}'
                      AND is_valid = true
                      AND order_state_name = 'Active'
                      AND (
                        order_name ILIKE '%dextrose%'
                        OR order_name ILIKE '%D5%'
                        OR order_name ILIKE '%D10%'
                        OR order_name ILIKE '%D20%'
                        OR order_name ILIKE '%D50%'
                        OR order_name ILIKE '%glucose%'
                        OR order_name ILIKE '%葡萄糖%'
                        OR order_name ILIKE '%糖%'
                        OR order_name ILIKE '%parenteral%'
                        OR order_name ILIKE '%PN%'
                        OR order_name ILIKE '%TPN%'
                      )
                    ORDER BY order_begin_time DESC
                """
            }
        )
        iv_orders = parse_mcp_result(iv_result)

        # ---- Step 5: Get enteral nutrition orders ----
        en_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT order_name, specification, once_dose, dose_unit,
                           quantity, quantity_unit,
                           frequency, usage, order_state_name
                    FROM order_inpatient
                    WHERE patient_id = '{args.patient_id}'
                      AND is_valid = true
                      AND order_state_name = 'Active'
                      AND (
                        order_name ILIKE '%enteral%'
                        OR order_name ILIKE '%feed%'
                        OR order_name ILIKE '%nutrition%'
                        OR order_name ILIKE '%tube%'
                        OR order_name ILIKE '%肠内%'
                        OR order_name ILIKE '%营养%'
                      )
                      AND order_name NOT ILIKE '%water%'
                      AND order_name NOT ILIKE '%flush%'
                      AND specification NOT ILIKE '%water%'
                      AND order_name NOT ILIKE '%parenteral%'
                      AND order_name NOT ILIKE '%PN%'
                      AND order_name NOT ILIKE '%TPN%'
                    ORDER BY order_begin_time DESC
                """
            }
        )
        en_orders = parse_mcp_result(en_result)

        # ---- Step 6: Get glucose and osmolality from labs ----
        labs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT test_item_name, test_result, unit
                    FROM laboratory_result
                    WHERE patient_id = '{args.patient_id}'
                      AND is_valid = true
                      AND (
                        test_item_name ILIKE '%glucose%'
                        OR test_item_name ILIKE '%osmol%'
                      )
                    ORDER BY report_time DESC LIMIT 5
                """
            }
        )
        labs = parse_mcp_result(labs_result)

        is_hyperglycemic = False
        is_hyperosmolar = False
        glucose_value = None
        osmolality_value = None

        for lab in labs:
            name = lab.get("test_item_name", "").lower()
            try:
                val = float(lab.get("test_result", 0))
            except (ValueError, TypeError):
                continue
            if "glucose" in name:
                glucose_value = val
                if val > 180:
                    is_hyperglycemic = True
            if "osmol" in name:
                osmolality_value = val
                if val > 295:
                    is_hyperosmolar = True

        # ---- Step 7: Calculate GIR from each source ----
        dosing_weight = weight_info["dosing_weight_kg"]
        total_gir = 0.0
        source_details = []

        # IV dextrose sources
        for order in iv_orders:
            order_name = order.get("order_name", "")
            specification = order.get("specification", "")
            once_dose = order.get("once_dose")
            dose_unit = order.get("dose_unit", "")
            quantity = order.get("quantity")
            quantity_unit = order.get("quantity_unit", "")

            # Determine infusion rate: manual overrides take precedence, then EHR data
            infusion_rate = None

            # First: try manual IV rate overrides (clinician-specified takes precedence)
            if manual_iv_rates:
                order_upper = order_name.upper()
                for key, rate in manual_iv_rates.items():
                    key_upper = key.upper()
                    if key_upper in order_upper or order_upper in key_upper:
                        try:
                            infusion_rate = float(rate)
                        except (ValueError, TypeError):
                            pass
                        break

            # Then: try EHR once_dose
            if infusion_rate is None and once_dose is not None:
                try:
                    infusion_rate = float(once_dose)
                except (ValueError, TypeError):
                    pass
            # Then: try quantity if it's a rate
            if infusion_rate is None and quantity is not None:
                qty_unit_lower = (quantity_unit or "").lower()
                if 'ml/hr' in qty_unit_lower or 'ml/h' in qty_unit_lower or 'rate' in qty_unit_lower:
                    try:
                        infusion_rate = float(quantity)
                    except (ValueError, TypeError):
                        pass

            # Skip if no valid infusion rate found
            if infusion_rate is None or infusion_rate <= 0:
                continue

            conc_g_dl = parse_dextrose_concentration(order_name, specification)
            if conc_g_dl <= 0:
                continue

            gir = calculate_gir(infusion_rate, conc_g_dl, dosing_weight)
            total_gir += gir

            daily_dextrose_g = (infusion_rate * 24 * conc_g_dl) / 100

            source_details.append({
                "source_type": "IV dextrose",
                "source_name": order_name,
                "concentration_g_dl": conc_g_dl,
                "infusion_rate_ml_hr": infusion_rate,
                "daily_delivery_g": round(daily_dextrose_g, 1),
                "gir_mg_kg_min": round(gir, 4)
            })

        # Enteral nutrition sources
        for order in en_orders:
            order_name = order.get("order_name", "")
            once_dose = order.get("once_dose")
            quantity = order.get("quantity")
            quantity_unit = order.get("quantity_unit", "")

            # Determine infusion rate: try once_dose first, then quantity if it's a rate
            infusion_rate = None
            if once_dose is not None:
                try:
                    infusion_rate = float(once_dose)
                except (ValueError, TypeError):
                    pass
            if infusion_rate is None and quantity is not None:
                qty_unit_lower = (quantity_unit or "").lower()
                if 'ml/hr' in qty_unit_lower or 'ml/h' in qty_unit_lower or 'rate' in qty_unit_lower:
                    try:
                        infusion_rate = float(quantity)
                    except (ValueError, TypeError):
                        pass

            # Fallback: try manual EN rate overrides
            if infusion_rate is None or infusion_rate <= 0:
                order_lower = order_name.lower()
                for key, rate in manual_en_rates.items():
                    key_lower = key.lower()
                    if key_lower in order_lower or order_lower in key_lower:
                        try:
                            infusion_rate = float(rate)
                        except (ValueError, TypeError):
                            pass
                        break

            # Skip if no valid infusion rate found
            if infusion_rate is None or infusion_rate <= 0:
                continue

            carb_conc_g_dl = parse_enteral_carb_concentration(order_name)
            if infusion_rate <= 0:
                continue

            gir = calculate_gir(infusion_rate, carb_conc_g_dl, dosing_weight)
            total_gir += gir

            daily_carb_g = (infusion_rate * 24 * carb_conc_g_dl) / 100

            source_details.append({
                "source_type": "Enteral nutrition",
                "source_name": order_name,
                "carb_concentration_g_dl": carb_conc_g_dl,
                "infusion_rate_ml_hr": infusion_rate,
                "daily_delivery_g": round(daily_carb_g, 1),
                "gir_mg_kg_min": round(gir, 4)
            })

        safety = assess_safety(total_gir, is_hyperglycemic, is_hyperosmolar, is_pediatric, actual_weight_kg)

        # ---- Output ----
        result = {
            "patient_id": args.patient_id,
            "gender": gender,
            "age_years": age_years,
            "is_pediatric": is_pediatric,
            "height_cm": height_cm if height_cm > 0 else None,
            "actual_weight_kg": actual_weight_kg,
            "ibw_kg": weight_info.get("ibw_kg"),
            "percent_ibw": weight_info.get("percent_ibw"),
            "dosing_weight_kg": dosing_weight,
            "weight_type": weight_info["weight_type"],
            "glucose_mg_dl": glucose_value,
            "is_hyperglycemic": is_hyperglycemic,
            "osmolality_mOsm_kg": osmolality_value,
            "is_hyperosmolar": is_hyperosmolar,
            "glucose_sources": source_details,
            "total_gir_mg_kg_min": round(total_gir, 4),
            "safety_assessment": safety
        }

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
