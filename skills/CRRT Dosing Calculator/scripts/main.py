#!/usr/bin/env python3
"""
CRRT Dosing Calculator

Calculates CRRT effluent delivery rate and net fluid removal strategy
for patients requiring continuous renal replacement therapy.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL query result from MCP into a list of row dicts."""
    if raw_result is None:
        return []
    # If it's a string, try to parse as JSON
    if isinstance(raw_result, str):
        try:
            raw_result = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    # Expected format: [{'sql_id': 0, 'result': [...]}, ...]
    if isinstance(raw_result, list) and len(raw_result) > 0:
        first = raw_result[0]
        if isinstance(first, dict) and 'result' in first:
            rows = first['result']
            if isinstance(rows, list):
                return rows
            if isinstance(rows, str):
                try:
                    return json.loads(rows)
                except (json.JSONDecodeError, TypeError):
                    return []
        # Might already be a list of row dicts
        return raw_result
    if isinstance(raw_result, dict) and 'result' in raw_result:
        rows = raw_result['result']
        if isinstance(rows, list):
            return rows
        if isinstance(rows, str):
            try:
                return json.loads(rows)
            except (json.JSONDecodeError, TypeError):
                return []
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from the EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Query vital signs
        vs_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT weight, systolic_pressure, diastolic_pressure,
                       urine_volume, output_total_volume, income_volume, heart_rate
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true AND weight IS NOT NULL
                ORDER BY measure_time DESC LIMIT 1
                """
            }
        )
        vs_rows = parse_sql_result(vs_raw)
        vs_data = vs_rows[0] if vs_rows else {}

        # 2. Query lab results
        lab_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND test_item_name IN ('Creatinine', 'Creatinine, Serum',
                                         'Potassium', 'Sodium',
                                         'Platelets', 'Total Bilirubin', 'Glucose',
                                         'BUN', 'Blood Urea Nitrogen (BUN)',
                                         'Measured serum osmolality',
                                         'Bicarbonate', 'CO2 (Bicarbonate)',
                                         'pH', 'Chloride', 'Lactate',
                                         'Ethylene Glycol, Serum', 'Ethylene glycol',
                                         'Osmolality, Serum', 'Osmolality (measured)',
                                         'Bicarbonate (CO2)', 'Albumin', 'Albumin, Serum',
                                         'Methanol (serum)', 'Ethanol (serum)',
                                         'Methanol', 'Methanol, Serum', 'Ethylene Glycol', 'Measured Osmolality',
                                         'Creatine kinase (CK), total',
                                         'Calcium', 'Phosphorus',
                                         'Osmolality, serum', 'Osmolality, urine',
                                         'Potassium, urine', 'Creatinine, urine', 'Creatinine, Urine',
                                         'Urea nitrogen, urine', 'Urea, Urine',
                                         'Cystatin C, Serum', 'Phenytoin, Total')
                ORDER BY report_time DESC
                """
            }
        )
        lab_rows = parse_sql_result(lab_raw)
        labs = {}
        lab_units = {}
        for item in lab_rows:
            name = item.get("test_item_name", "").strip()
            value = item.get("test_result", "")
            unit = item.get("unit", "")
            if name not in labs:  # Keep first (most recent) value only
                try:
                    labs[name] = float(value)
                except (ValueError, TypeError):
                    labs[name] = value
                if unit:
                    lab_units[name] = unit.strip().lower()

        # Normalize alternate lab names to canonical keys
        lab_aliases = {
            "CO2 (Bicarbonate)": "Bicarbonate",
            "Bicarbonate (CO2)": "Bicarbonate",
            "Blood Urea Nitrogen (BUN)": "BUN",
            "Osmolality, serum": "Osmolality, Serum",
            "Measured Osmolality": "Osmolality, Serum",
            "Measured serum osmolality": "Osmolality, Serum",
            "Creatine kinase (CK), total": "CK",
            "Potassium, urine": "Urine Potassium",
            "Creatinine, urine": "Urine Creatinine",
            "Urea nitrogen, urine": "Urine Urea Nitrogen",
            "Osmolality, urine": "Urine Osmolality",
            "Creatinine, Serum": "Creatinine",
            "Albumin, Serum": "Albumin",
            "Urea, Urine": "Urine Urea Nitrogen",
            "Ethylene glycol": "Ethylene Glycol",
            "Osmolality (measured)": "Osmolality, Serum",
            "Cystatin C, Serum": "Cystatin C",
            "Phenytoin, Total": "Phenytoin",
            "Methanol, Serum": "Methanol",
        }
        for alias, canonical in lab_aliases.items():
            if alias in labs and canonical not in labs:
                labs[canonical] = labs[alias]
                if alias in lab_units:
                    lab_units[canonical] = lab_units[alias]

        # 3. Query vasopressor orders
        med_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, once_dose, dose_unit, frequency, order_state_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (order_name ILIKE '%norepinephrine%'
                    OR order_name ILIKE '%vasopress%'
                    OR order_name ILIKE '%dopamine%'
                    OR order_name ILIKE '%epinephrine%'
                    OR order_name ILIKE '%phenylephrine%')
                ORDER BY order_begin_time DESC LIMIT 5
                """
            }
        )
        med_rows = parse_sql_result(med_raw)

        # 4. Query CRRT orders
        crrt_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, frequency, usage
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (order_name ILIKE '%CRRT%' OR order_name ILIKE '%dialysis%'
                       OR order_name ILIKE '%hemofiltr%' OR order_name ILIKE '%CVVH%'
                       OR order_name ILIKE '%renal replacement%')
                ORDER BY order_begin_time DESC LIMIT 5
                """
            }
        )
        crrt_rows = parse_sql_result(crrt_raw)

        # 5. Query ALL medication orders (for vancomycin, carboplatin, paclitaxel, etc.)
        all_meds_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, once_dose, dose_unit, frequency, usage, order_state_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (order_name ILIKE '%vancomycin%'
                    OR order_name ILIKE '%carboplatin%'
                    OR order_name ILIKE '%paclitaxel%'
                    OR order_name ILIKE '%norepinephrine%'
                    OR order_name ILIKE '%vasopress%'
                    OR order_name ILIKE '%dopamine%'
                    OR order_name ILIKE '%epinephrine%'
                    OR order_name ILIKE '%phenylephrine%')
                ORDER BY order_begin_time DESC LIMIT 20
                """
            }
        )
        all_meds_rows = parse_sql_result(all_meds_raw)

        # 6. Query diagnostic records for severity assessment
        dx_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, main_flag
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC LIMIT 10
                """
            }
        )
        dx_rows = parse_sql_result(dx_raw)

    finally:
        await manager.cleanup()

    return {
        "vital_signs": vs_data,
        "labs": labs,
        "lab_units": lab_units,
        "medications": med_rows,
        "all_orders": all_meds_rows,
        "crrt_orders": crrt_rows,
        "diagnoses": dx_rows
    }


def safe_float(val, default=0.0):
    """Safely convert a value to float, stripping units if present."""
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        pass
    # Try extracting the leading numeric portion from strings like '82.6 kg', '360 mL/24h'
    if isinstance(val, str):
        import re
        match = re.match(r'^\s*([0-9]*\.?[0-9]+)', val.strip())
        if match:
            try:
                return float(match.group(1))
            except (ValueError, TypeError):
                pass
    return default


def classify_hemodynamic_stability(map_val, ne_dose, has_sepsis=False,
                                   shock_index=None,
                                   has_hemodynamic_instability=False):
    """
    Classify hemodynamic stability to guide net UF rate.
    
    Categories based on MAP and vasopressor requirements:
    - Stable: MAP >=65, no vasopressors
    - Moderately unstable: MAP 55-65, low-dose vasopressors (NE <=0.1 mcg/kg/min)
    - Unstable: MAP <55 and/or high-dose vasopressors (NE >0.1 mcg/kg/min)
    """
    # Shock index >1.0 or explicit hemodynamic instability dx -> Unstable
    is_unstable_by_shock = shock_index is not None and shock_index > 1.0
    is_moderate_by_shock = shock_index is not None and 0.9 <= shock_index <= 1.0

    if is_unstable_by_shock or has_hemodynamic_instability:
        parts = []
        if is_unstable_by_shock:
            parts.append(f"Shock index {shock_index:.2f}")
        if has_hemodynamic_instability:
            parts.append("diagnosed hemodynamic instability")
        if map_val is not None:
            parts.append(f"MAP {map_val:.0f} mmHg")
        return {
            "category": "Unstable",
            "max_net_uf_rate_ml_h": 100,
            "recommended_net_uf_rate_ml_h": 50,
            "rationale": f"{'; '.join(parts)} — hemodynamically unstable; CRRT preferred over IHD"
        }
    elif (map_val is not None and map_val >= 65 and ne_dose == 0
          and not has_sepsis and not is_moderate_by_shock):
        si_text = f", shock index {shock_index:.2f}" if shock_index else ""
        return {
            "category": "Stable",
            "max_net_uf_rate_ml_h": 300,
            "recommended_net_uf_rate_ml_h": 200,
            "rationale": f"MAP {map_val:.0f} mmHg{si_text}, no vasopressors — hemodynamically stable"
        }
    elif (map_val is not None and map_val >= 55
          and (ne_dose <= 0.1 or (map_val < 75 and has_sepsis)
               or is_moderate_by_shock)):
        parts = [f"MAP {map_val:.0f} mmHg"]
        if shock_index:
            parts.append(f"shock index {shock_index:.2f}")
        if has_sepsis:
            parts.append("sepsis")
        if ne_dose > 0:
            parts.append(f"low-dose NE ({ne_dose} mcg/kg/min)")
        return {
            "category": "Moderately Unstable",
            "max_net_uf_rate_ml_h": 200,
            "recommended_net_uf_rate_ml_h": 100,
            "rationale": f"{'; '.join(parts)} — moderately unstable"
        }
    else:
        parts = []
        if map_val is not None:
            parts.append(f"MAP {map_val:.0f} mmHg")
        else:
            parts.append("MAP N/A")
        if shock_index:
            parts.append(f"shock index {shock_index:.2f}")
        if has_sepsis:
            parts.append("sepsis")
        parts.append(f"norepinephrine {ne_dose} mcg/kg/min")
        return {
            "category": "Unstable",
            "max_net_uf_rate_ml_h": 100,
            "recommended_net_uf_rate_ml_h": 50,
            "rationale": f"{'; '.join(parts)} — hemodynamically unstable"
        }


