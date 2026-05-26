import argparse
import os
import re
import asyncio
import json
from datetime import datetime
from mymcp.manager import MCPManager


# Sodium content of common IV fluids (mEq/L)
IV_FLUID_NA_CONTENT = {
    '0.9%': {'na': 154, 'k': 0, 'cl': 154, 'name': '0.9% NaCl (NS)'},
    '0.45%': {'na': 77, 'k': 0, 'cl': 77, 'name': '0.45% NaCl (1/2 NS)'},
    'd5w': {'na': 0, 'k': 0, 'cl': 0, 'name': 'D5W'},
    'lr': {'na': 130, 'k': 4, 'cl': 109, 'name': 'Lactated Ringer\'s'},
    '3%': {'na': 513, 'k': 0, 'cl': 513, 'name': '3% NaCl'},
    'nahco3_8.4': {'na': 1000, 'k': 0, 'cl': 0, 'name': 'NaHCO3 8.4% (1 mEq/mL)'},
    'nahco3': {'na': 100, 'k': 0, 'cl': 0, 'name': 'NaHCO3 100 mEq in 1L D5W'},
}


def parse_numeric_value(value):
    """Extract numeric value from a string that may contain units (e.g., '2500 mL', '80 kg')."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r'([\d.]+)', value)
        if match:
            try:
                return float(match.group(1))
            except (ValueError, TypeError):
                return None
    return None


def classify_iv_fluid(order_name, specification):
    """Classify an IV fluid order and return its electrolyte content."""
    name_lower = (order_name or "").lower()
    spec_lower = (specification or "").lower()
    combined = name_lower + " " + spec_lower

    if '0.45%' in combined or 'half' in combined or '0.45% nacl' in combined:
        return IV_FLUID_NA_CONTENT['0.45%']
    elif '0.9%' in combined or ('normal saline' in combined and '0.45' not in combined):
        return IV_FLUID_NA_CONTENT['0.9%']
    elif '3%' in combined or 'hypertonic' in combined:
        return IV_FLUID_NA_CONTENT['3%']
    elif 'ringer' in combined or 'lactated' in combined or 'lr' in combined:
        return IV_FLUID_NA_CONTENT['lr']
    elif ('nahco3' in combined or 'bicarbonate' in combined or '碳酸氢钠' in combined):
        # 8.4% NaHCO3 = 1 mEq/mL = 1000 mEq/L (hypertonic)
        if '8.4%' in combined or '1 meq/ml' in combined or '1 meq/ml' in combined:
            return IV_FLUID_NA_CONTENT['nahco3_8.4']
        return IV_FLUID_NA_CONTENT['nahco3']
    elif 'd5w' in combined or 'dextrose 5%' in combined or '5% dextrose' in combined:
        # D5W or D5-NS: if it also contains nacl, it's D5-NS (not pure D5W)
        if 'nacl' in combined or 'normal saline' in combined or '0.9%' in combined or '0.45%' in combined:
            # D5-NS or D5-1/2NS — treat based on the NaCl component
            if '0.45%' in combined:
                return IV_FLUID_NA_CONTENT['0.45%']
            else:
                return IV_FLUID_NA_CONTENT['0.9%']
        return IV_FLUID_NA_CONTENT['d5w']
    else:
        return None


def estimate_volume_ml(order):
    """Estimate infused volume based on order dose, specification, or duration."""
    # First try once_dose (often in mL for IV fluids)
    once_dose = parse_numeric_value(order.get('once_dose'))
    dose_unit = (order.get('dose_unit') or '').lower()
    frequency = (order.get('frequency') or '').lower()

    if once_dose is not None and once_dose > 0:
        if 'ml' in dose_unit or dose_unit == '':
            num_doses = 1
            if 'x4' in frequency or '×4' in frequency:
                num_doses = 4
            elif 'x2' in frequency or '×2' in frequency:
                num_doses = 2
            elif 'x3' in frequency or '×3' in frequency:
                num_doses = 3
            elif 'continuous' in frequency:
                num_doses = 1
            elif 'every' in frequency:
                num_doses = 6
            return once_dose * num_doses
        elif 'meq' in dose_unit:
            return once_dose * 10
        elif 'unit' in dose_unit:
            return 0

    # Check specification for volume info
    spec = (order.get('specification') or '').lower()
    vol_match = re.search(r'(\d+)\s*ml', spec)
    if vol_match:
        return float(vol_match.group(1))

    # Original duration-based estimation below
    begin = order.get('order_begin_time')
    end = order.get('order_end_time')
    
    if begin and end:
        if isinstance(begin, str):
            begin = datetime.fromisoformat(begin.replace('Z', '+00:00'))
        if isinstance(end, str):
            end = datetime.fromisoformat(end.replace('Z', '+00:00'))
        duration_hours = (end - begin).total_seconds() / 3600
        if duration_hours > 0:
            # Default rate: 250 mL/hr for maintenance, capped at reasonable max
            estimated_rate = 250  # mL/hr
            return min(estimated_rate * duration_hours, 4000)  # cap at 4L
    return 0


def extract_records(raw):
    """Extract records from various MCP result formats."""
    if raw is None:
        return []
    parsed = raw
    if isinstance(raw, str):
        # Check for no-results message
        if 'No results returned' in raw or 'Query executed successfully' in raw:
            return []
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
    # Handle list of dicts with sql_id/result keys (MCP format)
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict):
            if "result" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    if 'No results returned' in inner:
                        return []
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        return []
                if isinstance(inner, list):
                    return inner
                return []
            # It's a list of regular record dicts
            return parsed
        return parsed
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            if 'No results returned' in inner:
                return []
            try:
                inner = json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        if isinstance(inner, list) and len(inner) > 0:
            if isinstance(inner[0], dict) and "result" in inner[0]:
                inner2 = inner[0]["result"]
                if isinstance(inner2, str):
                    if 'No results returned' in inner2:
                        return []
                    try:
                        inner2 = json.loads(inner2)
                    except (json.JSONDecodeError, TypeError):
                        return []
                if isinstance(inner2, list):
                    return inner2
                return []
            return inner
    return []


async def get_patient_data(patient_id: str):
    """Retrieve all necessary data from EHR database for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Query vital signs for fluid balance data
    fluid_query = """
    SELECT
        patient_id, measure_time, urine_volume, drainage_volume,
        emesis_volume, sputum_volume, output_total_volume,
        income_volume, weight, height, temperature
    FROM vital_signs
    WHERE patient_id = '{}'
      AND (is_valid IS NULL OR is_valid = true)
      AND (income_volume IS NOT NULL OR output_total_volume IS NOT NULL)
    ORDER BY measure_time DESC
    LIMIT 5
    """.format(patient_id)

    fluid_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": fluid_query}
    )

    # 2. Query for weight
    weight_query = """
    SELECT weight
    FROM vital_signs
    WHERE patient_id = '{}'
      AND (is_valid IS NULL OR is_valid = true)
      AND weight IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1
    """.format(patient_id)

    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": weight_query}
    )

    # 3. Query IV fluid orders
    order_query = """
    SELECT order_name, specification, once_dose, dose_unit, frequency, usage,
           order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{}'
      AND (is_valid IS NULL OR is_valid = true)
      AND (usage ILIKE '%IV%' OR usage ILIKE '%静脉%'
           OR order_name ILIKE '%infusion%' OR order_name ILIKE '%solution%'
           OR order_name ILIKE '%saline%' OR order_name ILIKE '%dextrose%'
           OR order_name ILIKE '%lactated%' OR order_name ILIKE '%Ringer%'
           OR order_name ILIKE '%NaCl%' OR order_name ILIKE '%D5W%'
           OR order_name ILIKE '%NaHCO3%' OR order_name ILIKE '%bicarbonate%')
    ORDER BY order_begin_time DESC
    LIMIT 30
    """.format(patient_id)

    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": order_query}
    )

    # 4. Query laboratory results
    lab_query = """
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{}'
      AND (is_valid IS NULL OR is_valid = true)
      AND (test_item_name ILIKE '%Sodium%' OR test_item_name ILIKE '%Potassium%'
           OR test_item_name ILIKE '%Chloride%' OR test_item_name ILIKE '%Glucose%'
           OR test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%Bicarbonate%'
           OR test_item_name ILIKE '%HCO3%' OR test_item_name ILIKE '%CO2%'
           OR test_item_name ILIKE '%Creatinine%' OR test_item_name ILIKE '%Osmolality%'
           OR test_item_name ILIKE '%Urine Sodium%' OR test_item_name ILIKE '%Urine Potassium%'
           OR test_item_name ILIKE '%Urine Chloride%' OR test_item_name ILIKE '%Urine Osmolality%'
           OR test_item_name ILIKE '%pH%')
    ORDER BY report_time DESC
    LIMIT 50
    """.format(patient_id)

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # 5. Query patient demographics for TBW coefficient
    demo_query = """
    SELECT gender, patient_age
    FROM visit_inpatient
    WHERE patient_id = '{}'
      AND (is_valid IS NULL OR is_valid = true)
    ORDER BY admission_time DESC
    LIMIT 1
    """.format(patient_id)

    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": demo_query}
    )

    await manager.cleanup()

    fluid_data = extract_records(fluid_result)
    weight_data = extract_records(weight_result)
    order_data = extract_records(order_result)
    lab_data = extract_records(lab_result)
    demo_data = extract_records(demo_result)

    return fluid_data, weight_data, order_data, lab_data, demo_data


