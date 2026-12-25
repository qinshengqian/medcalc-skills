#!/usr/bin/env python3
"""
MR Quantification (Volumetric) Calculator

Quantifies mitral regurgitation severity using the volumetric method by comparing
total LV stroke volume (Teichholz method from LVIDd/LVIDs) against forward
stroke volume (LVOT Area × VTI) to calculate regurgitant volume and fraction.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_echo_data(patient_id: str) -> dict:
    """Fetch echocardiographic data from the EHR database for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, exam_item_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%echo%' OR exam_item_name ILIKE '%cardiac%'
           OR exam_item_name ILIKE '%TEE%' OR exam_item_name ILIKE '%transesophageal%'
           OR exam_item_name ILIKE '%heart%' OR exam_type ILIKE '%echo%'
           OR exam_type ILIKE '%cardiac%' OR exam_type ILIKE '%heart%')
    ORDER BY exam_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


async def fetch_vital_signs(patient_id: str) -> dict:
    """Fetch vital signs (heart rate) from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT heart_rate, pulse, systolic_pressure, diastolic_pressure,
           temperature, height, weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND COALESCE(is_valid, TRUE) = TRUE
    ORDER BY create_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


async def fetch_patient_info(patient_id: str) -> dict:
    """Fetch patient information (BSA) from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT height, weight
    FROM patient_information
    WHERE patient_id = '{patient_id}'
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_echo_measurements(text: str) -> dict:
    """Parse LV dimensions, LVOT, and other measurements from echo report text."""
    measurements = {}

    # Parse LVEDD / LVIDd (mm or cm)
    lvedd_match = re.search(r'LVEDD\s*[≈~:]?\s*([\d.]+)\s*mm', text, re.IGNORECASE)
    if not lvedd_match:
        lvedd_match = re.search(r'LVIDd\s*[≈~:]?\s*([\d.]+)\s*mm', text, re.IGNORECASE)
    if lvedd_match:
        measurements['lvedd_mm'] = float(lvedd_match.group(1))
    else:
        lvedd_match = re.search(r'(?:LVEDD|LVIDd)\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
        if lvedd_match:
            measurements['lvedd_mm'] = float(lvedd_match.group(1)) * 10

    # Parse LVESD / LVIDs (mm or cm)
    lvesd_match = re.search(r'LVESD\s*[≈~:]?\s*([\d.]+)\s*mm', text, re.IGNORECASE)
    if not lvesd_match:
        lvesd_match = re.search(r'LVIDs\s*[≈~:]?\s*([\d.]+)\s*mm', text, re.IGNORECASE)
    if lvesd_match:
        measurements['lvesd_mm'] = float(lvesd_match.group(1))
    else:
        lvesd_match = re.search(r'(?:LVESD|LVIDs)\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
        if lvesd_match:
            measurements['lvesd_mm'] = float(lvesd_match.group(1)) * 10

    # Parse LVOT diameter (cm)
    lvot_d_match = re.search(r'LVOT\s*diameter\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
    if lvot_d_match:
        measurements['lvot_diameter'] = float(lvot_d_match.group(1))

    # Parse LVOT VTI (cm)
    lvot_vti_match = re.search(r'LVOT\s*VTI\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
    if lvot_vti_match:
        measurements['lvot_vti'] = float(lvot_vti_match.group(1))

    # Parse EROA if available
    eroa_match = re.search(r'(?:EROA|effective regurgitant orifice area)\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
    if eroa_match:
        measurements['eroa'] = float(eroa_match.group(1))

    # Parse echo-reported regurgitant volume and fraction
    rv_match = re.search(r'regurgitant volume\s*[≈~:]?\s*([\d.]+)\s*mL', text, re.IGNORECASE)
    if rv_match:
        measurements['echo_rv'] = float(rv_match.group(1))

    rf_match = re.search(r'regurgitant fraction\s*[≈~:]?\s*([\d.]+)%', text, re.IGNORECASE)
    if rf_match:
        measurements['echo_rf'] = float(rf_match.group(1))

    # Parse LVEF if available
    lvef_match = re.search(r'LVEF\s*[≈~:]?\s*([\d.]+)\s*%?', text, re.IGNORECASE)
    if lvef_match:
        measurements['lvef_reported'] = float(lvef_match.group(1))
    # Also try EF pattern with range
    if 'lvef_reported' not in measurements:
        ef_match = re.search(r'EF\s*[≈~:]?\s*(?:approximately\s*)?([\d.]+)\s*(?:–|-)\s*([\d.]+)\s*%?', text, re.IGNORECASE)
        if ef_match:
            measurements['lvef_reported'] = (float(ef_match.group(1)) + float(ef_match.group(2))) / 2
    if 'lvef_reported' not in measurements:
        ef_match = re.search(r'EF\s*[≈~:]?\s*(?:approximately\s*)?([\d.]+)\s*%?', text, re.IGNORECASE)
        if ef_match:
            measurements['lvef_reported'] = float(ef_match.group(1))

    return measurements


def teichholz_volume(diameter_cm: float) -> float:
    """
    Calculate LV volume using the Teichholz method.
    V = 7 / (2.4 + D) × D³
    where D is the LV internal diameter in cm.
    """
    return (7.0 / (2.4 + diameter_cm)) * diameter_cm ** 3


def calculate_mr_volumetric(lvidd_mm: float, lvids_mm: float,
                             lvot_diameter: float, lvot_vti: float) -> dict:
    """
    Calculate MR severity using the volumetric method.

    Method:
        Total SV (Teichholz) = LVEDV - LVESV  (total LV stroke volume)
        Forward SV (LVOT)    = LVOT Area × LVOT VTI  (net antegrade flow through aortic valve)
        Regurgitant Volume   = Total SV - Forward SV
        Regurgitant Fraction = RV / Total SV × 100%

    In MR, the LV ejects blood both antegrade through the aortic valve (forward SV)
    and retrograde through the incompetent mitral valve (regurgitant volume).
    Total SV = Forward SV + Regurgitant Volume.
    """
    # Convert to cm
    lvidd_cm = lvidd_mm / 10.0
    lvids_cm = lvids_mm / 10.0

    # Step 1: Calculate LV volumes using Teichholz method
    lvedv = teichholz_volume(lvidd_cm)
    lvesv = teichholz_volume(lvids_cm)

    # Step 2: Calculate total LV stroke volume
    total_sv = lvedv - lvesv

    # Step 3: Calculate LVEF
    lvef = (total_sv / lvedv) * 100 if lvedv > 0 else 0

    # Step 4: Calculate LVOT area and forward SV
    lvot_area = math.pi * (lvot_diameter / 2) ** 2
    forward_sv = lvot_area * lvot_vti

    # Step 5: Regurgitant volume = Total SV - Forward SV
    regurgitant_volume = total_sv - forward_sv

    # Step 6: Regurgitant fraction
    regurgitant_fraction = (regurgitant_volume / total_sv) * 100 if total_sv > 0 else 0

    # Step 7: Severity classification per ASE guidelines for MR
    if regurgitant_volume >= 60 or regurgitant_fraction >= 50:
        severity = 'Severe'
    elif regurgitant_volume >= 45 or regurgitant_fraction >= 40:
        severity = 'Moderate-to-Severe'
    elif regurgitant_volume >= 30 or regurgitant_fraction >= 30:
        severity = 'Moderate'
    else:
        severity = 'Mild'

    valid = total_sv >= forward_sv

    return {
        'lvidd_cm': round(lvidd_cm, 1),
        'lvids_cm': round(lvids_cm, 1),
        'lvedv': round(lvedv, 1),
        'lvesv': round(lvesv, 1),
        'total_sv': round(total_sv, 1),
        'lvef': round(lvef, 1),
        'lvot_diameter': lvot_diameter,
        'lvot_area': round(lvot_area, 4),
        'lvot_vti': lvot_vti,
        'forward_sv': round(forward_sv, 1),
        'regurgitant_volume': round(regurgitant_volume, 1),
        'regurgitant_fraction': round(regurgitant_fraction, 1),
        'severity': severity,
        'valid': valid,
        'method': 'LV Volumetric (Teichholz Total SV vs LVOT Forward SV)'
    }


def parse_sql_result(raw_result):
    """Parse the SQL result from MCP execution into usable data."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            parsed = raw_result
    else:
        parsed = raw_result

    rows = None
    if isinstance(parsed, list):
        if len(parsed) > 0 and isinstance(parsed[0], dict):
            if "result" in parsed[0]:
                rows = parsed[0]["result"]
            else:
                rows = parsed
        else:
            rows = parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    pass
            if isinstance(inner, list):
                rows = inner
            else:
                rows = [inner]
        else:
            rows = [parsed]

    return rows or []


async def main_async(patient_id: str):
    """Main async function to run the MR volumetric calculation."""

    # Step 1: Fetch echo data from EHR
    raw_echo = await fetch_echo_data(patient_id)
    rows = parse_sql_result(raw_echo)

    if not rows:
        print(f"ERROR: No echocardiography reports found for patient {patient_id}")
        sys.exit(1)

    # Combine all report text
    report_text = ""
    for row in rows:
        if isinstance(row, dict):
            findings = row.get('exam_findings', '') or ''
            conclusion = row.get('exam_conclusion', '') or ''
            intact = row.get('intact_exam_report', '') or ''
            report_text += findings + ' ' + conclusion + ' ' + intact + ' '

    if not report_text.strip():
        print(f"ERROR: No report text found for patient {patient_id}")
        sys.exit(1)

    # Step 2: Parse measurements from report text
    measurements = parse_echo_measurements(report_text)

    # Step 3: Fetch vital signs for heart rate
    raw_vitals = await fetch_vital_signs(patient_id)
    vitals_rows = parse_sql_result(raw_vitals)
    heart_rate = None
    if vitals_rows:
        vitals = vitals_rows[0] if isinstance(vitals_rows[0], dict) else {}
        hr_raw = vitals.get('heart_rate') or vitals.get('pulse') or None
        if hr_raw is not None:
            hr_match = re.search(r'[\d.]+', str(hr_raw))
            heart_rate = int(float(hr_match.group())) if hr_match else None

    # Step 4: Fetch patient info for BSA
    raw_info = await fetch_patient_info(patient_id)
    info_rows = parse_sql_result(raw_info)
    bsa = None
    height_cm = None
    weight_kg = None
    if info_rows:
        info = info_rows[0] if isinstance(info_rows[0], dict) else {}
        h = info.get('height')
        w = info.get('weight')
        if h is not None and w is not None:
            try:
                h_val = float(h)
                w_val = float(w)
                # Height might be in cm; convert to m if > 3
                if h_val > 3:
                    height_cm = h_val
                    h_val = h_val / 100.0
                else:
                    height_cm = h_val * 100
                weight_kg = w_val
                # Du Bois formula
                bsa = 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)
            except (ValueError, TypeError):
                pass

    # Step 5: Check for required data
    has_lv_dims = 'lvedd_mm' in measurements and 'lvesd_mm' in measurements
    has_lvot = 'lvot_diameter' in measurements and 'lvot_vti' in measurements

    if not has_lv_dims or not has_lvot:
        print("ERROR: Insufficient data for MR volumetric calculation.")
        print(f"  Need: LVIDd + LVIDs + LVOT diameter + LVOT VTI")
        print(f"  Available measurements: {measurements}")
        sys.exit(1)

    # Step 6: Calculate MR volumetric
    result = calculate_mr_volumetric(
        lvidd_mm=measurements['lvedd_mm'],
        lvids_mm=measurements['lvesd_mm'],
        lvot_diameter=measurements['lvot_diameter'],
        lvot_vti=measurements['lvot_vti']
    )

    # Step 7: Calculate cardiac output and index
    forward_co = None
    forward_ci = None
    if heart_rate:
        forward_co = result['forward_sv'] * heart_rate / 1000
        if bsa:
            forward_ci = forward_co / bsa

    # Output results
    print("=" * 70)
    print("  MITRAL REGURGITATION: VOLUMETRIC QUANTIFICATION")
    print("=" * 70)
    print(f"  Patient ID: {patient_id}")
    print()

    print("━" * 50)
    print("  METHOD: Teichholz Total SV vs LVOT Forward SV")
    print("━" * 50)
    print()

    # --- LV Dimensions & Teichholz Volumes ---
    print("  --- LV Dimensions (Teichholz) ---")
    print(f"  LVIDd:                  {result['lvidd_cm']:.1f} cm ({measurements['lvedd_mm']:.0f} mm)")
    print(f"  LVIDs:                  {result['lvids_cm']:.1f} cm ({measurements['lvesd_mm']:.0f} mm)")
    print(f"  LVEDV (Teichholz):      {result['lvedv']:.1f} mL")
    print(f"  LVESV (Teichholz):      {result['lvesv']:.1f} mL")
    print(f"  Total SV (Teichholz):   {result['total_sv']:.1f} mL/beat")
    print(f"  LVEF (Teichholz):       {result['lvef']:.1f}%")
    lvef_reported = measurements.get('lvef_reported')
    if lvef_reported is not None:
        print(f"  LVEF (reported):        ~{lvef_reported:.0f}%")
    print()

    # --- LVOT Forward Flow ---
    print("  --- LVOT Forward Flow ---")
    print(f"  LVOT Diameter:          {result['lvot_diameter']:.1f} cm")
    print(f"  LVOT Area:              {result['lvot_area']:.4f} cm²")
    print(f"  LVOT VTI:               {result['lvot_vti']:.1f} cm")
    print(f"  Forward SV (LVOT):      {result['forward_sv']:.1f} mL/beat")
    print()

    # --- Regurgitation Results ---
    print("  --- Regurgitation Results (Volumetric Method) ---")
    if not result['valid']:
        print("  ⚠ WARNING: Teichholz Total SV < LVOT Forward SV")
        print(f"    Teichholz Total SV = {result['total_sv']:.1f} mL < LVOT Forward SV = {result['forward_sv']:.1f} mL")
        print("  This is physiologically impossible. Teichholz method underestimates")
        print("  volumes in dilated ventricles with regional wall motion abnormalities")
        print("  or may not capture the full volumetric load from severe MR.")
        print("  → The volumetric method is UNRELIABLE in this case.")
        print("  → Use PISA method or Simpson's biplane for more accurate quantification.")
        print()
    else:
        print(f"  Regurgitant Volume:     {result['regurgitant_volume']:.1f} mL/beat")
        print(f"    (Total SV {result['total_sv']:.1f} - Forward SV {result['forward_sv']:.1f})")
        print(f"  Regurgitant Fraction:   {result['regurgitant_fraction']:.1f}%")
        print(f"    (RV {result['regurgitant_volume']:.1f} / Total SV {result['total_sv']:.1f} × 100)")
        print()

    # --- Hemodynamics ---
    if heart_rate:
        print("  --- Hemodynamics ---")
        print(f"  Heart Rate:             {heart_rate} bpm")
        print(f"  Forward CO:             {forward_co:.2f} L/min" if forward_co else "  Forward CO:             N/A")
        if forward_ci is not None:
            print(f"  Forward CI:             {forward_ci:.2f} L/min/m²" if bsa else "  Forward CI:             N/A")
        print()

    # --- Severity Classification ---
    print("  --- Severity (ASE Guidelines for MR) ---")
    if result['valid']:
        print(f"  By RV ({result['regurgitant_volume']:.1f} mL): ", end="")
        if result['regurgitant_volume'] >= 60:
            print("Severe")
        elif result['regurgitant_volume'] >= 45:
            print("Moderate-to-Severe")
        elif result['regurgitant_volume'] >= 30:
            print("Moderate")
        else:
            print("Mild")
        print(f"    [Mild <30, Moderate 30–44, Mod-Severe 45–59, Severe ≥60 mL/beat]")

        print(f"  By RF ({result['regurgitant_fraction']:.1f}%): ", end="")
        if result['regurgitant_fraction'] >= 50:
            print("Severe")
        elif result['regurgitant_fraction'] >= 40:
            print("Moderate-to-Severe")
        elif result['regurgitant_fraction'] >= 30:
            print("Moderate")
        else:
            print("Mild")
        print(f"    [Mild <30%, Moderate 30–39%, Mod-Severe 40–49%, Severe ≥50%]")
        print()

        print(f"  ▶ CALCULATED MR SEVERITY (Volumetric): {result['severity'].upper()}")
    else:
        print("  ⚠ Volumetric method INVALID (Total SV < Forward SV)")
        print("  Cannot reliably classify MR severity by this method.")
    print()

    # --- Cross-validation with PISA ---
    eroa = measurements.get('eroa')

    print("━" * 50)
    print("  CROSS-VALIDATION SUMMARY")
    print("━" * 50)
    print()
    if result['valid']:
        print(f"  Volumetric Method:      RV {result['regurgitant_volume']:.1f} mL, RF {result['regurgitant_fraction']:.1f}% → {result['severity']}")
    else:
        print(f"  Volumetric Method:      INVALID (Teichholz underestimates total SV)")
    if eroa is not None:
        eroa_sev = 'Severe' if eroa >= 0.40 else 'Moderate' if eroa >= 0.20 else 'Mild'
        print(f"  PISA EROA:              {eroa:.2f} cm² → {eroa_sev}  [Mild <0.20, Moderate 0.20–0.39, Severe ≥0.40 cm²]")
    print()

    if result['valid'] and eroa is not None:
        vol_severe = result['severity'] == 'Severe'
        pisa_severe = eroa >= 0.40
        if vol_severe and pisa_severe:
            print("  ✅ Both methods CONCORDANT for SEVERE MR")
            print("  → High confidence in severe MR diagnosis")
            print("  → Supports urgent surgical intervention")
        elif not vol_severe and not pisa_severe:
            print("  Both methods concordant — confidence in classification")
        else:
            print("  ⚠ Methods DISCORDANT")
            print("  → Consider additional quantification (Simpson's biplane, angiography)")
            print("  → Teichholz may underestimate total SV in non-spherical LV geometry")
    elif not result['valid'] and eroa is not None:
        print("  ⚠ Volumetric method invalid; PISA method provides primary quantification")
        print("  → Rely on PISA EROA and regurgitant volume for severity assessment")
        print("  → Teichholz underestimation is a known limitation with eccentric MR")
    print()

    print("  Important Notes:")
    print("  • Teichholz method assumes normal LV geometry and can underestimate")
    print("    volumes in dilated ventricles or with regional wall motion abnormalities.")
    print("  • In acute severe MR (e.g., flail leaflet), the LV may not be dilated yet,")
    print("    so Teichholz total SV may underestimate true total SV → volumetric")
    print("    method may underestimate MR severity compared to PISA.")
    print("  • Simpson's biplane method (when available) is preferred over Teichholz")
    print("    for volumetric MR quantification.")
    print()

    print("=" * 70)

    # JSON output
    print()
    print("JSON_OUTPUT:")
    output = {
        "patient_id": patient_id,
        "calculator": "MR: Quantification (Volumetric)",
        "method": "Teichholz vs LVOT Forward SV",
        "inputs": {
            "lvidd_mm": measurements['lvedd_mm'],
            "lvids_mm": measurements['lvesd_mm'],
            "lvot_diameter_cm": result['lvot_diameter'],
            "lvot_vti_cm": result['lvot_vti']
        },
        "outputs": {
            "lvedv_ml": result['lvedv'],
            "lvesv_ml": result['lvesv'],
            "total_sv_ml": result['total_sv'],
            "lvef_pct": result['lvef'],
            "forward_sv_ml": result['forward_sv'],
            "regurgitant_volume_ml": result['regurgitant_volume'],
            "regurgitant_fraction_pct": result['regurgitant_fraction'],
            "severity": result['severity'],
            "valid": result['valid']
        }
    }

    if heart_rate:
        output["outputs"]["heart_rate_bpm"] = heart_rate
        if forward_co:
            output["outputs"]["forward_co_l_min"] = round(forward_co, 2)
        if forward_ci:
            output["outputs"]["forward_ci_l_min_m2"] = round(forward_ci, 2)

    if eroa is not None:
        output["outputs"]["pisa_eroa_cm2"] = eroa

    if bsa:
        output["outputs"]["bsa_m2"] = round(bsa, 2)

    print(json.dumps(output, indent=2))

    return result


def main():
    parser = argparse.ArgumentParser(
        description='MR Quantification (Volumetric) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID for EHR data retrieval'
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()