def calculate_crrt_dosing(patient_data: dict) -> dict:
    """
    Calculate CRRT dosing parameters based on KDIGO guidelines.
    
    Key calculations:
    1. Effluent delivery rate for solute clearance (mL/kg/h)
    2. Total effluent flow rate (mL/h)
    3. Net fluid removal strategy based on hemodynamic stability
    4. Estimated time to achieve euvolemia
    """
    vs = patient_data.get("vital_signs", {})
    labs = patient_data.get("labs", {})
    meds = patient_data.get("medications", [])
    crrt_orders = patient_data.get("crrt_orders", [])
    diagnoses = patient_data.get("diagnoses", [])

    # === Extract patient parameters ===
    weight = safe_float(vs.get("weight"), 80.0)
    sbp = safe_float(vs.get("systolic_pressure"))
    dbp = safe_float(vs.get("diastolic_pressure"))
    # Estimate DBP if missing (assume ~60% of SBP as rough estimate)
    if dbp == 0 and sbp > 0:
        dbp = sbp * 0.6
    map_val = dbp + (sbp - dbp) / 3.0 if sbp > 0 and dbp > 0 else None
    
    urine_output_24h = safe_float(vs.get("urine_volume"))
    total_output_24h = safe_float(vs.get("output_total_volume"))
    intake_24h = safe_float(vs.get("income_volume"))

    uo_rate_ml_kg_h = urine_output_24h / weight / 24.0 if weight > 0 else 0
    net_balance_24h = intake_24h - total_output_24h
    
    # === Lab values ===
    creatinine = labs.get("Creatinine")
    potassium = labs.get("Potassium")
    sodium = labs.get("Sodium")
    glucose = labs.get("Glucose")
    bun = labs.get("BUN")
    platelets = labs.get("Platelets")
    bilirubin = labs.get("Total Bilirubin")
    ck = labs.get("CK")
    calcium = labs.get("Calcium")
    phosphorus = labs.get("Phosphorus")

    # === Sodium correction for hyperglycemia ===
    # Corrected Na+ = measured Na+ + 1.6 * ((glucose - 100) / 100)
    corrected_sodium = None
    if sodium is not None and glucose is not None and glucose > 100:
        corrected_sodium = sodium + 1.6 * ((glucose - 100) / 100)
    elif sodium is not None:
        corrected_sodium = sodium

    # === Hyponatremia severity assessment ===
    has_hyponatremia = corrected_sodium is not None and corrected_sodium < 130
    has_severe_hyponatremia = corrected_sodium is not None and corrected_sodium < 120
    # Total body water for Na correction calculations
    tbw_l = weight * 0.6  # 0.6 L/kg for men; could adjust for age/gender

    # === Parse diagnoses for severity assessment ===
    dx_names = [d.get("diagnosis_name", "").lower() for d in diagnoses if d.get("diagnosis_name")]
    has_sepsis = any("sepsis" in dn for dn in dx_names)
    has_hypernatremia = any("hypernatremia" in dn for dn in dx_names)
    has_aki = any(("acute kidney" in dn or "aki" in dn or "renal failure" in dn) for dn in dx_names)
    has_oliguria = any(("oliguria" in dn or "anuria" in dn) for dn in dx_names)
    has_toxic_alcohol = any(("ethylene glycol" in dn or "methanol" in dn or "toxic alcohol" in dn or "toxic effect" in dn) for dn in dx_names)
    has_rhabdomyolysis = any(("rhabdomyolysis" in dn or "crush" in dn) for dn in dx_names)

    # === Lab-based severity flags ===
    bicarbonate = labs.get("Bicarbonate")
    ph = labs.get("pH")
    lactate = labs.get("Lactate")
    has_severe_acidemia = (ph is not None and ph < 7.20) or (bicarbonate is not None and bicarbonate < 10)
    has_severe_lactic_acidosis = lactate is not None and lactate > 5

    # === Determine vasopressor dose ===
    ne_dose = 0.0
    for med in meds:
        name = (med.get("order_name", "") or "").lower()
        state = med.get("order_state_name", "")
        if "norepinephrine" in name and state == "Active":
            ne_dose = safe_float(med.get("once_dose"), 0.0)

    # === Determine CRRT mode ===
    crrt_mode = "CVVHDF"  # default: most versatile for septic AKI
    if crrt_orders:
        order_name = (crrt_orders[0].get("order_name", "") or "").upper()
        if "CVVHDF" in order_name:
            crrt_mode = "CVVHDF"
        elif "CVVHD" in order_name:
            crrt_mode = "CVVHD"
        elif "CVVH" in order_name:
            crrt_mode = "CVVH"

    # ==========================================================
    # CALCULATION 1: Effluent Delivery Rate (Solute Clearance)
    # ==========================================================
    # KDIGO recommendation: delivered dose 20–25 mL/kg/h
    # Account for ~15% downtime (circuit changes, alarms, procedures)
    # Prescribed = Target / (1 - downtime_fraction)
    
    # For septic shock with severe AKI, target upper end of KDIGO range
    target_delivered_dose = 25.0  # mL/kg/h
    
    # Check for severity factors suggesting higher dose
    severity_factors = 0
    if map_val is not None and map_val < 65:
        severity_factors += 1  # hemodynamic instability
    if creatinine is not None and creatinine > 3.5:
        severity_factors += 1  # severe AKI
    if potassium is not None and (potassium > 5.5 or potassium < 3.5):
        severity_factors += 1  # significant electrolyte derangement
    if urine_output_24h < 400 or (weight > 0 and urine_output_24h / weight / 24.0 < 0.5):
        severity_factors += 1  # oliguria (<0.5 mL/kg/h or <400 mL/24h)
    if has_aki:
        severity_factors += 1  # AKI — renal support needed
    if has_sepsis:
        severity_factors += 1  # sepsis — catabolic state
    if corrected_sodium is not None and corrected_sodium > 150:
        severity_factors += 1  # true hypernatremia requiring controlled correction
    if glucose is not None and glucose > 400:
        severity_factors += 1  # severe hyperglycemia (HHS)

    if has_toxic_alcohol:
        severity_factors += 2  # toxic alcohol poisoning requires aggressive clearance
    if has_rhabdomyolysis and ck is not None and ck > 10000:
        severity_factors += 1  # severe rhabdomyolysis with massive myoglobin load
    if has_severe_acidemia:
        severity_factors += 1  # severe metabolic acidemia
    if has_severe_lactic_acidosis:
        severity_factors += 1  # severe lactic acidosis

    if severity_factors >= 3 or has_toxic_alcohol:
        target_delivered_dose = 25.0  # Upper end of KDIGO
        severity_tags = []
        if has_toxic_alcohol:
            severity_tags.append("toxic alcohol poisoning")
        if has_severe_acidemia:
            severity_tags.append("severe acidemia")
        if has_sepsis:
            severity_tags.append("sepsis")
        if map_val is not None and map_val < 65:
            severity_tags.append("hemodynamic instability")
        if has_oliguria:
            severity_tags.append("oliguria")
        if has_aki:
            severity_tags.append("AKI")
        dose_rationale = f"High severity ({', '.join(severity_tags)}) — targeting upper KDIGO range for maximal toxin clearance"
    elif severity_factors >= 2 and (has_sepsis or has_aki or has_oliguria):
        # 2+ factors including sepsis/AKI/oliguria warrants upper KDIGO
        target_delivered_dose = 25.0  # Upper end of KDIGO
        severity_tags = []
        if has_sepsis:
            severity_tags.append("sepsis")
        if has_aki:
            severity_tags.append("AKI")
        if has_oliguria:
            severity_tags.append("oliguria")
        if map_val is not None and map_val < 70:
            severity_tags.append("borderline hemodynamics")
        dose_rationale = f"Moderate-high severity ({', '.join(severity_tags)}) — targeting upper KDIGO range for adequate clearance"
    else:
        target_delivered_dose = 22.0  # Mid-range
        dose_rationale = "Standard severity — targeting mid-KDIGO range"

    # Prescribed dose (accounting for downtime)
    downtime_fraction = 0.15
    prescribed_dose = target_delivered_dose / (1.0 - downtime_fraction)  # ~29.4 for 25 target
    
    # Total effluent flow
    total_effluent_ml_h = prescribed_dose * weight
    daily_effluent_l = total_effluent_ml_h * 24 / 1000.0
    
    # Estimated actual delivered dose
    estimated_delivered = prescribed_dose * (1.0 - downtime_fraction)

    # === Shock index and hemodynamic instability ===
    heart_rate = safe_float(vs.get("heart_rate"))
    shock_index = heart_rate / sbp if sbp > 0 and heart_rate > 0 else None
    has_hemodynamic_instability = any("hypotension" in dn or "hemodynamic instability" in dn for dn in dx_names)

    # ==========================================================
    # CALCULATION 2: Hemodynamic Stability Classification
    # ==========================================================
    hemodynamic = classify_hemodynamic_stability(map_val, ne_dose, has_sepsis,
                                                  shock_index=shock_index,
                                                  has_hemodynamic_instability=has_hemodynamic_instability)

    # ==========================================================
    # CALCULATION 3: Net Fluid Removal Strategy
    # ==========================================================
    # Account for insensible losses (~500 mL/day from respiratory/skin)
    insensible_losses_ml = 500.0
    gross_positive_balance = net_balance_24h
    net_fluid_to_remove = max(0, gross_positive_balance - insensible_losses_ml)
    
    # Fluid overload as % body weight
    # Convert mL to L for %BW calculation (weight in kg ≈ L)
    pct_fluid_overload = (gross_positive_balance / 1000.0 / weight) * 100 if weight > 0 else 0
    
    # Use hemodynamic classification to determine safe UF rate
    rec_uf_rate = hemodynamic["recommended_net_uf_rate_ml_h"]
    max_uf_rate = hemodynamic["max_net_uf_rate_ml_h"]
    
    # Adjust for severe fluid overload (>10% body weight)
    if pct_fluid_overload > 10:
        # Can be slightly more aggressive if tolerated
        adjusted_uf = min(max_uf_rate, rec_uf_rate + 50)
        adjustment_note = f"Severe fluid overload ({pct_fluid_overload:.1f}% BW) — adjusted UF rate upward to {adjusted_uf} mL/h within safety limits"
        rec_uf_rate = adjusted_uf
    else:
        adjustment_note = None
    
    # Estimated correction time
    est_correction_hours = net_fluid_to_remove / rec_uf_rate if rec_uf_rate > 0 else float('inf')

    # ==========================================================
    # CALCULATION 4: Hyponatremia-Safe Dialysate Sodium
    # ==========================================================
    # For severe hyponatremia (Na < 130), using standard dialysate Na 140
    # risks overly rapid correction → osmotic demyelination syndrome.
    # Safe correction: ≤6-8 mEq/L in 24h for chronic/severe hyponatremia
    #
    # Sodium mass balance during CRRT (simplified first-order model):
    #   ΔNa/Δt (mEq/L/h) ≈ (Dialysate_Na - Serum_Na) × Effluent_rate / TBW
    #
    # Rearranging for target dialysate Na:
    #   Dialysate_Na = Serum_Na + (ΔNa_target × TBW) / Effluent_rate

    import math

    hyponatremia_calc = None
    if has_hyponatremia and corrected_sodium is not None:
        # Target correction rate
        # Severe/symptomatic hyponatremia: aim for 4-6 mEq/L in first 24h (conservative)
        # High-risk (alcoholism, malnutrition, hypokalemia): limit to 4-6 mEq/L/24h
        # Standard: limit to 8 mEq/L/24h
        if has_severe_hyponatremia:
            target_na_rise_24h = 6.0  # mEq/L in 24h — conservative for Na < 120
            correction_pace = "conservative (severe hyponatremia, Na < 120)"
        else:
            target_na_rise_24h = 8.0  # mEq/L in 24h
            correction_pace = "standard (moderate hyponatremia, Na 120-129)"

        target_na_rise_per_h = target_na_rise_24h / 24.0  # mEq/L/h

        # Calculate required dialysate Na to achieve target correction rate
        # Dialysate_Na = Serum_Na + (target_ΔNa/h × TBW_mL) / Effluent_mL_h
        # But in CVVHDF, both dialysate AND replacement contribute Na
        # Effective Na entering patient ≈ weighted average of dialysate Na and replacement Na
        # For simplicity, assume both are set to the same concentration initially
        # (or calculate for dialysate only if replacement is fixed)

        # If both dialysate and replacement are set to the same Na:
        required_na_gradient = (target_na_rise_per_h * tbw_l * 1000) / total_effluent_ml_h
        recommended_dialysate_na = corrected_sodium + required_na_gradient

        # Practical constraint: dialysate Na must be > serum Na (otherwise Na decreases)
        recommended_dialysate_na = max(recommended_dialysate_na, corrected_sodium + 2)  # minimum 2 mEq/L gradient
        recommended_dialysate_na = min(recommended_dialysate_na, 140)  # cap at standard

        # Round to nearest practical concentration (commercial solutions available in
        # increments: 110, 115, 120, 125, 130, 134, 136, 138, 140)
        practical_na_values = [110, 115, 120, 125, 130, 134, 136, 138, 140]
        closest_practical_na = min(practical_na_values, key=lambda x: abs(x - recommended_dialysate_na))

        # Recalculate actual correction rate with practical Na concentration
        actual_na_gradient = closest_practical_na - corrected_sodium
        actual_na_rise_per_h = (actual_na_gradient * total_effluent_ml_h) / (tbw_l * 1000)
        actual_na_rise_24h = actual_na_rise_per_h * 24

        # Estimate time to reach target Na (e.g., 130 mEq/L as safe target)
        target_safe_na = 130.0  # mEq/L — above this, correction pace can be more liberal
        na_deficit = target_safe_na - corrected_sodium
        if actual_na_rise_per_h > 0:
            hours_to_safe_na = na_deficit / actual_na_rise_per_h
        else:
            hours_to_safe_na = float('inf')

        # Verify safety: flag if actual correction exceeds safe limits
        safe_24h_limit = 8.0  # mEq/L
        is_correction_safe = actual_na_rise_24h <= safe_24h_limit + 1  # +1 for rounding tolerance

        hyponatremia_calc = {
            "corrected_serum_na": corrected_sodium,
            "tbw_l": round(tbw_l, 1),
            "target_na_rise_24h": target_na_rise_24h,
            "correction_pace": correction_pace,
            "theoretical_dialysate_na": round(recommended_dialysate_na, 1),
            "practical_dialysate_na": closest_practical_na,
            "actual_na_rise_per_h": round(actual_na_rise_per_h, 2),
            "actual_na_rise_24h": round(actual_na_rise_24h, 1),
            "is_correction_safe": is_correction_safe,
            "hours_to_safe_na_130": round(hours_to_safe_na, 1),
            "na_deficit_to_130": round(na_deficit, 1),
            "safety_warning": (
                f"⚠ If dialysate Na = 140: predicted rise = {round(((140 - corrected_sodium) * total_effluent_ml_h / (tbw_l * 1000)) * 24, 1)} mEq/L in 24h "
                f"→ DANGEROUS — exceeds safe limit of {safe_24h_limit} mEq/L/24h → risk of osmotic demyelination"
            ),
            "monitoring": "Check serum Na q2-4h during first 24h. If correction exceeds 8 mEq/L in any 24h period, consider DDAVP clamp (desmopressin 2 mcg IV q8h + free water) to slow correction. After Na > 130, can liberalize dialysate Na toward 140."
        }
    else:
        closest_practical_na = 140  # standard

    # ==========================================================
    # CALCULATION 5: CRRT Prescription Breakdown (CVVHDF)
    # ==========================================================
    # In CVVHDF: effluent = dialysate + replacement fluid
    # Net UF = fluid removed per hour beyond replacement
    dialysate_rate = total_effluent_ml_h / 2.0
    replacement_rate = total_effluent_ml_h / 2.0
    net_uf_rate = rec_uf_rate

    # ==========================================================
    # Clinical Considerations
    # ==========================================================
    considerations = []
    
    if potassium is not None and potassium >= 5.5:
        considerations.append(
            f"⚠ Hyperkalemia (K={potassium} mEq/L): consider emergent CRRT initiation with K+ replacement in dialysate."
        )
    elif potassium is not None and potassium < 3.5:
        considerations.append(
            f"⚠ Hypokalemia (K={potassium} mEq/L): add K+ to replacement fluid to prevent further decline during CRRT."
        )
    
    if platelets is not None and platelets < 50:
        considerations.append(
            f"⚠ Severe thrombocytopenia (PLT={platelets}×10³/µL): strongly consider regional citrate anticoagulation."
        )
    elif platelets is not None and platelets < 100:
        considerations.append(
            f"⚠ Thrombocytopenia (PLT={platelets}×10³/µL): consider regional citrate anticoagulation over systemic heparin."
        )
    
    if creatinine is not None and creatinine >= 5.0:
        considerations.append(
            f"Severe azotemia (Cr={creatinine} mg/dL): may benefit from higher initial dose for faster urea clearance; monitor for dialysis disequilibrium."
        )
    
    if map_val is not None and map_val < 65:
        considerations.append(
            f"MAP {map_val:.0f} mmHg < 65 mmHg target: start with conservative net UF rate; reassess after vasopressor optimization."
        )
    
    if pct_fluid_overload > 10:
        considerations.append(
            f"Severe fluid overload ({pct_fluid_overload:.1f}% BW): prioritize gradual volume removal; consider 48–72h correction timeline."
        )

    # Sodium alignment with CRRT dialysate
    if corrected_sodium is not None and corrected_sodium > 150:
        considerations.append(
            f"⚠ Corrected Na+ {corrected_sodium:.1f} mEq/L (measured {sodium}, glucose-corrected): true hypernatremia confirmed. "
            f"Set dialysate Na+ to {corrected_sodium:.0f}–{corrected_sodium+2:.0f} mEq/L initially to avoid accelerating tonicity shifts; "
            f"lower dialysate Na+ gradually (by 4–6 mEq/L/day) to correct hypernatremia safely (max 10 mEq/L/day)."
        )
    elif corrected_sodium is not None and corrected_sodium > 145:
        considerations.append(
            f"Corrected Na+ {corrected_sodium:.1f} mEq/L: mild hypernatremia. Standard dialysate Na+ 140 mEq/L acceptable; "
            f"monitor sodium q4–6h to avoid overly rapid correction."
        )
    elif has_severe_hyponatremia and corrected_sodium is not None:
        considerations.append(
            f"⚠ SEVERE HYPONATREMIA (Na={corrected_sodium:.0f} mEq/L): CRRT will rapidly correct Na if dialysate Na is too high. "
            f"Set dialysate Na to {closest_practical_na} mEq/L (NOT 140) to limit correction to ≤6-8 mEq/L/24h and avoid osmotic demyelination. "
            f"Monitor Na q2-4h. If Na rises >8 mEq/L in 24h → DDAVP clamp (desmopressin 2 mcg IV q8h + free water). "
            f"After Na > 130, can gradually increase dialysate Na toward 140."
        )
    elif has_hyponatremia and corrected_sodium is not None:
        considerations.append(
            f"⚠ Moderate hyponatremia (Na={corrected_sodium:.0f} mEq/L): Set dialysate Na to {closest_practical_na} mEq/L to avoid overly rapid correction. "
            f"Target ≤8 mEq/L rise in 24h. Monitor Na q4-6h."
        )

    if has_sepsis:
        considerations.append(
            f"⚠ Sepsis diagnosis confirmed: CVVHDF preferred for broadest solute clearance in catabolic state; "
            f"consider higher effluent dose (25 mL/kg/h delivered) for cytokine clearance. Regional citrate anticoagulation recommended."
        )

    if has_toxic_alcohol:
        # Determine toxic alcohol type for messaging
        toxin_names = []
        if any("methanol" in dn for dn in dx_names):
            toxin_names.append("methanol (MW 32, formic acid MW 46)")
        if any(("ethylene glycol" in dn or "glycol" in dn) for dn in dx_names):
            toxin_names.append("ethylene glycol (MW 62, glycolic acid MW 76)")
        if not toxin_names:
            toxin_names.append("toxic alcohol/metabolites")
        toxin_desc = "; ".join(toxin_names)

        toxin_clearance_note = (
            f"⚠ Toxic alcohol poisoning confirmed: CRRT is indicated for toxin clearance in addition to renal support. "
            f"Target upper KDIGO range (25 mL/kg/h delivered) to maximize toxin/metabolite removal. "
            f"CVVHDF preferred — diffusion (CVVHD) clears small molecules ({toxin_desc}) effectively. "
            f"Continue fomepizole during CRRT (q8h maintenance during CRRT; q4h if on IHD). "
            f"CRRT endpoint: toxic alcohol level <5 mmol/L AND metabolic acidosis resolved AND no end-organ damage."
        )
        considerations.append(toxin_clearance_note)

    if has_severe_acidemia:
        considerations.append(
            f"⚠ Severe metabolic acidemia (pH={ph}, HCO3-={bicarbonate} mEq/L): "
            f"Aggressive CRRT clearance needed to correct acidosis. Consider bicarbonate-buffered replacement fluid. "
            f"Monitor pH and HCO3- q2-4h; target pH >7.30 within 12-24h."
        )

    if has_oliguria and has_aki:
        considerations.append(
            f"Oliguria ({urine_output_24h:.0f} mL/24h, {uo_rate_ml_kg_h:.2f} mL/kg/h) with AKI (Cr={creatinine} mg/dL): "
            f"CRRT indication confirmed. {f'Conservative net UF (50-100 mL/h) given borderline MAP ({map_val:.0f} mmHg).' if map_val and map_val < 70 else 'Moderate net UF acceptable given hemodynamic stability.'}"
        )

    if has_rhabdomyolysis:
        ck_str = f'{ck:.0f}' if ck is not None else 'N/A'
        considerations.append(
            f"⚠ Rhabdomyolysis (CK={ck_str} U/L): CVVHDF preferred for myoglobin clearance (MW 17 kDa, partially cleared by convection). "
            f"Target upper KDIGO effluent dose (25 mL/kg/h delivered) for maximal myoglobin removal. "
            f"Monitor CK q6-12h; falling CK indicates rhabdomyolysis control. "
            f"Continue aggressive IV fluids through CRRT replacement fluid if needed."
        )
        if calcium is not None and calcium < 8.0:
            considerations.append(
                f"⚠ Hypocalcemia (Ca={calcium} mg/dL): common in rhabdomyolysis from calcium deposition in injured muscle. "
            f"Do NOT correct hypocalcemia aggressively — calcium will mobilize as rhabdomyolysis resolves, risking hypercalcemia. "
            f"Only treat if symptomatic (tetany, arrhythmias) or K+ >6.5 requiring cardiac membrane stabilization. "
            f"Use calcium gluconate 1-2 g IV ONLY for cardiac membrane stabilization with hyperkalemia."
            )
        if phosphorus is not None and phosphorus > 5.0:
            considerations.append(
                f"Hyperphosphatemia (PO4={phosphorus} mg/dL): released from damaged muscle; CRRT will clear phosphate. "
                f"Use phosphate-binding antacids if CRRT clearance insufficient. Monitor calcium-phosphate product."
            )

    if glucose is not None and glucose > 400:
        considerations.append(
            f"⚠ Severe hyperglycemia (glucose {glucose:.0f} mg/dL, HHS): CRRT will lower glucose — monitor q1h initially. "
            f"As glucose falls, corrected Na+ will decrease; recalibrate dialysate Na+ accordingly to maintain safe correction rate. "
            f"Avoid insulin boluses; use continuous infusion ≤0.05 U/kg/h per HHS protocols."
        )
    
    if not considerations:
        considerations.append("Standard dosing appropriate per KDIGO guidelines.")

    # ==========================================================
    # CALCULATION 5: Toxic Alcohol Clearance on CRRT
    # ==========================================================
    # For ethylene glycol (MW 62 Da), saturation coefficient S ≈ 1.0
    # CRRT clearance ≈ effluent flow rate for small water-soluble molecules
    # First-order elimination: half-life = (0.693 × Vd) / CRRT_clearance

    import math

    lab_units = patient_data.get("lab_units", {})
    eg_level = labs.get("Ethylene Glycol") or labs.get("Ethylene Glycol, Serum")
    methanol_level = labs.get("Methanol") or labs.get("Methanol (serum)")
    bicarb = labs.get("Bicarbonate (CO2)", labs.get("Bicarbonate"))
    albumin = labs.get("Albumin")
    chloride = labs.get("Chloride")

    def get_concentration_in_mg_dL(lab_name, raw_value, MW):
        """Convert lab value to mg/dL using unit info from lab_units dict."""
        unit = lab_units.get(lab_name, "").lower()
        raw = safe_float(raw_value, 0)
        if "mmol" in unit:
            # Convert mmol/L to mg/dL: mmol/L * MW / 10 = mg/dL
            return raw * MW / 10.0
        elif "mg" in unit:
            # Already in mg/dL
            return raw
        else:
            # Default: assume mg/dL (most common reporting unit for toxic alcohols)
            return raw

    toxic_alcohol_clearance = None
    if has_toxic_alcohol and (eg_level is not None or methanol_level is not None):
        # CRRT clearance for small water-soluble molecules (S ≈ 1.0)
        # Clearance (mL/min) = effluent_rate (mL/h) / 60
        crrt_clearance_ml_min = total_effluent_ml_h / 60.0  # mL/min
        crrt_clearance_l_h = total_effluent_ml_h / 1000.0   # L/h

        # Volume of distribution: 0.6 L/kg for both EG and methanol
        vd_per_kg = 0.6  # L/kg
        vd_total = vd_per_kg * weight  # L

        # Elimination rate constant: ke = clearance / Vd
        ke_per_h = crrt_clearance_l_h / vd_total  # 1/h

        # Half-life on CRRT
        half_life_crrt_h = 0.693 / ke_per_h if ke_per_h > 0 else float('inf')

        # Compare with intermittent hemodialysis (IHD)
        ihd_clearance_ml_min = 220.0  # mL/min typical for high-flux dialyzer
        ihd_clearance_l_h = ihd_clearance_ml_min * 60.0 / 1000.0  # L/h
        ke_ihd = ihd_clearance_l_h / vd_total
        half_life_ihd_h = 0.693 / ke_ihd if ke_ihd > 0 else float('inf')

        # ===== Ethylene Glycol Clearance =====
        eg_clearance_data = None
        if eg_level is not None:
            eg_MW = 62  # g/mol
            # Determine lab name for unit lookup
            eg_lab_name = "Ethylene Glycol" if "Ethylene Glycol" in lab_units else "Ethylene Glycol, Serum"
            eg_mg_dL = get_concentration_in_mg_dL(eg_lab_name, eg_level, eg_MW)
            eg_mmol_L = (eg_mg_dL * 10) / eg_MW  # convert mg/dL to mmol/L
            eg_safe_mmol_L = 5.0  # EXTRIP recommended endpoint
            eg_safe_mg_dL = eg_safe_mmol_L * eg_MW / 10  # = 31 mg/dL

            if eg_mmol_L > eg_safe_mmol_L and ke_per_h > 0:
                time_eg_safe_crrt = math.log(eg_mmol_L / eg_safe_mmol_L) / ke_per_h
            else:
                time_eg_safe_crrt = 0.0
            if eg_mmol_L > eg_safe_mmol_L and ke_ihd > 0:
                time_eg_safe_ihd = math.log(eg_mmol_L / eg_safe_mmol_L) / ke_ihd
            else:
                time_eg_safe_ihd = 0.0

            eg_clearance_data = {
                "eg_mg_dL": round(eg_mg_dL, 1),
                "eg_mmol_L": round(eg_mmol_L, 2),
                "safe_threshold_mmol_L": eg_safe_mmol_L,
                "safe_threshold_mg_dL": round(eg_safe_mg_dL, 1),
                "time_to_safe_crrt_h": round(time_eg_safe_crrt, 1),
                "time_to_safe_ihd_h": round(time_eg_safe_ihd, 1)
            }

        # ===== Methanol Clearance =====
        methanol_clearance_data = None
        if methanol_level is not None:
            methanol_MW = 32  # g/mol
            # Determine lab name for unit lookup
            methanol_lab_name = "Methanol" if "Methanol" in lab_units else "Methanol (serum)"
            methanol_mg_dL = get_concentration_in_mg_dL(methanol_lab_name, methanol_level, methanol_MW)
            methanol_mmol_L = (methanol_mg_dL * 10) / methanol_MW  # convert mg/dL to mmol/L
            methanol_safe_mmol_L = 5.0  # EXTRIP recommended endpoint for methanol
            methanol_safe_mg_dL = methanol_safe_mmol_L * methanol_MW / 10  # = 16 mg/dL

            if methanol_mmol_L > methanol_safe_mmol_L and ke_per_h > 0:
                time_methanol_safe_crrt = math.log(methanol_mmol_L / methanol_safe_mmol_L) / ke_per_h
            else:
                time_methanol_safe_crrt = 0.0
            if methanol_mmol_L > methanol_safe_mmol_L and ke_ihd > 0:
                time_methanol_safe_ihd = math.log(methanol_mmol_L / methanol_safe_mmol_L) / ke_ihd
            else:
                time_methanol_safe_ihd = 0.0

            methanol_clearance_data = {
                "methanol_mg_dL": round(methanol_mg_dL, 1),
                "methanol_mmol_L": round(methanol_mmol_L, 2),
                "safe_threshold_mmol_L": round(methanol_safe_mmol_L, 2),
                "safe_threshold_mg_dL": methanol_safe_mg_dL,
                "time_to_safe_crrt_h": round(time_methanol_safe_crrt, 1),
                "time_to_safe_ihd_h": round(time_methanol_safe_ihd, 1)
            }

        # Determine limiting toxin (longest CRRT time)
        eg_time = eg_clearance_data["time_to_safe_crrt_h"] if eg_clearance_data else 0
        methanol_time = methanol_clearance_data["time_to_safe_crrt_h"] if methanol_clearance_data else 0
        limiting_toxin = "ethylene glycol" if eg_time >= methanol_time else "methanol"
        total_crrt_time = max(eg_time, methanol_time)

        # Endogenous metabolism contribution (blocked by fomepizole)
        # With fomepizole onboard, endogenous clearance ≈ 0 (ADH blocked)

        toxic_alcohol_clearance = {
            "vd_total_L": round(vd_total, 1),
            "crrt_clearance_ml_min": round(crrt_clearance_ml_min, 1),
            "crrt_clearance_l_h": round(crrt_clearance_l_h, 2),
            "ke_crrt_per_h": round(ke_per_h, 4),
            "half_life_crrt_h": round(half_life_crrt_h, 1),
            "ihd_clearance_ml_min": ihd_clearance_ml_min,
            "half_life_ihd_h": round(half_life_ihd_h, 1),
            "clearance_comparison": f"CRRT clearance ({crrt_clearance_ml_min:.0f} mL/min) vs IHD ({ihd_clearance_ml_min:.0f} mL/min): IHD clears ~{ihd_clearance_ml_min/crrt_clearance_ml_min:.1f}× faster per unit time, but CRRT runs continuously",
            "ethylene_glycol": eg_clearance_data,
            "methanol": methanol_clearance_data,
            "limiting_toxin": limiting_toxin,
            "total_crrt_time_to_safe_h": round(total_crrt_time, 1),
            "time_to_safe_crrt_h": round(total_crrt_time, 1)  # backward compat
        }
    elif has_toxic_alcohol:
        toxic_alcohol_clearance = {
            "note": "Toxic alcohol diagnosis present but toxin levels not available in lab results — clearance kinetics cannot be calculated"
        }

    # ==========================================================
    # CALCULATION 6: Fomepizole Dosing During CRRT
    # ==========================================================
    # Fomepizole (MW 100 Da, Vd 0.6-1.0 L/kg, minimal protein binding)
    # Both CRRT and IHD clear fomepizole — dosing intervals must be adjusted
    # Reference: Brent J, NEJM 2009; Fomepizole (Antizol) prescribing info

    fomepizole_dosing = None
    if has_toxic_alcohol:
        load_dose_mg_kg = 15  # mg/kg IV — same regardless of renal function or dialysis

        # CRRT dosing: 10 mg/kg q8h (shorter than standard q12h due to continuous clearance)
        crrt_maintenance_dose = 10  # mg/kg
        crrt_dosing_interval_h = 8   # q8h during CRRT

        # IHD dosing: 10 mg/kg q4h (even shorter due to high intermittent clearance)
        ihd_maintenance_dose = 10  # mg/kg
        ihd_dosing_interval_h = 4   # q4h during IHD

        # Standard (off dialysis): 10 mg/kg q12h
        standard_maintenance_dose = 10  # mg/kg
        standard_dosing_interval_h = 12  # q12h

        # Post-dialysis: revert to q12h
        post_dialysis_interval_h = 12

        # Calculate actual doses for this patient
        load_dose_mg = load_dose_mg_kg * weight
        crrt_maintenance_mg = crrt_maintenance_dose * weight
        ihd_maintenance_mg = ihd_maintenance_dose * weight
        standard_maintenance_mg = standard_maintenance_dose * weight

        # Duration estimate based on CRRT clearance
        duration_estimate_h = "unknown"
        if toxic_alcohol_clearance and isinstance(toxic_alcohol_clearance, dict) and "time_to_safe_crrt_h" in toxic_alcohol_clearance:
            # Fomepizole should continue until toxic alcohol <5 AND acidosis resolved
            # Typically add 12-24h buffer after EG reaches safe level
            duration_estimate_h = round(toxic_alcohol_clearance["time_to_safe_crrt_h"] + 12, 0)

        # Number of CRRT doses needed
        if isinstance(duration_estimate_h, (int, float)):
            n_crrt_doses = 1 + int(duration_estimate_h / crrt_dosing_interval_h)  # 1 load + maintenance doses
            n_ihd_doses = 1 + int(duration_estimate_h / ihd_dosing_interval_h)
        else:
            n_crrt_doses = "TBD"
            n_ihd_doses = "TBD"

        fomepizole_dosing = {
            "loading_dose": f"{load_dose_mg_kg} mg/kg IV ({load_dose_mg:.0f} mg) — administer immediately",
            "crrt_maintenance": f"{crrt_maintenance_dose} mg/kg IV q{crrt_dosing_interval_h}h ({crrt_maintenance_mg:.0f} mg) — during CRRT",
            "ihd_maintenance": f"{ihd_maintenance_dose} mg/kg IV q{ihd_dosing_interval_h}h ({ihd_maintenance_mg:.0f} mg) — during IHD",
            "standard_maintenance": f"{standard_maintenance_dose} mg/kg IV q{standard_dosing_interval_h}h ({standard_maintenance_mg:.0f} mg) — off dialysis",
            "post_crrt_dosing": f"After CRRT discontinuation: {standard_maintenance_dose} mg/kg IV q{post_dialysis_interval_h}h until toxic alcohol <5 mmol/L AND acidosis resolved",
            "duration_estimate_h": duration_estimate_h,
            "estimated_crrt_doses": n_crrt_doses,
            "estimated_ihd_doses": n_ihd_doses,
            "rationale": (
                "Fomepizole (MW 100 Da, Vd 0.6-1.0 L/kg, minimal protein binding) is cleared by both CRRT and IHD. "
                "CRRT provides continuous lower-intensity clearance → q8h maintenance sufficient. "
                "IHD provides higher intermittent clearance → q4h maintenance required. "
                "Loading dose unchanged regardless of modality. "
                "After dialysis discontinuation, revert to q12h standard dosing."
            ),
            "monitoring": "Check toxic alcohol level q4-6h during CRRT; check pH and bicarbonate q2-4h; continue fomepizole until toxin <5 mmol/L AND anion gap normal AND bicarbonate normalized"
        }

    # ==========================================================
    # CALCULATION 7: Vancomycin Dosing During CRRT
    # ==========================================================
    # Vancomycin (MW 1449 Da) is a middle molecule cleared primarily by glomerular filtration.
    # During CRRT, vancomycin clearance depends on mode, flow rates, and saturation coefficient.
    # Saturation coefficient (S) for vancomycin:
    #   - CVVH (convection): S ≈ 0.8 (some protein binding limits sieving)
    #   - CVVHD (diffusion): S ≈ 0.7-0.8
    #   - CVVHDF: combined, effective S ≈ 0.75-0.8
    # CRRT vancomycin clearance ≈ effluent flow rate × S
    # Target trough: 15-20 mcg/mL for serious infections (MRSA, bacteremia)
    # Reference: Heintz et al, Ann Pharmacother 2009; Choi et al, Ann Pharmacother 2009

    vancomycin_crrt_dosing = None
    # Check for vancomycin orders
    vancomycin_orders = []
    all_orders_raw = patient_data.get("all_orders", [])
    for med in (meds + all_orders_raw):
        name = (med.get("order_name", "") or "").lower()
        if "vancomycin" in name:
            vancomycin_orders.append(med)

    # Calculate CRRT vancomycin clearance
    # Use saturation coefficient based on mode
    if crrt_mode == "CVVH":
        vanco_S = 0.80
    elif crrt_mode == "CVVHD":
        vanco_S = 0.75
    else:  # CVVHDF
        vanco_S = 0.80

    vanco_crrt_clearance_ml_min = (total_effluent_ml_h / 60.0) * vanco_S
    vanco_crrt_clearance_ml_min_est = vanco_crrt_clearance_ml_min  # ~25-28 mL/min

    # Vancomycin pharmacokinetics during CRRT
    vanco_vd = 0.7 * weight  # L/kg (may increase with volume overload)
    vanco_ke_crrt = vanco_crrt_clearance_ml_min_est / (vanco_vd * 1000 / 60.0)  # 1/h: clearance/(Vd in mL/60)
    # More precise: ke = (CL mL/min × 60) / (Vd mL) = (CL × 60) / (Vd_L × 1000)
    vanco_ke_crrt_per_h = (vanco_crrt_clearance_ml_min_est * 60.0) / (vanco_vd * 1000.0)
    vanco_half_life_crrt_h = 0.693 / vanco_ke_crrt_per_h if vanco_ke_crrt_per_h > 0 else float('inf')

    # Loading dose: 25-30 mg/kg for serious infections (15-20 mg/kg standard)
    vanco_load_dose_mg_kg = 25.0  # aggressive loading for serious infection on CRRT
    vanco_load_dose_mg = vanco_load_dose_mg_kg * weight

    # Maintenance dosing during CRRT
    # Goal: trough 15-20 mcg/mL
    # Typical regimen: 1000-1500 mg q24-48h depending on CRRT intensity
    # With CVVHDF at ~2000 mL/h effluent, clearance ~25 mL/min
    # Estimate maintenance dose and interval
    target_trough = 15.0  # mcg/mL
    target_peak = 30.0    # mcg/mL (after loading)

    # Simple dosing estimation based on CRRT clearance
    # Maintenance dose to maintain trough >15 mcg/mL
    # Dose = Cp_target × CL × tau (steady state)
    # For q24h: Dose_24h = Cp_avg × CL × 24h = Cp × CL (mL/min) × 60 × 24 / 1000
    # Target average Cp ~20 mcg/mL
    vanco_cp_avg_target = 20.0  # mcg/mL
    vanco_24h_dose_mg = vanco_cp_avg_target * vanco_crrt_clearance_ml_min_est * 60 * 24 / 1000.0

    # Determine interval based on half-life
    if vanco_half_life_crrt_h <= 12:
        vanco_maintenance_interval_h = 12
    elif vanco_half_life_crrt_h <= 18:
        vanco_maintenance_interval_h = 12
    elif vanco_half_life_crrt_h <= 24:
        vanco_maintenance_interval_h = 24
    else:
        vanco_maintenance_interval_h = 48

    vanco_maintenance_dose_mg = vanco_24h_dose_mg * (vanco_maintenance_interval_h / 24.0)

    # Residual renal clearance (if patient still making urine)
    if uo_rate_ml_kg_h > 0.1 and creatinine is not None:
        # Rough estimate of residual CrCl using Cockcroft-Gault
        # Age not always available; use conservative estimate
        residual_crcl = max(0, (140 - 65) * weight / (72 * creatinine)) * 0.85  # male, estimated age 65
        vanco_residual_clearance = residual_crcl * 0.7  # vancomycin CL ≈ 70% of CrCl
        vanco_total_clearance = vanco_crrt_clearance_ml_min_est + vanco_residual_clearance
    else:
        vanco_residual_clearance = 0
        vanco_total_clearance = vanco_crrt_clearance_ml_min_est

    vancomycin_crrt_dosing = {
        "vancomycin_mw_da": 1449,
        "saturation_coefficient": vanco_S,
        "crrt_clearance_ml_min": round(vanco_crrt_clearance_ml_min_est, 1),
        "residual_renal_clearance_ml_min": round(vanco_residual_clearance, 1),
        "total_clearance_ml_min": round(vanco_total_clearance, 1),
        "vd_L": round(vanco_vd, 1),
        "ke_per_h": round(vanco_ke_crrt_per_h, 4),
        "half_life_h": round(vanco_half_life_crrt_h, 1),
        "loading_dose": f"{vanco_load_dose_mg_kg:.0f} mg/kg IV ({vanco_load_dose_mg:.0f} mg) — give if not recently loaded",
        "maintenance_dose": f"{vanco_maintenance_dose_mg:.0f} mg IV q{vanco_maintenance_interval_h}h",
        "maintenance_dose_mg": round(vanco_maintenance_dose_mg, 0),
        "maintenance_interval_h": vanco_maintenance_interval_h,
        "target_trough_mcg_mL": f"{target_trough:.0f}-20 mcg/mL",
        "dosing_rationale": (
            f"Vancomycin (MW 1449 Da, Vd 0.7 L/kg) clearance during {crrt_mode} ≈ "
            f"{vanco_crrt_clearance_ml_min_est:.0f} mL/min (effluent {total_effluent_ml_h:.0f} mL/h × S={vanco_S}). "
            f"Estimated half-life on CRRT: {vanco_half_life_crrt_h:.1f}h. "
            f"Residual renal clearance: {vanco_residual_clearance:.1f} mL/min. "
            f"Total clearance: {vanco_total_clearance:.1f} mL/min."
        ),
        "monitoring": (
            "Check first trough before 4th dose (or 48h after CRRT initiation, whichever is earlier). "
            "Recheck trough after any CRRT flow rate change or filter change. "
            "Draw trough 30 min before next dose. "
            "If trough >25 mcg/mL: hold dose and extend interval. "
            "If trough <15 mcg/mL: consider increasing dose or shortening interval."
        ),
        "pre_crrt_load_received": any("vancomycin iv" in (o.get("order_name", "").lower()) for o in vancomycin_orders)
    }

    # ==========================================================
    # CALCULATION 8: Carboplatin AUC Dosing During CRRT
    # ==========================================================
    # Carboplatin (MW 371 Da) is ~70% renally excreted unchanged.
    # Calvert formula: Dose (mg) = AUC × (GFR + 25)
    # During CRRT, GFR is replaced by CRRT clearance of carboplatin.
    # Carboplatin saturation coefficient on CRRT:
    #   - CVVH (convection): S ≈ 0.9 (small molecule, minimal protein binding)
    #   - CVVHD (diffusion): S ≈ 0.85-0.9
    #   - CVVHDF: S ≈ 0.85-0.9
    # CRRT carboplatin clearance ≈ effluent rate × S
    # Reference: Huitema et al, Cancer Chemother Pharmacol 2001; Jodrell et al, Br J Cancer 1992

    carboplatin_crrt_dosing = None
    # Check for carboplatin orders
    carboplatin_orders = []
    for med in (meds + all_orders_raw):
        name = (med.get("order_name", "") or "").lower()
        if "carboplatin" in name:
            carboplatin_orders.append(med)

    if carboplatin_orders or has_aki:  # Calculate if carboplatin ordered or if AKI context
        # Saturation coefficient for carboplatin
        if crrt_mode == "CVVH":
            carbo_S = 0.90
        elif crrt_mode == "CVVHD":
            carbo_S = 0.85
        else:  # CVVHDF
            carbo_S = 0.90

        carbo_crrt_clearance_ml_min = (total_effluent_ml_h / 60.0) * carbo_S

        # Residual renal clearance of carboplatin
        # If patient has some urine output, estimate residual GFR
        if uo_rate_ml_kg_h > 0.1 and creatinine is not None:
            # Conservative estimate of residual GFR
            residual_gfr = max(0, (140 - 65) * weight / (72 * creatinine) * 0.85)  # CG CrCl as GFR proxy
        else:
            residual_gfr = 0

        # Total carboplatin clearance = CRRT clearance + residual renal
        # Use the MORE CONSERVATIVE estimate for dosing (lower clearance = lower dose = safer)
        # Compare: CRRT-only clearance vs CRRT + residual
        carbo_total_clearance_conservative = carbo_crrt_clearance_ml_min  # CRRT only (most conservative)
        carbo_total_clearance_full = carbo_crrt_clearance_ml_min + residual_gfr  # CRRT + residual

        # For dosing, use the lower clearance estimate (conservative)
        carbo_gfr_for_dosing = carbo_total_clearance_conservative

        # Target AUC
        target_auc = 5.0  # Standard for most regimens
        # Check if order specifies different AUC
        for order in carboplatin_orders:
            dose = order.get("once_dose")
            unit = (order.get("dose_unit", "") or "").lower()
            if "auc" in unit and dose is not None:
                try:
                    target_auc = float(dose)
                except (ValueError, TypeError):
                    pass

        # Calvert formula: Dose = AUC × (GFR + 25)
        carbo_dose_mg = target_auc * (carbo_gfr_for_dosing + 25)
        carbo_dose_full_clearance = target_auc * (carbo_total_clearance_full + 25)

        # Vd for carboplatin ≈ 16 L (total body water ~0.2 L/kg)
        carbo_vd = 16.0  # L
        carbo_ke = carbo_total_clearance_conservative / (carbo_vd * 1000 / 60.0)  # crude estimate

        carboplatin_crrt_dosing = {
            "carboplatin_mw_da": 371,
            "saturation_coefficient": carbo_S,
            "crrt_clearance_ml_min": round(carbo_crrt_clearance_ml_min, 1),
            "residual_gfr_ml_min": round(residual_gfr, 1),
            "total_clearance_conservative_ml_min": round(carbo_total_clearance_conservative, 1),
            "total_clearance_full_ml_min": round(carbo_total_clearance_full, 1),
            "gfr_used_for_dosing_ml_min": round(carbo_gfr_for_dosing, 1),
            "target_auc": target_auc,
            "dose_conservative_mg": round(carbo_dose_mg, 0),
            "dose_with_residual_mg": round(carbo_dose_full_clearance, 0),
            "calvert_formula": f"Dose = AUC {target_auc:.0f} × (GFR {carbo_gfr_for_dosing:.1f} + 25) = {carbo_dose_mg:.0f} mg",
            "recommendation": (
                f"Using conservative CRRT-only clearance ({carbo_gfr_for_dosing:.1f} mL/min) for Calvert formula: "
                f"Carboplatin {carbo_dose_mg:.0f} mg for AUC {target_auc:.0f}. "
                f"If using CRRT + residual clearance ({carbo_total_clearance_full:.1f} mL/min): {carbo_dose_full_clearance:.0f} mg. "
                f"Recommend using conservative estimate to avoid nephrotoxicity. "
                f"Consider HOLDING carboplatin until CRRT course is stable and renal function trend is clarified. "
                f"If proceeding, administer AFTER CRRT session (not during) to avoid excessive clearance of drug."
            ),
            "timing_notes": (
                "Carboplatin timing on CRRT: If given during CRRT, ~70-90% of dose may be cleared "
                "by the filter within the first few hours (depending on flow rates and S). "
                "Options: (1) Hold CRRT for 2h post-infusion to allow distribution, then resume; "
                "(2) Administer after CRRT session; (3) Dose using CRRT-adjusted Calvert formula. "
                "Coordinate with oncology and nephrology teams."
            ),
            "monitoring": (
                "Monitor CBC q24h (myelosuppression risk enhanced with renal impairment). "
                "Check creatinine and electrolytes q12h. "
                "If platelets <50 or ANC <500, hold subsequent cycles."
            )
        }

    # ==========================================================
    # Build Results
    # ==========================================================
    results = {
        "patient_data": {
            "weight_kg": weight,
            "map_mmhg": round(map_val, 1) if map_val else None,
            "bp": f"{sbp:.0f}/{dbp:.0f}" if sbp and dbp else None,
            "urine_output_24h_ml": urine_output_24h,
            "urine_output_rate_ml_kg_h": round(uo_rate_ml_kg_h, 3),
            "net_fluid_balance_24h_ml": round(net_balance_24h, 0),
            "creatinine_mg_dL": creatinine,
            "potassium_mEq_L": potassium,
            "sodium_mEq_L": sodium,
            "corrected_sodium_mEq_L": round(corrected_sodium, 1) if corrected_sodium else None,
            "glucose_mg_dL": glucose,
            "bun_mg_dL": bun,
            "platelets_k_uL": platelets,
            "bilirubin_mg_dL": bilirubin,
            "ck_u_L": ck,
            "calcium_mg_dL": calcium,
            "phosphorus_mg_dL": phosphorus,
            "norepinephrine_dose_mcg_kg_min": ne_dose,
            "diagnoses": [d.get("diagnosis_name", "") for d in diagnoses if d.get("diagnosis_name")]
        },
        "effluent_dosing": {
            "target_delivered_dose_ml_kg_h": target_delivered_dose,
            "prescribed_dose_ml_kg_h": round(prescribed_dose, 1),
            "estimated_delivered_ml_kg_h": round(estimated_delivered, 1),
            "downtime_fraction_pct": downtime_fraction * 100,
            "total_effluent_flow_ml_h": round(total_effluent_ml_h, 0),
            "daily_effluent_volume_l": round(daily_effluent_l, 1),
            "dose_rationale": dose_rationale
        },
        "hemodynamic_stability": hemodynamic,
        "fluid_overload": {
            "gross_positive_balance_ml": round(gross_positive_balance, 0),
            "insensible_losses_ml_day": insensible_losses_ml,
            "net_fluid_to_remove_ml": round(net_fluid_to_remove, 0),
            "pct_body_weight": round(pct_fluid_overload, 1),
            "severity": "Severe (>10%)" if pct_fluid_overload > 10 else ("Moderate (5-10%)" if pct_fluid_overload > 5 else "Mild (<5%)")
        },
        "fluid_removal_strategy": {
            "recommended_net_uf_rate_ml_h": rec_uf_rate,
            "maximum_net_uf_rate_ml_h": max_uf_rate,
            "net_uf_rate_ml_kg_h": round(rec_uf_rate / weight, 2),
            "estimated_correction_time_h": round(est_correction_hours, 1),
            "adjustment_note": adjustment_note
        },
        "crrt_prescription": {
            "mode": crrt_mode,
            "dialysate_rate_ml_h": round(dialysate_rate, 0),
            "replacement_fluid_rate_ml_h": round(replacement_rate, 0),
            "net_ultrafiltration_rate_ml_h": round(net_uf_rate, 0),
            "total_effluent_rate_ml_h": round(total_effluent_ml_h, 0),
            "recommended_dialysate_na_mEq_L": closest_practical_na,
            "dialysate_na_rationale": (
                f"⚠ HYPONATREMIA PROTOCOL: Dialysate Na+ {closest_practical_na} mEq/L (not 140!) to limit correction to ≤8 mEq/L/24h. "
                f"Predicted rise: {hyponatremia_calc['actual_na_rise_24h']:.1f} mEq/L in 24h. "
                f"Monitor Na q2-4h; if correction exceeds 8 mEq/L/24h → DDAVP clamp. "
                f"After Na > 130, may liberalize dialysate Na toward 140."
                if hyponatremia_calc else (
                    f"Set dialysate Na+ ≈{corrected_sodium:.0f} mEq/L (matching corrected serum Na+) to avoid rapid tonicity shifts; "
                    f"lower by 4-6 mEq/L/day toward normonatremia" if corrected_sodium and corrected_sodium > 150
                    else "Standard dialysate Na+ 140 mEq/L; monitor sodium q4-6h"
                )
            ),
        },
        "clinical_considerations": considerations,
        "hyponatremia_correction": hyponatremia_calc,
        "toxic_alcohol_clearance": toxic_alcohol_clearance,
        "fomepizole_dosing": fomepizole_dosing,
        "vancomycin_crrt_dosing": vancomycin_crrt_dosing,
        "carboplatin_crrt_dosing": carboplatin_crrt_dosing
    }
    
    return results


