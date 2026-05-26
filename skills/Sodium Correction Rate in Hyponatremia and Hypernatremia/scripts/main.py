#!/usr/bin/env python3
"""
Sodium Correction Rate Calculator for Hyponatremia and Hypernatremia
Uses the Adrogue-Madias formula to calculate safe correction rates.
Enhanced with Hillier correction for hyperglycemia and dynamic glucose-mediated
sodium trajectory modeling.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse SQL result from MCP executor, handling nested format."""
    data = raw_result
    
    # If string, try JSON parse
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            # Not JSON - could be a plain message like "No results returned"
            return []
    
    # Handle MCP response wrapper: {"content": [{"type": "text", "text": "..."}]}
    if isinstance(data, dict):
        if "content" in data:
            content = data["content"]
            if isinstance(content, list) and len(content) > 0:
                text_val = content[0].get("text", "")
                try:
                    data = json.loads(text_val)
                except (json.JSONDecodeError, TypeError):
                    return []
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    data = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            else:
                data = inner
    
    # Handle list with sql_id wrapper
    if isinstance(data, list) and len(data) > 0:
        first_item = data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            inner = first_item["result"]
            if isinstance(inner, str):
                try:
                    data = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            else:
                data = inner
    
    # Ensure we return a list of dicts
    if not isinstance(data, list):
        return []
    
    return data


def parse_numeric(value):
    """Parse a numeric value that may include units."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    import re
    match = re.search(r'[-+]?[0-9]*\.?[0-9]+', str(value))
    if match:
        return float(match.group())
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient sodium, weight, and demographic data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sodium_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('Sodium', 'Sodium, Serum', 'Na', 'Na+', 'Serum Sodium')
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY report_time DESC
            LIMIT 1
            """
        }
    )

    potassium_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('Potassium', 'K', 'K+', 'Potassium, Serum', 'Serum Potassium')
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY report_time DESC
            LIMIT 1
            """
        }
    )

    glucose_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('Glucose', 'Blood Glucose', 'Random Blood Glucose', 'Fasting Blood Glucose', 'Glucose, Serum', 'Serum Glucose', 'Glucose, Plasma')
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY report_time DESC
            LIMIT 1
            """
        }
    )

    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, height, heart_rate, breathe, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND weight IS NOT NULL AND weight != ''
              AND is_valid = true
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )

    patient_info = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    admission_info = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    data = {}

    try:
        sodium_rows = parse_sql_result(sodium_result)
        if sodium_rows and len(sodium_rows) > 0:
            row = sodium_rows[0]
            data['sodium'] = parse_numeric(row.get('test_result'))
            data['sodium_unit'] = row.get('unit', 'mEq/L')
    except Exception as e:
        print(f"Warning: Could not parse sodium result: {e}", file=sys.stderr)
        data['sodium'] = None

    try:
        potassium_rows = parse_sql_result(potassium_result)
        if potassium_rows and len(potassium_rows) > 0:
            row = potassium_rows[0]
            if isinstance(row, dict):
                data['potassium'] = parse_numeric(row.get('test_result'))
            else:
                data['potassium'] = 4.0
        else:
            data['potassium'] = 4.0
    except Exception as e:
        print(f"Warning: Could not parse potassium result: {e}", file=sys.stderr)
        data['potassium'] = 4.0

    try:
        glucose_rows = parse_sql_result(glucose_result)
        if glucose_rows and len(glucose_rows) > 0:
            row = glucose_rows[0]
            data['glucose'] = parse_numeric(row.get('test_result'))
            data['glucose_unit'] = row.get('unit', 'mg/dL')
        else:
            data['glucose'] = None
    except Exception as e:
        print(f"Warning: Could not parse glucose result: {e}", file=sys.stderr)
        data['glucose'] = None

    try:
        weight_rows = parse_sql_result(weight_result)
        if weight_rows and len(weight_rows) > 0:
            row = weight_rows[0]
            data['weight'] = parse_numeric(row.get('weight'))
            data['height'] = parse_numeric(row.get('height'))
            data['heart_rate'] = row.get('heart_rate')
            data['respiratory_rate'] = row.get('breathe')
            data['systolic_bp'] = row.get('systolic_pressure')
            data['diastolic_bp'] = row.get('diastolic_pressure')
    except Exception as e:
        print(f"Warning: Could not parse weight result: {e}", file=sys.stderr)
        data['weight'] = None

    try:
        info_rows = parse_sql_result(patient_info)
        if info_rows and len(info_rows) > 0:
            row = info_rows[0]
            data['gender'] = row.get('gender', 'Unknown')
            data['birth_date'] = row.get('birth_date')
    except Exception as e:
        print(f"Warning: Could not parse patient info: {e}", file=sys.stderr)
        data['gender'] = 'Unknown'

    try:
        adm_rows = parse_sql_result(admission_info)
        if adm_rows and len(adm_rows) > 0:
            doc_content = adm_rows[0].get('document_content', '')
            if doc_content:
                import re
                age_match = re.search(r'(\d+)-year-old', doc_content)
                if age_match:
                    data['age_from_record'] = int(age_match.group(1))
    except Exception as e:
        print(f"Warning: Could not parse admission record: {e}", file=sys.stderr)

    return data


