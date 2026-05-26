#!/usr/bin/env python3
"""
Carboplatin AUC Dosing (Calvert Formula)

Calculates carboplatin dose using:
  Dose (mg) = AUC × (GFR + 25)

Where GFR is the LOWER of:
  - Cockcroft-Gault creatinine clearance (static, using current SCr)
  - Kinetic eGFR (keGFR, Chen method, accounts for acute SCr changes)

Using the lower value provides conservative dosing in AKI.

Usage:
  python main.py --patient_id P000928_8d6d84b6 --target_auc 5
  python main.py --patient_id P000928_8d6d84b6 --target_auc 5 --bsa_cap 2.0
  python main.py --patient_id P000928_8d6d84b6 --target_auc 5 --override_gfr 18.5
  python main.py --patient_id P000928_8d6d84b6 --target_auc 5 --delta_hours 12
"""

import argparse
import asyncio
import json
import math
import os
from datetime import datetime

from mymcp.manager import MCPManager


def ckd_epi_2021(scr, age, is_female):
    """CKD-EPI 2021 eGFR equation."""
    kappa = 0.7 if is_female else 0.9
    alpha = -0.241 if is_female else -0.302
    scr_k = scr / kappa
    min_term = min(scr_k, 1) ** alpha
    max_term = max(scr_k, 1) ** (-1.200)
    sex_coeff = 1.012 if is_female else 1.0
    eGFR = 142 * min_term * max_term * (0.9938 ** age) * sex_coeff
    return eGFR


def calculate_kegfr(scr_current, scr_previous, delta_hours, weight_kg, age, is_female):
    """
    Calculate kinetic eGFR using the Chen method.

    Accounts for acute changes in serum creatinine by modeling
    the mass balance of creatinine production and excretion.

    keGFR = eGFR_static × (Cr_avg / Cr_current) - (100 × Vd_dL × dCr/dt) / Cr_current
    """
    delta_days = delta_hours / 24.0
    delta_scr = scr_current - scr_previous
    delta_scr_per_day = delta_scr / delta_days
    delta_scr_per_min = delta_scr_per_day / (24 * 60)

    scr_avg = (scr_current + scr_previous) / 2.0
    egfr_avg = ckd_epi_2021(scr_avg, age, is_female)

    Vd_L = 0.6 * weight_kg
    Vd_dL = Vd_L * 10

    term1 = egfr_avg * scr_avg / scr_current
    term2 = 100 * Vd_dL * delta_scr_per_min / scr_current
    kegfr = term1 - term2

    # Clamp at 0: negative keGFR means GFR is effectively zero
    if kegfr < 0:
        kegfr = 0.0

    return kegfr


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient demographics, vitals, and lab data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, pi.birth_date, vi.patient_age
            FROM patient_information pi
            LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )
    demographics = json.loads(demo_result) if isinstance(demo_result, str) else demo_result
    demo_rows = demographics[0]["result"] if isinstance(demographics, list) else demographics.get("result", [])

    # Query vital signs for height and weight
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, height, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL AND weight IS NOT NULL
              AND is_valid = true
            ORDER BY measure_time DESC
            LIMIT 1;
            """
        }
    )
    vitals = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result
    vital_rows = vitals[0]["result"] if isinstance(vitals, list) else vitals.get("result", [])

    # Query lab results for serum creatinine (multiple values for keGFR)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%肌酐%')
              AND test_item_name NOT ILIKE '%urine%' AND test_item_name NOT ILIKE '%尿%'
              AND test_item_name NOT ILIKE '%clearance%' AND test_item_name NOT ILIKE '%清除率%'
              AND test_item_name NOT ILIKE '%eGFR%' AND test_item_name NOT ILIKE '%e_g_f_r%' AND test_item_name NOT ILIKE '%GFR%'
              AND is_valid = true
            ORDER BY report_time DESC
            LIMIT 10;
            """
        }
    )
    labs = json.loads(lab_result) if isinstance(lab_result, str) else lab_result
    lab_rows = labs[0]["result"] if isinstance(labs, list) else labs.get("result", [])

    await manager.cleanup()

    # Parse demographics
    age = None
    gender = None
    if demo_rows:
        age = demo_rows[0].get("patient_age")
        gender = demo_rows[0].get("gender")
        if gender:
            gender = gender.strip().lower()

    # Parse vitals - handle strings with units (e.g., "160 cm", "104 kg")
    import re
    height_cm = None
    weight_kg = None
    if vital_rows:
        h_raw = vital_rows[0].get("height", "")
        w_raw = vital_rows[0].get("weight", "")
        try:
            h_match = re.search(r'[\d.]+', str(h_raw))
            height_cm = float(h_match.group()) if h_match else None
        except (ValueError, TypeError, AttributeError):
            height_cm = None
        try:
            w_match = re.search(r'[\d.]+', str(w_raw))
            weight_kg = float(w_match.group()) if w_match else None
        except (ValueError, TypeError, AttributeError):
            weight_kg = None

    # Parse creatinine values with timestamps
    scr_records = []
    for row in lab_rows:
        item_name = (row.get("test_item_name") or "").lower()
        unit = (row.get("unit") or "").lower()
        if ("creatinine" in item_name or "肌酐" in item_name) and "urine" not in item_name and "尿" not in item_name and "clearance" not in item_name and "清除率" not in item_name and "egfr" not in item_name and "gfr" not in item_name:
            try:
                val = float(row.get("test_result", 0))
            except (ValueError, TypeError):
                continue
            if "umol" in unit:
                val = val / 88.4
            report_time = row.get("report_time")
            scr_records.append({"value": val, "time": report_time})

    # Sort records: if timestamps available, use them (most recent first);
    # otherwise sort by value descending (in AKI, highest SCr is most recent)
    has_timestamps = all(r["time"] is not None for r in scr_records) if scr_records else False
    if not has_timestamps and len(scr_records) >= 2:
        scr_records.sort(key=lambda r: r["value"], reverse=True)

    # Current SCr (most recent) and previous SCr
    scr_current = scr_records[0]["value"] if len(scr_records) >= 1 else None
    scr_previous = scr_records[1]["value"] if len(scr_records) >= 2 else None
    scr_baseline = scr_records[-1]["value"] if len(scr_records) >= 1 else None

    # Calculate time delta in hours between current and previous SCr
    delta_hours = None
    if len(scr_records) >= 2 and scr_records[0]["time"] and scr_records[1]["time"]:
        try:
            t_current = datetime.fromisoformat(str(scr_records[0]["time"]).replace("Z", "+00:00"))
            t_previous = datetime.fromisoformat(str(scr_records[1]["time"]).replace("Z", "+00:00"))
            delta_hours = abs((t_current - t_previous).total_seconds()) / 3600.0
        except (ValueError, TypeError):
            delta_hours = None

    return {
        "age": age,
        "gender": gender,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "serum_creatinine_mg_dl": scr_current,
        "scr_previous": scr_previous,
        "scr_baseline": scr_baseline,
        "delta_hours": delta_hours,
        "scr_records": scr_records,
    }


