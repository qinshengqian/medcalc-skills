#!/usr/bin/env python3
"""
CKD-EPI Equations for Glomerular Filtration Rate (GFR) Calculator

Calculates estimated GFR using CKD-EPI 2021 (Race-Free) creatinine,
2021 creatinine-cystatin C, 2012 cystatin C, 2012 creatinine-cystatin C,
and 2009 creatinine-based equations, with comparison to measured
creatinine clearance and AKI staging.
"""

import argparse
import os
import asyncio
import json
from datetime import datetime
from mymcp.manager import MCPManager


async def query_db(manager, sql):
    """Execute a read-only SQL query via MCP and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    # Parse the result - handle nested format [{"sql_id": 0, "result": [...]}]
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # Handle the nested format
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]

    return parsed


def ckd_epi_2021_cr(scr, age, sex):
    """CKD-EPI 2021 (Race-Free) Creatinine Equation."""
    if sex == "Female":
        kappa = 0.7
        alpha = -0.241 if scr <= 0.7 else -1.200
        sex_coeff = 1.012
    else:
        kappa = 0.9
        alpha = -0.302 if scr <= 0.9 else -1.200
        sex_coeff = 1.0
    egfr = 142 * (scr / kappa) ** alpha * (0.9938 ** age) * sex_coeff
    return round(egfr, 1)


def ckd_epi_2009_cr(scr, age, sex, is_black=False):
    """CKD-EPI 2009 Creatinine Equation."""
    if sex == "Female":
        kappa = 0.7
        alpha = -0.329 if scr <= 0.7 else -1.209
        sex_coeff = 1.018
    else:
        kappa = 0.9
        alpha = -0.411 if scr <= 0.9 else -1.209
        sex_coeff = 1.0
    race_coeff = 1.159 if is_black else 1.0
    egfr = 141 * (scr / kappa) ** alpha * (0.993 ** age) * sex_coeff * race_coeff
    return round(egfr, 1)


def ckd_epi_2012_cys(scys, age, sex):
    """CKD-EPI 2012 Cystatin C Equation."""
    if sex == "Female":
        alpha_low = -0.499
        sex_coeff = 0.932
    else:
        alpha_low = -0.499
        sex_coeff = 1.0
    ratio = scys / 0.8
    min_term = min(ratio, 1) ** alpha_low
    max_term = max(ratio, 1) ** (-1.328)
    egfr = 133 * min_term * max_term * (0.996 ** age) * sex_coeff
    return round(egfr, 1)


def ckd_epi_2021_cr_cys(scr, scys, age, sex):
    """CKD-EPI 2021 Creatinine-Cystatin C Equation (Race-Free)."""
    if sex == "Female":
        kappa_cr = 0.7
        alpha_cr = -0.219
        alpha_cys = -0.266
        sex_coeff = 1.008
    else:
        kappa_cr = 0.9
        alpha_cr = -0.144
        alpha_cys = -0.322
        sex_coeff = 1.0
    kappa_cys = 0.8

    min_cr = min(scr / kappa_cr, 1)
    max_cr = max(scr / kappa_cr, 1)
    min_cys = min(scys / kappa_cys, 1)
    max_cys = max(scys / kappa_cys, 1)

    egfr = (135 * (min_cr ** alpha_cr) * (max_cr ** -0.601)
            * (min_cys ** alpha_cys) * (max_cys ** -0.375)
            * (0.9959 ** age) * sex_coeff)
    return round(egfr, 1)


def ckd_epi_2012_cr_cys(scr, scys, age, sex, is_black=False):
    """CKD-EPI 2012 Creatinine-Cystatin C Equation (Inker et al, AJKD 2012)."""
    if sex == "Female":
        kappa_cr = 0.7
        alpha_cr = -0.248
        sex_coeff = 0.969
    else:
        kappa_cr = 0.9
        alpha_cr = -0.207
        sex_coeff = 1.0
    kappa_cys = 0.8
    alpha_cys_min = -0.375
    alpha_cys_max = -0.711
    race_coeff = 1.082 if is_black else 1.0

    min_cr = min(scr / kappa_cr, 1)
    max_cr = max(scr / kappa_cr, 1)
    min_cys = min(scys / kappa_cys, 1)
    max_cys = max(scys / kappa_cys, 1)

    egfr = (135.5 * (min_cr ** alpha_cr) * (max_cr ** -0.601)
            * (min_cys ** alpha_cys_min) * (max_cys ** alpha_cys_max)
            * (0.9947 ** age) * sex_coeff * race_coeff)
    return round(egfr, 1)


def calc_bsa(height_cm, weight_kg):
    """Calculate BSA using Du Bois formula."""
    return 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)


def ckd_stage(egfr):
    """Determine CKD stage from eGFR."""
    if egfr >= 90:
        return "G1"
    elif egfr >= 60:
        return "G2"
    elif egfr >= 45:
        return "G3a"
    elif egfr >= 30:
        return "G3b"
    elif egfr >= 15:
        return "G4"
    else:
        return "G5"


def ckd_stage_full(egfr):
    """Determine CKD stage with description."""
    if egfr >= 90:
        return "G1 (Normal or high)"
    elif egfr >= 60:
        return "G2 (Mildly decreased)"
    elif egfr >= 45:
        return "G3a (Mildly to moderately decreased)"
    elif egfr >= 30:
        return "G3b (Moderately to severely decreased)"
    elif egfr >= 15:
        return "G4 (Severely decreased)"
    else:
        return "G5 (Kidney failure)"


def kdigo_aki_stage(current_scr, baseline_scr):
    """Determine KDIGO AKI stage."""
    ratio = current_scr / baseline_scr
    delta = current_scr - baseline_scr
    if ratio >= 3.0 or current_scr >= 4.0:
        return "Stage 3 AKI"
    elif ratio >= 2.0:
        return "Stage 2 AKI"
    elif ratio >= 1.5 or delta >= 0.3:
        return "Stage 1 AKI"
    else:
        return "No AKI by KDIGO criteria"


def albuminuria_category(uacr_mg_g):
    """Determine albuminuria category from UACR in mg/g."""
    if uacr_mg_g < 30:
        return "A1 (Normal to mildly increased)"
    elif uacr_mg_g < 300:
        return "A2 (Moderately increased)"
    else:
        return "A3 (Severely increased)"


def extract_baseline_cr_from_text(text):
    """Extract outpatient baseline creatinine from admission record text."""
    if not text:
        return None
    import re
    patterns = [
        # Most specific patterns FIRST to avoid false matches
        # Handle 'Prior baseline serum creatinine X mg/dL'
        r'prior\s+baseline\s+\w+\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        # Handle 'baseline serum creatinine X mg/dL' (with words between baseline and creatinine)
        r'baseline\s+\w+\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        # Handle 'creatinine from X mg/dL baseline' (number BEFORE baseline keyword)
        r'creatinine\s+from\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL\s+baseline',
        # Handle 'from X mg/dL baseline' (baseline after the number)
        r'from\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL\s+baseline',
        # Handle 'prior serum creatinine X mg/dL'
        r'prior\s+\w+\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        # Handle 'outpatient baseline creatinine X mg/dL'
        r'outpatient\s+baseline\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        # Handle 'baseline creatinine per prior records X mg/dL'
        r'baseline\s+creatinine\s+per\s+prior\s+records\s*(\d+\.?\d*)\s*mg/dL',
        # Handle 'baseline creatinine X mg/dL'
        r'baseline\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        # Handle 'outpatient creatinine X mg/dL'
        r'outpatient.*?creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        # Handle 'creatinine X mg/dL baseline' (baseline after mg/dL)
        r'creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL\s+baseline',
        # Handle 'from baseline X mg/dL'
        r'from\s+baseline\s+(\d+\.?\d*)\s*mg/dL',
        # Generic fallback: 'creatinine...baseline...X mg/dL' (least reliable)
        r'creatinine.*?baseline.*?(\d+\.?\d*)\s*mg/dL',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient demographics
        demo_data = await query_db(manager,
            f"""SELECT patient_id, patient_name, gender, ethnicity
               FROM patient_information
               WHERE patient_id = '{patient_id}'""")

        if not demo_data or not isinstance(demo_data, list) or len(demo_data) == 0:
            print(f"No patient found with ID: {patient_id}")
            return

        patient = demo_data[0]
        sex = patient.get("gender", "Unknown")
        is_black = patient.get("ethnicity", "") == "Black"

        # Query age from visit_inpatient
        age_data = await query_db(manager,
            f"""SELECT patient_age, patient_age_unit
               FROM visit_inpatient
               WHERE patient_id = '{patient_id}'
               ORDER BY admission_time DESC LIMIT 1""")

        age = None
        if age_data and isinstance(age_data, list) and len(age_data) > 0 and isinstance(age_data[0], dict):
            try:
                age_val = float(age_data[0].get("patient_age", 0))
                age_unit = age_data[0].get("patient_age_unit", "years")
                if age_unit in ("years", "year"):
                    age = int(age_val)
                elif age_unit in ("months", "month"):
                    age = int(age_val / 12)
                elif age_unit in ("days", "day"):
                    age = 0
            except (ValueError, TypeError):
                pass

        if age is None:
            print("Warning: Could not determine patient age from visit records.")
            return

        # Query all relevant lab values
        lab_data = await query_db(manager,
            f"""SELECT test_item_name, test_result, unit, report_time, abnormal_flag, comment
               FROM laboratory_result
               WHERE patient_id = '{patient_id}'
               AND (test_item_name ILIKE '%creatinine%' 
                    OR test_item_name ILIKE '%cystatin%'
                    OR test_item_name ILIKE '%albumin/creatinine%'
                    OR test_item_name ILIKE '%eGFR%')
               ORDER BY report_time DESC""")

        # Parse lab values
        creatinine_values = []
        measured_crcl = None
        cystatin_c = []  # Will be a list of dicts with value, comment, date
        lab_reported_egfr = None
        uacr_mg_g = None
        uacr_mg_mmol = None

        for row in (lab_data if isinstance(lab_data, list) else []):
            test_name = row.get("test_item_name", "").lower()
            test_result_str = row.get("test_result", "")
            report_time = row.get("report_time", "")
            unit = row.get("unit", "")
            comment = row.get("comment", "")

            try:
                test_result = float(test_result_str)
            except (ValueError, TypeError):
                continue

            if "creatinine clearance" in test_name and ("24h" in test_name or "24 h" in test_name or "24-hour" in test_name):
                if measured_crcl is None:
                    measured_crcl = test_result
            elif "cystatin c" in test_name and "clearance" not in test_name:
                # Store all cystatin C values with comment for baseline/current identification
                if not isinstance(cystatin_c, list):
                    cystatin_c = []
                cystatin_c.append({"value": test_result, "comment": comment or "", "date": report_time})
            elif "egfr" in test_name and "reported" in test_name:
                if lab_reported_egfr is None:
                    lab_reported_egfr = test_result
            elif "albumin/creatinine ratio" in test_name and "urine" in test_name:
                if unit == "mg/g" and uacr_mg_g is None:
                    uacr_mg_g = test_result
                elif unit == "mg/mmol" and uacr_mg_mmol is None:
                    uacr_mg_mmol = test_result
            elif ("creatinine" in test_name and "clearance" not in test_name 
                  and "urine" not in test_name and "plasma" not in test_name 
                  and "concurrent" not in test_name and unit == "mg/dL"
                  and "albumin" not in test_name):
                creatinine_values.append({
                    "value": test_result,
                    "date": report_time,
                    "unit": unit,
                    "comment": comment or ""
                })

        # Sort creatinine values using comment-based priority when dates are missing
        def get_sort_priority(comment):
            c = comment.lower()
            if "baseline" in c or "initial" in c or "prior to admission" in c:
                return 0
            elif "prior" in c or "earlier" in c or "previous" in c or "interim" in c:
                return 1
            elif "current" in c or "most recent" in c:
                return 2
            return 3

        def sort_key(x):
            d = x.get("date")
            if d is not None and str(d).strip() != "":
                return (1, str(d))
            return (0, get_sort_priority(x.get("comment", "")))

        creatinine_values.sort(key=sort_key)

        # Identify baseline from comment hints
        baseline_scr = None
        baseline_index = None
        for i, cr in enumerate(creatinine_values):
            if "baseline" in cr["comment"].lower() or "initial" in cr["comment"].lower() or "prior to admission" in cr["comment"].lower():
                baseline_scr = cr["value"]
                baseline_index = i
                break

        # If no explicit baseline identified, use the lowest creatinine as baseline proxy
        if baseline_scr is None and len(creatinine_values) > 1:
            min_cr = min(creatinine_values, key=lambda x: x["value"])
            baseline_scr = min_cr["value"]
            baseline_index = creatinine_values.index(min_cr)
        elif baseline_scr is None and len(creatinine_values) == 1:
            baseline_scr = creatinine_values[0]["value"]
            baseline_index = 0

        # Also check if we can derive baseline from the normal high reference
        if baseline_scr is None:
            # Try to use the reference range high as a proxy
            for row in (lab_data if isinstance(lab_data, list) else []):
                test_name = row.get("test_item_name", "").lower()
                if "creatinine" in test_name and "serum" in test_name:
                    nh = row.get("normal_high")
                    if nh is not None:
                        try:
                            baseline_scr = float(nh)
                        except (ValueError, TypeError):
                            pass
                    break

        # Query outpatient baseline creatinine from admission record
        outpatient_baseline_cr = None
        adm_data = await query_db(manager,
            f"""SELECT present_illness, accessory_examination, document_content
               FROM admission_record
               WHERE patient_id = '{patient_id}'
               ORDER BY record_time DESC LIMIT 1""")

        if adm_data and isinstance(adm_data, list) and len(adm_data) > 0 and isinstance(adm_data[0], dict):
            for field in ["present_illness", "accessory_examination", "document_content"]:
                text = adm_data[0].get(field, "")
                if text:
                    extracted = extract_baseline_cr_from_text(text)
                    if extracted:
                        outpatient_baseline_cr = extracted
                        break

        # Use outpatient baseline if available (overrides inpatient baseline for CKD staging)
        if outpatient_baseline_cr is not None:
            baseline_scr = outpatient_baseline_cr

        # Query vital signs for height and weight
        vs_data = await query_db(manager,
            f"""SELECT height, weight, systolic_pressure, diastolic_pressure, measure_time
               FROM vital_signs
               WHERE patient_id = '{patient_id}'
               ORDER BY measure_time DESC LIMIT 1""")

        height_cm = None
        weight_kg = None
        if vs_data and isinstance(vs_data, list) and len(vs_data) > 0 and isinstance(vs_data[0], dict):
            vs = vs_data[0]
            try:
                height_cm = float(vs.get("height", 0))
            except (ValueError, TypeError):
                pass
            try:
                weight_kg = float(vs.get("weight", 0))
            except (ValueError, TypeError):
                pass

        # Calculate BSA
        bsa = None
        if height_cm and weight_kg:
            bsa = calc_bsa(height_cm, weight_kg)

        # Output header
        print('=' * 80)
        print('CKD-EPI EQUATIONS FOR GLOMERULAR FILTRATION RATE (GFR)')
        print('=' * 80)
        print(f"Patient ID: {patient_id}")
        print(f"Sex: {sex}")
        print(f"Age: {age} years")
        print(f"Ethnicity: {'Black' if is_black else 'Non-Black'}")
        if height_cm and weight_kg:
            print(f"Height: {height_cm} cm")
            print(f"Weight: {weight_kg} kg")
            print(f"BSA (Du Bois): {bsa:.2f} m\u00b2")
        print()

        # Outpatient baseline eGFR (for CKD staging)
        if outpatient_baseline_cr is not None:
            print("=" * 80)
            print("STABLE OUTPATIENT BASELINE (Pre-AKI) — For CKD Staging")
            print("=" * 80)
            print(f"Outpatient Baseline Creatinine: ~{outpatient_baseline_cr} mg/dL")
            baseline_egfr_2021 = ckd_epi_2021_cr(outpatient_baseline_cr, age, sex)
            baseline_egfr_2009 = ckd_epi_2009_cr(outpatient_baseline_cr, age, sex, is_black)
            baseline_stage = ckd_stage_full(baseline_egfr_2021)
            print(f"CKD-EPI 2021 (Race-Free): eGFR = {baseline_egfr_2021} mL/min/1.73m²")
            print(f"CKD-EPI 2009 (with race): eGFR = {baseline_egfr_2009} mL/min/1.73m²")
            print(f"CKD Stage: {baseline_stage}")
            print()
            print("NOTE: This eGFR is calculated from the stable outpatient creatinine")
            print("and represents the patient's TRUE baseline kidney function for CKD")
            print("staging. The admission creatinine values already reflect AKI and")
            print("should NOT be used for CKD staging.")
            print()

        # Calculate eGFR for each creatinine value
        print("-" * 50)
        print("INPATIENT SERUM CREATININE AND eGFR RESULTS (During AKI)")
        print("-" * 50)
        print("⚠ These eGFR values are UNRELIABLE for CKD staging because")
        print("  creatinine is in flux (non-steady-state). They UNDERESTIMATE")
        print("  true GFR when creatinine is rising.\n")

        results = []

        for i, cr in enumerate(creatinine_values):
            scr = cr["value"]
            date_str = cr["date"] or "N/A"
            comment = cr["comment"]

            egfr_2021 = ckd_epi_2021_cr(scr, age, sex)
            egfr_2009 = ckd_epi_2009_cr(scr, age, sex, is_black)
            stage = ckd_stage(egfr_2021)

            if i == 0 and len(creatinine_values) > 1:
                label = "BASELINE"
            else:
                label = "CURRENT" if i == len(creatinine_values) - 1 else "INTERIM"

            # Override label if comment suggests baseline
            if "baseline" in comment.lower() or "initial" in comment.lower():
                label = "BASELINE"

            result_entry = {
                "date": date_str,
                "label": label,
                "creatinine_mg_dL": scr,
                "eGFR_2021_cr": egfr_2021,
                "eGFR_2009_cr": egfr_2009,
                "CKD_stage": stage
            }
            results.append(result_entry)

            print(f"\n[{label}] Date: {date_str}")
            print(f"  Serum Creatinine: {scr} mg/dL")
            print(f"  CKD-EPI 2021 (Race-Free): eGFR = {egfr_2021} mL/min/1.73m\u00b2 \u2192 {stage}")
            print(f"  CKD-EPI 2009 (with race): eGFR = {egfr_2009} mL/min/1.73m\u00b2")

        # Cystatin C-based eGFR
        # Resolve cystatin C values: separate baseline and current
        baseline_cystatin_c = None
        current_cystatin_c = None
        if isinstance(cystatin_c, list) and len(cystatin_c) > 0:
            for cys_entry in cystatin_c:
                c = cys_entry.get("comment", "").lower()
                if "baseline" in c or "initial" in c or "prior to admission" in c:
                    baseline_cystatin_c = cys_entry["value"]
                elif "current" in c or "most recent" in c:
                    current_cystatin_c = cys_entry["value"]
                else:
                    if current_cystatin_c is None:
                        current_cystatin_c = cys_entry["value"]  # default to current
            if current_cystatin_c is None and baseline_cystatin_c is not None and len(cystatin_c) == 1:
                current_cystatin_c = baseline_cystatin_c
            elif current_cystatin_c is None and len(cystatin_c) > 0:
                current_cystatin_c = cystatin_c[-1]["value"]
        elif isinstance(cystatin_c, (int, float)):
            current_cystatin_c = cystatin_c

        cystatin_c_value = current_cystatin_c
        # Ensure cystatin_c_value is a number, not an empty list or other non-numeric type
        if cystatin_c_value is not None and isinstance(cystatin_c_value, (int, float)):
            print()
            print("-" * 50)
            print("CYSTATIN C-BASED eGFR RESULTS")
            print("-" * 50)
            print(f"\nCystatin C (current): {cystatin_c_value} mg/L")
            if baseline_cystatin_c is not None:
                print(f"Cystatin C (baseline): {baseline_cystatin_c} mg/L")
            egfr_cys_2012 = ckd_epi_2012_cys(cystatin_c_value, age, sex)
            print(f"  CKD-EPI 2012 Cystatin C: eGFR = {egfr_cys_2012} mL/min/1.73m\u00b2 \u2192 {ckd_stage(egfr_cys_2012)}")

            if baseline_cystatin_c is not None:
                baseline_egfr_cys = ckd_epi_2012_cys(baseline_cystatin_c, age, sex)
                print(f"  CKD-EPI 2012 Cystatin C (baseline): eGFR = {baseline_egfr_cys} mL/min/1.73m\u00b2 \u2192 {ckd_stage(baseline_egfr_cys)}")

            if results:
                current_scr = results[-1]["creatinine_mg_dL"]
                print()
                print("-" * 50)
                print("COMBINED CREATININE-CYSTATIN C eGFR RESULTS")
                print("-" * 50)
                print(f"\nUsing current Scr = {current_scr} mg/dL + CysC = {cystatin_c_value} mg/L:")
                egfr_cr_cys_2021 = ckd_epi_2021_cr_cys(current_scr, cystatin_c_value, age, sex)
                egfr_cr_cys_2012 = ckd_epi_2012_cr_cys(current_scr, cystatin_c_value, age, sex, is_black)
                print(f"  CKD-EPI 2021 Cr-CysC (Race-Free): eGFR = {egfr_cr_cys_2021} mL/min/1.73m\u00b2 \u2192 {ckd_stage(egfr_cr_cys_2021)}")
                print(f"  CKD-EPI 2012 Cr-CysC (with race): eGFR = {egfr_cr_cys_2012} mL/min/1.73m\u00b2")

                results[-1]["eGFR_2021_cr_cys"] = egfr_cr_cys_2021
                results[-1]["eGFR_2012_cys"] = egfr_cys_2012

                for j in range(len(results) - 2, max(-1, len(results) - 3), -1):
                    prev_scr = results[j]["creatinine_mg_dL"]
                    egfr_cr_cys_2021_prev = ckd_epi_2021_cr_cys(prev_scr, cystatin_c_value, age, sex)
                    print(f"\nUsing Scr = {prev_scr} mg/dL + CysC = {cystatin_c_value} mg/L:")
                    print(f"  CKD-EPI 2021 Cr-CysC (Race-Free): eGFR = {egfr_cr_cys_2021_prev} mL/min/1.73m\u00b2 \u2192 {ckd_stage(egfr_cr_cys_2021_prev)}")
                    results[j]["eGFR_2021_cr_cys"] = egfr_cr_cys_2021_prev

                if baseline_cystatin_c is not None and outpatient_baseline_cr is not None:
                    print(f"\nUsing baseline Scr = {outpatient_baseline_cr} mg/dL + baseline CysC = {baseline_cystatin_c} mg/L:")
                    egfr_cr_cys_2021_baseline = ckd_epi_2021_cr_cys(outpatient_baseline_cr, baseline_cystatin_c, age, sex)
                    print(f"  CKD-EPI 2021 Cr-CysC (Race-Free): eGFR = {egfr_cr_cys_2021_baseline} mL/min/1.73m\u00b2 \u2192 {ckd_stage(egfr_cr_cys_2021_baseline)}")

        # Measured CrCl comparison
        if measured_crcl is not None:
            print()
            print("-" * 50)
            print("MEASURED CREATININE CLEARANCE COMPARISON")
            print("-" * 50)
            print(f"Measured 24h CrCl: {measured_crcl} mL/min")
            if bsa:
                crcl_adjusted = measured_crcl * (1.73 / bsa)
                print(f"BSA-adjusted CrCl: {crcl_adjusted:.1f} mL/min/1.73m\u00b2")

            if lab_reported_egfr is not None:
                print(f"Laboratory-reported eGFR: {lab_reported_egfr} mL/min/1.73m\u00b2")

            # Compare with current eGFR
            if results and bsa:
                current = results[-1]
                current_egfr_cr = current["eGFR_2021_cr"]
                print(f"\nCurrent eGFR (2021 Cr): {current_egfr_cr} mL/min/1.73m\u00b2")
                if "eGFR_2021_cr_cys" in current:
                    current_egfr_cys = current["eGFR_2021_cr_cys"]
                    print(f"Current eGFR (2021 Cr-CysC): {current_egfr_cys} mL/min/1.73m\u00b2")
                print(f"BSA-adjusted CrCl: {crcl_adjusted:.1f} mL/min/1.73m\u00b2")

                ratio = current_egfr_cr / crcl_adjusted
                print(f"\neGFR(Cr)/CrCl ratio: {ratio:.2f}")
                if "eGFR_2021_cr_cys" in current:
                    ratio_cys = current["eGFR_2021_cr_cys"] / crcl_adjusted
                    print(f"eGFR(Cr-CysC)/CrCl ratio: {ratio_cys:.2f}")

                if ratio < 0.85:
                    print("  \u2192 eGFR(Cr) significantly LOWER than measured CrCl")
                    print("  \u2192 Suggests non-steady-state creatinine (rising), causing eGFR to underestimate true GFR")
                elif ratio > 1.15:
                    print("  \u2192 eGFR(Cr) significantly HIGHER than measured CrCl")
                    print("  \u2192 May indicate tubular creatinine secretion impairment or incomplete urine collection")
                else:
                    print("  \u2192 eGFR(Cr) and measured CrCl are in reasonable agreement")

        # AKI Assessment
        if outpatient_baseline_cr is not None and results:
            print()
            print("-" * 50)
            print("AKI ASSESSMENT (KDIGO CRITERIA) — Using Outpatient Baseline")
            print("-" * 50)
            print(f"Stable Outpatient Baseline Creatinine: {outpatient_baseline_cr} mg/dL")
            print()

            for r in results:
                current_scr = r["creatinine_mg_dL"]
                aki = kdigo_aki_stage(current_scr, outpatient_baseline_cr)
                ratio = current_scr / outpatient_baseline_cr
                delta = current_scr - outpatient_baseline_cr

                print(f"[{r['label']}] Date: {r['date']} | Scr: {current_scr} mg/dL")
                print(f"  Ratio to outpatient baseline: {ratio:.2f}x")
                print(f"  Absolute increase from baseline: {delta:.2f} mg/dL")
                print(f"  KDIGO Assessment: {aki}")
                print()
        elif baseline_scr and len(results) > 1:
            print()
            print("-" * 50)
            print("AKI ASSESSMENT (KDIGO CRITERIA) — Using First Inpatient Cr as Reference")
            print("-" * 50)
            print("⚠ No outpatient baseline found; using first inpatient creatinine")
            print("  (which may already reflect AKI — staging may be underestimated)\n")
            print(f"Reference Creatinine: {baseline_scr} mg/dL")
            print()

            for r in results[1:]:
                current_scr = r["creatinine_mg_dL"]
                aki = kdigo_aki_stage(current_scr, baseline_scr)
                ratio = current_scr / baseline_scr
                delta = current_scr - baseline_scr

                print(f"[{r['label']}] Date: {r['date']} | Scr: {current_scr} mg/dL")
                print(f"  Ratio: {ratio:.2f}x | Delta: {delta:.2f} mg/dL")
                print(f"  Assessment: {aki}")
                print()

        # Albuminuria / CKD Classification
        if uacr_mg_g is not None or uacr_mg_mmol is not None:
            print("-" * 50)
            print("ALBUMINURIA AND CKD CLASSIFICATION")
            print("-" * 50)
            if uacr_mg_g is not None:
                print(f"UACR: {uacr_mg_g} mg/g → {albuminuria_category(uacr_mg_g)}")
            elif uacr_mg_mmol is not None:
                uacr_converted = uacr_mg_mmol * 8.84  # approximate conversion
                print(f"UACR: {uacr_mg_mmol} mg/mmol (~{uacr_converted:.0f} mg/g) → {albuminuria_category(uacr_converted)}")

        # Summary and interpretation
        print()
        print('=' * 80)
        print('CLINICAL INTERPRETATION')
        print('=' * 80)

        if outpatient_baseline_cr is not None:
            baseline_egfr_2021 = ckd_epi_2021_cr(outpatient_baseline_cr, age, sex)
            baseline_stage = ckd_stage_full(baseline_egfr_2021)
            current = results[-1] if results else None

            print(f"\n▸ STABLE BASELINE KIDNEY FUNCTION (for CKD staging & risk framing):")
            print(f"  Outpatient baseline creatinine: ~{outpatient_baseline_cr} mg/dL")
            print(f"  CKD-EPI 2021 eGFR: {baseline_egfr_2021} mL/min/1.73m²")
            print(f"  CKD Stage: {baseline_stage}")
            print()

            if current:
                current_scr = current["creatinine_mg_dL"]
                current_egfr = current["eGFR_2021_cr"]
                print(f"▸ CURRENT (INPATIENT) — AFFECTED BY AKI:")
                print(f"  Current creatinine: {current_scr} mg/dL (rising)")
                print(f"  CKD-EPI 2021 Cr eGFR: {current_egfr} mL/min/1.73m² ⚠ UNRELIABLE (non-steady-state)")
                if "eGFR_2021_cr_cys" in current:
                    print(f"  CKD-EPI 2021 Cr-CysC eGFR: {current['eGFR_2021_cr_cys']} mL/min/1.73m² (more accurate during AKI)")
                if "eGFR_2012_cys" in current:
                    print(f"  CKD-EPI 2012 CysC eGFR: {current['eGFR_2012_cys']} mL/min/1.73m² (less affected by acute changes)")
                print()

            if measured_crcl and bsa:
                crcl_adj = measured_crcl * (1.73 / bsa)
                print(f"▸ MEASURED 24h CREATININE CLEARANCE (best for med dosing):")
                print(f"  CrCl (normalized): {crcl_adj:.1f} mL/min/1.73m²")
                print(f"  This is the most reliable estimate of true current GFR")
                print(f"  during this non-steady-state (rising creatinine) period.")
                print()

            if current:
                aki = kdigo_aki_stage(current["creatinine_mg_dL"], outpatient_baseline_cr)
                print(f"▸ AKI ASSESSMENT:")
                print(f"  Current AKI: {aki}")
                ratio = current["creatinine_mg_dL"] / outpatient_baseline_cr
                delta = current["creatinine_mg_dL"] - outpatient_baseline_cr
                print(f"  - Creatinine rose from baseline {outpatient_baseline_cr} to {current['creatinine_mg_dL']} mg/dL")
                print(f"  - Ratio: {ratio:.2f}x baseline")
                print(f"  - Delta: {delta:.1f} mg/dL")
                print()

            print(f"▸ CKD STAGING (using stable outpatient baseline):")
            print(f"  CKD Stage {baseline_stage} (eGFR {baseline_egfr_2021} mL/min/1.73m²)")
            if uacr_mg_g is not None:
                alb_cat = albuminuria_category(uacr_mg_g)
                print(f"  UACR = {uacr_mg_g} mg/g → {alb_cat}")
                print(f"  CKD classification: {ckd_stage(baseline_egfr_2021)}/{alb_cat[:2]}")
                if uacr_mg_g >= 300:
                    print(f"  → HIGH risk of CKD progression (severely increased albuminuria)")
                elif uacr_mg_g >= 30:
                    print(f"  → Moderately increased risk of CKD progression")
            print()

            print(f"▸ KEY CLINICAL POINTS:")
            print(f"  1. For CKD STAGING: Use the stable outpatient baseline eGFR")
            print(f"     of {baseline_egfr_2021} mL/min/1.73m² → {baseline_stage}")
            print(f"     The admission/current eGFR is artifactually low due to AKI.")
            print()
            print(f"  2. For MEDICATION DOSING during AKI: Use measured CrCl")
            if measured_crcl and bsa:
                crcl_dose = measured_crcl * (1.73 / bsa)
                print(f"     of ~{crcl_dose:.0f} mL/min/1.73m² as the best current estimate")
            print(f"     of actual renal clearance. eGFR underestimates true GFR")
            print(f"     in non-steady-state.")
            print()
            if current and "eGFR_2021_cr_cys" in current:
                print(f"  3. CYSTATIN C VALUE: The combined Cr-CysC eGFR of")
                print(f"     {current['eGFR_2021_cr_cys']} mL/min/1.73m² is considered the most accurate")
                print(f"     estimate during non-steady-state conditions, as cystatin C")
                print(f"     is less affected by muscle mass and acute tubular changes.")
                print()
            print(f"  4. PROGNOSIS: This patient has AKI superimposed on CKD")
            print(f"     {ckd_stage(baseline_egfr_2021)}. After AKI resolution, creatinine")
            print(f"     may not fully return to the ~{outpatient_baseline_cr} mg/dL baseline")
            print(f"     if there has been permanent nephron loss.")

        elif baseline_scr and results:
            current = results[-1]
            current_scr = current["creatinine_mg_dL"]
            current_egfr = current["eGFR_2021_cr"]
            baseline_egfr = results[0]["eGFR_2021_cr"]

            if current_scr > baseline_scr:
                print(f"This patient has ACUTE-ON-CHRONIC kidney injury.")
                print(f"Baseline eGFR (CKD-EPI 2021 Cr): {baseline_egfr} mL/min/1.73m² ({results[0]['CKD_stage']})")
                print(f"Current eGFR (CKD-EPI 2021 Cr): {current_egfr} mL/min/1.73m² ({current['CKD_stage']})")
                if "eGFR_2021_cr_cys" in current:
                    print(f"Current eGFR (CKD-EPI 2021 Cr-CysC): {current['eGFR_2021_cr_cys']} mL/min/1.73m² ({ckd_stage(current['eGFR_2021_cr_cys'])})")
                if "eGFR_2012_cys" in current:
                    print(f"Current eGFR (CKD-EPI 2012 CysC): {current['eGFR_2012_cys']} mL/min/1.73m² ({ckd_stage(current['eGFR_2012_cys'])})")
                print()

                if measured_crcl and bsa:
                    crcl_adj = measured_crcl * (1.73 / bsa)
                    print(f"The measured 24h CrCl ({crcl_adj:.1f} mL/min/1.73m²) compared to")
                    print(f"the creatinine-based eGFR ({current_egfr} mL/min/1.73m²):")
                    print(f"The eGFR equation assumes steady-state creatinine, and when")
                    print(f"creatinine is rising, it UNDERESTIMATES the true GFR.")
                    print()

                    print(f"For medication dosing: Use the measured CrCl (~{crcl_adj:.0f} mL/min/1.73m²)")
                    print(f"or the combined Cr-CysC eGFR as the more reliable")
                    print(f"estimate of actual renal clearance in this non-steady-state setting.")
                    print()
                    print(f"Once the acute insult resolves, creatinine should return toward")
                    print(f"the baseline of ~{baseline_scr} mg/dL (eGFR ~{baseline_egfr} mL/min/1.73m²),")
                    print(f"though this may not fully occur if there has been permanent nephron loss.")

                # CKD staging based on baseline
                print()
                print(f"CKD STAGING (baseline): {results[0]['CKD_stage']} (eGFR {baseline_egfr} mL/min/1.73m²)")
                if uacr_mg_g is not None:
                    alb_cat = albuminuria_category(uacr_mg_g)
                    print(f"UACR = {uacr_mg_g} mg/g → {alb_cat}")
                    print(f"CKD classification at baseline: {results[0]['CKD_stage']}/{alb_cat[:2]}")
                    if uacr_mg_g >= 300:
                        print(f"  → HIGH risk of progression (nephrotic-range proteinuria)")
                    elif uacr_mg_g >= 30:
                        print(f"  → Moderately increased risk of progression")
            else:
                print(f"No acute deterioration detected.")
                print(f"Current eGFR (CKD-EPI 2021 Cr): {current_egfr} mL/min/1.73m² ({current['CKD_stage']})")
                if uacr_mg_g is not None:
                    print(f"UACR = {uacr_mg_g} mg/g → {albuminuria_category(uacr_mg_g)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="CKD-EPI Equations for Glomerular Filtration Rate (GFR)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