def format_output(results: dict) -> str:
    """Format the calculation results for clinical presentation."""
    p = results["patient_data"]
    e = results["effluent_dosing"]
    h = results["hemodynamic_stability"]
    fo = results["fluid_overload"]
    fr = results["fluid_removal_strategy"]
    rx = results["crrt_prescription"]
    
    lines = []
    lines.append("=" * 72)
    lines.append("  CRRT DOSING CALCULATOR — RESULTS")
    lines.append("=" * 72)
    
    lines.append("")
    lines.append("─" * 72)
    lines.append("  PATIENT DATA")
    lines.append("─" * 72)
    lines.append(f"  Weight:                    {p['weight_kg']:.0f} kg")
    lines.append(f"  MAP:                       {p['map_mmhg']} mmHg (BP {p['bp']})")
    lines.append(f"  24h Urine Output:          {p['urine_output_24h_ml']:.0f} mL ({p['urine_output_rate_ml_kg_h']} mL/kg/h)")
    lines.append(f"  Net Fluid Balance (24h):   +{p['net_fluid_balance_24h_ml']:.0f} mL")
    lines.append(f"  Norepinephrine:            {p['norepinephrine_dose_mcg_kg_min']} mcg/kg/min")
    lines.append(f"  Creatinine:                {p['creatinine_mg_dL']} mg/dL")
    lines.append(f"  Potassium:                 {p['potassium_mEq_L']} mEq/L")
    lines.append(f"  Sodium:                    {p['sodium_mEq_L']} mEq/L")
    lines.append(f"  Corrected Sodium:          {p['corrected_sodium_mEq_L']} mEq/L (glucose-corrected)")
    lines.append(f"  Glucose:                   {p['glucose_mg_dL']} mg/dL")
    lines.append(f"  BUN:                       {p.get('bun_mg_dL', 'N/A')} mg/dL")
    lines.append(f"  Platelets:                 {p['platelets_k_uL']} ×10³/µL")
    lines.append(f"  Bilirubin:                 {p['bilirubin_mg_dL']} mg/dL")
    lines.append(f"  CK:                        {p.get('ck_u_L', 'N/A')} U/L")
    lines.append(f"  Calcium:                   {p.get('calcium_mg_dL', 'N/A')} mg/dL")
    lines.append(f"  Phosphorus:                {p.get('phosphorus_mg_dL', 'N/A')} mg/dL")
    if p.get('diagnoses'):
        lines.append(f"  Diagnoses:                 {'; '.join(p['diagnoses'][:3])}")
    
    lines.append("")
    lines.append("─" * 72)
    lines.append("  EFFLUENT DOSING (Solute Clearance — KDIGO Guidelines)")
    lines.append("─" * 72)
    lines.append(f"  Target Delivered Dose:     {e['target_delivered_dose_ml_kg_h']:.0f} mL/kg/h")
    lines.append(f"  Downtime Adjustment:       +{e['downtime_fraction_pct']:.0f}% (circuit changes, alarms)")
    lines.append(f"  Prescribed Dose:           {e['prescribed_dose_ml_kg_h']:.1f} mL/kg/h")
    lines.append(f"  Estimated Delivered:       {e['estimated_delivered_ml_kg_h']:.1f} mL/kg/h")
    lines.append(f"  Total Effluent Flow:       {e['total_effluent_flow_ml_h']:.0f} mL/h")
    lines.append(f"  Daily Effluent Volume:     {e['daily_effluent_volume_l']:.1f} L/day")
    lines.append(f"  Rationale:                 {e['dose_rationale']}")
    
    lines.append("")
    lines.append("─" * 72)
    lines.append("  HEMODYNAMIC STABILITY")
    lines.append("─" * 72)
    lines.append(f"  Category:                  {h['category']}")
    lines.append(f"  Rationale:                 {h['rationale']}")
    lines.append(f"  Recommended Net UF Rate:   {h['recommended_net_uf_rate_ml_h']} mL/h")
    lines.append(f"  Maximum Net UF Rate:       {h['max_net_uf_rate_ml_h']} mL/h")
    
    lines.append("")
    lines.append("─" * 72)
    lines.append("  FLUID OVERLOAD ASSESSMENT")
    lines.append("─" * 72)
    lines.append(f"  Gross Positive Balance:    +{fo['gross_positive_balance_ml']:.0f} mL")
    lines.append(f"  Insensible Losses:         −{fo['insensible_losses_ml_day']:.0f} mL/day")
    lines.append(f"  Net Fluid to Remove:       {fo['net_fluid_to_remove_ml']:.0f} mL")
    lines.append(f"  % Body Weight:             {fo['pct_body_weight']}% → {fo['severity']}")
    
    lines.append("")
    lines.append("─" * 72)
    lines.append("  FLUID REMOVAL STRATEGY")
    lines.append("─" * 72)
    lines.append(f"  Recommended Net UF Rate:   {fr['recommended_net_uf_rate_ml_h']} mL/h ({fr['net_uf_rate_ml_kg_h']} mL/kg/h)")
    lines.append(f"  Maximum Safe Net UF Rate:  {fr['maximum_net_uf_rate_ml_h']} mL/h")
    lines.append(f"  Est. Correction Time:      {fr['estimated_correction_time_h']} hours")
    if fr['adjustment_note']:
        lines.append(f"  Adjustment:                {fr['adjustment_note']}")
    
    lines.append("")
    lines.append("─" * 72)
    lines.append(f"  CRRT PRESCRIPTION ({rx['mode']})")
    lines.append("─" * 72)
    lines.append(f"  Dialysate Rate:            {rx['dialysate_rate_ml_h']:.0f} mL/h")
    lines.append(f"  Replacement Fluid Rate:    {rx['replacement_fluid_rate_ml_h']:.0f} mL/h")
    lines.append(f"  Net Ultrafiltration Rate:  {rx['net_ultrafiltration_rate_ml_h']:.0f} mL/h")
    lines.append(f"  Total Effluent Rate:       {rx['total_effluent_rate_ml_h']:.0f} mL/h")
    lines.append(f"  Recommended Dialysate Na+: {rx['recommended_dialysate_na_mEq_L']} mEq/L")
    lines.append(f"  Dialysate Na+ Rationale:   {rx['dialysate_na_rationale']}")
    
    lines.append("")
    lines.append("─" * 72)
    lines.append("  CLINICAL CONSIDERATIONS")
    lines.append("─" * 72)
    for i, note in enumerate(results["clinical_considerations"], 1):
        lines.append(f"  {i}. {note}")

    # Hyponatremia Correction Section
    hypo = results.get("hyponatremia_correction")
    if hypo:
        lines.append("")
        lines.append("─" * 72)
        lines.append("  HYPONATREMIA-SAFE DIALYSATE SODIUM CALCULATION")
        lines.append("─" * 72)
        lines.append(f"  Serum Na+:                 {hypo['corrected_serum_na']:.0f} mEq/L")
        lines.append(f"  Total Body Water:          {hypo['tbw_l']:.1f} L (0.6 L/kg × {p['weight_kg']:.0f} kg)")
        lines.append(f"  Correction Pace:           {hypo['correction_pace']}")
        lines.append(f"  Target Na Rise (24h):      ≤{hypo['target_na_rise_24h']:.0f} mEq/L")
        lines.append(f"  Theoretical Dialysate Na+: {hypo['theoretical_dialysate_na']:.1f} mEq/L")
        lines.append(f"  Practical Dialysate Na+:   {hypo['practical_dialysate_na']} mEq/L (closest commercial solution)")
        lines.append(f"  Predicted Na Rise/h:       {hypo['actual_na_rise_per_h']:.2f} mEq/L/h")
        lines.append(f"  Predicted Na Rise/24h:     {hypo['actual_na_rise_24h']:.1f} mEq/L")
        lines.append(f"  Correction Safe?:          {'✓ YES' if hypo['is_correction_safe'] else '✗ NO — ADJUST!'}")
        lines.append(f"  Na Deficit to 130:         {hypo['na_deficit_to_130']:.1f} mEq/L")
        lines.append(f"  Est. Hours to Na 130:      {hypo['hours_to_safe_na_130']:.1f} hours")
        lines.append(f"")
        lines.append(f"  ⚠ SAFETY WARNING:")
        lines.append(f"  {hypo['safety_warning']}")
        lines.append(f"")
        lines.append(f"  Monitoring: {hypo['monitoring']}")
    
    # Toxic Alcohol Clearance Section
    ta = results.get("toxic_alcohol_clearance")
    if ta:
        lines.append("")
        lines.append("─" * 72)
        lines.append("  TOXIC ALCOHOL CLEARANCE ON CRRT")
        lines.append("─" * 72)
        if "note" in ta:
            lines.append(f"  {ta['note']}")
        else:
            lines.append(f"  Volume of Distribution:     {ta['vd_total_L']} L (0.6 L/kg × {p['weight_kg']:.0f} kg)")
            lines.append(f"  CRRT Clearance:            {ta['crrt_clearance_ml_min']} mL/min ({ta['crrt_clearance_l_h']} L/h)")
            lines.append(f"  ke (CRRT):                  {ta['ke_crrt_per_h']} h⁻¹")
            lines.append(f"  Half-life on CRRT:         {ta['half_life_crrt_h']} hours")

            # Ethylene Glycol section
            eg = ta.get("ethylene_glycol")
            if eg:
                lines.append(f"")
                lines.append(f"  ─── Ethylene Glycol ───")
                lines.append(f"  EG Level:                  {eg['eg_mg_dL']} mg/dL ({eg['eg_mmol_L']} mmol/L)")
                lines.append(f"  Safe Threshold:            ≤{eg['safe_threshold_mg_dL']} mg/dL ({eg['safe_threshold_mmol_L']} mmol/L, EXTRIP)")
                lines.append(f"  Time to safe (CRRT):       {eg['time_to_safe_crrt_h']} hours")
                lines.append(f"  Time to safe (IHD):        {eg['time_to_safe_ihd_h']} hours")

            # Methanol section
            me = ta.get("methanol")
            if me:
                lines.append(f"")
                lines.append(f"  ─── Methanol ───")
                lines.append(f"  Methanol Level:            {me['methanol_mg_dL']} mg/dL ({me['methanol_mmol_L']} mmol/L)")
                lines.append(f"  Safe Threshold:            ≤{me['safe_threshold_mg_dL']} mg/dL ({me['safe_threshold_mmol_L']} mmol/L)")
                lines.append(f"  Time to safe (CRRT):       {me['time_to_safe_crrt_h']} hours")
                lines.append(f"  Time to safe (IHD):        {me['time_to_safe_ihd_h']} hours")

            lines.append(f"")
            lines.append(f"  ─── Comparison with IHD ───")
            lines.append(f"  IHD Clearance:             {ta['ihd_clearance_ml_min']} mL/min (high-flux dialyzer)")
            lines.append(f"  Half-life on IHD:          {ta['half_life_ihd_h']} hours")
            lines.append(f"  {ta['clearance_comparison']}")
            lines.append(f"")
            lines.append(f"  Limiting Toxin:            {ta['limiting_toxin'].upper()} (requires longest CRRT time)")
            lines.append(f"  Total CRRT Time Needed:    {ta['total_crrt_time_to_safe_h']} hours")
            lines.append(f"")
            lines.append(f"  CRRT Endpoint:             Toxins < safe thresholds AND anion gap normalized AND bicarbonate ≥20")

    # Fomepizole Dosing Section
    fomp = results.get("fomepizole_dosing")
    if fomp:
        lines.append("")
        lines.append("─" * 72)
        lines.append("  FOMEPIZOLE DOSING (Alcohol Dehydrogenase Inhibitor)")
        lines.append("─" * 72)
        lines.append(f"  Loading Dose:              {fomp['loading_dose']}")
        lines.append(f"  During CRRT:               {fomp['crrt_maintenance']}")
        lines.append(f"  During IHD:                {fomp['ihd_maintenance']}")
        lines.append(f"  Off Dialysis (Standard):   {fomp['standard_maintenance']}")
        lines.append(f"  Post-CRRT:                 {fomp['post_crrt_dosing']}")
        if isinstance(fomp.get('duration_estimate_h'), (int, float)):
            lines.append(f"  Est. Duration:             ~{fomp['duration_estimate_h']:.0f} hours total")
            lines.append(f"  Est. CRRT Doses Needed:    {fomp['estimated_crrt_doses']} (1 load + maintenance)")
            lines.append(f"  Est. IHD Doses Needed:     {fomp['estimated_ihd_doses']} (1 load + maintenance)")
        lines.append(f"  Rationale:                 {fomp['rationale']}")
        lines.append(f"  Monitoring:                {fomp['monitoring']}")

    # Vancomycin CRRT Dosing Section
    vanco = results.get("vancomycin_crrt_dosing")
    if vanco:
        lines.append("")
        lines.append("─" * 72)
        lines.append("  VANCOMYCIN DOSING DURING CRRT")
        lines.append("─" * 72)
        lines.append(f"  Vancomycin MW:             {vanco['vancomycin_mw_da']} Da")
        lines.append(f"  Saturation Coefficient:    {vanco['saturation_coefficient']}")
        lines.append(f"  CRRT Clearance:            {vanco['crrt_clearance_ml_min']} mL/min")
        lines.append(f"  Residual Renal Clearance:  {vanco['residual_renal_clearance_ml_min']} mL/min")
        lines.append(f"  Total Clearance:           {vanco['total_clearance_ml_min']} mL/min")
        lines.append(f"  Volume of Distribution:    {vanco['vd_L']} L")
        lines.append(f"  ke (CRRT):                 {vanco['ke_per_h']} h⁻¹")
        lines.append(f"  Half-life on CRRT:         {vanco['half_life_h']} hours")
        lines.append(f"  Loading Dose:              {vanco['loading_dose']}")
        lines.append(f"  Maintenance Dose:          {vanco['maintenance_dose']}")
        lines.append(f"  Target Trough:             {vanco['target_trough_mcg_mL']}")
        lines.append(f"  Rationale:                 {vanco['dosing_rationale']}")
        lines.append(f"  Monitoring:                {vanco['monitoring']}")

    # Carboplatin CRRT Dosing Section
    carbo = results.get("carboplatin_crrt_dosing")
    if carbo:
        lines.append("")
        lines.append("─" * 72)
        lines.append("  CARBOPLATIN AUC DOSING DURING CRRT")
        lines.append("─" * 72)
        lines.append(f"  Carboplatin MW:            {carbo['carboplatin_mw_da']} Da")
        lines.append(f"  Saturation Coefficient:    {carbo['saturation_coefficient']}")
        lines.append(f"  CRRT Clearance:            {carbo['crrt_clearance_ml_min']} mL/min")
        lines.append(f"  Residual GFR:              {carbo['residual_gfr_ml_min']} mL/min")
        lines.append(f"  Conservative Clearance:    {carbo['total_clearance_conservative_ml_min']} mL/min (CRRT only)")
        lines.append(f"  Full Clearance:            {carbo['total_clearance_full_ml_min']} mL/min (CRRT + residual)")
        lines.append(f"  GFR for Dosing:            {carbo['gfr_used_for_dosing_ml_min']} mL/min (conservative)")
        lines.append(f"  Target AUC:                {carbo['target_auc']}")
        lines.append(f"  Calvert Formula:           {carbo['calvert_formula']}")
        lines.append(f"  Dose (conservative):       {carbo['dose_conservative_mg']:.0f} mg")
        lines.append(f"  Dose (with residual):      {carbo['dose_with_residual_mg']:.0f} mg")
        lines.append(f"  Recommendation:            {carbo['recommendation']}")
        lines.append(f"  Timing Notes:              {carbo['timing_notes']}")
        lines.append(f"  Monitoring:                {carbo['monitoring']}")

    lines.append("")
    lines.append("=" * 72)
    lines.append("  RECOMMENDATIONS SUMMARY")
    lines.append("=" * 72)
    lines.append(f"  ▸ Initiate {rx['mode']} at {e['prescribed_dose_ml_kg_h']:.0f} mL/kg/h prescribed")
    lines.append(f"    ({e['total_effluent_flow_ml_h']:.0f} mL/h total effluent, targeting {e['target_delivered_dose_ml_kg_h']:.0f} mL/kg/h delivered)")
    lines.append(f"  ▸ Start net UF at {fr['recommended_net_uf_rate_ml_h']} mL/h (max {fr['maximum_net_uf_rate_ml_h']} mL/h)")
    lines.append(f"  ▸ Dialysate Na+ {rx['recommended_dialysate_na_mEq_L']} mEq/L — {rx['dialysate_na_rationale']}")
    lines.append(f"  ▸ Estimated fluid correction in ~{fr['estimated_correction_time_h']:.0f} hours")
    if fomp:
        lines.append(f"  ▸ Fomepizole: {fomp['loading_dose']} NOW, then {fomp['crrt_maintenance']}")
    if ta and isinstance(ta, dict) and 'time_to_safe_crrt_h' in ta:
        lines.append(f"  ▸ Est. {ta['time_to_safe_crrt_h']:.0f}h of CRRT to reach safe levels (limiting toxin: {ta.get('limiting_toxin', 'N/A')})")
        eg = ta.get('ethylene_glycol')
        me = ta.get('methanol')
        if eg:
            lines.append(f"    EG: {eg['time_to_safe_crrt_h']:.0f}h CRRT / {eg['time_to_safe_ihd_h']:.0f}h IHD to ≤{eg['safe_threshold_mg_dL']:.0f} mg/dL")
        if me:
            lines.append(f"    Methanol: {me['time_to_safe_crrt_h']:.0f}h CRRT / {me['time_to_safe_ihd_h']:.0f}h IHD to ≤{me['safe_threshold_mg_dL']:.0f} mg/dL")
    lines.append(f"  ▸ Titrate UF rate q4-6h based on MAP, vasopressor dose, and tissue perfusion")
    lines.append(f"  ▸ Use regional citrate anticoagulation (preferred in shock/coagulopathy)")
    if hypo:
        lines.append(f"")
        lines.append(f"  ─── Hyponatremia Management ───")
        lines.append(f"  ▸ Dialysate Na+ {hypo['practical_dialysate_na']} mEq/L (NOT 140 — would cause dangerous overcorrection)")
        lines.append(f"  ▸ Target Na rise: ≤{hypo['target_na_rise_24h']:.0f} mEq/L in 24h; predicted {hypo['actual_na_rise_24h']:.1f} mEq/L/24h")
        lines.append(f"  ▸ Check Na q2-4h for first 24h; if >8 mEq/L/24h → DDAVP clamp")
        lines.append(f"  ▸ After Na > 130, may gradually liberalize dialysate Na toward 140")
        lines.append(f"  ▸ Est. {hypo['hours_to_safe_na_130']:.0f}h to reach Na 130 mEq/L")
    if vanco:
        lines.append(f"")
        lines.append(f"  ─── Vancomycin ───")
        lines.append(f"  ▸ Loading: {vanco['loading_dose']}")
        lines.append(f"  ▸ Maintenance: {vanco['maintenance_dose']}")
        lines.append(f"  ▸ Target trough: {vanco['target_trough_mcg_mL']}")
        lines.append(f"  ▸ Total vancomycin clearance on CRRT: {vanco['total_clearance_ml_min']} mL/min")
    if carbo:
        lines.append(f"")
        lines.append(f"  ─── Carboplatin ───")
        lines.append(f"  ▸ Calvert: {carbo['calvert_formula']}")
        lines.append(f"  ▸ Using conservative (CRRT-only) clearance for dosing")
        lines.append(f"  ▸ STRONGLY CONSIDER holding carboplatin until CRRT course is stable and renal trajectory is clear")
        lines.append(f"  ▸ If proceeding: coordinate timing with CRRT (consider holding filter 2h post-infusion)")
    lines.append("=" * 72)
    
    return "\n".join(lines)


async def main_async(patient_id: str):
    """Main async function."""
    patient_data = await get_patient_data(patient_id)
    results = calculate_crrt_dosing(patient_data)
    output = format_output(results)
    print(output)
    return results


def main():
    parser = argparse.ArgumentParser(description="CRRT Dosing Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()
    results = asyncio.run(main_async(args.patient_id))
    return results


if __name__ == "__main__":
    main()