def calculate_carboplatin_dose(
    age: int,
    gender: str,
    weight_kg: float,
    height_cm: float,
    scr: float,
    scr_previous: float = None,
    delta_hours: float = None,
    scr_baseline: float = None,
    target_auc: float = 5,
    bsa_cap: float = None,
    override_gfr: float = None,
) -> dict:
    """
    Calculate carboplatin dose using Calvert formula with GFR selection.

    GFR for dosing is the LOWER of:
      - Cockcroft-Gault CrCl (static, current SCr)
      - Kinetic eGFR (keGFR, Chen method, if acute SCr rise data available)
      - override_gfr (if explicitly provided, e.g., from external keGFR calc)

    Calvert: Dose (mg) = AUC × (GFR + 25)
    Cockcroft-Gault CrCl:
      Males:   CrCl = [(140 - Age) × Weight] / (72 × SCr)
      Females: CrCl = [(140 - Age) × Weight] / (72 × SCr) × 0.85

    For obese patients (BMI >= 30), Adjusted Body Weight (ABW) is used:
      IBW (male)   = 50 + 2.3 × (height_in - 60)
      IBW (female) = 45.5 + 2.3 × (height_in - 60)
      ABW = IBW + 0.4 × (Actual Weight - IBW)

    If BSA exceeds bsa_cap, AUC is reduced by 1.
    """
    is_female = gender and gender.startswith("f")

    # Calculate BSA (Mosteller)
    bsa = math.sqrt((height_cm * weight_kg) / 3600.0)

    # Calculate BMI
    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)

    # Determine weight for Cockcroft-Gault
    weight_for_cg = weight_kg  # default: actual body weight
    ibw = None
    abw = None
    if bmi >= 30:
        height_in = height_cm / 2.54
        if is_female:
            ibw = 45.5 + 2.3 * (height_in - 60)
        else:
            ibw = 50 + 2.3 * (height_in - 60)
        abw = ibw + 0.4 * (weight_kg - ibw)
        weight_for_cg = abw

    # Calculate CrCl (Cockcroft-Gault) using appropriate weight
    crcl = ((140 - age) * weight_for_cg) / (72.0 * scr)
    if is_female:
        crcl *= 0.85

    # Calculate keGFR if previous SCr and time delta available
    kegfr = None
    kegfr_clamped = False
    if scr_previous is not None and delta_hours is not None and delta_hours > 0:
        kegfr = calculate_kegfr(scr, scr_previous, delta_hours, weight_for_cg, age, is_female)
        # Note: clamping already done inside calculate_kegfr

    # Calculate CKD-EPI eGFR for reference
    egfr_current = ckd_epi_2021(scr, age, is_female)
    egfr_baseline = ckd_epi_2021(scr_baseline, age, is_female) if scr_baseline else None

    # Determine all candidate GFR values
    gfr_candidates = [("CrCl (Cockcroft-Gault)", crcl)]
    if kegfr is not None:
        gfr_candidates.append(("keGFR (kinetic)", kegfr))
    if override_gfr is not None:
        gfr_candidates.append(("Override GFR", override_gfr))

    # Select the lowest GFR for conservative dosing
    gfr_source, gfr_selected = min(gfr_candidates, key=lambda x: x[1])

    # Determine effective AUC
    auc_used = target_auc
    bsa_capped = False
    if bsa_cap is not None and bsa > bsa_cap:
        auc_used = target_auc - 1
        bsa_capped = True

    # Calvert formula
    gfr_adjusted = gfr_selected + 25
    dose_mg = auc_used * gfr_adjusted

    # Round to nearest 5 mg
    dose_rounded = round(dose_mg / 5.0) * 5.0

    # CKD staging at baseline
    ckd_stage = None
    if egfr_baseline is not None:
        if egfr_baseline >= 90: ckd_stage = "G1"
        elif egfr_baseline >= 60: ckd_stage = "G2"
        elif egfr_baseline >= 45: ckd_stage = "G3a"
        elif egfr_baseline >= 30: ckd_stage = "G3b"
        elif egfr_baseline >= 15: ckd_stage = "G4"
        else: ckd_stage = "G5"

    return {
        "bsa_m2": round(bsa, 3),
        "bmi": round(bmi, 1),
        "ibw_kg": round(ibw, 1) if ibw else None,
        "abw_kg": round(abw, 1) if abw else None,
        "weight_used_kg": round(weight_for_cg, 1),
        "weight_used_type": "ABW (obese)" if abw else "Actual BW",
        "bsa_cap": bsa_cap,
        "bsa_exceeds_cap": bsa_capped,
        "scr_current": scr,
        "scr_previous": scr_previous,
        "scr_baseline": scr_baseline,
        "delta_hours": round(delta_hours, 1) if delta_hours else None,
        "egfr_current": round(egfr_current, 1),
        "egfr_baseline": round(egfr_baseline, 1) if egfr_baseline else None,
        "ckd_stage": ckd_stage,
        "kegfr_ml_min": round(kegfr, 1) if kegfr is not None else None,
        "crcl_ml_min": round(crcl, 2),
        "override_gfr": round(override_gfr, 2) if override_gfr is not None else None,
        "gfr_selected": round(gfr_selected, 1),
        "gfr_source": gfr_source,
        "gfr_adjusted": round(gfr_adjusted, 2),
        "target_auc": target_auc,
        "auc_used": auc_used,
        "dose_mg_exact": round(dose_mg, 2),
        "dose_mg_rounded": dose_rounded,
    }