def calculate_tbw_fraction(age_years: float, gender: str) -> float:
    """Determine total body water fraction based on age and gender."""
    if age_years < 1:
        return 0.7
    elif age_years <= 12:
        return 0.6
    elif gender.lower() in ['male', 'm']:
        return 0.5 if age_years >= 65 else 0.6
    else:
        return 0.45 if age_years >= 65 else 0.5


def calculate_age(birth_date) -> float:
    """Calculate age in years from birth date."""
    if birth_date is None:
        return None
    if isinstance(birth_date, str):
        birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
    today = datetime.now().date()
    age = (today - birth_date).days / 365.25
    return age


def calculate_corrected_sodium(measured_na, glucose_mg_dL, method='auto'):
    """
    Calculate sodium corrected for hyperglycemia.

    Methods:
      'katz':    1.6 mEq/L per 100 mg/dL glucose above 100 (traditional)
      'hillier': 2.4 mEq/L per 100 mg/dL glucose above 100 (validated for glucose >400)
      'auto':    Uses Hillier for glucose >400, Katz otherwise

    References:
      Katz MA. N Engl J Med. 1973;289(16):843-844.
      Hillier TA, et al. Am J Med. 1999;106(4):399-403.
    """
    if glucose_mg_dL is None or glucose_mg_dL <= 100:
        return measured_na, 1.6
    if method == 'hillier' or (method == 'auto' and glucose_mg_dL > 400):
        factor = 2.4
    else:
        factor = 1.6
    correction = factor * (glucose_mg_dL - 100) / 100
    return measured_na + correction, factor


def androgue_madias_delta_na(na_infusate, k_infusate, na_serum, tbw):
    """
    Adrogue-Madias formula: change in serum sodium per liter of infusate.
    DeltaNa = (Na_infusate + K_infusate - Na_serum) / (TBW + 1)
    """
    return (na_infusate + k_infusate - na_serum) / (tbw + 1)


def calculate_glucose_na_projection(glucose_current, glucose_target, correction_factor):
    """
    Calculate the expected Na+ rise from glucose normalization alone.
    For every 100 mg/dL decrease in glucose, Na+ rises by correction_factor.
    """
    glucose_drop = max(0, glucose_current - glucose_target)
    na_rise = correction_factor * glucose_drop / 100
    return na_rise


