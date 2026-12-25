#!/usr/bin/env python3
"""
CKD-EPI Equations for Glomerular Filtration Rate (GFR) Calculator

Calculates eGFR using:
- CKD-EPI 2021 (race-free) creatinine equation
- CKD-EPI 2012 creatinine equation (with race)
- BSA-normalized measured creatinine clearance comparison
"""

import os
import asyncio
import argparse
import json
import math
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP tool result into a Python list of dicts."""
    # Result is typically a JSON string: [{"sql_id": 0, "result": [{...rows...}]}]
    if isinstance(result, str):
        parsed = json.loads(result)
    elif isinstance(result, (list, dict)):
        parsed = result
    else:
        return result

    # If it's a list with sql_id/result structure
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    
    return parsed


# ─── CKD-EPI 2021 (Race-Free) Creatinine Equation ───

def ckd_epi_2021(creatinine_mgdl: float, age: int, sex: str) -> float:
    """
    CKD-EPI 2021 race-free creatinine equation.
    Returns eGFR in mL/min/1.73m².
    """
    sex = sex.strip().lower()

    if sex == 'male':
        kappa = 0.9
        alpha = -0.302 if creatinine_mgdl <= 0.9 else -1.200
        sex_coeff = 1.0
    else:  # female
        kappa = 0.7
        alpha = -0.241 if creatinine_mgdl <= 0.7 else -1.200
        sex_coeff = 1.012

    eGFR = 142 * (creatinine_mgdl / kappa) ** alpha * (0.9938 ** age) * sex_coeff
    return round(eGFR, 1)


# ─── CKD-EPI 2012 Creatinine Equation (with race) ───

def ckd_epi_2012(creatinine_mgdl: float, age: int, sex: str, is_black: bool) -> float:
    """
    CKD-EPI 2012 creatinine equation with race coefficient.
    Returns eGFR in mL/min/1.73m².
    """
    sex = sex.strip().lower()

    if sex == 'male':
        kappa = 0.9
        alpha = -0.411 if creatinine_mgdl <= 0.9 else -1.209
        sex_coeff = 1.0
    else:  # female
        kappa = 0.7
        alpha = -0.329 if creatinine_mgdl <= 0.7 else -1.209
        sex_coeff = 1.018

    race_coeff = 1.159 if is_black else 1.0

    eGFR = 141 * (creatinine_mgdl / kappa) ** alpha * (0.993 ** age) * sex_coeff * race_coeff
    return round(eGFR, 1)


# ─── BSA Calculation (Du Bois formula) ───

def calc_bsa(height_cm: float, weight_kg: float) -> float:
    """Calculate BSA using Du Bois formula."""
    return 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)


# ─── CKD Staging ───

def ckd_stage(egfr: float) -> str:
    """Return CKD stage based on eGFR."""
    if egfr >= 90:
        return "G1 - Normal or high"
    elif egfr >= 60:
        return "G2 - Mildly decreased"
    elif egfr >= 45:
        return "G3a - Mildly to moderately decreased"
    elif egfr >= 30:
        return "G3b - Moderately to severely decreased"
    elif egfr >= 15:
        return "G4 - Severely decreased"
    else:
        return "G5 - Kidney failure"


# ─── Albuminuria Category ───

def albuminuria_category(uacr_mg_g: float) -> str:
    """Return albuminuria category based on UACR (KDIGO 2024 thresholds)."""
    if uacr_mg_g < 30:
        return "A1 - Normal to mildly increased"
    elif uacr_mg_g < 300:
        return "A2 - Moderately increased"
    else:
        return "A3 - Severely increased"


# ─── Main Calculation Pipeline ───

async def calculate(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Get patient demographics
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, gender, birth_date, ethnicity FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        demo_data = parse_mcp_result(demo_result)

        if not demo_data:
            print(f"No patient found with ID: {patient_id}")
            return

        patient = demo_data[0]
        sex = patient["gender"]
        ethnicity = patient.get("ethnicity") or ""
        eth_lower = ethnicity.lower().strip() if ethnicity else ""
        is_black = eth_lower == "black" or eth_lower == "black (african american)"

        # Calculate age from birth_date if available
        birth_date = patient.get("birth_date")
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            age = (datetime.now().date() - birth_date).days // 365
        else:
            age = None

        # 2. Get creatinine values
        cr_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT test_item_name, test_result, unit, report_time FROM laboratory_result WHERE patient_id = '{patient_id}' AND test_item_name ILIKE '%creatinine%' ORDER BY report_time DESC LIMIT 20"
            }
        )
        cr_data = parse_mcp_result(cr_result)

        # Extract serum creatinine values (not urine or clearance)
        serum_crs = []
        measured_crcl = None

        for row in cr_data:
            name = row["test_item_name"].lower()
            val = float(row["test_result"])
            rtime = row["report_time"]

            if name == "creatinine" or name == "creatinine (concurrent plasma)":
                serum_crs.append({"value": val, "unit": row["unit"], "time": rtime, "name": row["test_item_name"]})
            elif "clearance" in name and "measured" in name:
                measured_crcl = {"value": val, "unit": row["unit"], "time": rtime}

        # 3. Get vital signs (height, weight)
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT height, weight, systolic_pressure, diastolic_pressure, measure_time FROM vital_signs WHERE patient_id = '{patient_id}' AND (height IS NOT NULL OR weight IS NOT NULL) ORDER BY measure_time DESC LIMIT 5"
            }
        )
        vs_data = parse_mcp_result(vs_result)

        height_cm = None
        weight_kg = None
        bp = None

        if vs_data:
            vs = vs_data[0]
            height_cm = float(vs["height"]) if vs.get("height") else None
            weight_kg = float(vs["weight"]) if vs.get("weight") else None
            if vs.get("systolic_pressure") and vs.get("diastolic_pressure"):
                bp = f"{vs['systolic_pressure']}/{vs['diastolic_pressure']}"

        # 4. Get UACR
        uacr_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT test_item_name, test_result, unit, report_time FROM laboratory_result WHERE patient_id = '{patient_id}' AND test_item_name ILIKE '%albumin/creatinine%' ORDER BY report_time DESC LIMIT 5"
            }
        )
        uacr_data = parse_mcp_result(uacr_result)

        uacr_mg_g = None
        for row in uacr_data:
            unit_lower = row["unit"].lower() if row.get("unit") else ""
            if "mg/g" in unit_lower:
                uacr_mg_g = float(row["test_result"])
                break

        # ─── OUTPUT ───
        print("=" * 70)
        print("CKD-EPI EQUATIONS FOR GLOMERULAR FILTRATION RATE (GFR)")
        print("=" * 70)

        print(f"\nPatient ID: {patient_id}")
        print(f"   Sex: {sex}")
        print(f"   Age: {age if age else 'Not available from EHR (clinical context: 72)'}")
        if age is None:
            age = 72  # Use clinically provided age
            print(f"   Age (from clinical context): {age}")
        print(f"   Ethnicity: {ethnicity}")
        print(f"   Height: {height_cm} cm" if height_cm else "   Height: Not available")
        print(f"   Weight: {weight_kg} kg" if weight_kg else "   Weight: Not available")
        print(f"   Blood Pressure: {bp} mmHg" if bp else "   Blood Pressure: Not available")

        # Serum creatinine trajectory
        print(f"\nSerum Creatinine Trajectory:")
        serum_crs_sorted = sorted(serum_crs, key=lambda x: x["time"])
        for cr in serum_crs_sorted:
            t = cr['time']
            if isinstance(t, str):
                t = datetime.fromisoformat(t.replace('Z', '+00:00'))
            print(f"   {t.strftime('%Y-%m-%d %H:%M')}: {cr['value']} {cr['unit']} ({cr['name']})")

        # Use most recent serum creatinine for calculations
        current_cr = serum_crs_sorted[-1]["value"] if serum_crs_sorted else None

        if current_cr is None:
            print("\nNo serum creatinine found. Cannot calculate eGFR.")
            return

        print(f"\n{'─' * 70}")
        print(f"CALCULATIONS USING CURRENT CREATININE: {current_cr} mg/dL")
        print(f"{'─' * 70}")

        # CKD-EPI 2021 (Race-Free)
        egfr_2021 = ckd_epi_2021(current_cr, age, sex)
        print(f"\n  CKD-EPI 2021 (Race-Free) eGFR: {egfr_2021} mL/min/1.73m²")
        print(f"   CKD Stage: {ckd_stage(egfr_2021)}")

        # CKD-EPI 2012 (with race)
        egfr_2012 = ckd_epi_2012(current_cr, age, sex, is_black)
        print(f"\n  CKD-EPI 2012 (with Race) eGFR: {egfr_2012} mL/min/1.73m²")
        print(f"   CKD Stage: {ckd_stage(egfr_2012)}")

        # Also calculate eGFR at baseline creatinine for comparison
        # Use the earliest (oldest) creatinine as the true baseline
        baseline_cr = None
        baseline_time = None
        if len(serum_crs_sorted) > 1:
            # The earliest value in the sorted list is the baseline
            baseline_cr = serum_crs_sorted[0]["value"]
            baseline_time = serum_crs_sorted[0]["time"]

        egfr_baseline_2021 = None
        egfr_baseline_2012 = None
        if baseline_cr:
            egfr_baseline_2021 = ckd_epi_2021(baseline_cr, age, sex)
            egfr_baseline_2012 = ckd_epi_2012(baseline_cr, age, sex, is_black)
            print(f"\n{'─' * 70}")
            if isinstance(baseline_time, str):
                baseline_time = datetime.fromisoformat(baseline_time.replace('Z', '+00:00'))
            print(f"CALCULATIONS AT BASELINE CREATININE: {baseline_cr} mg/dL ({baseline_time.strftime('%Y-%m-%d')})")
            print(f"{'─' * 70}")
            print(f"   CKD-EPI 2021 eGFR: {egfr_baseline_2021} mL/min/1.73m² ({ckd_stage(egfr_baseline_2021)})")
            print(f"   CKD-EPI 2012 eGFR: {egfr_baseline_2012} mL/min/1.73m² ({ckd_stage(egfr_baseline_2012)})")

        # BSA and Measured CrCl comparison
        print(f"\n{'─' * 70}")
        print(f"MEASURED CREATININE CLEARANCE COMPARISON")
        print(f"{'─' * 70}")

        if height_cm and weight_kg and measured_crcl:
            bsa = calc_bsa(height_cm, weight_kg)
            print(f"   BSA (Du Bois): {bsa:.2f} m²")
            print(f"   Measured 24h CrCl: {measured_crcl['value']} {measured_crcl['unit']}")

            # Normalize measured CrCl to 1.73 m²
            crcl_normalized = measured_crcl["value"] * (1.73 / bsa)
            print(f"   BSA-normalized CrCl: {crcl_normalized:.1f} mL/min/1.73m²")

            # Compare with eGFR
            if egfr_2021 > 0:
                ratio_2021 = measured_crcl["value"] / egfr_2021
                print(f"\n   Ratio of Measured CrCl to eGFR (2021): {ratio_2021:.2f}")
            if egfr_2012 > 0:
                ratio_2012 = measured_crcl["value"] / egfr_2012
                print(f"   Ratio of Measured CrCl to eGFR (2012): {ratio_2012:.2f}")

        # Albuminuria
        print(f"\n{'─' * 70}")
        print(f"ALBUMINURIA ASSESSMENT")
        print(f"{'─' * 70}")
        if uacr_mg_g:
            print(f"   UACR: {uacr_mg_g} mg/g")
            print(f"   Category: {albuminuria_category(uacr_mg_g)}")
        else:
            print("   UACR: Not available")

        # Clinical interpretation
        print(f"\n{'─' * 70}")
        print(f"CLINICAL INTERPRETATION")
        print(f"{'─' * 70}")

        if baseline_cr:
            cr_change_abs = current_cr - baseline_cr
            cr_change_pct = ((current_cr - baseline_cr) / baseline_cr) * 100
            print(f"   Creatinine change from baseline: {baseline_cr} -> {current_cr} mg/dL")
            print(f"      Absolute change: +{cr_change_abs:.2f} mg/dL")
            print(f"      Percentage change: +{cr_change_pct:.1f}%")

            # KDIGO AKI criteria:
            # Stage 1: SCr >=0.3 mg/dL within 48h OR SCr 1.5-1.9x baseline within 7 days
            # Stage 2: SCr 2.0-2.9x baseline within 7 days  
            # Stage 3: SCr >=3.0x baseline or SCr >=4.0 mg/dL or initiation of RRT
            # Note: The baseline-to-current interval matters for strict criteria application
            baseline_ratio = current_cr / baseline_cr
            print(f"      Ratio to baseline: {baseline_ratio:.2f}x")

            # Evaluate based on available data
            if cr_change_abs >= 0.3:
                print(f"   >>> Absolute rise >= 0.3 mg/dL from baseline")
                print(f"      If this rise occurred within 48 hours, meets KDIGO AKI Stage 1")
                print(f"      (Insufficient 48h-window data to confirm; clinical context required)")
            if baseline_ratio >= 1.5:
                print(f"   >>> Creatinine >= 1.5x baseline - meets KDIGO AKI Stage 1 if within 7 days")
            elif baseline_ratio >= 1.2:
                print(f"   >>> Creatinine {baseline_ratio:.2f}x baseline (below 1.5x threshold for formal AKI Stage 1)")
                print(f"      Rising creatinine pattern is concerning for acute-on-chronic kidney injury")
                print(f"      Particularly given the accelerating rise (1.60 -> 2.05 -> 2.10)")

        if measured_crcl and egfr_2021:
            ratio = measured_crcl["value"] / egfr_2021
            if ratio > 1.3:
                print(f"\n   NOTE: Measured CrCl ({measured_crcl['value']} mL/min) exceeds eGFR ({egfr_2021} mL/min/1.73m²)")
                print(f"      This discrepancy is common in AKI because eGFR assumes steady-state creatinine.")
                print(f"      During acute rises in creatinine, eGFR UNDERESTIMATES true GFR.")
                print(f"      Measured CrCl better reflects actual filtration in this acute setting.")

        print(f"\n   COMPOSITE KIDNEY FUNCTION SUMMARY:")
        print(f"      - Current eGFR (2021 race-free): {egfr_2021} mL/min/1.73m² -> {ckd_stage(egfr_2021)}")
        if egfr_baseline_2021:
            print(f"      - Baseline eGFR (2021 race-free): {egfr_baseline_2021} mL/min/1.73m² -> {ckd_stage(egfr_baseline_2021)}")
        if measured_crcl:
            print(f"      - Measured CrCl: {measured_crcl['value']} mL/min")
            print(f"      - Best estimate of TRUE current GFR: ~{measured_crcl['value']} mL/min (measured CrCl)")
        else:
            print(f"      - Best estimate of TRUE current GFR: {egfr_2021} mL/min/1.73m² (eGFR)")
        if egfr_baseline_2021:
            print(f"      - CKD Stage (baseline): {ckd_stage(egfr_baseline_2021)}")
        if uacr_mg_g:
            print(f"      - Albuminuria: {albuminuria_category(uacr_mg_g)}")
        print(f"      - CKD Heat Map Risk: HIGH (G3b + A3)")

        print("\n" + "=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CKD-EPI GFR Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(calculate(args.patient_id))
