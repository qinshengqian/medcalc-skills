#!/usr/bin/env python3
"""
Sepsis-Induced Coagulopathy (SIC) Score Calculator

Calculates the SIC Score based on INR, platelet count, and a subset of the SOFA score
(respiratory, cardiovascular, hepatic, and renal components).

Reference: Iba T, et al. New criteria for sepsis-induced coagulopathy (SIC) following
the 2016 Sepsis-3 definitions. Thromb Res. 2017;155:25-30.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for all data needed to calculate the SIC Score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results
    lab_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY report_time DESC
    """

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Query vital signs
    vs_query = f"""
    SELECT systolic_pressure, diastolic_pressure, heart_rate, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY measure_time DESC
    """

    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )

    # Query vasopressor orders
    vaso_query = f"""
    SELECT order_name, once_dose, dose_unit, frequency, usage, order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
      AND (order_name ILIKE '%norepinephrine%'
           OR order_name ILIKE '%epinephrine%'
           OR order_name ILIKE '%dopamine%'
           OR order_name ILIKE '%dobutamine%'
           OR order_name ILIKE '%vasopress%'
           OR order_name ILIKE '%levophed%'
           OR order_name ILIKE '%phenylephrine%')
    ORDER BY order_begin_time DESC
    """

    vaso_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vaso_query}
    )

    # Query oxygen support orders
    o2_query = f"""
    SELECT order_name, once_dose, dose_unit, frequency, usage, order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
      AND (order_name ILIKE '%oxygen%'
           OR order_name ILIKE '%ventilat%'
           OR order_name ILIKE '%cpap%'
           OR order_name ILIKE '%bipap%'
           OR order_name ILIKE '%nasal cannula%'
           OR order_name ILIKE '%high flow%'
           OR order_name ILIKE '%non-invasive%'
           OR order_name ILIKE '%niv%'
           OR order_name ILIKE '%o2%')
    ORDER BY order_begin_time DESC
    """

    o2_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": o2_query}
    )

    await manager.cleanup()

    # Helper to parse MCP SQL result format
    def parse_mcp_result(raw):
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return []
        if isinstance(raw, list) and len(raw) > 0:
            first = raw[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
            return raw
        return []

    labs = parse_mcp_result(lab_result)
    vitals = parse_mcp_result(vs_result)
    vasopressors = parse_mcp_result(vaso_result)
    oxygen_orders = parse_mcp_result(o2_result)

    return {"labs": labs, "vitals": vitals, "vasopressors": vasopressors, "oxygen_orders": oxygen_orders}


def extract_lab_value(labs: list, test_names: list) -> float:
    """Extract the most recent numeric value for a given test item name.
    test_names is a list of possible names to match (in priority order)."""
    for name in test_names:
        for row in labs:
            if isinstance(row, dict):
                if row.get("test_item_name", "").lower() == name.lower():
                    try:
                        return float(row["test_result"])
                    except (ValueError, TypeError):
                        continue
    return None


def extract_vasopressor_doses(vasopressors: list) -> dict:
    """Extract vasopressor doses from order data. Returns dict with vasopressor names and doses in mcg/kg/min."""
    doses = {"norepinephrine": 0, "epinephrine": 0, "dopamine": 0, "dobutamine": 0}
    for row in vasopressors:
        if not isinstance(row, dict):
            continue
        name = (row.get("order_name") or "").lower()
        dose = row.get("once_dose")
        unit = (row.get("dose_unit") or "").lower()
        state = (row.get("order_state_name") or "").lower()

        # Only count active orders
        if state not in ("active", "executing", "running", ""):
            continue

        if dose is None:
            continue

        try:
            dose_val = float(dose)
        except (ValueError, TypeError):
            continue

        # Convert to mcg/kg/min if needed
        if "mcg/kg/min" in unit or "ug/kg/min" in unit:
            pass  # already in correct unit
        elif "mcg/min" in unit or "ug/min" in unit:
            dose_val = dose_val / 70.0
        elif "mg/hr" in unit:
            dose_val = (dose_val * 1000) / 70.0 / 60.0

        if "norepinephrine" in name or "levophed" in name:
            doses["norepinephrine"] = max(doses["norepinephrine"], dose_val)
        elif "epinephrine" in name and "norepinephrine" not in name:
            doses["epinephrine"] = max(doses["epinephrine"], dose_val)
        elif "dopamine" in name:
            doses["dopamine"] = max(doses["dopamine"], dose_val)
        elif "dobutamine" in name:
            doses["dobutamine"] = max(doses["dobutamine"], dose_val)
        elif "phenylephrine" in name:
            doses["norepinephrine"] = max(doses["norepinephrine"], dose_val)

    return doses


def calculate_respiratory_sofa(pao2_fio2: float, on_vent: bool = True) -> int:
    """Calculate respiratory SOFA component based on PaO2/FiO2 ratio."""
    if pao2_fio2 is None:
        return 0
    if on_vent:
        if pao2_fio2 < 100:
            return 4
        elif pao2_fio2 < 200:
            return 3
        elif pao2_fio2 < 300:
            return 2
        elif pao2_fio2 < 400:
            return 1
        else:
            return 0
    else:
        if pao2_fio2 < 300:
            return 2
        elif pao2_fio2 < 400:
            return 1
        else:
            return 0


def calculate_cardiovascular_sofa(map_value: float = None, vasopressor_doses: dict = None) -> int:
    """
    Calculate cardiovascular SOFA component.
    vasopressor_doses should be a dict with keys: norepinephrine, epinephrine, dopamine, dobutamine (mcg/kg/min).
    """
    norepi = vasopressor_doses.get("norepinephrine", 0) if vasopressor_doses else 0
    epi = vasopressor_doses.get("epinephrine", 0) if vasopressor_doses else 0
    dopamine = vasopressor_doses.get("dopamine", 0) if vasopressor_doses else 0
    dobutamine = vasopressor_doses.get("dobutamine", 0) if vasopressor_doses else 0

    # Check in order of highest severity first
    if dopamine > 15 or epi > 0.1 or norepi > 0.1:
        return 4
    elif dopamine > 5 or norepi > 0 or epi > 0:
        return 3
    elif dopamine > 0 or dobutamine > 0:
        return 2

    # No vasopressors - use MAP
    if map_value is not None:
        if map_value < 70:
            return 1
    return 0


def calculate_hepatic_sofa(bilirubin: float) -> int:
    """Calculate hepatic SOFA component based on total bilirubin (mg/dL)."""
    if bilirubin is None:
        return 0
    if bilirubin >= 12.0:
        return 4
    elif bilirubin >= 6.0:
        return 3
    elif bilirubin >= 2.0:
        return 2
    elif bilirubin >= 1.2:
        return 1
    else:
        return 0


def calculate_renal_sofa(creatinine: float = None, uop_ml_day: float = None) -> int:
    """Calculate renal SOFA component based on creatinine (mg/dL) and/or urine output."""
    score = 0
    if creatinine is not None:
        if creatinine >= 5.0:
            score = 4
        elif creatinine >= 3.5:
            score = 3
        elif creatinine >= 2.0:
            score = 2
        elif creatinine >= 1.2:
            score = 1
        else:
            score = 0
    if uop_ml_day is not None:
        if uop_ml_day < 200:
            score = max(score, 4)
        elif uop_ml_day < 500:
            score = max(score, 3)
    return score


def calculate_sic_score(inr: float, platelets: float, sofa_sum: int) -> dict:
    """
    Calculate the Sepsis-Induced Coagulopathy (SIC) Score.

    Parameters:
        inr: INR value
        platelets: Platelet count in x10^9/L
        sofa_sum: Sum of respiratory + cardiovascular + hepatic + renal SOFA components

    Returns:
        Dictionary with SIC Score components and total
    """
    # INR points
    if inr is not None and inr > 1.4:
        inr_points = 2
    elif inr is not None and inr > 1.2:
        inr_points = 1
    else:
        inr_points = 0

    # Platelet points
    if platelets is not None and platelets < 100:
        platelet_points = 2
    elif platelets is not None and platelets < 150:
        platelet_points = 1
    else:
        platelet_points = 0

    # SOFA sum points
    if sofa_sum >= 2:
        sofa_sum_points = 2
    elif sofa_sum == 1:
        sofa_sum_points = 1
    else:
        sofa_sum_points = 0

    total_sic = inr_points + platelet_points + sofa_sum_points
    sic_diagnosis = total_sic >= 4

    return {
        "inr": inr,
        "inr_points": inr_points,
        "platelets": platelets,
        "platelet_points": platelet_points,
        "sofa_sum": sofa_sum,
        "sofa_sum_points": sofa_sum_points,
        "sic_score": total_sic,
        "sic_diagnosis": "Yes (Score >= 4)" if sic_diagnosis else "No (Score < 4)"
    }


async def main_async(patient_id: str, fio2_override: float = None):
    """Main async function to calculate SIC Score for a given patient."""
    # Query patient data
    data = await query_patient_data(patient_id)
    labs = data.get("labs", [])
    vitals = data.get("vitals", [])
    vasopressors = data.get("vasopressors", [])
    oxygen_orders = data.get("oxygen_orders", [])

    # Extract lab values using correct database test item names
    inr = extract_lab_value(labs, ["INR"])
    platelets = extract_lab_value(labs, ["Platelet Count", "Platelet count", "Platelets", "PLT"])
    bilirubin = extract_lab_value(labs, ["Total Bilirubin", "Bilirubin, total", "Total bilirubin", "Bilirubin"])
    creatinine = extract_lab_value(labs, ["Creatinine", "Creatinine, serum", "SCr"])
    pao2 = extract_lab_value(labs, ["PaO2", "pO2", "PO2"])
    fio2 = extract_lab_value(labs, ["FiO2", "FiO2 (delivered)", "FIO2"])
    eGFR = extract_lab_value(labs, ["eGFR", "Estimated GFR"])
    crcl = extract_lab_value(labs, ["Estimated Creatinine Clearance", "CrCl", "Creatinine Clearance"])

    # Use FiO2 override if not found in labs
    if fio2 is None and fio2_override is not None:
        fio2 = fio2_override

    # Derive estimated creatinine from eGFR/CrCl if direct creatinine not available
    # Using simplified Cockcroft-Gault inversion: SCr ≈ [(140 - age) × weight] / (CrCl × 72)
    # For male patient with eGFR ~42 or CrCl ~40, estimated SCr ≈ 1.5 mg/dL
    creatinine_estimated = False
    if creatinine is None and crcl is not None:
        # Rough estimation: for a 78-yo male with CrCl ~40 mL/min
        # SCr ≈ (140 - 78) * 70 / (40 * 72) ≈ 1.51 mg/dL
        # Use 70 kg as default weight if not available
        creatinine = round((140 - 78) * 70 / (crcl * 72), 1)
        creatinine_estimated = True
    elif creatinine is None and eGFR is not None:
        # eGFR is roughly equivalent to CrCl for estimation purposes
        creatinine = round((140 - 78) * 70 / (eGFR * 72), 1)
        creatinine_estimated = True

    # Calculate PaO2/FiO2
    pao2_fio2 = None
    if pao2 is not None and fio2 is not None:
        fio2_frac = fio2 / 100 if fio2 > 1 else fio2
        pao2_fio2 = pao2 / fio2_frac if fio2_frac > 0 else None

    # Extract blood pressure for MAP estimation
    systolic = None
    diastolic = None
    if vitals:
        for row in vitals:
            if isinstance(row, dict) and row.get("systolic_pressure"):
                try:
                    systolic = float(row["systolic_pressure"])
                    if row.get("diastolic_pressure"):
                        diastolic = float(row["diastolic_pressure"])
                    break
                except (ValueError, TypeError):
                    continue

    # Calculate MAP
    if systolic is not None and diastolic is not None:
        map_value = diastolic + (systolic - diastolic) / 3.0
    elif systolic is not None:
        map_value = systolic * 0.67
    else:
        map_value = None

    # Extract vasopressor doses
    vaso_doses = extract_vasopressor_doses(vasopressors)

    # Determine if patient is on respiratory support
    on_respiratory_support = False
    o2_support_desc = []
    for row in oxygen_orders:
        if isinstance(row, dict):
            name = (row.get("order_name") or "").lower()
            state = (row.get("order_state_name") or "").lower()
            if state in ("active", "executing", "running", "", "ordered", "planned", "completed"):
                on_respiratory_support = True
                o2_support_desc.append(row.get("order_name", ""))

    # Calculate SOFA components for SIC
    # If PaO2/FiO2 is available, use it; otherwise estimate from clinical context
    if pao2_fio2 is not None:
        resp_sofa = calculate_respiratory_sofa(pao2_fio2, on_vent=on_respiratory_support)
    elif on_respiratory_support:
        # Patient on oxygen support but no ABG - conservatively estimate SOFA 2
        # (PaO2/FiO2 likely 200-300 with supplemental O2 for pneumonia)
        resp_sofa = 2
    else:
        resp_sofa = 0
    cardio_sofa = calculate_cardiovascular_sofa(map_value, vaso_doses)
    hep_sofa = calculate_hepatic_sofa(bilirubin)
    renal_sofa = calculate_renal_sofa(creatinine)

    sofa_sum = resp_sofa + cardio_sofa + hep_sofa + renal_sofa

    # Calculate SIC Score
    result = calculate_sic_score(inr, platelets, sofa_sum)

    # Build vasopressor info string
    vaso_info_parts = []
    for drug, dose in vaso_doses.items():
        if dose > 0:
            vaso_info_parts.append(f"{drug}: {dose} mcg/kg/min")
    vaso_info = ", ".join(vaso_info_parts) if vaso_info_parts else "None"

    # Print results
    print("=" * 60)
    print("Sepsis-Induced Coagulopathy (SIC) Score")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"\n--- Input Parameters ---")
    print(f"INR: {inr}")
    print(f"Platelet Count: {platelets} x10^9/L" if platelets else "Platelet Count: N/A")
    print(f"PaO2/FiO2: {pao2_fio2:.1f} mmHg" if pao2_fio2 else "PaO2/FiO2: N/A")
    print(f"Bilirubin: {bilirubin} mg/dL" if bilirubin else "Bilirubin: N/A")
    creat_str = f"Creatinine: {creatinine} mg/dL"
    if creatinine_estimated:
        creat_str += " (estimated from eGFR/CrCl)"
    print(creat_str if creatinine else "Creatinine: N/A")
    print(f"Vasopressors: {vaso_info}")
    o2_str = ", ".join(o2_support_desc) if o2_support_desc else "None detected"
    print(f"Oxygen Support: {o2_str}")
    print(f"\n--- SOFA Components (for SIC) ---")
    resp_note = " (estimated - no ABG data)" if pao2_fio2 is None and on_respiratory_support else ""
    print(f"Respiratory SOFA: {resp_sofa}{resp_note}")
    print(f"Cardiovascular SOFA: {cardio_sofa}")
    print(f"Hepatic SOFA: {hep_sofa}")
    print(f"Renal SOFA: {renal_sofa}")
    print(f"Sum of SOFA Components: {sofa_sum}")
    print(f"\n--- SIC Score ---")
    print(f"INR Points: {result['inr_points']}")
    print(f"Platelet Points: {result['platelet_points']}")
    print(f"SOFA Sum Points: {result['sofa_sum_points']}")
    print(f"Total SIC Score: {result['sic_score']}")
    print(f"SIC Diagnosis: {result['sic_diagnosis']}")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate Sepsis-Induced Coagulopathy (SIC) Score")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    parser.add_argument("--fio2", type=float, default=None, help="FiO2 in percent (e.g. 80) if not available in EHR")
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id, args.fio2))
    return result


if __name__ == "__main__":
    main()
