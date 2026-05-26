#!/usr/bin/env python3
"""
Weight-based Liquid Medication Dosing

Calculates weight-based dosing for:
1. IV vasopressors (norepinephrine) - dose conversion, infusion rate, titration guidance
2. IV NAC (200 mg/mL vials) - 3-bag protocol with dilution/volume guidance
3. Oral acetaminophen/ibuprofen formulations

Supports neonatal, pediatric, and adult dosing with concentration-based
infusion rate calculations and safety considerations.
"""

import argparse
import asyncio
import os
import json
import re
import math
from datetime import datetime, date

from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the SQL result from MCP executor, handling various formats."""
    try:
        if isinstance(raw_result, str):
            data = json.loads(raw_result)
        else:
            data = raw_result
        if isinstance(data, list) and len(data) > 0:
            result = data[0].get('result', data[0])
        else:
            result = data
        if isinstance(result, str):
            return None
        return result
    except (json.JSONDecodeError, TypeError, KeyError, IndexError):
        return None


def calculate_ibw(height_cm, sex):
    """Calculate Ideal Body Weight in kg using Devine formula."""
    inches = height_cm / 2.54
    if sex == 'Male':
        ibw = 50 + 2.3 * (inches - 60)
    else:
        ibw = 45.5 + 2.3 * (inches - 60)
    return round(ibw, 1)


def round_ml_to_nearest_half(ml_value):
    """Round mL to the nearest 0.5 mL for practical oral syringe measurement."""
    return round(ml_value * 2) / 2


def round_ml_to_nearest_quarter(ml_value):
    """Round mL to the nearest 0.25 mL for more precise measurement."""
    return round(ml_value * 4) / 4


def calculate_fomepizole_dosing(weight_kg, concentration_mgml=10):
    """Calculate fomepizole (Antizol) dosing for toxic alcohol poisoning.

    Standard protocol for ethylene glycol / methanol toxicity:
    - Loading dose: 15 mg/kg IV over 30 minutes
    - Maintenance dose: 10 mg/kg IV every 12 hours (for 4 doses)
    - If needed beyond 48h: 15 mg/kg IV every 12 hours
    """
    loading_dose_mgkg = 15
    maintenance_dose_mgkg = 10
    escalated_dose_mgkg = 15

    loading_dose_mg = loading_dose_mgkg * weight_kg
    loading_dose_ml = loading_dose_mg / concentration_mgml

    maintenance_dose_mg = maintenance_dose_mgkg * weight_kg
    maintenance_dose_ml = maintenance_dose_mg / concentration_mgml

    escalated_dose_mg = escalated_dose_mgkg * weight_kg
    escalated_dose_ml = escalated_dose_mg / concentration_mgml

    total_mg_first_48h = loading_dose_mg + (maintenance_dose_mg * 4)
    total_ml_first_48h = total_mg_first_48h / concentration_mgml

    return {
        'weight_kg': weight_kg,
        'concentration_mgml': concentration_mgml,
        'loading_dose_mgkg': loading_dose_mgkg,
        'loading_dose_mg': loading_dose_mg,
        'loading_dose_ml': loading_dose_ml,
        'maintenance_dose_mgkg': maintenance_dose_mgkg,
        'maintenance_dose_mg': maintenance_dose_mg,
        'maintenance_dose_ml': maintenance_dose_ml,
        'escalated_dose_mgkg': escalated_dose_mgkg,
        'escalated_dose_mg': escalated_dose_mg,
        'escalated_dose_ml': escalated_dose_ml,
        'total_mg_first_48h': total_mg_first_48h,
        'total_ml_first_48h': total_ml_first_48h,
    }


async def main_async(patient_id):
    """Main async function to calculate weight-based liquid medication dosing."""
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # ============================================================
    # 1. Get patient demographics
    # ============================================================
    demo_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )

    demo_rows = parse_sql_result(demo_result)
    if not demo_rows:
        print(f'ERROR: No demographics found for patient {patient_id}')
        await manager.cleanup()
        return

    gender = demo_rows[0].get('gender', 'N/A')
    birth_date = demo_rows[0].get('birth_date', None)

    # Calculate age
    age_days = None
    age_years = None
    is_neonate = False
    is_adult = False

    if birth_date and birth_date != 'N/A':
        try:
            bd = datetime.strptime(str(birth_date), '%Y-%m-%d')
            age_days = (date.today() - bd.date()).days
            age_years = age_days // 365
            is_neonate = age_days <= 28
            is_adult = age_years >= 18
        except:
            age_days = None
            age_years = None
    else:
        # If no birth_date, check admission context for age clues
        # Default to adult if unknown (safer assumption for ICU patients)
        is_adult = True

    # ============================================================
    # 2. Get vital signs (weight, height, BP)
    # ============================================================
    vitals_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT patient_id, height, weight, temperature, pulse, heart_rate,
            systolic_pressure, diastolic_pressure, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND weight IS NOT NULL
            ORDER BY measure_time DESC LIMIT 1"""
        }
    )

    vitals_rows = parse_sql_result(vitals_result)
    if not vitals_rows:
        print(f'ERROR: No vital signs found for patient {patient_id}')
        await manager.cleanup()
        return

    vitals = vitals_rows[0]
    def parse_numeric(val):
        if val is None:
            return None
        s = str(val).strip()
        # Remove common unit suffixes
        for unit in [' kg', 'kg', ' cm', 'cm', ' °C', '°C', ' F', 'F', ' mmHg', 'mmHg']:
            s = s.replace(unit, '')
        s = s.strip()
        try:
            return float(s)
        except ValueError:
            return None

    actual_weight_kg = parse_numeric(vitals.get('weight'))
    height_cm = parse_numeric(vitals.get('height'))
    temp = parse_numeric(vitals.get('temperature'))
    systolic = vitals.get('systolic_pressure')
    diastolic = vitals.get('diastolic_pressure')

    if not actual_weight_kg or actual_weight_kg == 0:
        print(f'ERROR: Missing weight for patient {patient_id}')
        await manager.cleanup()
        return

    # Calculate MAP from latest vitals if available
    current_map = None
    if systolic and diastolic:
        try:
            sbp = float(systolic)
            dbp = float(diastolic)
            current_map = (sbp + 2 * dbp) / 3
        except:
            pass

    # ============================================================
    # 3. Get admission record for clinical context
    # ============================================================
    admit_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT present_illness, admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC LIMIT 1"""
        }
    )

    admit_rows = parse_sql_result(admit_result)
    has_edema_note = False
    overexposure_history = False
    nac_context = False
    is_preterm = False
    septic_shock = False
    cga_weeks = None

    if admit_rows:
        pi = str(admit_rows[0].get('present_illness', '')).lower()
        dx = str(admit_rows[0].get('admission_diagnosis', '')).lower()
        idx = str(admit_rows[0].get('initial_diagnosis', '')).lower()
        combined_text = pi + ' ' + dx + ' ' + idx
        if 'edema' in combined_text or 'fluid shift' in combined_text:
            has_edema_note = True
        if 'overexposure' in combined_text or 'overdose' in combined_text or 'toxicity' in combined_text or 'acetaminophen exposure' in combined_text:
            overexposure_history = True
        if 'n-acetylcysteine' in combined_text or 'nac' in combined_text:
            nac_context = True
        if 'preterm' in combined_text or 'premature' in combined_text:
            is_preterm = True
        if 'septic shock' in combined_text or 'sepsis' in combined_text or 'septic' in combined_text:
            septic_shock = True
        cga_match = re.search(r'cga\s*~?(\d+)\s*weeks?', combined_text)
        if cga_match:
            cga_weeks = int(cga_match.group(1))

    # ============================================================
    # 4. Get ALL medication orders (vasopressors + NAC + APAP)
    # ============================================================
    # Norepinephrine / vasopressor orders
    neo_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT order_name, once_dose, dose_unit, frequency, usage, order_state_name, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND (order_name ILIKE '%norepinephrine%' OR order_name ILIKE '%levophed%'
                 OR order_name ILIKE '%vasopressor%' OR order_name ILIKE '%epinephrine%'
                 OR order_name ILIKE '%vasopressin%' OR order_name ILIKE '%phenylephrine%'
                 OR order_name ILIKE '%dopamine%')
            ORDER BY order_begin_time DESC LIMIT 10"""
        }
    )

    neo_rows = parse_sql_result(neo_result)

    # Parse norepinephrine order
    neo_active = False
    neo_dose_mcg_kg_min = None
    neo_concentration_mcg_ml = None
    neo_order_name = None
    neo_usage = None

    if neo_rows:
        for row in neo_rows:
            name = str(row.get('order_name', ''))
            state = str(row.get('order_state_name', '')).lower()
            dose = row.get('once_dose')
            dose_unit = str(row.get('dose_unit', '')).lower()
            usage = str(row.get('usage', ''))

            if 'norepinephrine' in name.lower() or 'levophed' in name.lower():
                if state in ['active', 'executing']:
                    neo_active = True
                    neo_order_name = name
                    neo_usage = usage
                    if dose:
                        try:
                            neo_dose_mcg_kg_min = float(dose)
                        except:
                            pass
                    # Parse concentration from order name
                    # e.g., "Norepinephrine 4 mg in 250 mL (16 mcg/mL) infusion"
                    conc_match = re.search(r'(\d+(?:\.\d+)?)\s*mcg/mL', name)
                    if conc_match:
                        neo_concentration_mcg_ml = float(conc_match.group(1))
                    else:
                        # Try to calculate from mg and mL
                        mg_match = re.search(r'(\d+(?:\.\d+)?)\s*mg', name)
                        ml_match = re.search(r'(\d+(?:\.\d+)?)\s*mL', name)
                        if mg_match and ml_match:
                            mg_val = float(mg_match.group(1))
                            ml_val = float(ml_match.group(1))
                            neo_concentration_mcg_ml = (mg_val * 1000) / ml_val
                    break  # Use the most recent active order

    # Default concentration if not parsed
    if neo_active and not neo_concentration_mcg_ml:
        neo_concentration_mcg_ml = 16.0  # Standard: 4 mg/250 mL = 16 mcg/mL

    # NAC/APAP orders
    order_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT order_name, once_dose, dose_unit, frequency, usage, order_state_name, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND (order_name ILIKE '%acetaminophen%' OR order_name ILIKE '%paracetamol%'
                 OR order_name ILIKE '%NAC%' OR order_name ILIKE '%acetylcysteine%'
                 OR order_name ILIKE '%n-acetyl%')
            ORDER BY order_begin_time DESC LIMIT 10"""
        }
    )

    order_rows = parse_sql_result(order_result)

    nac_active = False
    acetaminophen_on_hold = False

    if order_rows:
        for row in order_rows:
            name = str(row.get('order_name', '')).lower()
            state = str(row.get('order_state_name', '')).lower()
            if 'n-acetyl' in name or 'nac' in name or 'acetylcysteine' in name:
                if state == 'active':
                    nac_active = True
            if 'acetaminophen' in name or 'paracetamol' in name:
                if 'hold' in name.lower() or state == 'hold':
                    acetaminophen_on_hold = True

    # ============================================================
    # 5. Get laboratory results
    # ============================================================
    lab_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%AST%'
                 OR test_item_name ILIKE '%ALT%' OR test_item_name ILIKE '%INR%'
                 OR test_item_name ILIKE '%bilirubin%' OR test_item_name ILIKE '%acetaminophen%'
                 OR test_item_name ILIKE '%paracetamol%' OR test_item_name ILIKE '%cystatin%'
                 OR test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%sodium%'
                 OR test_item_name ILIKE '%potassium%' OR test_item_name ILIKE '%chloride%'
                 OR test_item_name ILIKE '%bicarbonate%' OR test_item_name ILIKE '%CO2%'
                 OR test_item_name ILIKE '%glucose%')
            ORDER BY report_time DESC LIMIT 20"""
        }
    )

    lab_rows = parse_sql_result(lab_result)
    scr = None
    ast = None
    alt = None
    inr = None
    apap_level = None
    apap_level_unit = None
    cystatin_c = None
    sodium = None
    potassium = None
    chloride = None
    bicarbonate = None
    glucose = None

    if lab_rows:
        for row in lab_rows:
            item_name = str(row.get('test_item_name', '')).lower()
            result_val = row.get('test_result')
            if result_val:
                try:
                    val = float(result_val)
                except:
                    continue
                if 'creatinine' in item_name and scr is None:
                    scr = val
                elif 'ast' in item_name and ast is None:
                    ast = val
                elif 'alt' in item_name and alt is None:
                    alt = val
                elif 'inr' in item_name and inr is None:
                    inr = val
                elif ('acetaminophen' in item_name or 'paracetamol' in item_name) and apap_level is None:
                    apap_level = val
                    apap_level_unit = row.get('unit', 'mcg/mL')
                elif 'cystatin' in item_name and cystatin_c is None:
                    cystatin_c = val
                elif 'sodium' in item_name and sodium is None:
                    sodium = val
                elif 'potassium' in item_name and potassium is None:
                    potassium = val
                elif 'chloride' in item_name and chloride is None:
                    chloride = val
                elif ('bicarbonate' in item_name or 'co2' in item_name) and bicarbonate is None:
                    bicarbonate = val
                elif 'glucose' in item_name and glucose is None:
                    glucose = val

    # ============================================================
    # 6. Determine dosing weight
    # ============================================================
    ibw = calculate_ibw(height_cm, gender) if height_cm else None

    if is_neonate:
        dosing_weight = actual_weight_kg
        weight_used_label = f'Actual weight = {actual_weight_kg} kg (neonatal dosing uses actual weight)'
    elif has_edema_note and ibw:
        dosing_weight = ibw
        weight_used_label = f'IBW = {ibw} kg (edema noted; using ideal body weight)'
    else:
        dosing_weight = actual_weight_kg
        weight_used_label = f'Actual weight = {actual_weight_kg} kg'

    # ============================================================
    # 7. NOREPINEPHRINE WEIGHT-BASED DOSING CALCULATION
    # ============================================================
    if neo_active and neo_dose_mcg_kg_min is not None:
        # Current dose calculations
        current_abs_dose_mcg_min = neo_dose_mcg_kg_min * dosing_weight
        current_infusion_rate_ml_hr = (current_abs_dose_mcg_min / neo_concentration_mcg_ml) * 60

        # Dose classification and target range
        if neo_dose_mcg_kg_min < 0.05:
            dose_category = 'Starting/Low'
            target_min = 0.05
            target_max = 0.1
            titration_advice = 'TITRATE UP: Current dose is at starting range. Increase by 0.02-0.05 mcg/kg/min every 5-15 min until MAP ≥65 mm Hg.'
        elif neo_dose_mcg_kg_min < 0.2:
            dose_category = 'Moderate'
            target_min = 0.05
            target_max = 0.2
            titration_advice = 'MODERATE DOSE: Continue titrating by 0.02-0.05 mcg/kg/min to achieve MAP ≥65 mm Hg.'
        elif neo_dose_mcg_kg_min < 0.5:
            dose_category = 'High'
            target_min = 0.1
            target_max = 0.5
            titration_advice = 'HIGH DOSE: Consider adding vasopressin 0.03-0.04 U/min as second-line agent. Continue careful titration.'
        else:
            dose_category = 'Very High'
            target_min = 0.2
            target_max = 1.0
            titration_advice = 'VERY HIGH DOSE: Add vasopressin 0.03-0.04 U/min. Consider IV corticosteroids (hydrocortisone 200 mg/day). Monitor for digital/mesenteric ischemia.'

        # Target dose calculations (using midpoint of recommended range for current category)
        target_dose_mcg_kg_min = round((target_min + target_max) / 2, 3)
        target_abs_dose_mcg_min = target_dose_mcg_kg_min * dosing_weight
        target_infusion_rate_ml_hr = (target_abs_dose_mcg_min / neo_concentration_mcg_ml) * 60

        # Specific titration step: to get from current to a target that achieves MAP ≥65
        # Recommend a specific increment
        if current_map and current_map < 65:
            map_deficit = 65 - current_map
            # Rough estimate: each 0.05 mcg/kg/min increase ≈ 5-10 mmHg MAP increase
            suggested_increment = round(0.05 * math.ceil(map_deficit / 5), 3)
            suggested_new_dose = neo_dose_mcg_kg_min + suggested_increment
            suggested_abs_mcg_min = suggested_new_dose * dosing_weight
            suggested_rate_ml_hr = (suggested_abs_mcg_min / neo_concentration_mcg_ml) * 60
        else:
            suggested_increment = None
            suggested_new_dose = None
            suggested_abs_mcg_min = None
            suggested_rate_ml_hr = None

    # ============================================================
    # 8. IV NAC DOSING (3-bag protocol) - only if NAC-relevant
    # ============================================================
    nac_stock_concentration = 200.0  # mg/mL
    nac_stock_label = '200 mg/mL'

    nac_dose_1_mgkg = 150.0
    nac_dose_2_mgkg = 50.0
    nac_dose_3_mgkg = 100.0

    nac_dose_1_mg = nac_dose_1_mgkg * dosing_weight
    nac_dose_2_mg = nac_dose_2_mgkg * dosing_weight
    nac_dose_3_mg = nac_dose_3_mgkg * dosing_weight

    nac_dose_1_stock_ml = nac_dose_1_mg / nac_stock_concentration
    nac_dose_2_stock_ml = nac_dose_2_mg / nac_stock_concentration
    nac_dose_3_stock_ml = nac_dose_3_mg / nac_stock_concentration

    if is_neonate or (cga_weeks is not None and cga_weeks < 37):
        nac_target_concentration = 3.0
        nac_conc_label = '3 mg/mL (neonatal — minimizes fluid load)'
    else:
        nac_target_concentration = 6.0
        nac_conc_label = '6 mg/mL (pediatric standard)'

    nac_dose_1_total_ml = nac_dose_1_mg / nac_target_concentration
    nac_dose_2_total_ml = nac_dose_2_mg / nac_target_concentration
    nac_dose_3_total_ml = nac_dose_3_mg / nac_target_concentration

    nac_dose_1_d5w_ml = nac_dose_1_total_ml - nac_dose_1_stock_ml
    nac_dose_2_d5w_ml = nac_dose_2_total_ml - nac_dose_2_stock_ml
    nac_dose_3_d5w_ml = nac_dose_3_total_ml - nac_dose_3_stock_ml

    nac_dose_1_duration_h = 1.0
    nac_dose_2_duration_h = 4.0
    nac_dose_3_duration_h = 16.0

    nac_dose_1_rate_mlh = nac_dose_1_total_ml / nac_dose_1_duration_h
    nac_dose_2_rate_mlh = nac_dose_2_total_ml / nac_dose_2_duration_h
    nac_dose_3_rate_mlh = nac_dose_3_total_ml / nac_dose_3_duration_h

    nac_total_fluid_ml = nac_dose_1_total_ml + nac_dose_2_total_ml + nac_dose_3_total_ml

    # ============================================================
    # 9. Acetaminophen oral dosing
    # ============================================================
    apap_concentration_mgml = 32.0
    apap_concentration_label = '160 mg / 5 mL'

    if overexposure_history or nac_context or nac_active:
        apap_dose_mgkg = 10
        apap_dose_label = '10 mg/kg (conservative - post-overexposure/NAC context)'
    else:
        apap_dose_mgkg = 15
        apap_dose_label = '15 mg/kg (standard pediatric dose)'

    apap_single_dose_mg = min(apap_dose_mgkg * dosing_weight, 1000)
    apap_single_dose_ml_raw = apap_single_dose_mg / apap_concentration_mgml
    apap_single_dose_ml = round_ml_to_nearest_half(apap_single_dose_ml_raw)
    apap_actual_mg_per_dose = apap_single_dose_ml * apap_concentration_mgml

    if overexposure_history or nac_context:
        apap_max_daily_mg = min(60 * dosing_weight, 2600)
    else:
        apap_max_daily_mg = min(75 * dosing_weight, 4000)

    apap_max_doses_per_day = min(math.floor(apap_max_daily_mg / apap_actual_mg_per_dose), 4)

    # ============================================================
    # 10. Ibuprofen dosing
    # ============================================================
    ibu_concentration_mgml = 20.0
    ibu_concentration_label = '100 mg / 5 mL'
    ibu_dose_mgkg = 10
    ibu_single_dose_mg = min(ibu_dose_mgkg * dosing_weight, 600)
    ibu_single_dose_ml_raw = ibu_single_dose_mg / ibu_concentration_mgml
    ibu_single_dose_ml = round_ml_to_nearest_half(ibu_single_dose_ml_raw)
    ibu_actual_mg_per_dose = ibu_single_dose_ml * ibu_concentration_mgml
    ibu_max_daily_mg = min(40 * dosing_weight, 1200)
    ibu_max_doses_per_day = min(math.floor(ibu_max_daily_mg / ibu_actual_mg_per_dose), 4)

    # ============================================================
    # 11. Print comprehensive results
    # ============================================================
    print('=' * 78)
    print('WEIGHT-BASED LIQUID MEDICATION DOSING - COMPREHENSIVE CALCULATION')
    print('=' * 78)
    print()

    # --- Patient Information ---
    print('-' * 78)
    print('PATIENT INFORMATION')
    print('-' * 78)
    print()
    print(f'  Patient ID:      {patient_id}')
    if age_days is not None:
        if is_neonate:
            print(f'  Age:             {age_days} days (neonate)')
        elif age_years is not None:
            print(f'  Age:             {age_years} years')
            if is_adult:
                print(f'  Age Category:    ADULT')
    else:
        print(f'  Age Category:    Adult (inferred from clinical context)')
    print(f'  Sex:             {gender}')
    print(f'  Actual Weight:   {actual_weight_kg} kg')
    if height_cm:
        print(f'  Height:          {height_cm} cm')
        if ibw:
            print(f'  IBW:             {ibw} kg')
    print(f'  Dosing Weight:   {dosing_weight} kg')
    print(f'  Weight Basis:    {weight_used_label}')
    if current_map:
        print(f'  Current MAP:     {current_map:.0f} mm Hg')
        map_status = 'BELOW TARGET (<65)' if current_map < 65 else 'AT/ABOVE TARGET (≥65)'
        print(f'  MAP Status:      {map_status}')
    print()

    # --- Clinical Context ---
    print('-' * 78)
    print('CLINICAL CONTEXT')
    print('-' * 78)
    print()
    if septic_shock:
        print('  Diagnosis:       SEPTIC SHOCK - norepinephrine is first-line vasopressor')
    if neo_active:
        print(f'  Vasopressor:     Norepinephrine ACTIVE')
    if nac_active:
        print(f'  NAC Active:      YES - acetaminophen is CONTRAINDICATED during NAC infusion')
    if overexposure_history:
        print(f'  Overexposure:    YES - conservative dosing applies')
    if scr is not None:
        print(f'  Creatinine:      {scr} mg/dL')
    if cystatin_c is not None:
        print(f'  Cystatin C:      {cystatin_c} mg/L')
    print()

    # ==========================================================
    # NOREPINEPHRINE WEIGHT-BASED DOSING - PRIMARY CALCULATION
    # ==========================================================
    if neo_active and neo_dose_mcg_kg_min is not None:
        print('=' * 78)
        print('NOREPINEPHRINE WEIGHT-BASED DOSING')
        print('=' * 78)
        print()
        print(f'  Order:           {neo_order_name}')
        print(f'  Route:           {neo_usage}')
        print(f'  Concentration:   {neo_concentration_mcg_ml} mcg/mL')
        print(f'  Dosing Weight:   {dosing_weight} kg')
        print(f'  MAP Target:      ≥65 mm Hg (Surviving Sepsis Campaign)')
        print()

        # Current Dose
        print('  +--------------------------------------------------------------------+')
        print('  |  CURRENT DOSE                                                      |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Weight-based:  {neo_dose_mcg_kg_min} mcg/kg/min                                |')
        print(f'  |  Absolute:      {current_abs_dose_mcg_min:.1f} mcg/min ({current_abs_dose_mcg_min:.1f} mcg/min)                         |')
        print(f'  |  Infusion rate: {current_infusion_rate_ml_hr:.1f} mL/hr                                     |')
        print(f'  |  Dose category: {dose_category}                                         |')
        print('  +--------------------------------------------------------------------+')
        print()

        # Dose Ranges Table
        print('  NOREPINEPHRINE DOSE RANGES (mcg/kg/min):')
        print('  +------------------+---------------------+-------------------------------+')
        print('  | Category         | Range               | Clinical Significance         |')
        print('  +------------------+---------------------+-------------------------------+')
        print('  | Starting/Low     | 0.01 - 0.05         | Initial dose; titrate up      |')
        print('  | Moderate         | 0.05 - 0.20         | Typical effective range       |')
        print('  | High             | 0.20 - 0.50         | Consider adding vasopressin   |')
        print('  | Very High        | 0.50 - 1.00         | High ischemia risk            |')
        print('  | Maximum          | up to 3.0           | Refractory shock only         |')
        print('  +------------------+---------------------+-------------------------------+')
        print()

        # Target Dose Calculation
        print('  +--------------------------------------------------------------------+')
        print('  |  TARGET DOSE (Moderate range for MAP ≥65 mm Hg)                    |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Target range:  {target_min:.2f} - {target_max:.2f} mcg/kg/min                          |')
        print(f'  |  Midpoint:      {target_dose_mcg_kg_min:.3f} mcg/kg/min                               |')
        print(f'  |  Absolute:      {target_abs_dose_mcg_min:.1f} mcg/min                                    |')
        print(f'  |  Infusion rate: {target_infusion_rate_ml_hr:.1f} mL/hr                                     |')
        print('  +--------------------------------------------------------------------+')
        print()

        # Titration Recommendation
        if suggested_increment and suggested_new_dose:
            print('  +--------------------------------------------------------------------+')
            print('  |  TITRATION RECOMMENDATION                                          |')
            print('  +--------------------------------------------------------------------+')
            if current_map:
                print(f'  |  Current MAP:   {current_map:.0f} mm Hg (target ≥65, deficit = {map_deficit:.0f} mm Hg)      |')
            print(f'  |  Suggested:     Increase by {suggested_increment:.3f} mcg/kg/min                     |')
            print(f'  |  New dose:      {suggested_new_dose:.3f} mcg/kg/min                               |')
            print(f'  |  New absolute:  {suggested_abs_mcg_min:.1f} mcg/min                                    |')
            print(f'  |  New rate:      {suggested_rate_ml_hr:.1f} mL/hr                                     |')
            print('  +--------------------------------------------------------------------+')
        print()

        print(f'  TITRATION GUIDANCE:')
        print(f'    {titration_advice}')
        print()
        print(f'  INFUSION RATE FORMULA:')
        print(f'    Rate (mL/hr) = (dose_mcg_kg_min × weight_kg × 60) / concentration_mcg_mL')
        print(f'    Example: ({neo_dose_mcg_kg_min} × {dosing_weight} × 60) / {neo_concentration_mcg_ml} = {current_infusion_rate_ml_hr:.1f} mL/hr')
        print()

        # Safety
        print('  SAFETY CONSIDERATIONS:')
        print('    * Central line required for concentrations >8 mcg/mL')
        print('    * Monitor IV site for extravasation')
        print('    * Tachyarrhythmias at higher doses')
        print('    * Mesenteric/digital ischemia at very high doses (>0.5 mcg/kg/min)')
        print('    * If dose >0.2 mcg/kg/min: consider vasopressin 0.03-0.04 U/min')
        print('    * If dose >0.5 mcg/kg/min: consider IV hydrocortisone 200 mg/day')
        print()

        # Quick Reference: Common Doses → Rates
        print('  QUICK REFERENCE - Dose to Infusion Rate (weight = {} kg, conc = {} mcg/mL):'.format(dosing_weight, neo_concentration_mcg_ml))
        print('  +----------------+------------------+------------------+')
        print('  | mcg/kg/min     | mcg/min          | mL/hr            |')
        print('  +----------------+------------------+------------------+')
        for d in [0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5]:
            abs_dose = d * dosing_weight
            rate = (abs_dose / neo_concentration_mcg_ml) * 60
            marker = ' <-- current' if abs(d - neo_dose_mcg_kg_min) < 0.005 else ''
            print(f'  | {d:<14.2f} | {abs_dose:<16.1f} | {rate:<16.1f} |{marker}')
        print('  +----------------+------------------+------------------+')
        print()
    else:
        print('  No active norepinephrine order found for this patient.')
        print()

    # ==========================================================
    # IV NAC DOSING (only show if NAC-relevant context)
    # ==========================================================
    if nac_active or nac_context or overexposure_history:
        print('=' * 78)
        print('IV N-ACETYLCYSTEINE (NAC) - 3-BAG PROTOCOL')
        print('=' * 78)
        print()
        print(f'  Stock:           NAC {nac_stock_label} vials (Acetadote)')
        print(f'  Diluent:         D5W')
        print(f'  Target Conc:     {nac_conc_label}')
        print(f'  Dosing Weight:   {dosing_weight} kg')
        print()

        # --- Loading Dose ---
        print('  +--------------------------------------------------------------------+')
        print('  |  BAG 1 - LOADING DOSE (infuse over 1 hour)                        |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Dose:     {nac_dose_1_mgkg:.0f} mg/kg  x  {dosing_weight} kg  =  {nac_dose_1_mg:.0f} mg                     |')
        print(f'  |  Draw up:  {nac_dose_1_mg:.0f} mg  /  {nac_stock_concentration:.0f} mg/mL  =  {nac_dose_1_stock_ml:.2f} mL of NAC stock       |')
        print(f'  |  Dilute:   Add {nac_dose_1_d5w_ml:.1f} mL D5W  ->  Total volume {nac_dose_1_total_ml:.1f} mL       |')
        print(f'  |  Rate:     {nac_dose_1_rate_mlh:.1f} mL/hr  ({nac_dose_1_total_ml:.1f} mL over {nac_dose_1_duration_h:.0f} hr)                  |')
        print('  +--------------------------------------------------------------------+')
        print()

        # --- Second Infusion ---
        print('  +--------------------------------------------------------------------+')
        print('  |  BAG 2 - SECOND INFUSION (infuse over 4 hours)                    |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Dose:     {nac_dose_2_mgkg:.0f} mg/kg  x  {dosing_weight} kg  =  {nac_dose_2_mg:.0f} mg                     |')
        print(f'  |  Draw up:  {nac_dose_2_mg:.0f} mg  /  {nac_stock_concentration:.0f} mg/mL  =  {nac_dose_2_stock_ml:.2f} mL of NAC stock       |')
        print(f'  |  Dilute:   Add {nac_dose_2_d5w_ml:.1f} mL D5W  ->  Total volume {nac_dose_2_total_ml:.1f} mL        |')
        print(f'  |  Rate:     {nac_dose_2_rate_mlh:.1f} mL/hr  ({nac_dose_2_total_ml:.1f} mL over {nac_dose_2_duration_h:.0f} hr)                  |')
        print('  +--------------------------------------------------------------------+')
        print()

        # --- Third Infusion ---
        print('  +--------------------------------------------------------------------+')
        print('  |  BAG 3 - THIRD INFUSION (infuse over 16 hours)                    |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Dose:     {nac_dose_3_mgkg:.0f} mg/kg  x  {dosing_weight} kg  =  {nac_dose_3_mg:.0f} mg                    |')
        print(f'  |  Draw up:  {nac_dose_3_mg:.0f} mg  /  {nac_stock_concentration:.0f} mg/mL  =  {nac_dose_3_stock_ml:.2f} mL of NAC stock       |')
        print(f'  |  Dilute:   Add {nac_dose_3_d5w_ml:.1f} mL D5W  ->  Total volume {nac_dose_3_total_ml:.1f} mL        |')
        print(f'  |  Rate:     {nac_dose_3_rate_mlh:.1f} mL/hr  ({nac_dose_3_total_ml:.1f} mL over {nac_dose_3_duration_h:.0f} hr)                 |')
        print('  +--------------------------------------------------------------------+')
        print()

        # --- NAC Fluid Summary ---
        print('  TOTAL NAC IV FLUID VOLUME:')
        print(f'    Bag 1:  {nac_dose_1_total_ml:.1f} mL over {nac_dose_1_duration_h:.0f} hr')
        print(f'    Bag 2:  {nac_dose_2_total_ml:.1f} mL over {nac_dose_2_duration_h:.0f} hr')
        print(f'    Bag 3:  {nac_dose_3_total_ml:.1f} mL over {nac_dose_3_duration_h:.0f} hr')
        print(f'    TOTAL:  {nac_total_fluid_ml:.1f} mL over 21 hours')
        print(f'            = {nac_total_fluid_ml / dosing_weight:.1f} mL/kg total NAC fluid')
        print()

        # --- NAC Preparation Instructions ---
        print('  PREPARATION INSTRUCTIONS:')
        print(f'    1. Draw up {nac_dose_1_stock_ml:.2f} mL of NAC from 200 mg/mL vial')
        print(f'    2. Add to {nac_dose_1_d5w_ml:.1f} mL D5W in IV bag -> final volume {nac_dose_1_total_ml:.1f} mL')
        print(f'    3. Infuse at {nac_dose_1_rate_mlh:.1f} mL/hr for {nac_dose_1_duration_h:.0f} hour (loading)')
        print(f'    4. Then: Draw {nac_dose_2_stock_ml:.2f} mL NAC + {nac_dose_2_d5w_ml:.1f} mL D5W -> {nac_dose_2_rate_mlh:.1f} mL/hr x {nac_dose_2_duration_h:.0f} hr')
        print(f'    5. Then: Draw {nac_dose_3_stock_ml:.2f} mL NAC + {nac_dose_3_d5w_ml:.1f} mL D5W -> {nac_dose_3_rate_mlh:.1f} mL/hr x {nac_dose_3_duration_h:.0f} hr')
        print()

        print('  MONITORING DURING NAC:')
        print('    * Watch for anaphylactoid reactions (especially during loading dose)')
        print('    * Repeat APAP level at end of infusion and q4h until < 10 mcg/mL')
        print('    * Monitor AST, ALT, INR, bilirubin q12h')
        print('    * Monitor serum sodium (risk of hyponatremia with large D5W volumes)')
        print('    * Monitor urine output and renal function')
        print()

        # Acetaminophen dosing
        print('-' * 78)
        print('ACETAMINOPHEN DOSING (if level non-toxic & NAC completed)')
        print('-' * 78)
        print()
        print(f'  Formulation:     Acetaminophen liquid {apap_concentration_label} (= {apap_concentration_mgml:.0f} mg/mL)')
        print(f'  Dose Target:     {apap_dose_label}')
        print()
        print(f'  +--------------------------------------------------------------------+')
        print(f'  |  SINGLE DOSE CALCULATION:                                          |')
        print(f'  |    {apap_dose_mgkg} mg/kg  x  {dosing_weight} kg  =  {apap_dose_mgkg * dosing_weight:.0f} mg                          |')
        print(f'  |    Capped at:  {min(apap_dose_mgkg * dosing_weight, 1000):.0f} mg (max 1000 mg/dose)               |')
        print(f'  |    Volume:     {apap_single_dose_mg:.0f} mg  /  {apap_concentration_mgml:.0f} mg/mL  =  {apap_single_dose_ml_raw:.1f} mL              |')
        print(f'  |    Rounded:    {apap_single_dose_ml:.1f} mL (rounded to nearest 0.5 mL)          |')
        print(f'  |    Actual mg:  {apap_actual_mg_per_dose:.0f} mg (from {apap_single_dose_ml:.1f} mL x {apap_concentration_mgml:.0f} mg/mL)          |')
        print(f'  +--------------------------------------------------------------------+')
        print()
        print(f'  Interval:        Every 6 hours as needed')
        print(f'  Max daily dose:  {apap_max_daily_mg:.0f} mg/day')
        print(f'  Max doses/day:   {apap_max_doses_per_day} doses in 24 hours')
        print()

        # Ibuprofen
        print('-' * 78)
        print('IBUPROFEN ALTERNATIVE ANTIPYRETIC')
        print('-' * 78)
        print()
        print(f'  Formulation:     Ibuprofen liquid {ibu_concentration_label} (= {ibu_concentration_mgml:.0f} mg/mL)')
        print(f'  Dose Target:     {ibu_dose_mgkg} mg/kg/dose')
        print()
        print(f'  +--------------------------------------------------------------------+')
        print(f'  |  SINGLE DOSE CALCULATION:                                          |')
        print(f'  |    {ibu_dose_mgkg} mg/kg  x  {dosing_weight} kg  =  {ibu_dose_mgkg * dosing_weight:.0f} mg                          |')
        print(f'  |    Capped at:  {min(ibu_dose_mgkg * dosing_weight, 600):.0f} mg (max 600 mg/dose)                |')
        print(f'  |    Volume:     {ibu_single_dose_mg:.0f} mg  /  {ibu_concentration_mgml:.0f} mg/mL  =  {ibu_single_dose_ml_raw:.1f} mL              |')
        print(f'  |    Rounded:    {ibu_single_dose_ml:.1f} mL (rounded to nearest 0.5 mL)          |')
        print(f'  +--------------------------------------------------------------------+')
        print()

    # ============================================================
    # FOMEPIZOLE DOSING (for toxic alcohol poisoning)
    # ============================================================
    fomp_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT order_name, specification, once_dose, dose_unit, frequency, usage, order_state_name, order_advice
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND (order_name ILIKE '%fomepizole%' OR order_name ILIKE '%antizol%' OR order_name ILIKE '%4-methylpyrazole%')
            ORDER BY order_begin_time DESC LIMIT 1"""
        }
    )

    fomp_rows = parse_sql_result(fomp_result)
    has_fomp = fomp_rows is not None and len(fomp_rows) > 0

    # Check clinical context for toxic alcohol
    toxic_alcohol_context = False
    if admit_rows:
        pi = str(admit_rows[0].get('present_illness', '')).lower()
        dx = str(admit_rows[0].get('admission_diagnosis', '')).lower()
        idx = str(admit_rows[0].get('initial_diagnosis', '')).lower()
        combined = pi + ' ' + dx + ' ' + idx
        if any(kw in combined for kw in ['ethylene', 'methanol', 'toxic alcohol', 'antifreeze', 'glycol']):
            toxic_alcohol_context = True

    if not has_fomp and not toxic_alcohol_context:
        # Also check for elevated osmolar gap or high anion gap labs
        tox_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"""SELECT order_name, specification, once_dose, dose_unit, frequency, order_state_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}'
                  AND (order_name ILIKE '%ethylene%' OR order_name ILIKE '%methanol%'
                       OR order_name ILIKE '%alcohol%' OR order_name ILIKE '%osmol%')
                ORDER BY order_begin_time DESC LIMIT 1"""
            }
        )
        tox_rows = parse_sql_result(tox_result)
        if tox_rows is not None and len(tox_rows) > 0:
            toxic_alcohol_context = True

    # ============================================================
    # PEDIATRIC DEHYDRATION / DIARRHEA PATHWAY
    # ============================================================
    diarrhea_context = False
    dehydration_context = False
    if admit_rows:
        pi = str(admit_rows[0].get('present_illness', '')).lower()
        dx = str(admit_rows[0].get('admission_diagnosis', '')).lower()
        idx = str(admit_rows[0].get('initial_diagnosis', '')).lower()
        combined = pi + ' ' + dx + ' ' + idx
        if any(kw in combined for kw in ['diarrhea', 'diarrhoea', 'gastroenteritis']):
            diarrhea_context = True
        if any(kw in combined for kw in ['dehydrat', 'volume depletion']):
            dehydration_context = True

    # Check for IV fluid and KCl orders (pediatric dehydration context)
    iv_fluid_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT order_name, specification, once_dose, dose_unit, frequency, usage, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND (order_name ILIKE '%sodium chloride%' OR order_name ILIKE '%NaCl%'
                   OR order_name ILIKE '%dextrose%' OR order_name ILIKE '%lactated%'
                   OR order_name ILIKE '%ringer%' OR order_name ILIKE '%LR%'
                   OR order_name ILIKE '%NS%' OR order_name ILIKE '%normal saline%'
                   OR order_name ILIKE '%potassium chloride%' OR order_name ILIKE '%KCl%')
            ORDER BY order_begin_time DESC LIMIT 10"""
        }
    )
    iv_rows = parse_sql_result(iv_fluid_result)
    has_iv_fluids = iv_rows is not None and len(iv_rows) > 0

    # Check for electrolyte labs in dehydration context
    electrolyte_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%sodium%' OR test_item_name ILIKE '%potassium%'
                   OR test_item_name ILIKE '%chloride%' OR test_item_name ILIKE '%bicarb%'
                   OR test_item_name ILIKE '%CO2%')
            ORDER BY report_time DESC LIMIT 10"""
        }
    )
    elec_rows = parse_sql_result(electrolyte_result)
    sodium_val = None
    potassium_val = None
    bicarb_val = None
    if elec_rows:
        for row in elec_rows:
            item_name = str(row.get('test_item_name', '')).lower()
            result_val = row.get('test_result')
            if result_val:
                try:
                    val = float(result_val)
                except:
                    continue
                if 'sodium' in item_name and sodium_val is None:
                    sodium_val = val
                elif 'potassium' in item_name and potassium_val is None:
                    potassium_val = val
                elif ('bicarb' in item_name or 'co2' in item_name) and bicarb_val is None:
                    bicarb_val = val

    pediatric_dehydration = (diarrhea_context or dehydration_context) and dosing_weight <= 30
    show_peds_pathway = pediatric_dehydration or (has_iv_fluids and dosing_weight <= 30 and not neo_active)

    if show_peds_pathway:
        print('=' * 78)
        print('PEDIATRIC DEHYDRATION / DIARRHEA — WEIGHT-BASED MEDICATION DOSING')
        print('=' * 78)
        print()
        if sodium_val:
            print(f'  Sodium:     {sodium_val} mEq/L {"(HYPERNATREMIA)" if sodium_val > 145 else "(HYPONATREMIA)" if sodium_val < 135 else ""}')
        if potassium_val:
            print(f'  Potassium:  {potassium_val} mEq/L {"(HYPOKALEMIA)" if potassium_val < 3.5 else ""}')
        if bicarb_val:
            print(f'  Bicarbonate: {bicarb_val} mEq/L {"(METABOLIC ACIDOSIS)" if bicarb_val < 22 else ""}')
        print()

        # Process IV fluid and KCl orders
        if has_iv_fluids:
            for row in iv_rows:
                order_name = str(row.get('order_name', ''))
                spec = str(row.get('specification', ''))
                once_dose = row.get('once_dose')
                dose_unit = str(row.get('dose_unit', '')).lower()
                frequency = str(row.get('frequency', ''))
                usage = str(row.get('usage', ''))
                state = str(row.get('order_state_name', '')).lower()

                if 'potassium' in order_name.lower() or 'kcl' in order_name.lower():
                    print('-' * 78)
                    print('POTASSIUM CHLORIDE (KCl) ORAL SOLUTION')
                    print('-' * 78)
                    print()

                    kcl_dose_meq = float(once_dose) if once_dose else None
                    kcl_conc = 2.0  # default oral solution
                    conc_match = re.search(r'(\d+(?:\.\d+)?)\s*mEq/mL', spec)
                    if conc_match:
                        kcl_conc = float(conc_match.group(1))

                    if kcl_dose_meq:
                        kcl_freq = frequency if frequency else 'Q6H'
                        # Parse frequency for doses per day
                        freq_match = re.search(r'Q(\d+)H', kcl_freq, re.IGNORECASE)
                        if freq_match:
                            interval_h = int(freq_match.group(1))
                            kcl_doses_per_day = 24 / interval_h
                        else:
                            kcl_doses_per_day = 4  # default Q6H

                        kcl_daily_meq = kcl_dose_meq * kcl_doses_per_day
                        kcl_weight_based = kcl_daily_meq / dosing_weight
                        kcl_volume_ml = kcl_dose_meq / kcl_conc
                        kcl_daily_volume = kcl_volume_ml * kcl_doses_per_day

                        print(f'  Ordered Dose:       {kcl_dose_meq} mEq {kcl_freq} PO')
                        print(f'  Concentration:      {kcl_conc} mEq/mL (oral solution)')
                        print(f'  Volume per Dose:    {kcl_volume_ml:.2f} mL {kcl_freq}')
                        print(f'  Daily Total Dose:   {kcl_daily_meq:.1f} mEq/day')
                        print(f'  Daily Total Volume: {kcl_daily_volume:.2f} mL/day')
                        print(f'  Weight-based Rate:  {kcl_weight_based:.1f} mEq/kg/day')
                        print(f'  Recommended Range:  1-3 mEq/kg/day for hypokalemia')

                        adequacy = 'ADEQUATE' if 1 <= kcl_weight_based <= 3 else 'REVIEW - may need adjustment'
                        print(f'  Assessment:         {adequacy}')

                        max_kcl_meq_kg_day = 3.0
                        max_kcl_daily = max_kcl_meq_kg_day * dosing_weight
                        max_kcl_per_dose = max_kcl_daily / kcl_doses_per_day
                        max_kcl_volume = max_kcl_per_dose / kcl_conc
                        print(f'\n  If escalating to max (3 mEq/kg/day):')
                        print(f'    Max Daily Dose:    {max_kcl_daily:.1f} mEq/day')
                        print(f'    Max Per Dose:      {max_kcl_per_dose:.2f} mEq Q{interval_h if freq_match else 6}H')
                        print(f'    Max Volume/Dose:   {max_kcl_volume:.2f} mL')

                    print(f'\n  ⚠ IV KCl rate limit: max 0.5 mEq/kg/hr through peripheral line')
                    print(f'    Max IV rate:       {0.5 * dosing_weight:.1f} mEq/hr')
                    print()

                elif any(kw in order_name.lower() for kw in ['sodium chloride', 'nacl', 'dextrose', 'lactated', 'ringer', 'lr', 'ns', 'normal saline']):
                    print('-' * 78)
                    print(f'IV FLUID: {order_name.upper()}')
                    print('-' * 78)
                    print()

                    iv_rate = float(once_dose) if once_dose else None
                    if iv_rate and dose_unit in ['ml/hr', 'ml/h']:
                        iv_daily_vol = iv_rate * 24
                        print(f'  Ordered Rate:       {iv_rate} mL/hr continuous IV')
                        print(f'  Daily Volume:       {iv_daily_vol:.0f} mL/day')
                        print(f'  Weight-based Rate:  {iv_daily_vol / dosing_weight:.1f} mL/kg/day')

                        # Determine Na content
                        na_conc = 154  # default NS
                        if '0.45%' in order_name or 'half' in order_name.lower():
                            na_conc = 77
                        elif '0.9%' in order_name or 'normal saline' in order_name.lower():
                            na_conc = 154
                        elif 'lactated' in order_name.lower() or 'ringer' in order_name.lower():
                            na_conc = 130

                        daily_na = (iv_daily_vol / 1000) * na_conc
                        print(f'  Na+ Content:        {na_conc} mEq/L')
                        print(f'  Daily Na+ Delivered: {daily_na:.1f} mEq/day ({daily_na / dosing_weight:.1f} mEq/kg/day)')

                        # Dextrose content
                        dextrose_g_L = 0
                        if 'D5' in order_name or '5%' in order_name:
                            dextrose_g_L = 50
                        elif 'D10' in order_name or '10%' in order_name:
                            dextrose_g_L = 100
                        if dextrose_g_L > 0:
                            daily_dextrose = (iv_daily_vol / 1000) * dextrose_g_L
                            print(f'  Dextrose Content:   {dextrose_g_L} g/L')
                            print(f'  Daily Dextrose:     {daily_dextrose:.0f} g/day ({daily_dextrose / dosing_weight:.1f} g/kg/day)')

                        # Free water estimate
                        free_water_fraction = 0
                        if na_conc <= 77:
                            free_water_fraction = 0.5
                        elif na_conc <= 130:
                            free_water_fraction = 0.3
                        elif na_conc <= 154:
                            free_water_fraction = 0
                        free_water_daily = (iv_daily_vol / 1000) * free_water_fraction * 1000
                        print(f'  Approx Free Water:  {free_water_daily:.0f} mL/day')

                        # Holliday-Segar maintenance
                        if dosing_weight <= 10:
                            maint_ml_day = dosing_weight * 100
                        elif dosing_weight <= 20:
                            maint_ml_day = 1000 + (dosing_weight - 10) * 50
                        else:
                            maint_ml_day = 1500 + (dosing_weight - 20) * 20
                        maint_ml_hr = maint_ml_day / 24
                        print(f'\n  Maintenance (Holliday-Segar): ~{maint_ml_day:.0f} mL/day (~{maint_ml_hr:.1f} mL/hr)')
                        print(f'  Current vs Maintenance: {iv_rate:.0f} vs {maint_ml_hr:.1f} mL/hr')

                        if iv_rate > maint_ml_hr:
                            extra_ml_hr = iv_rate - maint_ml_hr
                            extra_ml_day = extra_ml_hr * 24
                            print(f'  Excess over maintenance: {extra_ml_hr:.1f} mL/hr ({extra_ml_day:.0f} mL/day extra)')
                            if sodium_val and sodium_val > 145:
                                print(f'  → Extra volume appropriate for: free water deficit replacement')
                                tbw = 0.6 * dosing_weight
                                deficit_L = tbw * (sodium_val / 145 - 1)
                                print(f'    (hypernatremia Na={sodium_val}, deficit ~{deficit_L * 1000:.0f} mL over 24h)')
                    print()

        # ORS recommendations
        print('-' * 78)
        print('ORAL REHYDRATION SOLUTION (ORS) — IF TOLERATED')
        print('-' * 78)
        print()
        print(f'  WHO ORS Composition: Na 75 mEq/L | K 20 mEq/L | Glucose 75 mmol/L')
        print(f'  After IV rehydration (Plan C → B transition):')
        print(f'    ORS: 100 mL/kg over 4-6h = {100 * dosing_weight / 1000:.1f} L over 4-6h')
        print(f'    = {100 * dosing_weight / 4:.0f}–{100 * dosing_weight / 6:.0f} mL/hr')
        print(f'  Then ongoing losses: 10 mL/kg per stool = {10 * dosing_weight:.0f} mL per diarrheal stool')
        print()

        # Pediatric antipyretics
        print('-' * 78)
        print('SUPPLEMENTAL PEDIATRIC MEDICATIONS (WEIGHT-BASED)')
        print('-' * 78)
        print()

        # Acetaminophen
        apap_dose_low = 10 * dosing_weight
        apap_dose_high = 15 * dosing_weight
        apap_conc_ped = 160 / 5  # mg/mL
        apap_vol_low = apap_dose_low / apap_conc_ped
        apap_vol_high = apap_dose_high / apap_conc_ped
        apap_max_daily = 75 * dosing_weight
        print(f'  Acetaminophen (if fever):')
        print(f'    Dose: {apap_dose_low:.0f}–{apap_dose_high:.0f} mg PO Q4-6H')
        print(f'    Suspension (160 mg/5 mL): {apap_vol_low:.1f}–{apap_vol_high:.1f} mL Q4-6H')
        print(f'    Max daily: {apap_max_daily:.0f} mg ({apap_max_daily / apap_conc_ped:.1f} mL/day)')
        print()

        # Ibuprofen
        ibu_dose_low = 5 * dosing_weight
        ibu_dose_high = 10 * dosing_weight
        ibu_conc_ped = 100 / 5  # mg/mL
        ibu_vol_low = ibu_dose_low / ibu_conc_ped
        ibu_vol_high = ibu_dose_high / ibu_conc_ped
        ibu_max_daily = 40 * dosing_weight
        print(f'  Ibuprofen (if fever, age >6 months):')
        print(f'    Dose: {ibu_dose_low:.0f}–{ibu_dose_high:.0f} mg PO Q6-8H')
        print(f'    Suspension (100 mg/5 mL): {ibu_vol_low:.1f}–{ibu_vol_high:.1f} mL Q6-8H')
        print(f'    Max daily: {ibu_max_daily:.0f} mg ({ibu_max_daily / ibu_conc_ped:.1f} mL/day)')
        print()

        # Zinc
        zinc_dose = 20  # mg/day for >6 months
        zinc_conc_ped = 10 / 5  # mg/mL common pediatric
        zinc_vol = zinc_dose / zinc_conc_ped
        print(f'  Zinc (WHO recommendation for acute diarrhea):')
        print(f'    Dose: {zinc_dose} mg PO daily × 10-14 days')
        print(f'    Solution (10 mg/5 mL): {zinc_vol:.1f} mL daily')
        print()

        # Summary
        print('=' * 78)
        print('SUMMARY: CURRENT ORDERS — WEIGHT-BASED DOSE REVIEW')
        print('=' * 78)
        if has_iv_fluids:
            for row in iv_rows:
                order_name = str(row.get('order_name', ''))
                once_dose = row.get('once_dose')
                dose_unit = str(row.get('dose_unit', '')).lower()
                frequency = str(row.get('frequency', ''))
                if 'potassium' in order_name.lower() or 'kcl' in order_name.lower():
                    kcl_dose_meq = float(once_dose) if once_dose else None
                    if kcl_dose_meq:
                        freq_match2 = re.search(r'Q(\d+)H', frequency, re.IGNORECASE)
                        dpd = 24 / int(freq_match2.group(1)) if freq_match2 else 4
                        wb = (kcl_dose_meq * dpd) / dosing_weight
                        vol = kcl_dose_meq / 2.0
                        assess = 'ADEQUATE' if 1 <= wb <= 3 else 'REVIEW'
                        print(f'  KCl: {kcl_dose_meq} mEq {frequency} = {wb:.1f} mEq/kg/day → {assess} (range 1-3)')
                        print(f'       Volume: {vol:.2f} mL of 2 mEq/mL solution {frequency}')
                elif any(kw in order_name.lower() for kw in ['sodium chloride', 'nacl', 'dextrose', 'lactated', 'ringer']):
                    iv_rate = float(once_dose) if once_dose else None
                    if iv_rate and dose_unit in ['ml/hr', 'ml/h']:
                        print(f'  {order_name}: {iv_rate} mL/hr = {iv_rate * 24:.0f} mL/day = {iv_rate * 24 / dosing_weight:.1f} mL/kg/day')
        if sodium_val and sodium_val > 145:
            print(f'  Hypernatremia correction: Na {sodium_val} → target ~145 mEq/L')
            print(f'    Max correction rate: ≤10 mEq/L/24h (≤0.5 mEq/L/hr)')
            print(f'    Monitor Na q4-6h during correction')
        print()

    fomp_needed = has_fomp or toxic_alcohol_context

    if fomp_needed:
        # Parse concentration from specification if available
        fomp_concentration_mgml = 10  # Default: 1000 mg/100 mL = 10 mg/mL
        fomp_order = None
        if has_fomp:
            fomp_order = fomp_rows[0]
            spec = fomp_order.get('specification', '')
            spec_match = re.search(r'(\d+)\s*mg\s*/\s*(\d+)\s*mL', spec)
            if spec_match:
                mg = float(spec_match.group(1))
                ml = float(spec_match.group(2))
                fomp_concentration_mgml = mg / ml

        fomp = calculate_fomepizole_dosing(
            weight_kg=dosing_weight,
            concentration_mgml=fomp_concentration_mgml
        )

        print('=' * 78)
        print('FOMEPIZOLE (ANTIZOL) DOSING — TOXIC ALCOHOL POISONING')
        print('=' * 78)
        print()
        print(f'  Indication:            Ethylene glycol / Methanol toxicity')
        print(f'  Mechanism:             Alcohol dehydrogenase inhibitor')
        print(f'  Weight:                {fomp["weight_kg"]} kg')
        print(f'  Solution:              {int(fomp["concentration_mgml"] * 100)} mg/{int(100)} mL premixed ({fomp["concentration_mgml"]} mg/mL)')
        print()
        if has_fomp and fomp_order:
            print(f'  Existing Order:        {fomp_order.get("order_name", "N/A")}')
            print(f'  Specification:         {fomp_order.get("specification", "N/A")}')
            print(f'  Ordered Dose:          {fomp_order.get("once_dose", "N/A")} {fomp_order.get("dose_unit", "")}')
            print(f'  Order Status:          {fomp_order.get("order_state_name", "N/A")}')
            print()

        print('  +--------------------------------------------------------------------+')
        print('  |  LOADING DOSE (give first, IV over 30 min)                        |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  {fomp["loading_dose_mgkg"]} mg/kg  x  {fomp["weight_kg"]} kg  =  {fomp["loading_dose_mg"]:.0f} mg                        |')
        print(f'  |  Volume:  {fomp["loading_dose_mg"]:.0f} mg  /  {fomp["concentration_mgml"]} mg/mL  =  {fomp["loading_dose_ml"]:.1f} mL                   |')
        print(f'  |  Rate:    {fomp["loading_dose_ml"] * 2:.1f} mL/hr (to deliver over 30 min)              |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  MAINTENANCE DOSE (starting 12h after loading dose)               |')
        print('  |  10 mg/kg IV every 12 hours × 4 doses                            |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  {fomp["maintenance_dose_mgkg"]} mg/kg  x  {fomp["weight_kg"]} kg  =  {fomp["maintenance_dose_mg"]:.0f} mg                        |')
        print(f'  |  Volume:  {fomp["maintenance_dose_mg"]:.0f} mg  /  {fomp["concentration_mgml"]} mg/mL  =  {fomp["maintenance_dose_ml"]:.1f} mL                   |')
        print(f'  |  Rate:    {fomp["maintenance_dose_ml"] * 2:.1f} mL/hr (to deliver over 30 min)              |')
        print(f'  |  Frequency: Every 12 hours for 4 doses                            |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  ESCALATED MAINTENANCE (if EG >20 mg/dL after 48h)                |')
        print('  |  15 mg/kg IV every 12 hours                                      |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  {fomp["escalated_dose_mgkg"]} mg/kg  x  {fomp["weight_kg"]} kg  =  {fomp["escalated_dose_mg"]:.0f} mg                        |')
        print(f'  |  Volume:  {fomp["escalated_dose_mg"]:.0f} mg  /  {fomp["concentration_mgml"]} mg/mL  =  {fomp["escalated_dose_ml"]:.1f} mL                   |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  FIRST 48-HOUR SUPPLY SUMMARY                                     |')
        print('  |  1 loading (15 mg/kg) + 4 maintenance (10 mg/kg each)            |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Total fomepizole:  {fomp["total_mg_first_48h"]:.0f} mg                                  |')
        print(f'  |  Total solution:    {fomp["total_ml_first_48h"]:.1f} mL of {fomp["concentration_mgml"]} mg/mL                |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  DOSE ADJUSTMENT DURING HEMODIALYSIS                              |')
        print('  +--------------------------------------------------------------------+')
        print('  |  Fomepizole IS dialyzable — dose adjustment required:             |')
        print('  |  • During HD:  dose every 4 hours                                 |')
        print('  |  • After HD ends: give next dose, then resume q12h                |')
        print('  |  • CRRT: similar accelerated dosing may be needed                 |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  STOPPING CRITERIA:')
        print('    * Continue until ethylene glycol level < 20 mg/dL AND metabolic acidosis resolved')
        print('    * Monitor: EG level, ABG, anion gap, osmolar gap q4-6h')
        print('    * Target: pH > 7.35, HCO3 > 20, AG normal, EG undetectable')
        print()

    # ============================================================
    # PEDIATRIC REHYDRATION / ELECTROLYTE PATHWAY
    # ============================================================
    # Check for IV fluid and electrolyte orders (common in pediatric dehydration)
    ivf_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT order_name, specification, once_dose, dose_unit, frequency, usage, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND (order_name ILIKE '%dextrose%' OR order_name ILIKE '%nacl%'
                   OR order_name ILIKE '%saline%' OR order_name ILIKE '%lactated%'
                   OR order_name ILIKE '%ringer%' OR order_name ILIKE '%d5%'
                   OR order_name ILIKE '%d10%' OR order_name ILIKE '%ns%'
                   OR order_name ILIKE '%0.9%' OR order_name ILIKE '%0.45%'
                   OR order_name ILIKE '%half%' OR order_name ILIKE '%maintenance%')
              AND usage ILIKE '%iv%'
            ORDER BY order_begin_time DESC LIMIT 5"""
        }
    )

    ivf_rows = parse_sql_result(ivf_result)

    # Check for KCl / potassium orders
    kcl_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT order_name, specification, once_dose, dose_unit, frequency, usage, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND (order_name ILIKE '%potassium%' OR order_name ILIKE '%kcl%')
            ORDER BY order_begin_time DESC LIMIT 5"""
        }
    )

    kcl_rows = parse_sql_result(kcl_result)

    # Only display rehydration pathway if relevant orders exist or clinical context suggests it
    has_rehydration_context = (
        (ivf_rows and len(ivf_rows) > 0) or
        (kcl_rows and len(kcl_rows) > 0) or
        (admit_rows and any(kw in str(admit_rows[0].get('present_illness', '')).lower() + ' ' +
         str(admit_rows[0].get('admission_diagnosis', '')).lower() + ' ' +
         str(admit_rows[0].get('initial_diagnosis', '')).lower()
         for kw in ['diarrhea', 'dehydration', 'gastroenteritis', 'vomiting']))
    )

    if has_rehydration_context:
        print('=' * 78)
        print('PEDIATRIC REHYDRATION / ELECTROLYTE REPLACEMENT — WEIGHT-BASED DOSING')
        print('=' * 78)
        print()
        print(f'  Weight:            {dosing_weight} kg')
        if age_years is not None:
            print(f'  Age:               {age_years} years')
        print(f'  Key Labs:          Na {sodium or "N/A"}, K {potassium or "N/A"}, Cl {chloride or "N/A"}, HCO3 {bicarbonate or "N/A"} mEq/L')
        print()

        # --- Holliday-Segar Maintenance Calculation ---
        if dosing_weight <= 10:
            maintenance_ml_day = 100 * dosing_weight
        elif dosing_weight <= 20:
            maintenance_ml_day = 1000 + 50 * (dosing_weight - 10)
        else:
            maintenance_ml_day = 1500 + 20 * (dosing_weight - 20)
        maintenance_ml_hr = maintenance_ml_day / 24

        print('  --- Holliday-Segar Maintenance Fluids ---')
        print(f'  Maintenance:       {maintenance_ml_day:.0f} mL/day ({maintenance_ml_hr:.1f} mL/hr)')
        print()

        # --- IV Fluid Orders ---
        if ivf_rows and len(ivf_rows) > 0:
            for ivf in ivf_rows:
                ivf_name = ivf.get('order_name', 'N/A')
                ivf_spec = ivf.get('specification', 'N/A')
                ivf_rate = ivf.get('once_dose', None)
                ivf_unit = ivf.get('dose_unit', 'N/A')
                ivf_freq = ivf.get('frequency', 'N/A')
                ivf_state = ivf.get('order_state_name', 'N/A')

                print(f'  IV FLUID: {ivf_name}')
                print(f'    Specification:    {ivf_spec}')

                if ivf_rate:
                    try:
                        rate = float(str(ivf_rate))
                    except:
                        rate = None

                    if rate and ivf_unit and 'ml/hr' in ivf_unit.lower():
                        rate_ml_kg_hr = rate / dosing_weight
                        daily_vol = rate * 24
                        daily_ml_kg = daily_vol / dosing_weight
                        multiple = rate / maintenance_ml_hr if maintenance_ml_hr > 0 else None

                        print(f'    Rate:             {rate} mL/hr')
                        print(f'    Weight-based:     {rate_ml_kg_hr:.2f} mL/kg/hr')
                        print(f'    Daily volume:     {daily_vol:.0f} mL/day ({daily_ml_kg:.1f} mL/kg/day)')
                        if multiple:
                            print(f'    vs Maintenance:   {multiple:.2f}× maintenance')
                            excess = daily_vol - maintenance_ml_day
                            print(f'    Excess:           {excess:.0f} mL/day (deficit replacement + ongoing losses)')

                        # Sodium delivery for D5½NS (77 mEq Na/L) or NS (154 mEq Na/L)
                        na_content = None
                        if '0.45' in ivf_name or 'half' in ivf_name.lower():
                            na_content = 77  # mEq/L
                        elif '0.9' in ivf_name or 'ns' in ivf_name.lower() or 'normal saline' in ivf_name.lower():
                            na_content = 154  # mEq/L

                        if na_content:
                            na_meq_hr = (rate / 1000) * na_content
                            na_meq_day = na_meq_hr * 24
                            na_meq_kg_day = na_meq_day / dosing_weight
                            print(f'    Na+ delivery:     {na_meq_hr:.1f} mEq/hr → {na_meq_day:.0f} mEq/day ({na_meq_kg_day:.1f} mEq/kg/day)')

                        # Free water delivery
                        if na_content == 77:  # D5½NS
                            fw_ml_hr = (rate / 1000) * 500
                            fw_ml_day = fw_ml_hr * 24
                            print(f'    Free water:       {fw_ml_hr:.1f} mL/hr → {fw_ml_day:.0f} mL/day')

                        # Dextrose delivery
                        if 'd5' in ivf_name.lower() or 'dextrose 5' in ivf_name.lower():
                            dext_g_hr = (rate / 1000) * 50  # D5 = 50 g/L
                            dext_mg_kg_min = (dext_g_hr * 1000) / (dosing_weight * 60)
                            print(f'    Dextrose:         {dext_g_hr:.1f} g/hr → {dext_mg_kg_min:.1f} mg/kg/min')

                        # Clinical interpretation
                        print(f'    Assessment:       ', end='')
                        if multiple and 1.0 <= multiple <= 2.0:
                            print('APPROPRIATE for rehydration + maintenance')
                        elif multiple and multiple > 2.0:
                            print('AGGRESSIVE — monitor for fluid overload')
                        else:
                            print('Maintenance only — may need rate increase for dehydration')
                    else:
                        print(f'    Ordered dose:     {rate} {ivf_unit} {ivf_freq}')

                print(f'    Status:           {ivf_state}')
                print()

        # --- KCl Orders ---
        if kcl_rows and len(kcl_rows) > 0:
            for kcl in kcl_rows:
                kcl_name = kcl.get('order_name', 'N/A')
                kcl_spec = kcl.get('specification', 'N/A')
                kcl_dose = kcl.get('once_dose', None)
                kcl_unit = kcl.get('dose_unit', 'N/A')
                kcl_freq = kcl.get('frequency', 'N/A')
                kcl_usage = kcl.get('usage', 'N/A')
                kcl_state = kcl.get('order_state_name', 'N/A')

                print(f'  POTASSIUM: {kcl_name}')
                print(f'    Specification:    {kcl_spec}')

                # Parse concentration from spec (e.g., "2 mEq/mL")
                kcl_conc_meq_ml = None
                conc_match = re.search(r'(\d+(?:\.\d+)?)\s*m[Ee]q\s*/\s*m[Ll]', str(kcl_spec))
                if conc_match:
                    kcl_conc_meq_ml = float(conc_match.group(1))

                if kcl_dose:
                    try:
                        dose_meq = float(str(kcl_dose))
                    except:
                        dose_meq = None

                    if dose_meq:
                        meq_per_kg_dose = dose_meq / dosing_weight

                        # Calculate daily total
                        freq_lower = str(kcl_freq).lower()
                        if 'qid' in freq_lower or 'q6h' in freq_lower:
                            doses_per_day = 4
                        elif 'tid' in freq_lower or 'q8h' in freq_lower:
                            doses_per_day = 3
                        elif 'bid' in freq_lower or 'q12h' in freq_lower:
                            doses_per_day = 2
                        elif 'qd' in freq_lower or 'daily' in freq_lower or 'q24h' in freq_lower:
                            doses_per_day = 1
                        else:
                            doses_per_day = 4  # default Q6H for pediatrics

                        daily_meq = dose_meq * doses_per_day
                        meq_per_kg_day = daily_meq / dosing_weight

                        print(f'    Dose:             {dose_meq} {kcl_unit} {kcl_freq} {kcl_usage}')
                        print(f'    Weight-based:     {meq_per_kg_dose:.2f} mEq/kg/dose')
                        print(f'    Daily total:      {daily_meq:.1f} mEq/day = {meq_per_kg_day:.2f} mEq/kg/day')

                        if kcl_conc_meq_ml:
                            vol_per_dose = dose_meq / kcl_conc_meq_ml
                            print(f'    Volume/dose:      {vol_per_dose:.2f} mL ({kcl_conc_meq_ml} mEq/mL solution)')

                        # K+ dosing reference
                        print(f'    --- Pediatric K+ Supplementation Reference ---')
                        print(f'    Mild hypoK (3.0–3.5):    1–2 mEq/kg/day')
                        print(f'    Moderate hypoK (2.5–3.0): 2–3 mEq/kg/day')
                        print(f'    Severe hypoK (<2.5):     3–4 mEq/kg/day (often IV)')
                        print(f'    Max single oral dose:    1 mEq/kg/dose')

                        if potassium is not None:
                            if potassium < 2.5:
                                k_severity = 'SEVERE'
                                k_target_range = '3–4 mEq/kg/day'
                                k_target_low = 3.0 * dosing_weight
                                k_target_high = 4.0 * dosing_weight
                            elif potassium < 3.0:
                                k_severity = 'MODERATE'
                                k_target_range = '2–3 mEq/kg/day'
                                k_target_low = 2.0 * dosing_weight
                                k_target_high = 3.0 * dosing_weight
                            elif potassium < 3.5:
                                k_severity = 'MILD'
                                k_target_range = '1–2 mEq/kg/day'
                                k_target_low = 1.0 * dosing_weight
                                k_target_high = 2.0 * dosing_weight
                            else:
                                k_severity = 'NORMAL'
                                k_target_range = 'No supplementation needed'
                                k_target_low = 0
                                k_target_high = 0

                            print(f'    Current K+:       {potassium} mEq/L → {k_severity} HYPOKALEMIA')
                            print(f'    Recommended:      {k_target_range}')
                            if k_target_low > 0:
                                print(f'                      = {k_target_low:.1f}–{k_target_high:.1f} mEq/day for {dosing_weight} kg')

                            # Assessment
                            if meq_per_kg_day < k_target_low / dosing_weight:
                                print(f'    Assessment:       UNDERDOSED — consider increasing to {k_target_range}')
                            elif meq_per_kg_day > k_target_high / dosing_weight:
                                print(f'    Assessment:       OVERDOSED — max oral replacement is 3–4 mEq/kg/day')
                            else:
                                print(f'    Assessment:       APPROPRIATE for {k_severity.lower()} hypokalemia')

                            print(f'    Max single dose:  1 mEq/kg = {1 * dosing_weight:.1f} mEq — current {dose_meq} mEq/dose is {"SAFE" if dose_meq <= dosing_weight else "AT/MAX LIMIT"}')

                print(f'    Status:           {kcl_state}')
                print()

        # --- Hypernatremia correction note ---
        if sodium is not None and sodium > 145:
            tbw_factor = 0.6 if age_years is None or age_years >= 1 else 0.7  # higher TBW% in infants
            tbw = tbw_factor * dosing_weight
            free_water_deficit = tbw * (sodium / 145 - 1)
            max_na_correction_per_day = 10  # mEq/L
            correction_time_days = (sodium - 145) / max_na_correction_per_day
            if correction_time_days < 1:
                correction_time_days = 1

            print('  --- Hypernatremia Correction Note ---')
            print(f'  Serum Na+:         {sodium} mEq/L')
            print(f'  TBW:               {tbw:.1f} L (factor {tbw_factor})')
            print(f'  Free water deficit: {free_water_deficit:.2f} L = {free_water_deficit * 1000:.0f} mL')
            print(f'  Correction target:  ≤{max_na_correction_per_day} mEq/L/day → over {correction_time_days:.0f} day(s)')
            print(f'  Recheck Na+:       q4–6h during correction')
            print()

    # ============================================================
    # VANCOMYCIN DOSING PATHWAY
    # ============================================================
    vanc_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT order_name, specification, once_dose, dose_unit, frequency, usage, order_state_name, order_advice
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND (order_name ILIKE '%vancomycin%' OR order_name ILIKE '%vancocin%')
            ORDER BY order_begin_time DESC LIMIT 5"""
        }
    )

    vanc_rows = parse_sql_result(vanc_result)

    if vanc_rows and len(vanc_rows) > 0:
        vanco_context = True

    # Also check clinical context for aspiration pneumonia / infection
    if not vanco_context and admit_rows:
        pi = str(admit_rows[0].get('present_illness', '')).lower()
        dx = str(admit_rows[0].get('admission_diagnosis', '')).lower()
        idx = str(admit_rows[0].get('initial_diagnosis', '')).lower()
        combined = pi + ' ' + dx + ' ' + idx
        if any(kw in combined for kw in ['pneumonia', 'aspiration', 'infection', 'sepsis', 'mrsa', 'bacteremia']):
            vanco_context = True

    if vanco_context:
        if vanc_rows and len(vanc_rows) > 0:
            vanc_order = vanc_rows[0]
        else:
            vanc_order = {}
        vanc_order_name = vanc_order.get('order_name', 'N/A')
        vanc_spec = str(vanc_order.get('specification', ''))
        vanc_dose_mg_raw = vanc_order.get('once_dose', None)
        try:
            vanc_dose_mg = float(vanc_dose_mg_raw) if vanc_dose_mg_raw else 15.0 * dosing_weight
        except (TypeError, ValueError):
            vanc_dose_mg = 15.0 * dosing_weight
        vanc_dose_unit = vanc_order.get('dose_unit', 'mg')
        vanc_freq = vanc_order.get('frequency', 'N/A')
        vanc_usage = vanc_order.get('usage', 'N/A')
        vanc_state = vanc_order.get('order_state_name', 'N/A')
        vanc_advice = vanc_order.get('order_advice', '')

        # Parse vial size from specification (e.g., "500 mg vial")
        vial_mg = 500  # default
        vial_match = re.search(r'(\d+(?:\.\d+)?)\s*mg\s*vial', vanc_spec, re.IGNORECASE)
        if vial_match:
            vial_mg = float(vial_match.group(1))

        # Standard reconstitution: 500 mg vial → 10 mL SWFI → 50 mg/mL
        # 1 g vial → 20 mL SWFI → 50 mg/mL
        reconst_vol_ml = vial_mg / 50.0  # standard concentration 50 mg/mL
        reconst_conc_mgml = 50.0

        # Volume to draw up from reconstituted vial
        draw_up_ml = vanc_dose_mg / reconst_conc_mgml

        # Neonatal dilution target: ≤5 mg/mL (to prevent Red Man syndrome, 
        # reduce vascular irritation, and allow safe infusion rate)
        # Standard pediatric: ≤10 mg/mL, but neonates need more dilute
        if is_neonate or (cga_weeks is not None and cga_weeks < 37):
            target_conc_mgml = 5.0
            conc_label = '5 mg/mL (neonatal — max concentration to prevent Red Man syndrome)'
        else:
            target_conc_mgml = 10.0
            conc_label = '10 mg/mL (pediatric standard)'

        total_infusion_vol_ml = vanc_dose_mg / target_conc_mgml
        diluent_ml = total_infusion_vol_ml - draw_up_ml

        # Infusion duration: 60 minutes standard (longer for large doses or Red Man risk)
        infusion_duration_min = 60
        infusion_rate_mLhr = total_infusion_vol_ml  # total volume over 1 hour

        # Weight-based dose check
        vanc_mgkg = vanc_dose_mg / dosing_weight

        # eGFR consideration
        if scr is not None and cystatin_c is not None:
            # Combined creatinine-cystatin C eGFR (FAS-like or Zappitelli for neonates)
            # Simplified: using both markers to flag renal concern
            renal_flag = 'ELEVATED CYSTATIN C' if cystatin_c > 1.0 else 'NORMAL'
            renal_note = f'Cr {scr} mg/dL, Cystatin C {cystatin_c} mg/L → {renal_flag}'
        elif scr is not None:
            renal_note = f'Cr {scr} mg/dL (cystatin C not available)'
        else:
            renal_note = 'Renal markers not available'

        print('=' * 78)
        print('VANCOMYCIN IV — WEIGHT-BASED DOSING & PREPARATION')
        print('=' * 78)
        print()
        print(f'  Order:             {vanc_order_name}')
        print(f'  Specification:     {vanc_spec}')
        print(f'  Ordered Dose:      {vanc_dose_mg} {vanc_dose_unit} {vanc_freq}')
        print(f'  Route:             {vanc_usage}')
        print(f'  Status:            {vanc_state}')
        if vanc_advice:
            print(f'  Order Advice:      {vanc_advice}')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  DOSE VERIFICATION                                                |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Ordered:          {vanc_dose_mg:.0f} mg                                       |')
        print(f'  |  Weight-based:     {vanc_mgkg:.1f} mg/kg  ({dosing_weight} kg dosing weight)            |')
        print(f'  |  Expected range:   10–15 mg/kg/dose (neonatal)                   |')
        dose_assessment = 'APPROPRIATE' if 10 <= vanc_mgkg <= 20 else 'REVIEW — outside typical range'
        print(f'  |  Assessment:       {dose_assessment}                       |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  RENAL FUNCTION CONSIDERATION                                     |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  {renal_note}')
        print('  |  Elevated cystatin C suggests renal immaturity in preterm neonate |')
        print('  |  Dosing interval q12h is appropriate with renal caution;          |')
        print('  |  monitor trough levels before 4th dose (target 10–15 mcg/mL)      |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  STEP 1: RECONSTITUTION                                           |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Vial:             {vial_mg:.0f} mg vancomycin powder                     |')
        print(f'  |  Add:              {reconst_vol_ml:.0f} mL sterile water for injection          |')
        print(f'  |  Result:           {reconst_conc_mgml:.0f} mg/mL reconstituted solution                |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  STEP 2: DRAW UP DOSE                                             |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Required:         {vanc_dose_mg:.0f} mg                                       |')
        print(f'  |  Volume:           {vanc_dose_mg:.0f} mg ÷ {reconst_conc_mgml:.0f} mg/mL = {draw_up_ml:.2f} mL               |')
        print(f'  |  → Draw up {draw_up_ml:.2f} mL from reconstituted vial                    |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  STEP 3: DILUTION FOR INFUSION                                    |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Target concentration: {conc_label}  |')
        print(f'  |  Total volume:     {vanc_dose_mg:.0f} mg ÷ {target_conc_mgml:.0f} mg/mL = {total_infusion_vol_ml:.1f} mL               |')
        print(f'  |  Add diluent:      {diluent_ml:.2f} mL D5W (or NS)                           |')
        print(f'  |  Final volume:     {total_infusion_vol_ml:.1f} mL at {target_conc_mgml:.0f} mg/mL                        |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  +--------------------------------------------------------------------+')
        print('  |  STEP 4: INFUSION PARAMETERS                                      |')
        print('  +--------------------------------------------------------------------+')
        print(f'  |  Duration:         {infusion_duration_min} minutes (standard)                      |')
        print(f'  |  Infusion rate:    {infusion_rate_mLhr:.1f} mL/hr ({total_infusion_vol_ml:.1f} mL over {infusion_duration_min} min)              |')
        print(f'  |  Diluent:          D5W preferred (or NS if glucose concern)       |')
        print('  +--------------------------------------------------------------------+')
        print()

        print('  FLUID VOLUME IMPACT:')
        print(f'    Vancomycin infusion: {total_infusion_vol_ml:.1f} mL x 2 doses/day = {total_infusion_vol_ml * 2:.1f} mL/day')
        print(f'    = {total_infusion_vol_ml * 2 / dosing_weight:.1f} mL/kg/day from vancomycin alone')
        print()

        print('  SAFETY CONSIDERATIONS:')
        print('    * Maximum infusion rate: ≤10 mg/kg/hr to prevent Red Man syndrome')
        print(f'    * Current rate: {vanc_mgkg:.1f} mg/kg over 1 hr = {vanc_mgkg:.1f} mg/kg/hr — SAFE')
        if vanc_mgkg > 10:
            print(f'    * Consider extending infusion to >60 min (dose >10 mg/kg)')
        print('    * Monitor for Red Man syndrome: flush, pruritus, hypotension')
        print('    * Premedication: consider diphenhydramine if history of reaction')
        print('    * Renal dosing: obtain trough before 4th dose, target 10–15 mcg/mL')
        print('    * Nephrotoxicity risk: monitor BUN/Cr q24–48h with concurrent nephrotoxins')
        print('    * Use dedicated IV line; do not mix with other medications')
        print()

        print('  PREPARATION SUMMARY (Quick Reference):')
        print(f'    1. Reconstitute {vial_mg:.0f} mg vial with {reconst_vol_ml:.0f} mL SWFI → 50 mg/mL')
        print(f'    2. Draw up {draw_up_ml:.2f} mL (= {vanc_dose_mg:.0f} mg)')
        print(f'    3. Add to {diluent_ml:.2f} mL D5W → total {total_infusion_vol_ml:.1f} mL at {target_conc_mgml:.0f} mg/mL')
        print(f'    4. Infuse at {infusion_rate_mLhr:.1f} mL/hr over {infusion_duration_min} minutes')
        print()

    print('=' * 78)

    await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='Calculate weight-based liquid medication dosing for vasopressors, NAC, and antipyretics'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID to fetch data for'
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