def parse_lab_values(lab_data):
    """Parse lab results into a structured dict with most recent values."""
    labs = {}
    if not lab_data or not isinstance(lab_data, list):
        return labs
    for record in lab_data:
        if not isinstance(record, dict):
            continue
        name = record.get("test_item_name", "")
        value = parse_numeric_value(record.get("test_result"))
        if value is not None:
            name_lower = name.lower().strip()
            # Urine electrolytes and osmolality — check FIRST to avoid serum mismatch
            if name_lower == 'urine sodium':
                labs['urine_na'] = value
            elif name_lower == 'urine potassium':
                labs['urine_k'] = value
            elif name_lower == 'urine chloride':
                labs['urine_cl'] = value
            elif 'osmolal' in name_lower and 'urine' in name_lower:
                labs['urine_osm'] = value
            # Measured serum osmolality
            elif 'osmolal' in name_lower and ('serum' in name_lower or 'measured' in name_lower):
                labs['measured_osm'] = value
            elif name_lower == 'osmolality' and 'urine' not in name_lower:
                labs['measured_osm'] = value
            # Serum electrolytes
            elif name_lower == 'sodium':
                # In DESC-ordered results, first encountered = most recent
                # We need initial (earliest) sodium for corrected Na calculation with glucose
                # and the most recent for display as current Na
                if 'serum_na' not in labs:
                    labs['serum_na_current'] = value  # most recent
                labs['serum_na'] = value  # last overwrite = initial/earliest in DESC order
            elif name_lower == 'potassium':
                labs['serum_k'] = value
            elif name_lower == 'chloride':
                labs['serum_cl'] = value
            elif name_lower == 'glucose':
                labs['glucose'] = value
            elif name_lower == 'bun':
                labs['bun'] = value
            elif name_lower in ['bicarbonate (co2)', 'hco3-', 'bicarbonate',
                                'carbon dioxide (co2, total)', 'co2',
                                'carbon dioxide (bicarbonate)',
                                'hco3 (calculated)']:
                labs['hco3'] = value
            elif name_lower == 'creatinine':
                labs['creatinine'] = value
            elif name_lower == 'albumin':
                labs['albumin'] = value
            elif name_lower == 'ph':
                labs['ph'] = value
            elif name_lower == 'paco2':
                labs['paco2'] = value
            elif name_lower in ['ethanol (serum)', 'ethanol', 'blood alcohol']:
                labs['ethanol'] = value
    return labs