def calculate_hyponatremia_correction(na_serum, tbw, target_na_24h=8,
                                      potassium=4.0, glucose=None,
                                      correction_factor=1.6):
    """Calculate correction plan for hyponatremia with glucose awareness."""
    infusates = {
        "3% NaCl (513 mEq/L)": {"na": 513, "k": 0},
        "0.9% NaCl (154 mEq/L)": {"na": 154, "k": 0},
        "0.45% NaCl (77 mEq/L)": {"na": 77, "k": 0},
        "Lactated Ringer's (130 mEq/L)": {"na": 130, "k": 4},
    }

    # Calculate projected Na+ rise from glucose normalization
    glucose_na_rise = 0
    if glucose and glucose > 100:
        glucose_na_rise = calculate_glucose_na_projection(
            glucose, 150, correction_factor  # assume glucose drops to ~150
        )

    # Adjust target: fluid contribution must not push total above safe limit
    # Total Na rise = glucose-mediated rise + fluid-mediated rise
    # Total must be <= target_na_24h
    fluid_target = max(0, target_na_24h - glucose_na_rise)

    results = {}
    for name, ions in infusates.items():
        delta = androgue_madias_delta_na(ions["na"], ions["k"], na_serum, tbw)
        if delta > 0:
            vol_needed = fluid_target / delta if fluid_target > 0 else 0
            rate_ml_hr = (vol_needed * 1000) / 24 if vol_needed > 0 else 0
        else:
            # Hypotonic fluid: will lower Na (useful for counterbalancing glucose effect)
            vol_needed = None
            rate_ml_hr = None
        results[name] = {
            "delta_na_per_liter": round(delta, 2),
            "volume_needed_L": round(vol_needed, 3) if vol_needed is not None else None,
            "rate_mL_per_hr": round(rate_ml_hr, 1) if rate_ml_hr is not None else None,
            "note": "Lowers Na+ (counterbalances glucose effect)" if delta < 0 else None,
        }

    results["_meta"] = {
        "glucose_mediated_na_rise_24h": round(glucose_na_rise, 1),
        "fluid_target_na_rise_24h": round(fluid_target, 1),
        "total_target_na_rise_24h": target_na_24h,
        "glucose_assumed_target": 150,
    }

    return results


def generate_hyponatremia_trajectory(na_serum, tbw, glucose, correction_factor,
                                     infusate_na, infusate_k, rate_ml_hr,
                                     glucose_drop_per_hr=75):
    """
    Generate a 24-hour trajectory combining glucose correction and fluid effects.
    Returns list of (hour, projected_na, glucose, delta_na_from_baseline).
    """
    trajectory = []
    current_na = na_serum
    current_glucose = glucose

    for hour in range(0, 25, 2):
        if hour > 0:
            # Glucose drop over 2 hours
            glucose_drop = min(glucose_drop_per_hr * 2, current_glucose - 100)
            glucose_drop = max(0, glucose_drop)
            current_glucose -= glucose_drop

            # Na rise from glucose drop
            na_from_glucose = correction_factor * glucose_drop / 100

            # Na change from infusate over 2 hours
            delta_per_liter = androgue_madias_delta_na(
                infusate_na, infusate_k, current_na, tbw
            )
            volume_l = (rate_ml_hr * 2) / 1000
            na_from_fluid = delta_per_liter * volume_l

            current_na += na_from_glucose + na_from_fluid

        delta_total = current_na - na_serum
        trajectory.append({
            "hour": hour,
            "glucose": round(current_glucose, 0),
            "projected_na": round(current_na, 1),
            "delta_na": round(delta_total, 1),
            "status": "SAFE" if abs(delta_total) <= 8 else (
                "CAUTION" if abs(delta_total) <= 10 else "DANGER"
            )
        })

    return trajectory