async def main():
    parser = argparse.ArgumentParser(description="Carboplatin AUC Dosing (Calvert Formula)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--target_auc", type=float, default=5, help="Target AUC (default: 5)")
    parser.add_argument("--bsa_cap", type=float, default=None, help="BSA cap in m2 (e.g. 2.0); if BSA exceeds cap, AUC reduced by 1")
    parser.add_argument("--override_gfr", type=float, default=None, help="Override GFR value (e.g. keGFR in mL/min); script uses lower of CrCl and this value")
    parser.add_argument("--delta_hours", type=float, default=None, help="Time interval in hours between current and previous SCr (use when lab timestamps are unavailable)")
    parser.add_argument("--scr_current", type=float, default=None, help="Override current (most recent) SCr in mg/dL; overrides database value and auto-sort logic")
    parser.add_argument("--scr_previous", type=float, default=None, help="Override previous SCr in mg/dL; overrides database value and auto-sort logic")
    args = parser.parse_args()

    # Fetch patient data from EHR
    data = await get_patient_data(args.patient_id)

    # Validate required data
    missing = []
    if data["age"] is None:
        missing.append("age")
    if data["gender"] is None:
        missing.append("gender")
    if data["height_cm"] is None:
        missing.append("height")
    if data["weight_kg"] is None:
        missing.append("weight")
    if data["serum_creatinine_mg_dl"] is None:
        missing.append("serum creatinine")

    if missing:
        print(f"ERROR: Missing required data for patient {args.patient_id}: {', '.join(missing)}")
        return

    # Override delta_hours from command line if provided and database doesn't have it
    delta_hours = data["delta_hours"]
    if delta_hours is None and args.delta_hours is not None:
        delta_hours = args.delta_hours

    # Override SCr values if manually specified (takes priority over database auto-sort)
    scr_current = data["serum_creatinine_mg_dl"]
    scr_previous = data["scr_previous"]
    if args.scr_current is not None:
        scr_current = args.scr_current
    if args.scr_previous is not None:
        scr_previous = args.scr_previous

    # Calculate carboplatin dose
    result = calculate_carboplatin_dose(
        age=data["age"],
        gender=data["gender"],
        weight_kg=data["weight_kg"],
        height_cm=data["height_cm"],
        scr=scr_current,
        scr_previous=scr_previous,
        delta_hours=delta_hours,
        scr_baseline=data["scr_baseline"],
        target_auc=args.target_auc,
        bsa_cap=args.bsa_cap,
        override_gfr=args.override_gfr,
    )

    # Print results
    print("=" * 60)
    print("CARBOPLATIN AUC DOSING (CALVERT FORMULA)")
    print("=" * 60)
    print(f"Patient ID:            {args.patient_id}")
    print(f"Age:                   {data['age']} years")
    print(f"Gender:                {data['gender']}")
    print(f"Height:                {data['height_cm']} cm")
    print(f"Weight:                {data['weight_kg']} kg")
    print(f"Serum Creatinine:      {scr_current} mg/dL" + (" (override)" if args.scr_current is not None else f" (from DB: {data['serum_creatinine_mg_dl']})" if args.scr_current is None and scr_current != data['serum_creatinine_mg_dl'] else ""))
    if scr_previous is not None:
        print(f"Previous SCr:          {scr_previous} mg/dL" + (" (override)" if args.scr_previous is not None else f" (from DB: {data['scr_previous']})" if args.scr_previous is None and scr_previous != data['scr_previous'] else ""))
    if data['scr_baseline'] is not None:
        print(f"Baseline SCr:          {data['scr_baseline']} mg/dL")
    if result['delta_hours'] is not None:
        print(f"Delta-t (SCr rise):    {result['delta_hours']} hours")
    print("-" * 60)
    print(f"BMI:                   {result['bmi']} kg/m2")
    if result['ibw_kg'] is not None:
        print(f"IBW:                   {result['ibw_kg']} kg")
    if result['abw_kg'] is not None:
        print(f"ABW:                   {result['abw_kg']} kg")
    print(f"Weight for CG:         {result['weight_used_kg']} kg ({result['weight_used_type']})")
    print(f"BSA (Mosteller):       {result['bsa_m2']} m2")
    if args.bsa_cap is not None:
        print(f"BSA Cap:               {result['bsa_cap']} m2")
        print(f"BSA Exceeds Cap:       {result['bsa_exceeds_cap']}")
    print("-" * 60)
    print(f"eGFR (CKD-EPI, current Cr): {result['egfr_current']} mL/min/1.73m2")
    if result['egfr_baseline'] is not None:
        print(f"eGFR (CKD-EPI, baseline Cr): {result['egfr_baseline']} mL/min/1.73m2")
        print(f"Baseline CKD Stage:    {result['ckd_stage']}")
    print(f"CrCl (Cockcroft-Gault):{result['crcl_ml_min']} mL/min")
    if result['kegfr_ml_min'] is not None:
        print(f"keGFR (kinetic):       {result['kegfr_ml_min']} mL/min")
    if result['override_gfr'] is not None:
        print(f"Override GFR:          {result['override_gfr']} mL/min")
    print(f"GFR selected (lowest): {result['gfr_selected']} mL/min -> {result['gfr_source']}")
    print("-" * 60)
    print(f"Calvert: Dose = AUC x (GFR + 25)")
    print(f"GFR + 25:              {result['gfr_adjusted']}")
    print(f"Target AUC:            {result['target_auc']}")
    print(f"AUC Used:              {result['auc_used']}")
    print("-" * 60)
    print(f"Carboplatin Dose:      {result['dose_mg_exact']} mg (exact)")
    print(f"Carboplatin Dose:      {result['dose_mg_rounded']:.0f} mg (rounded to nearest 5 mg)")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())