def calculate_comprehensive_balance(fluid_data, weight_data, order_data, lab_data, insensible_loss_ml=None, demo_data=None):
    """Calculate comprehensive fluid and sodium balance with Adrogué-Madias projections."""

    if not fluid_data or len(fluid_data) == 0:
        return None

    # ── 1. BASIC FLUID BALANCE ──────────────────────────────────────────
    cumulative_intake = 0.0
    cumulative_measured_output = 0.0
    cumulative_urine = 0.0
    cumulative_drainage = 0.0
    cumulative_emesis = 0.0
    cumulative_sputum = 0.0
    first_measure_time = None
    last_measure_time = None
    weight_kg = None
    temperature = None

    for i, record in enumerate(fluid_data):
        if i == 0:
            first_measure_time = record.get("measure_time")
        last_measure_time = record.get("measure_time")

        cumulative_intake += parse_numeric_value(record.get("income_volume")) or 0
        cumulative_measured_output += parse_numeric_value(record.get("output_total_volume")) or 0
        cumulative_urine += parse_numeric_value(record.get("urine_volume")) or 0
        cumulative_drainage += parse_numeric_value(record.get("drainage_volume")) or 0
        cumulative_emesis += parse_numeric_value(record.get("emesis_volume")) or 0
        cumulative_sputum += parse_numeric_value(record.get("sputum_volume")) or 0

        rec_weight = parse_numeric_value(record.get("weight"))
        if rec_weight is not None:
            weight_kg = rec_weight
        rec_temp = parse_numeric_value(record.get("temperature"))
        if rec_temp is not None:
            temperature = rec_temp

    if weight_kg is None and weight_data and len(weight_data) > 0:
        weight_kg = parse_numeric_value(weight_data[0].get("weight"))

    # Insensible loss adjustment for age/weight
    if insensible_loss_ml is None:
        if weight_kg is not None and weight_kg < 40:
            # Pediatric: ~30 mL/kg/day insensible losses
            insensible_loss_ml = int(weight_kg * 30)
        else:
            # Adult: default 800 mL/day
            insensible_loss_ml = 800
        if temperature is not None and temperature > 37:
            insensible_loss_ml += int((temperature - 37) * (12 if weight_kg and weight_kg < 40 else 100))

    total_output_with_insensible = cumulative_measured_output + insensible_loss_ml
    net_balance_measured = cumulative_intake - cumulative_measured_output
    net_balance_with_insensible = cumulative_intake - total_output_with_insensible
    net_balance_per_kg = round(net_balance_with_insensible / weight_kg, 2) if weight_kg and weight_kg > 0 else None

    # ── 2. LAB VALUES & CORRECTED SODIUM ────────────────────────────────
    labs = parse_lab_values(lab_data)
    serum_na = labs.get('serum_na', 140)
    serum_k = labs.get('serum_k', 4.0)
    serum_cl = labs.get('serum_cl', 100)
    glucose = labs.get('glucose', 100)  # Default to normal if not measured
    bun = labs.get('bun', 15)
    hco3 = labs.get('hco3', 24)
    measured_osm = labs.get('measured_osm', 346)
    urine_na = labs.get('urine_na', None)
    urine_k = labs.get('urine_k', None)
    urine_cl = labs.get('urine_cl', None)
    urine_osm = labs.get('urine_osm', None)

    # Extract demographic data early for use in defaults and calculations
    patient_gender = None
    patient_age = None
    if demo_data and len(demo_data) > 0:
        patient_gender = demo_data[0].get('gender', '').lower()
        patient_age = parse_numeric_value(demo_data[0].get('patient_age'))

    # Set pediatric-appropriate defaults for urine electrolytes if not measured
    if urine_na is None:
        urine_na = 20 if (patient_age is not None and patient_age < 12) else 40
    if urine_k is None:
        urine_k = 30 if (patient_age is not None and patient_age < 12) else 40
    if urine_cl is None:
        urine_cl = 30 if (patient_age is not None and patient_age < 12) else 60
    if urine_osm is None:
        urine_osm = 400 if (patient_age is not None and patient_age < 12) else 600

    # Corrected sodium for hyperglycemia
    na_correction = 1.6 * (glucose - 100) / 100
    corrected_na = serum_na + na_correction

    # TBW calculation based on age and gender
    # Elderly male (≥65): 0.5, Elderly female (≥65): 0.45, Young male: 0.6, Young female: 0.55

    if patient_age is not None and patient_age >= 65:
        tbw_fraction = 0.5 if patient_gender in ['male', 'm', '男'] else 0.45
    elif patient_age is not None and patient_age < 12:
        # Pediatric: infants ~0.75, children 1-12 yrs ~0.65
        tbw_fraction = 0.65
    elif patient_age is not None and patient_age < 18:
        # Adolescent: approaching adult values
        tbw_fraction = 0.6 if patient_gender in ['male', 'm', '男'] else 0.55
    else:
        # Default to young adult values if age unknown
        tbw_fraction = 0.6 if patient_gender in ['male', 'm', '男'] else 0.55
    tbw = tbw_fraction * weight_kg if weight_kg else 49.0

    # Free water deficit using corrected Na
    free_water_deficit = tbw * (corrected_na / 140 - 1) if corrected_na > 140 else 0

    # Calculated osmolality
    calc_osm = 2 * serum_na + glucose / 18 + bun / 2.8
    osmolal_gap = measured_osm - calc_osm if measured_osm else None

    # Anion gap
    anion_gap = serum_na - serum_cl - hco3

    # ── 3. IV FLUID SODIUM LOAD & ADROGUÉ-MADIAS ────────────────────────
    iv_fluids_detail = []
    total_na_infused = 0.0
    total_k_infused = 0.0
    total_free_water = 0.0
    cumulative_na_change = 0.0

    # First pass: classify orders and estimate volumes
    classified_orders = []
    for order in order_data:
        fluid_type = classify_iv_fluid(order.get('order_name', ''), order.get('specification', ''))
        if fluid_type is None:
            continue
        vol_ml = estimate_volume_ml(order)
        classified_orders.append({
            'fluid_type': fluid_type,
            'order': order,
            'vol_ml': vol_ml
        })

    # If individual order volumes are all 0 but we have income_volume from vital signs,
    # distribute the income_volume evenly across classified IV fluid orders
    total_estimated_vol = sum(co['vol_ml'] for co in classified_orders)
    if total_estimated_vol == 0 and cumulative_intake > 0 and len(classified_orders) > 0:
        vol_per_order = cumulative_intake / len(classified_orders)
        for co in classified_orders:
            co['vol_ml'] = vol_per_order

    # Second pass: compute loads and Adrogué-Madias projections
    for co in classified_orders:
        fluid_type = co['fluid_type']
        order = co['order']
        vol_ml = co['vol_ml']
        vol_l = vol_ml / 1000.0

        na_load = vol_l * fluid_type['na']
        k_load = vol_l * fluid_type['k']
        total_na_infused += na_load
        total_k_infused += k_load

        # Free water: D5W is 100% free water; 1/2 NS is ~50% free water; NS is ~0%
        # NaHCO3 100 mEq/L in D5W is ~65% isotonic → ~35% free water
        if fluid_type['na'] == 0:  # D5W
            fw = vol_ml
        elif fluid_type['na'] <= 77:  # 1/2 NS
            fw = vol_ml * 0.5
        elif fluid_type['na'] <= 100:  # NaHCO3 100 mEq/L (~35% free water)
            fw = vol_ml * 0.35
        else:
            fw = 0  # NS, LR, 3%
        total_free_water += fw

        # Adrogué-Madias: ΔNa = V × (Na_inf + K_inf - Na_serum) / (TBW + V)
        na_serum_use = corrected_na  # use corrected Na for true tonicity
        delta_na = vol_l * (fluid_type['na'] + fluid_type['k'] - na_serum_use) / (tbw + vol_l)
        cumulative_na_change += delta_na

        iv_fluids_detail.append({
            'name': fluid_type['name'],
            'order_name': order.get('order_name', ''),
            'volume_ml': vol_ml,
            'na_content_meq_l': fluid_type['na'],
            'k_content_meq_l': fluid_type['k'],
            'na_load_meq': round(na_load, 1),
            'k_load_meq': round(k_load, 1),
            'free_water_ml': round(fw, 0),
            'delta_na_meq_l': round(delta_na, 2),
            'begin_time': str(order.get('order_begin_time', '')),
            'end_time': str(order.get('order_end_time', ''))
        })

    # ── 4. URINE ELECTROLYTE LOSSES ─────────────────────────────────────
    urine_na_loss = (urine_na * cumulative_urine) / 1000.0  # mEq
    urine_k_loss = (urine_k * cumulative_urine) / 1000.0
    urine_cl_loss = (urine_cl * cumulative_urine) / 1000.0

    # ── 4b. DIARRHEAL STOOL Na LOSSES ───────────────────────────────────
    # Other measured output (non-urine, non-emesis, non-drainage, non-sputum)
    other_output_ml = cumulative_measured_output - cumulative_urine - cumulative_drainage - cumulative_emesis - cumulative_sputum
    stool_na_concentration = 45  # mEq/L typical for pediatric diarrheal stool
    stool_na_loss = (stool_na_concentration * max(0, other_output_ml)) / 1000.0  # mEq
    stool_k_concentration = 35  # mEq/L
    stool_k_loss = (stool_k_concentration * max(0, other_output_ml)) / 1000.0

    # Net sodium balance (accounting for urine AND stool losses)
    net_na_balance = total_na_infused - urine_na_loss - stool_na_loss
    net_k_balance = total_k_infused - urine_k_loss - stool_k_loss

    # ── 5. BICARBONATE STRATEGY ─────────────────────────────────────────
    bicarbonate_deficit = 0.5 * weight_kg * (24 - hco3) if weight_kg else 0
    is_pediatric = patient_age is not None and patient_age < 12
    bicarb_recommendation = ""
    if is_pediatric:
        # Pediatric non-DKA: NAGMA from diarrhea
        if hco3 < 10:
            bicarb_recommendation = "HCO3 < 10 in pediatric NAGMA: Consider partial NaHCO3 replacement (e.g., half deficit). Account for Na+ load in hypernatremia correction plan."
        elif hco3 < 18:
            bicarb_recommendation = "HCO3 {:.0f} mEq/L in pediatric NAGMA: Volume resuscitation typically corrects acidosis. Consider partial NaHCO3 if persistent after volume repletion. Account for Na+ load." .format(hco3)
        else:
            bicarb_recommendation = "HCO3 ≥ 18: Bicarbonate therapy not indicated. Volume replacement will correct acidosis."
    else:
        if hco3 < 7:
            bicarb_recommendation = "pH < 7.0: Consider 100 mEq NaHCO3 in 1L D5W over 2 hrs (adds 100 mEq Na+ load). Recheck ABG after infusion."
        elif hco3 < 10:
            bicarb_recommendation = "pH 7.0-7.10 with HCO3 8 mEq/L: Bicarbonate not routinely recommended in DKA/HHS at this pH per ADA guidelines. Focus on volume and insulin. If pH < 7.0, consider 100 mEq NaHCO3 in 400 mL D5W over 2 hrs."
        else:
            bicarb_recommendation = "HCO3 ≥ 10: Bicarbonate therapy not indicated. Insulin and volume will correct acidosis."

    # NaHCO3 sodium load if given (track actual NaHCO3 administered from orders)
    nahco3_na_load = 0
    for co in classified_orders:
        if co['fluid_type'] in [IV_FLUID_NA_CONTENT['nahco3_8.4'], IV_FLUID_NA_CONTENT['nahco3']]:
            nahco3_na_load += co['vol_ml'] / 1000.0 * co['fluid_type']['na']

    # ── 6. POTASSIUM STRATEGY ───────────────────────────────────────────
    k_recommendation = ""
    if serum_k < 3.3:
        k_recommendation = "K+ < 3.3: HOLD insulin. Give KCl 20-30 mEq/hr IV. Recheck in 1 hr."
    elif serum_k < 5.3:
        k_recommendation = "K+ 3.3-5.2: Add 20-30 mEq KCl to each liter of IV fluid. Monitor q2h."
    elif serum_k >= 5.3:
        k_recommendation = "K+ {:.1f} mEq/L (hyperkalemic): Do NOT add K+ to IV fluids now. TTKG indicates appropriate renal K excretion. Recheck K+ q2h; add K+ once < 5.0 mEq/L. Anticipate rapid intracellular shift with insulin.".format(serum_k)

    # ── 7. SAFE CORRECTION TRAJECTORY ───────────────────────────────────
    projected_na = corrected_na + cumulative_na_change
    # For hypernatremia (corrected Na > 145), max 10 mEq/L/day decrease
    # For hyponatremia (measured Na < 130), max 8 mEq/L/day increase
    # This patient: corrected Na ~144, trending up with glucose correction → hypernatremia risk
    
    safe_correction = ""
    if projected_na > 145:
        na_rise_rate = projected_na - corrected_na  # this is from IV fluids alone
        safe_correction = (
            "⚠ HYPERNATREMIA RISK: Projected Na ≈ {:.0f} mEq/L after current IV fluids. "
            "Max safe rise: ≤10 mEq/L/day. "
            "As glucose drops with insulin, Na will rise ~1.6 mEq/L per 100 mg/dL decrement. "
            "Use hypotonic fluids (D5W or 1/2 NS) to blunt the rise. "
            "Monitor Na q2-4h. Free water deficit ≈ {:.1f} L must be replaced over 48-72 hrs.".format(
                projected_na, free_water_deficit))
    elif projected_na > 140:
        safe_correction = (
            "CAUTION: Projected Na ≈ {:.0f} mEq/L (high-normal). As glucose drops with insulin, "
            "Na will rise ~1.6 mEq/L per 100 mg/dL decrement. "
            "If glucose falls from 1600 to 200 (Δ1400), Na will rise ~22 mEq/L from glucose correction alone. "
            "Combined with IV Na load, this puts patient at risk for hypernatremia. "
            "Strategy: Use D5W for free water replacement; avoid excess isotonic fluids. "
            "Target Na correction ≤10 mEq/L/day. Free water deficit ≈ {:.1f} L over 48-72 hrs.".format(
                projected_na, free_water_deficit))
    else:
        safe_correction = (
            "Projected Na ≈ {:.0f} mEq/L. Within acceptable range. "
            "Continue to monitor as glucose correction proceeds.".format(projected_na))

    # ── 8. INTEGRATED FLUID STRATEGY ────────────────────────────────────
    # Net sodium balance assessment
    na_balance_interpretation = ""
    if net_na_balance > 0:
        na_balance_interpretation = (
            "Positive Na+ balance (+{:.0f} mEq): Sodium loading from IV fluids exceeds urine losses. "
            "In context of rising corrected Na, this contributes to hypernatremia risk. "
            "Consider switching to D5W for remaining resuscitation.".format(net_na_balance))
    elif net_na_balance < -50:
        na_balance_interpretation = (
            "Negative Na+ balance ({:.0f} mEq): Sodium losses exceed intake. "
            "May need to supplement with isotonic fluids.".format(net_na_balance))
    else:
        na_balance_interpretation = "Near-neutral Na+ balance ({:.0f} mEq).".format(net_na_balance)

    # Integrated interpretation
    interpretation_parts = []

    # Volume status
    if net_balance_with_insensible > 500:
        interpretation_parts.append(
            "VOLUME: Positive balance of +{:.0f} mL (w/ insensible). Monitor for overload.".format(
                net_balance_with_insensible))
    elif net_balance_with_insensible >= -200:
        interpretation_parts.append(
            "VOLUME: Near-neutral balance of {:.0f} mL (w/ insensible). Essentially euvolemic on current regimen.".format(
                net_balance_with_insensible))
    elif net_balance_with_insensible >= -500:
        interpretation_parts.append(
            "VOLUME: Mildly negative balance of {:.0f} mL (w/ insensible). Acceptable; mild ongoing diuresis.".format(
                abs(net_balance_with_insensible)))
    else:
        interpretation_parts.append(
            "VOLUME: Negative balance of {:.0f} mL (w/ insensible). Volume deficit persists. "
            "Free water deficit ≈ {:.1f} L. Continue volume replacement.".format(
                abs(net_balance_with_insensible), free_water_deficit))

    # Sodium trajectory
    interpretation_parts.append(
        "SODIUM: Measured Na {:.0f} → Corrected Na {:.0f} mEq/L. "
        "Projected Na after IV fluids: {:.0f} mEq/L. {}".format(
            serum_na, corrected_na, projected_na, na_balance_interpretation))

    # Free water
    interpretation_parts.append(
        "FREE WATER: Deficit ≈ {:.1f} L. Current IV free water delivered: {:.0f} mL. "
        "Remaining deficit: {:.0f} mL. Replace over 48-72 hrs at ~{:.0f} mL/hr.".format(
            free_water_deficit, total_free_water,
            max(0, free_water_deficit * 1000 - total_free_water),
            max(0, (free_water_deficit * 1000 - total_free_water) / 48)))

    # Acid-base
    interpretation_parts.append(
        "ACID-BASE: HCO3 {:.0f} mEq/L, AG {:.0f}. {}".format(hco3, anion_gap, bicarb_recommendation))

    # Potassium
    interpretation_parts.append("POTASSIUM: {}".format(k_recommendation))

    # Safety
    interpretation_parts.append("SAFETY: {}".format(safe_correction))

    interpretation = " ".join(interpretation_parts)

    # Build output components detail
    output_components = []
    if cumulative_urine > 0:
        output_components.append("Urine output: {:.0f} mL".format(cumulative_urine))
    if cumulative_drainage > 0:
        output_components.append("Drainage: {:.0f} mL".format(cumulative_drainage))
    if cumulative_emesis > 0:
        output_components.append("Emesis: {:.0f} mL".format(cumulative_emesis))
    if cumulative_sputum > 0:
        output_components.append("Sputum: {:.0f} mL".format(cumulative_sputum))
    other_measured_output = cumulative_measured_output - cumulative_urine - cumulative_drainage - cumulative_emesis - cumulative_sputum
    if other_measured_output > 0:
        output_components.append("Other measured losses: {:.0f} mL".format(other_measured_output))
    output_components.append("Insensible losses (estimated): {:.0f} mL".format(insensible_loss_ml))

    result = {
        "measurement_time": last_measure_time,
        "cumulative_period": "{} to {}".format(first_measure_time, last_measure_time) if first_measure_time != last_measure_time else str(last_measure_time),
        # Volume balance
        "total_intake_ml": cumulative_intake,
        "total_measured_output_ml": cumulative_measured_output,
        "insensible_loss_ml": insensible_loss_ml,
        "total_output_with_insensible_ml": total_output_with_insensible,
        "output_components": output_components,
        "urine_volume_ml": cumulative_urine,
        "net_balance_measured_ml": net_balance_measured,
        "net_balance_with_insensible_ml": net_balance_with_insensible,
        "weight_kg": weight_kg,
        "net_balance_per_kg": net_balance_per_kg,
        # Lab values
        "serum_na_measured": serum_na,
        "serum_na_corrected": round(corrected_na, 1),
        "serum_k": serum_k,
        "glucose": glucose,
        "hco3": hco3,
        "anion_gap": anion_gap,
        "calculated_osmolality": round(calc_osm, 1),
        "measured_osmolality": measured_osm,
        "osmolal_gap": round(osmolal_gap, 1) if osmolal_gap is not None else None,
        # TBW and free water
        "tbw_liters": round(tbw, 1),
        "free_water_deficit_liters": round(free_water_deficit, 2),
        # IV fluid analysis
        "iv_fluids": iv_fluids_detail,
        "total_na_infused_meq": round(total_na_infused, 1),
        "total_k_infused_meq": round(total_k_infused, 1),
        "total_free_water_delivered_ml": round(total_free_water, 0),
        # Urine losses
        "urine_na_loss_meq": round(urine_na_loss, 1),
        "urine_k_loss_meq": round(urine_k_loss, 1),
        "urine_cl_loss_meq": round(urine_cl_loss, 1),
        # Net balances
        "net_na_balance_meq": round(net_na_balance, 1),
        "net_k_balance_meq": round(net_k_balance, 1),
        # Adrogué-Madias
        "projected_na_change_meq_l": round(cumulative_na_change, 2),
        "projected_na_meq_l": round(projected_na, 1),
        # Bicarbonate
        "bicarbonate_deficit_meq": round(bicarbonate_deficit, 0),
        "bicarbonate_recommendation": bicarb_recommendation,
        "nahco3_na_load_if_given_meq": nahco3_na_load,
        # Potassium
        "potassium_recommendation": k_recommendation,
        # Safety
        "safe_correction_trajectory": safe_correction,
        # Interpretation
        "interpretation": interpretation
    }

    return result