def calculate_hypernatremia_correction(na_serum, tbw, weight_kg,
                                        target_na_24h=10, potassium=4.0):
    """Calculate correction plan for hypernatremia."""
    fwd = tbw * ((na_serum / 145.0) - 1)
    target_decrease = min(target_na_24h, na_serum - 145)
    target_na = na_serum - target_decrease

    infusates = {
        "D5W (0 mEq/L)": {"na": 0, "k": 0},
        "0.45% NaCl (77 mEq/L)": {"na": 77, "k": 0},
        "D5W + 0.45% NaCl (77 mEq/L)": {"na": 77, "k": 0},
        "0.9% NaCl (154 mEq/L)": {"na": 154, "k": 0},
        "D5W + 0.2% NaCl (34 mEq/L)": {"na": 34, "k": 0},
    }

    results = {}
    for name, ions in infusates.items():
        delta = androgue_madias_delta_na(ions["na"], ions["k"], na_serum, tbw)
        if delta < 0:
            vol_needed = abs(target_decrease / delta)
            rate_ml_hr = (vol_needed * 1000) / 24
            results[name] = {
                "delta_na_per_liter": round(delta, 2),
                "volume_for_target_L": round(vol_needed, 3),
                "rate_mL_per_hr": round(rate_ml_hr, 1),
            }
        else:
            results[name] = {
                "delta_na_per_liter": round(delta, 2),
                "volume_for_target_L": None,
                "rate_mL_per_hr": None,
                "note": "This fluid would not correct hypernatremia"
            }

    if weight_kg <= 10:
        maintenance_ml_day = weight_kg * 100
    elif weight_kg <= 20:
        maintenance_ml_day = 1000 + (weight_kg - 10) * 50
    else:
        maintenance_ml_day = 1500 + (weight_kg - 20) * 20
    maintenance_ml_hr = maintenance_ml_day / 24

    return {
        "free_water_deficit_L": round(fwd, 3),
        "free_water_deficit_mL": round(fwd * 1000, 1),
        "target_sodium_decrease_per_24h": target_decrease,
        "target_sodium_24h": target_na,
        "infusate_options": results,
        "maintenance_mL_day": maintenance_ml_day,
        "maintenance_mL_hr": round(maintenance_ml_hr, 1),
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Sodium Correction Rate Calculator for Hypo/Hypernatremia"
    )
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID for EHR lookup")
    parser.add_argument("--weight_kg", type=float, default=None,
                        help="Patient weight in kg (overrides EHR data)")
    parser.add_argument("--sodium", type=float, default=None,
                        help="Current serum sodium in mEq/L (overrides EHR data)")
    parser.add_argument("--age_years", type=float, default=None,
                        help="Patient age in years (overrides EHR data)")
    parser.add_argument("--target_correction_24h", type=float, default=8,
                        help="Target Na correction per 24h in mEq/L (default: 8)")
    parser.add_argument("--potassium", type=float, default=None,
                        help="Serum potassium in mEq/L (default: auto or 4.0)")
    parser.add_argument("--glucose", type=float, default=None,
                        help="Serum glucose in mg/dL (overrides EHR data)")

    args = parser.parse_args()

    patient_data = await get_patient_data(args.patient_id)

    weight = args.weight_kg or patient_data.get('weight')
    sodium = args.sodium or patient_data.get('sodium')
    glucose = args.glucose if args.glucose is not None else patient_data.get('glucose')
    potassium = args.potassium or patient_data.get('potassium', 4.0)
    age_years = args.age_years

    # Calculate corrected sodium using both Katz and Hillier
    corrected_na_katz, katz_factor = calculate_corrected_sodium(
        sodium, glucose, method='katz'
    )
    corrected_na_hillier, hillier_factor = calculate_corrected_sodium(
        sodium, glucose, method='hillier'
    )
    corrected_na_auto, auto_factor = calculate_corrected_sodium(
        sodium, glucose, method='auto'
    )

    # Use auto-corrected sodium (Hillier for glucose>400, Katz otherwise)
    use_sodium = corrected_na_auto
    use_factor = auto_factor

    if age_years is None and patient_data.get('birth_date'):
        age_years = calculate_age(patient_data['birth_date'])
    if age_years is None and patient_data.get('age_from_record'):
        age_years = float(patient_data['age_from_record'])

    if weight is None:
        print("ERROR: Weight not found. Please provide --weight_kg", file=sys.stderr)
        sys.exit(1)
    if sodium is None:
        print("ERROR: Sodium not found. Please provide --sodium", file=sys.stderr)
        sys.exit(1)

    if age_years is None:
        if weight <= 15:
            age_years = 2
        elif weight <= 30:
            age_years = 8
        else:
            age_years = 40

    gender = patient_data.get('gender', 'Unknown')
    tbw_fraction = calculate_tbw_fraction(age_years, gender)
    tbw = weight * tbw_fraction

    print("=" * 70)
    print("SODIUM CORRECTION RATE CALCULATOR")
    print("Adrogue-Madias Method with Glucose-Aware Dynamic Modeling")
    print("=" * 70)
    print()
    print(f"Patient ID: {args.patient_id}")
    print(f"Weight: {weight} kg")
    print(f"Estimated Age: {age_years:.1f} years")
    print(f"Gender: {gender}")
    print(f"TBW Fraction: {tbw_fraction}")
    print(f"Total Body Water: {tbw:.2f} L")
    print(f"Measured Serum Sodium: {sodium} mEq/L")

    if glucose and glucose > 100:
        print(f"Glucose: {glucose} mg/dL")
        print()
        print("Sodium Correction for Hyperglycemia:")
        katz_corr = katz_factor * (glucose - 100) / 100
        hillier_corr = hillier_factor * (glucose - 100) / 100
        print(f"  Katz (1.6/100):    +{katz_corr:.1f} mEq/L -> Corrected Na+: {corrected_na_katz:.1f} mEq/L")
        print(f"  Hillier (2.4/100): +{hillier_corr:.1f} mEq/L -> Corrected Na+: {corrected_na_hillier:.1f} mEq/L")
        if glucose > 400:
            print(f"  ** Using Hillier factor (glucose >400 mg/dL) **")
            print(f"  Corrected Serum Sodium: {corrected_na_hillier:.1f} mEq/L")
        else:
            print(f"  ** Using Katz factor (glucose <=400 mg/dL) **")
            print(f"  Corrected Serum Sodium: {corrected_na_katz:.1f} mEq/L")
        print()
        print(f"  CRITICAL: As glucose falls with insulin, Na+ will RISE independently.")
        glucose_na_rise = calculate_glucose_na_projection(
            glucose, 150, use_factor
        )
        print(f"  Projected Na+ rise from glucose normalization (to 150): "
              f"+{glucose_na_rise:.1f} mEq/L")
        print(f"  This is the DOMINANT driver of Na+ change - fluid choice must")
        print(f"  COUNTERBALANCE, not amplify, this effect.")
    else:
        print(f"Glucose: Normal or not available (no correction applied)")
    if potassium:
        print(f"Serum Potassium: {potassium} mEq/L")
    print()

    decision_sodium = use_sodium

    if decision_sodium < 135:
        print("=" * 70)
        print("CONDITION: HYPONATREMIA (after glucose correction)")
        severity = 'Mild' if decision_sodium >= 130 else 'Moderate' if decision_sodium >= 125 else 'Severe'
        print(f"Severity: {severity} ({decision_sodium:.1f} mEq/L)")
        print("=" * 70)
        print()

        results = calculate_hyponatremia_correction(
            decision_sodium, tbw, args.target_correction_24h, potassium,
            glucose=glucose, correction_factor=use_factor
        )

        meta = results.pop("_meta", {})
        if meta:
            print("GLUCOSE-AWARE CORRECTION PLANNING:")
            print(f"  Na+ rise from glucose normalization (to ~150): "
                  f"+{meta['glucose_mediated_na_rise_24h']:.1f} mEq/L")
            print(f"  Remaining Na+ rise budget for fluids: "
                  f"+{meta['fluid_target_na_rise_24h']:.1f} mEq/L")
            print(f"  Total target Na+ rise over 24h: "
                  f"{meta['total_target_na_rise_24h']} mEq/L")
            if meta['fluid_target_na_rise_24h'] <= 0:
                print(f"  *** GLUCOSE CORRECTION ALONE MAY EXCEED SAFE LIMIT ***")
                print(f"  *** Use HYPOTONIC fluids (0.45% NaCl) to counterbalance ***")
            print()

        print("Adrogue-Madias Infusate Analysis:")
        print("-" * 60)
        for name, data in results.items():
            print(f"  {name}:")
            print(f"    DeltaNa per liter: {data['delta_na_per_liter']:+.2f} mEq/L")
            if data.get('volume_needed_L') is not None and data['volume_needed_L'] > 0:
                print(f"    Volume for {meta.get('fluid_target_na_rise_24h', args.target_correction_24h):.1f} mEq/L rise: "
                      f"{data['volume_needed_L']:.3f} L")
                print(f"    Rate over 24h: {data['rate_mL_per_hr']:.1f} mL/hr")
            if data.get('note'):
                print(f"    Note: {data['note']}")
            print()

        # Generate trajectory with 0.45% NaCl (recommended for hyperglycemia)
        if glucose and glucose > 200:
            print("=" * 70)
            print("RECOMMENDED 24-HOUR TRAJECTORY: 0.45% NaCl at 200 mL/hr")
            print("=" * 70)
            trajectory = generate_hyponatremia_trajectory(
                decision_sodium, tbw, glucose, use_factor,
                infusate_na=77, infusate_k=0, rate_ml_hr=200,
                glucose_drop_per_hr=75
            )
            print(f"{'Hour':>4} | {'Glucose':>8} | {'Proj Na+':>8} | {'Delta Na+':>9} | {'Status':>8}")
            print("-" * 50)
            for t in trajectory:
                print(f"{t['hour']:>4} | {t['glucose']:>6.0f} | {t['projected_na']:>6.1f} | "
                      f"{t['delta_na']:>+7.1f} | {t['status']:>8}")
            print()

            # Compare with 0.9% NaCl
            print("COMPARISON: 0.9% NaCl at 250 mL/hr (shows overcorrection risk):")
            trajectory_ns = generate_hyponatremia_trajectory(
                decision_sodium, tbw, glucose, use_factor,
                infusate_na=154, infusate_k=0, rate_ml_hr=250,
                glucose_drop_per_hr=75
            )
            print(f"{'Hour':>4} | {'Glucose':>8} | {'Proj Na+':>8} | {'Delta Na+':>9} | {'Status':>8}")
            print("-" * 50)
            for t in trajectory_ns:
                print(f"{t['hour']:>4} | {t['glucose']:>6.0f} | {t['projected_na']:>6.1f} | "
                      f"{t['delta_na']:>+7.1f} | {t['status']:>8}")
            print()

        # Clinical recommendations
        print("=" * 70)
        print("CLINICAL RECOMMENDATIONS")
        print("=" * 70)
        print()
        if glucose and glucose > 200:
            print("PHASE 1 - Initial Volume Resuscitation (0-2 hours):")
            print("  -> 0.9% NaCl at 500-1000 mL/hr x 1-2 hours")
            print("  -> Goal: Restore intravascular volume")
            print("  -> Start insulin ONLY after K+ confirmed >= 3.3 mEq/L")
            print()
            print("PHASE 2 - Ongoing Hydration (2-12 hours):")
            print("  -> Switch to 0.45% NaCl at 150-250 mL/hr")
            delta_half = androgue_madias_delta_na(77, 0, decision_sodium, tbw)
            print(f"  -> DeltaNa per L of 0.45% NaCl: {delta_half:+.2f} mEq/L")
            if delta_half < 0:
                print("  -> This SLIGHTLY LOWERS Na+, counterbalancing glucose effect!")
            print("  -> Continue insulin to lower glucose by 50-75 mg/dL/hr")
            print("  -> Add K+ supplementation as needed")
            print()
            print("PHASE 3 - Transition (12-24 hours):")
            print("  -> When glucose <250 mg/dL, add D5W to IV fluids")
            print("  -> D5W + 0.45% NaCl at 150-200 mL/hr")
            print("  -> Switch insulin to subcutaneous when tolerating PO")
        else:
            print("Standard hyponatremia correction with isotonic/hypertonic saline")
            print(f"Target: <= {args.target_correction_24h} mEq/L rise over 24 hours")

        print()
        print("MONITORING:")
        print("  -> Check Na+ every 2 hours for first 12 hours")
        print("  -> Check glucose every 1 hour while on insulin drip")
        print("  -> If Na+ rises >10 mEq/L/24h: switch to D5W + 0.2% NaCl")
        print("  -> If Na+ rises >12 mEq/L/24h: URGENT D5W 3 mL/kg/hr + DDAVP 1-2 mcg IV")
        print("  -> Osmotic demyelination risk if correction >10-12 mEq/L/24h")

    elif decision_sodium > 145:
        print("=" * 70)
        print("CONDITION: HYPERNATREMIA")
        severity = 'Mild' if decision_sodium <= 150 else 'Moderate' if decision_sodium <= 160 else 'Severe'
        print(f"Severity: {severity} ({decision_sodium:.1f} mEq/L)")
        if glucose and glucose > 100:
            print(f"NOTE: Hypernatremia is REVEALED after correcting for glucose dilution")
        print("=" * 70)
        print()

        results = calculate_hypernatremia_correction(
            decision_sodium, tbw, weight, args.target_correction_24h, potassium
        )
        print(f"Free Water Deficit: {results['free_water_deficit_mL']:.0f} mL ({results['free_water_deficit_L']:.3f} L)")
        print(f"Target Na+ Decrease: {results['target_sodium_decrease_per_24h']} mEq/L per 24h")
        print(f"Target Na+ at 24h: {results['target_sodium_24h']} mEq/L")
        print()
        print("Adrogue-Madias Infusate Analysis:")
        print("-" * 60)
        for name, data in results['infusate_options'].items():
            print(f"  {name}:")
            print(f"    DeltaNa per liter: {data['delta_na_per_liter']:+.2f} mEq/L")
            if data.get('volume_for_target_L') is not None:
                print(f"    Volume for {args.target_correction_24h} mEq/L drop: {data['volume_for_target_L']*1000:.0f} mL")
                print(f"    Rate over 24h: {data['rate_mL_per_hr']:.1f} mL/hr")
            elif data.get('note'):
                print(f"    Note: {data['note']}")
            print()
        print(f"Maintenance Fluids: {results['maintenance_mL_day']:.0f} mL/day ({results['maintenance_mL_hr']:.0f} mL/hr)")

    else:
        print("=" * 70)
        print("CONDITION: NORMAL SODIUM (after glucose correction)")
        print(f"Corrected Sodium: {decision_sodium:.1f} mEq/L (Normal: 135-145)")
        print("=" * 70)
        print()

        if glucose and glucose > 200:
            print("WARNING: Although corrected Na+ is normal, glucose is significantly")
            print(f"elevated ({glucose} mg/dL). As glucose normalizes with insulin,")
            glucose_na_rise = calculate_glucose_na_projection(
                glucose, 150, use_factor
            )
            projected_na = decision_sodium + glucose_na_rise
            print(f"Na+ will rise by ~+{glucose_na_rise:.1f} mEq/L to ~{projected_na:.1f} mEq/L.")
            print()
            if projected_na > 145:
                print("*** PROJECTED HYPERNATREMIA as glucose normalizes ***")
                print("Use HYPOTONIC fluids (0.45% NaCl or D5W) to provide free water.")
            else:
                print("Projected Na+ remains within or near normal range.")
                print("Use 0.45% NaCl for volume replacement to avoid overcorrection.")
            print()

            # Show trajectory
            print("RECOMMENDED 24-HOUR TRAJECTORY: 0.45% NaCl at 200 mL/hr")
            trajectory = generate_hyponatremia_trajectory(
                decision_sodium, tbw, glucose, use_factor,
                infusate_na=77, infusate_k=0, rate_ml_hr=200,
                glucose_drop_per_hr=75
            )
            print(f"{'Hour':>4} | {'Glucose':>8} | {'Proj Na+':>8} | {'Delta Na+':>9} | {'Status':>8}")
            print("-" * 50)
            for t in trajectory:
                print(f"{t['hour']:>4} | {t['glucose']:>6.0f} | {t['projected_na']:>6.1f} | "
                      f"{t['delta_na']:>+7.1f} | {t['status']:>8}")
        else:
            print("No sodium correction needed. Standard maintenance fluids appropriate.")

    print()
    print("=" * 70)
    print("DISCLAIMER: This calculator is for clinical decision support only.")
    print("Always correlate with clinical picture and monitor frequently.")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
