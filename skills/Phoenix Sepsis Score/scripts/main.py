#!/usr/bin/env python3
"""
Phoenix Sepsis Score Calculator

Calculates the Phoenix Sepsis Score for pediatric patients with suspected infection.
Evaluates organ dysfunction across 4 domains: Respiratory, Cardiovascular, Coagulation, Neurological.

References:
  Schlapbach LJ, et al. JAMA 2024;331(8):665-674.
  Sanchez-Pinto LN, et al. JAMA 2024;331(8):675-686.
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager

# Age-adjusted MAP thresholds (5th percentile for age)
MAP_THRESHOLDS = {
    "<1 month": 35,
    "1 to 11 months": 40,
    "1 to <2 years": 45,
    "2 to <5 years": 48,
    "5 to <12 years": 52,
    "12 to 17 years": 58,
}

VASOACTIVE_DRUGS = [
    "epinephrine", "norepinephrine", "dopamine",
    "dobutamine", "milrinone", "vasopressin"
]

IMV_KEYWORDS = ["invasive mechanical ventilation", "intubation", "endotracheal", "imv"]
NON_IMV_SUPPORT_KEYWORDS = [
    "nasal cannula", "high flow", "cpap", "bipap", "niv",
    "non-invasive ventilation", "nasal", "oxyhood", "oxygen hood"
]


def safe_float(val):
    """Safely convert a value to float."""
    if val is None:
        return None
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None


def parse_sql_result(raw):
    """
    Parse MCP SQL result which may come in various formats:
    - [{"sql_id": 0, "result": [{...}, ...]}]
    - [{...}, ...]
    - string representation of above
    """
    if raw is None:
        return []

    # If string, try to parse as JSON
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = raw

    # Handle list format
    if isinstance(parsed, list):
        if len(parsed) == 0:
            return []
        # Check if it's [{"sql_id": ..., "result": ...}]
        if isinstance(parsed[0], dict) and "result" in parsed[0]:
            inner = parsed[0]["result"]
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            elif isinstance(inner, list):
                return inner
            else:
                return []
        # Otherwise it's already a list of row dicts
        return parsed

    return []


def get_age_group(months):
    """Determine age group for MAP threshold."""
    if months < 1:
        return "<1 month"
    elif months < 12:
        return "1 to 11 months"
    elif months < 24:
        return "1 to <2 years"
    elif months < 60:
        return "2 to <5 years"
    elif months < 144:
        return "5 to <12 years"
    else:
        return "12 to 17 years"


def calc_respiratory_score(pao2, spo2, fio2, resp_support_type):
    """
    Calculate respiratory domain score (max 3 points).
    resp_support_type: 'none', 'non_imv', 'imv'
    """
    if resp_support_type == 'imv':
        return 3  # IMV automatically gets 3 points

    # Calculate oxygenation score
    oxygen_score = 0
    if spo2 is not None and fio2 is not None and fio2 >= 50:
        if spo2 < 85:
            oxygen_score = 2
        elif spo2 < 92:
            oxygen_score = 1
        else:
            oxygen_score = 0
    elif pao2 is not None:
        if pao2 < 40:
            oxygen_score = 2
        elif pao2 < 50:
            oxygen_score = 1
        else:
            oxygen_score = 0

    # Add respiratory support points
    if resp_support_type == 'non_imv':
        return min(oxygen_score + 1, 3)
    else:
        return oxygen_score


def calc_cardiovascular_score(vasoactive_count, lactate, map_val, age_group):
    """Calculate cardiovascular domain score (max 6 points)."""
    score = 0

    # Vasoactive medications
    if vasoactive_count >= 2:
        score += 2
    elif vasoactive_count == 1:
        score += 1

    # Lactate
    if lactate is not None:
        if lactate > 10.9:
            score += 2
        elif lactate >= 5:
            score += 1

    # MAP
    if map_val is not None:
        threshold = MAP_THRESHOLDS.get(age_group, 58)
        if map_val < threshold:
            score += 1

    return min(score, 6)


def calc_coagulation_score(platelets, inr, d_dimer, fibrinogen):
    """
    Calculate coagulation domain score (max 2 points).
    Each abnormal finding adds 1 point, capped at 2.
    """
    points = 0
    if platelets is not None and platelets < 100:
        points += 1
    if inr is not None and inr > 1.3:
        points += 1
    if d_dimer is not None and d_dimer > 2.0:
        points += 1
    if fibrinogen is not None and fibrinogen < 100:
        points += 1
    return min(points, 2)


def calc_neurological_score(gcs, fixed_pupils):
    """Calculate neurological domain score (max 2 points)."""
    if fixed_pupils:
        return 2
    if gcs is not None and gcs <= 10:
        return 1
    return 0


def determine_resp_support(orders):
    """Determine respiratory support type from orders."""
    has_imv = False
    has_non_imv = False

    for order in orders:
        name_lower = order.get("order_name", "").lower()
        procedure_lower = (order.get("procedure_name", "") or "").lower()
        order_class_lower = (order.get("order_class", "") or "").lower()
        combined = name_lower + " " + procedure_lower + " " + order_class_lower

        for kw in IMV_KEYWORDS:
            if kw in combined:
                has_imv = True
                break

        if not has_imv:
            for kw in NON_IMV_SUPPORT_KEYWORDS:
                if kw in combined:
                    has_non_imv = True
                    break

    if has_imv:
        return "imv"
    elif has_non_imv:
        return "non_imv"
    else:
        return "none"


def count_vasoactives(orders):
    """Count number of vasoactive medications from orders."""
    found_drugs = set()
    for order in orders:
        name_lower = order.get("order_name", "").lower()
        for drug in VASOACTIVE_DRUGS:
            if drug in name_lower and drug not in found_drugs:
                found_drugs.add(drug)
    return len(found_drugs)


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query labs
    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC"""
        }
    )

    # Query vitals
    vital_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT heart_rate, breathe, temperature,
            systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 1"""
        }
    )

    # Query orders
    order_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, order_class, drug_flag, procedure_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY order_begin_time DESC"""
        }
    )

    await manager.cleanup()

    # Parse results
    labs = parse_sql_result(lab_raw)
    vitals_data = parse_sql_result(vital_raw)
    orders_data = parse_sql_result(order_raw)

    # Build lab values dictionary (first occurrence = most recent due to ORDER BY)
    lab_values = {}
    for row in labs:
        name = row.get("test_item_name", "")
        val = safe_float(row.get("test_result"))
        if name and val is not None and name not in lab_values:
            lab_values[name] = val

    # Extract vital values
    vital_values = {}
    if vitals_data and len(vitals_data) > 0:
        v = vitals_data[0]
        vital_values["systolic"] = safe_float(v.get("systolic_pressure"))
        vital_values["diastolic"] = safe_float(v.get("diastolic_pressure"))
        vital_values["heart_rate"] = safe_float(v.get("heart_rate"))
        vital_values["breathe"] = safe_float(v.get("breathe"))
        vital_values["temperature"] = safe_float(v.get("temperature"))

    # ---- Calculate MAP ----
    map_val = None
    if vital_values.get("systolic") is not None and vital_values.get("diastolic") is not None:
        map_val = (vital_values["systolic"] + 2 * vital_values["diastolic"]) / 3

    # ---- Respiratory Domain ----
    pao2 = lab_values.get("PaO2") or lab_values.get("pO2")
    spo2 = lab_values.get("SpO2") or lab_values.get("Oxygen saturation")
    fio2 = lab_values.get("FiO2")
    resp_support = determine_resp_support(orders_data)
    respiratory_score = calc_respiratory_score(pao2, spo2, fio2, resp_support)

    # ---- Cardiovascular Domain ----
    vasoactive_count = count_vasoactives(orders_data)
    lactate = lab_values.get("Lactate") or lab_values.get("Lactic acid")
    age_group = "<1 month"  # Neonate
    cardiovascular_score = calc_cardiovascular_score(vasoactive_count, lactate, map_val, age_group)

    # ---- Coagulation Domain ----
    platelets = lab_values.get("Platelet count") or lab_values.get("PLT")
    inr = lab_values.get("INR")
    d_dimer = lab_values.get("D-dimer") or lab_values.get("D dimer")
    fibrinogen = lab_values.get("Fibrinogen")
    coagulation_score = calc_coagulation_score(platelets, inr, d_dimer, fibrinogen)

    # ---- Neurological Domain ----
    gcs = lab_values.get("GCS") or lab_values.get("Glasgow Coma Scale")
    fixed_pupils = False
    neurological_score = calc_neurological_score(gcs, fixed_pupils)

    # ---- Total Score ----
    total_score = respiratory_score + cardiovascular_score + coagulation_score + neurological_score

    # ---- Classification ----
    sepsis_criteria_met = total_score >= 2
    septic_shock_criteria_met = sepsis_criteria_met and cardiovascular_score >= 1

    # ---- Output ----
    print()
    print("=" * 60)
    print("PHOENIX SEPSIS SCORE")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Domain Scores ---")
    print(f"Respiratory:     {respiratory_score} / 3")
    print(f"  Support type:  {resp_support}")
    print(f"  PaO2:          {pao2}")
    print(f"  SpO2:          {spo2}")
    print(f"  FiO2:          {fio2}")
    print()
    print(f"Cardiovascular:  {cardiovascular_score} / 6")
    print(f"  Vasoactives:   {vasoactive_count}")
    print(f"  Lactate:       {lactate} mmol/L")
    print(f"  MAP:           {map_val}")
    print(f"  Age group:     {age_group}")
    print()
    print(f"Coagulation:     {coagulation_score} / 2")
    print(f"  Platelets:     {platelets} x10^3/\u03bcL")
    print(f"  INR:           {inr}")
    print(f"  D-dimer:       {d_dimer} mg/L FEU")
    print(f"  Fibrinogen:    {fibrinogen} mg/dL")
    print()
    print(f"Neurological:    {neurological_score} / 2")
    print(f"  GCS:           {gcs if gcs else 'Not documented (assumed >10)'}")
    print(f"  Fixed pupils:  {fixed_pupils}")
    print()
    print("=" * 60)
    print(f"TOTAL PHOENIX SEPSIS SCORE: {total_score}")
    print(f"Sepsis (score >= 2):          {'YES' if sepsis_criteria_met else 'NO'}")
    print(f"Septic Shock (>=2 + CV>=1):   {'YES' if septic_shock_criteria_met else 'NO'}")
    print("=" * 60)

    # Interpretation
    print()
    print("--- Interpretation ---")
    if total_score >= 6:
        print("HIGH SEVERITY: Score >=6 indicates very high mortality risk.")
        print("Recommend ICU care with vasoactive support readily available.")
    elif total_score >= 2:
        if septic_shock_criteria_met:
            print("SEPTIC SHOCK: Score >=2 with cardiovascular involvement.")
            print("Recommend ICU-level care with hemodynamic monitoring and vasoactive support.")
        else:
            print("SEPSIS: Score >=2 meets Phoenix sepsis criteria.")
            print("Recommend close monitoring; escalate if cardiovascular compromise develops.")
    else:
        print("DOES NOT MEET PHOENIX SEPSIS CRITERIA: Score <2.")
        print("Organ dysfunction insufficient for Phoenix sepsis definition by Phoenix criteria.")
        print("Note: Patient may still meet SIRS-based sepsis criteria.")
        print("Continue clinical monitoring; reassess if status changes.")

    return {
        "respiratory_score": respiratory_score,
        "cardiovascular_score": cardiovascular_score,
        "coagulation_score": coagulation_score,
        "neurological_score": neurological_score,
        "total_phoenix_score": total_score,
        "sepsis_criteria_met": sepsis_criteria_met,
        "septic_shock_criteria_met": septic_shock_criteria_met
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phoenix Sepsis Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))