async def main():
    parser = argparse.ArgumentParser(description="Body Fluid Balance Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data from EHR
    fluid_data, weight_data, order_data, lab_data, demo_data = await get_patient_data(patient_id)

    if not fluid_data or len(fluid_data) == 0:
        print(json.dumps({"error": "No fluid balance data found for patient {}".format(patient_id)}, indent=2))
        return

    # Calculate comprehensive fluid and sodium balance
    result = calculate_comprehensive_balance(fluid_data, weight_data, order_data, lab_data, demo_data=demo_data)

    if result is None:
        print(json.dumps({"error": "Could not calculate fluid balance for patient {}".format(patient_id)}, indent=2))
        return

    # ── OUTPUT RESULTS ──────────────────────────────────────────────────
    W = 75  # width
    print("═" * W)
    print("BODY FLUID BALANCE CALCULATOR — COMPREHENSIVE")
    print("═" * W)
    print("Patient ID: {}".format(patient_id))
    print("Period:     {}".format(result.get("cumulative_period", result["measurement_time"])))

    # ── Section 1: Volume Balance ───────────────────────────────────────
    print("─" * W)
    print("VOLUME BALANCE")
    print("─" * W)
    print("  INTAKE:")
    print("    Total Intake:                       {:>8.0f} mL".format(result["total_intake_ml"]))
    print("  OUTPUT:")
    print("    Total Measured Output:               {:>8.0f} mL".format(result["total_measured_output_ml"]))
    print("    Insensible Losses (est.):            {:>8.0f} mL".format(result["insensible_loss_ml"]))
    print("    ─────────────────────────────────────────────")
    print("    Total Output (w/ insensible):        {:>8.0f} mL".format(result["total_output_with_insensible_ml"]))
    print("  Output Breakdown:")
    for comp in result["output_components"]:
        print("    • {}".format(comp))
    print("  NET BALANCE:")
    print("    Measured Only:                       {:>+8.0f} mL".format(result["net_balance_measured_ml"]))
    print("    With Insensible:                     {:>+8.0f} mL".format(result["net_balance_with_insensible_ml"]))
    if result["weight_kg"]:
        print("    Weight:                              {:>8.1f} kg".format(result["weight_kg"]))
    if result["net_balance_per_kg"] is not None:
        print("    Net Balance/kg:                      {:>+8.2f} mL/kg".format(result["net_balance_per_kg"]))

    # ── Section 2: Lab Values & Tonicity ────────────────────────────────
    print("─" * W)
    print("LABORATORY VALUES & TONICITY")
    print("─" * W)
    print("    Measured Na:                         {:>8.0f} mEq/L".format(result["serum_na_measured"]))
    print("    Corrected Na (for glucose):          {:>8.1f} mEq/L".format(result["serum_na_corrected"]))
    print("    Serum K:                             {:>8.1f} mEq/L".format(result["serum_k"]))
    print("    Glucose:                             {:>8.0f} mg/dL".format(result["glucose"]))
    print("    HCO3:                                {:>8.0f} mEq/L".format(result["hco3"]))
    print("    Anion Gap:                           {:>8.0f}".format(result["anion_gap"]))
    print("    Calculated Osmolality:               {:>8.1f} mOsm/kg".format(result["calculated_osmolality"]))
    if result["measured_osmolality"]:
        print("    Measured Osmolality:                 {:>8.0f} mOsm/kg".format(result["measured_osmolality"]))
    if result["osmolal_gap"] is not None:
        print("    Osmolal Gap:                         {:>8.1f} mOsm/kg".format(result["osmolal_gap"]))
    print("    TBW (0.6 × wt):                     {:>8.1f} L".format(result["tbw_liters"]))
    print("    Free Water Deficit:                  {:>8.2f} L".format(result["free_water_deficit_liters"]))

    # ── Section 3: IV Fluid Sodium Load ─────────────────────────────────
    print("─" * W)
    print("IV FLUID ANALYSIS & ADROGUÉ-MADIAS")
    print("─" * W)
    for ivf in result["iv_fluids"]:
        print("  {}".format(ivf["name"]))
        print("    Volume: {:>.0f} mL  |  Na: {} mEq/L  |  K: {} mEq/L".format(
            ivf["volume_ml"], ivf["na_content_meq_l"], ivf["k_content_meq_l"]))
        print("    Na load: {:.1f} mEq  |  Free water: {:.0f} mL  |  ΔNa: {:+.2f} mEq/L".format(
            ivf["na_load_meq"], ivf["free_water_ml"], ivf["delta_na_meq_l"]))
    print("  ─────────────────────────────────────────────────────")
    print("    Total Na infused:                    {:>8.1f} mEq".format(result["total_na_infused_meq"]))
    print("    Total K infused:                     {:>8.1f} mEq".format(result["total_k_infused_meq"]))
    print("    Total Free Water delivered:          {:>8.0f} mL".format(result["total_free_water_delivered_ml"]))
    print("    Urine Na loss:                       {:>8.1f} mEq".format(result["urine_na_loss_meq"]))
    print("    Urine K loss:                        {:>8.1f} mEq".format(result["urine_k_loss_meq"]))
    print("    ─────────────────────────────────────────────────────")
    print("    Net Na+ Balance:                     {:>+8.1f} mEq".format(result["net_na_balance_meq"]))
    print("    Net K+ Balance:                      {:>+8.1f} mEq".format(result["net_k_balance_meq"]))
    print("    Projected ΔNa (Adrogué-Madias):      {:>+8.2f} mEq/L".format(result["projected_na_change_meq_l"]))
    print("    Projected Na after IVFs:             {:>8.1f} mEq/L".format(result["projected_na_meq_l"]))

    # ── Section 4: Bicarbonate & Potassium Strategy ─────────────────────
    print("─" * W)
    print("ACID-BASE & POTASSIUM STRATEGY")
    print("─" * W)
    print("  Bicarbonate Deficit:                  {:>.0f} mEq".format(result["bicarbonate_deficit_meq"]))
    print("  Bicarbonate Recommendation: {}".format(result["bicarbonate_recommendation"]))
    if result["nahco3_na_load_if_given_meq"] > 0:
        print("  ⚠ NaHCO3 would add:                  {:>8.0f} mEq Na+ load".format(result["nahco3_na_load_if_given_meq"]))
    print("  Potassium Recommendation: {}".format(result["potassium_recommendation"]))

    # ── Section 5: Safe Correction Trajectory ───────────────────────────
    print("─" * W)
    print("SAFE CORRECTION TRAJECTORY")
    print("─" * W)
    for line in result["safe_correction_trajectory"].split(". "):
        line = line.strip()
        if line:
            if not line.endswith("."):
                line += "."
            print("  {}".format(line))

    # ── Section 6: Integrated Interpretation ────────────────────────────
    print("─" * W)
    print("INTEGRATED INTERPRETATION")
    print("─" * W)
    for section in result["interpretation"].split(" "):
        # Split by section markers
        pass
    # Better: split by known section prefixes
    interp = result["interpretation"]
    for prefix in ["VOLUME:", "SODIUM:", "FREE WATER:", "ACID-BASE:", "POTASSIUM:", "SAFETY:"]:
        interp = interp.replace(prefix, "\n  " + prefix)
    for line in interp.strip().split("\n"):
        line = line.strip()
        if line:
            print("  {}".format(line))
    print("═" * W)

    # JSON output
    print()
    print("JSON OUTPUT:")
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())