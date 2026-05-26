#!/usr/bin/env python3
"""
AR Quantification (Volumetric) Calculator

Quantifies aortic regurgitation severity using the volumetric method by comparing
total LV stroke volume (Teichholz method from LVEDD/LVESD) against forward
stroke volume (LVOT) to calculate regurgitant volume and regurgitant fraction.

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

    # Query for TEE and TTE echo reports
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


def parse_echo_measurements(text: str) -> dict:
    """Parse LV dimensions, LVOT, and MV measurements from echo report text."""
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

    # Parse mitral annulus diameter (cm)
    # Handle formats: 'MV annulus diameter 2.8 cm', 'Mitral inflow: annulus diameter 2.8 cm'
    mv_d_match = re.search(r'(?:mitral|MV)[^;]*?annulus\s*diameter\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
    if not mv_d_match:
        mv_d_match = re.search(r'(?:mitral|MV)\s*(?:annulus\s*)?diameter\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
    if mv_d_match:
        measurements['mv_diameter'] = float(mv_d_match.group(1))

    # Parse MV / Mitral inflow VTI (cm)
    # Handle formats: 'MV VTI 6.4 cm', 'Mitral inflow: annulus diameter 2.8 cm; VTI 6.4 cm'
    # Extract the clause after 'Mitral inflow' (up to the next major section or sentence ending)
    mv_inflow_clause = re.search(r'(?:mitral|MV)\s*inflow[:\s][^.]*(?:\.(?!\s*[A-Z])|(?=\s+[A-Z][a-z]+:))', text, re.IGNORECASE)
    if not mv_inflow_clause:
        mv_inflow_clause = re.search(r'(?:mitral|MV)\s*inflow[:\s][^;]*;[^.]*', text, re.IGNORECASE)
    if mv_inflow_clause:
        clause_text = mv_inflow_clause.group(0)
        mv_vti_in_clause = re.search(r'VTI\s*[≈~:]?\s*([\d.]+)\s*cm', clause_text, re.IGNORECASE)
        if mv_vti_in_clause:
            measurements['mv_vti'] = float(mv_vti_in_clause.group(1))
    if 'mv_vti' not in measurements:
        # Fallback: broader search for VTI near mitral/MV context
        mv_vti_match = re.search(r'(?:mitral|MV)(?:\s*inflow)?[\s:;]*[^;]*;\s*VTI\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
        if mv_vti_match:
            measurements['mv_vti'] = float(mv_vti_match.group(1))
    if 'mv_vti' not in measurements:
        # Last resort: simple MV VTI pattern
        mv_vti_match = re.search(r'(?:mitral|MV)\s*VTI\s*[≈~:]?\s*([\d.]+)\s*cm', text, re.IGNORECASE)
        if mv_vti_match:
            measurements['mv_vti'] = float(mv_vti_match.group(1))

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
    # Also try EF pattern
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


def calculate_ar_volumetric_lv(lvedd_mm: float, lvesd_mm: float,
                                forward_sv: float) -> dict:
    """
    Calculate AR severity using the LV volumetric method.

    Method:
        Total SV (Teichholz) = LVEDV - LVESV  (total LV stroke volume)
        Forward SV (LVOT)    = LVOT Area × LVOT VTI  (net forward flow)
        Regurgitant Volume   = Total SV - Forward SV
        Regurgitant Fraction = RV / Total SV × 100%
    """
    # Convert to cm
    lvedd_cm = lvedd_mm / 10.0
    lvesd_cm = lvesd_mm / 10.0

    # Step 1: Calculate LV volumes using Teichholz method
    lvedv = teichholz_volume(lvedd_cm)
    lvesv = teichholz_volume(lvesd_cm)

    # Step 2: Calculate total LV stroke volume
    total_sv = lvedv - lvesv

    # Step 3: Calculate LVEF
    lvef = (total_sv / lvedv) * 100 if lvedv > 0 else 0

    # Step 4: Regurgitant volume = Total SV - Forward SV
    regurgitant_volume = total_sv - forward_sv

    # Step 5: Regurgitant fraction
    regurgitant_fraction = (regurgitant_volume / total_sv) * 100 if total_sv > 0 else 0

    # Step 6: Severity classification per ASE guidelines
    if regurgitant_volume >= 60 or regurgitant_fraction >= 50:
        severity = 'Severe'
    elif regurgitant_volume >= 30 or regurgitant_fraction >= 30:
        severity = 'Moderate'
    else:
        severity = 'Mild'

    return {
        'lvedd_cm': round(lvedd_cm, 1),
        'lvesd_cm': round(lvesd_cm, 1),
        'lvedv': round(lvedv, 1),
        'lvesv': round(lvesv, 1),
        'total_sv': round(total_sv, 1),
        'lvef': round(lvef, 1),
        'forward_sv': round(forward_sv, 1),
        'regurgitant_volume': round(regurgitant_volume, 1),
        'regurgitant_fraction': round(regurgitant_fraction, 1),
        'severity': severity,
        'method': 'LV Volumetric (Teichholz vs LVOT Forward SV)'
    }


def calculate_ar_volumetric_lvot_mv(lvot_diameter: float, lvot_vti: float,
                                     mv_diameter: float, mv_vti: float) -> dict:
    """
    Calculate AR severity using the LVOT-MV volumetric method.

    For isolated AR (no significant AS):
        Total SV (LVOT) = all blood crossing the aortic valve = LVOT Area × LVOT VTI
        Forward SV (MV) = net forward flow returning through mitral valve = MV Area × MV VTI
        Regurgitant Volume = Total SV (LVOT) - Forward SV (MV)
        Regurgitant Fraction = RV / Total SV (LVOT) × 100%

    For mixed AS + AR (when LVOT SV < MV SV):
        Total SV (MV inflow) = all blood entering LV = MV Area × MV VTI
        Forward SV (LVOT) = net antegrade flow through stenotic valve = LVOT Area × LVOT VTI
        Regurgitant Volume = Total SV (MV) - Forward SV (LVOT)
        Regurgitant Fraction = RV / Total SV (MV) × 100%

    Note: This method assumes NO significant mitral regurgitation.
    """
    lvot_area = math.pi * (lvot_diameter / 2) ** 2
    mv_area = math.pi * (mv_diameter / 2) ** 2

    lvot_sv = lvot_area * lvot_vti  # LVOT stroke volume
    mv_sv = mv_area * mv_vti       # Mitral inflow stroke volume

    # Determine direction based on which is larger
    # In isolated AR: LVOT SV > MV SV (LVOT captures total forward + regurgitant flow)
    # In mixed AS+AR: LVOT SV < MV SV (AS restricts LVOT flow; MV inflow = true total SV)
    if lvot_sv >= mv_sv:
        # Isolated AR: LVOT = total SV, MV = forward SV
        total_sv = lvot_sv
        forward_sv = mv_sv
        method_desc = 'LVOT-MV Volumetric (LVOT Total SV vs MV Inflow)'
        context = 'isolated AR'
    else:
        # Mixed AS+AR: MV inflow = total SV, LVOT = forward SV
        total_sv = mv_sv
        forward_sv = lvot_sv
        method_desc = 'LVOT-MV Volumetric (MV Inflow = Total SV vs LVOT = Forward SV)'
        context = 'mixed AS+AR'

    regurgitant_volume = total_sv - forward_sv
    regurgitant_fraction = (regurgitant_volume / total_sv) * 100 if total_sv > 0 else 0

    # Severity classification per ASE guidelines
    if regurgitant_volume >= 60 or regurgitant_fraction >= 50:
        severity = 'Severe'
    elif regurgitant_volume >= 30 or regurgitant_fraction >= 30:
        severity = 'Moderate'
    else:
        severity = 'Mild'

    return {
        'lvot_area': round(lvot_area, 4),
        'lvot_diameter': lvot_diameter,
        'lvot_vti': lvot_vti,
        'lvot_sv': round(lvot_sv, 1),
        'mv_area': round(mv_area, 4),
        'mv_diameter': mv_diameter,
        'mv_vti': mv_vti,
        'mv_sv': round(mv_sv, 1),
        'total_sv': round(total_sv, 1),
        'forward_sv': round(forward_sv, 1),
        'regurgitant_volume': round(regurgitant_volume, 1),
        'regurgitant_fraction': round(regurgitant_fraction, 1),
        'severity': severity,
        'method': method_desc,
        'context': context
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

    # Navigate the result structure to find the rows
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
    """Main async function to run the AR volumetric calculation."""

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
            import re
            hr_match = re.search(r'[\d.]+', str(hr_raw))
            heart_rate = int(float(hr_match.group())) if hr_match else None
        else:
            heart_rate = None

    # Step 4: Determine which volumetric method to use
    has_lvot = 'lvot_diameter' in measurements and 'lvot_vti' in measurements
    has_mv = 'mv_diameter' in measurements and 'mv_vti' in measurements
    has_lv_dims = 'lvedd_mm' in measurements and 'lvesd_mm' in measurements

    # Primary method: LVOT-MV comparison (preferred for AR)
    lvot_mv_result = None
    teichholz_result = None
    primary_method = None

    if has_lvot and has_mv:
        # LVOT-MV method: LVOT SV = total SV, MV inflow = forward SV
        lvot_mv_result = calculate_ar_volumetric_lvot_mv(
            lvot_diameter=measurements['lvot_diameter'],
            lvot_vti=measurements['lvot_vti'],
            mv_diameter=measurements['mv_diameter'],
            mv_vti=measurements['mv_vti']
        )
        primary_method = 'LVOT-MV'

    if has_lv_dims:
        # Teichholz method as secondary/comparison
        if has_lvot:
            lvot_area = math.pi * (measurements['lvot_diameter'] / 2) ** 2
            forward_sv_lvot = lvot_area * measurements['lvot_vti']
        else:
            forward_sv_lvot = None

        if forward_sv_lvot is not None:
            teichholz_result = calculate_ar_volumetric_lv(
                lvedd_mm=measurements['lvedd_mm'],
                lvesd_mm=measurements['lvesd_mm'],
                forward_sv=forward_sv_lvot
            )

    # If no LVOT-MV and no Teichholz possible, try fallback
    if lvot_mv_result is None and teichholz_result is None:
        echo_rf = measurements.get('echo_rf')
        echo_rv = measurements.get('echo_rv')
        if echo_rf is not None and echo_rv is not None and echo_rf > 0:
            total_sv_echo = echo_rv / (echo_rf / 100)
            forward_sv_echo = total_sv_echo - echo_rv
            severity = 'Severe' if echo_rv >= 60 or echo_rf >= 50 else 'Moderate' if echo_rv >= 30 or echo_rf >= 30 else 'Mild'
            print(f"WARNING: Insufficient data for volumetric calculation; using echo-reported values.")
            print(f"  Echo-reported RV: {echo_rv:.1f} mL, RF: {echo_rf:.1f}% → {severity}")
            sys.exit(0)
        else:
            print("ERROR: Insufficient data for volumetric calculation.")
            print(f"  Need: (LVOT diameter + VTI + MV diameter + VTI) or (LVEDD + LVESD + LVOT data)")
            print(f"  Available measurements: {measurements}")
            sys.exit(1)

    # If only Teichholz available (no MV data), use as primary
    if lvot_mv_result is None and teichholz_result is not None:
        primary_method = 'Teichholz'

    # Calculate cardiac output
    forward_co = None
    if heart_rate:
        if lvot_mv_result is not None:
            forward_co = lvot_mv_result['forward_sv'] * heart_rate / 1000
        elif teichholz_result is not None:
            forward_co = teichholz_result['forward_sv'] * heart_rate / 1000

    # Output results
    print("=" * 70)
    print("  AORTIC REGURGITATION: VOLUMETRIC QUANTIFICATION")
    print("=" * 70)
    print(f"  Patient ID: {patient_id}")
    print()

    # --- Primary Method: LVOT-MV ---
    if lvot_mv_result is not None:
        context = lvot_mv_result.get('context', 'isolated AR')
        print("━" * 50)
        if context == 'mixed AS+AR':
            print("  PRIMARY METHOD: LVOT-MV Volumetric Comparison")
            print("  (MV Inflow = Total LV SV, LVOT = Forward SV)")
            print("  ⚠ Mixed AS+AR detected: LVOT SV < MV SV")
            print("  In AS+AR, the stenotic valve restricts LVOT flow;")
            print("  MV inflow better represents total LV stroke volume.")
        else:
            print("  PRIMARY METHOD: LVOT-MV Volumetric Comparison")
            print("  (LVOT SV = Total SV, MV Inflow = Forward SV)")
        print("━" * 50)
        print()
        print("  --- LVOT Measurements ---")
        print(f"  LVOT Diameter:         {lvot_mv_result['lvot_diameter']:.1f} cm")
        print(f"  LVOT Area:             {lvot_mv_result['lvot_area']:.4f} cm²")
        print(f"  LVOT VTI:              {lvot_mv_result['lvot_vti']:.1f} cm")
        if context == 'mixed AS+AR':
            print(f"  LVOT SV (Forward SV):  {lvot_mv_result['lvot_sv']:.1f} mL/beat")
        else:
            print(f"  LVOT SV (Total SV):    {lvot_mv_result['lvot_sv']:.1f} mL/beat")
        print()
        print("  --- Mitral Inflow Measurements ---")
        print(f"  MV Annulus Diameter:   {lvot_mv_result['mv_diameter']:.1f} cm")
        print(f"  MV Area:               {lvot_mv_result['mv_area']:.4f} cm²")
        print(f"  MV VTI:                {lvot_mv_result['mv_vti']:.1f} cm")
        if context == 'mixed AS+AR':
            print(f"  MV SV (Total LV SV):   {lvot_mv_result['mv_sv']:.1f} mL/beat")
        else:
            print(f"  MV SV (Forward SV):    {lvot_mv_result['mv_sv']:.1f} mL/beat")
        print()
        print("  --- Regurgitation Results (LVOT-MV Method) ---")
        print(f"  Total SV:              {lvot_mv_result['total_sv']:.1f} mL/beat")
        print(f"  Forward SV:            {lvot_mv_result['forward_sv']:.1f} mL/beat")
        print(f"  Regurgitant Volume:    {lvot_mv_result['regurgitant_volume']:.1f} mL/beat")
        print(f"    (Total SV {lvot_mv_result['total_sv']:.1f} - Forward SV {lvot_mv_result['forward_sv']:.1f})")
        print(f"  Regurgitant Fraction:  {lvot_mv_result['regurgitant_fraction']:.1f}%")
        print(f"    (RV {lvot_mv_result['regurgitant_volume']:.1f} / Total SV {lvot_mv_result['total_sv']:.1f} × 100)")
        print()

        if forward_co and heart_rate:
            print(f"  Heart Rate:            {heart_rate} bpm")
            print(f"  Forward CO:            {forward_co:.2f} L/min")
            print()

        print("  --- Severity (ASE Guidelines) ---")
        print(f"  By RV ({lvot_mv_result['regurgitant_volume']:.1f} mL): ", end="")
        if lvot_mv_result['regurgitant_volume'] >= 60:
            print("Severe")
        elif lvot_mv_result['regurgitant_volume'] >= 30:
            print("Moderate")
        else:
            print("Mild")
        print(f"    [Mild <30, Moderate 30–59, Severe ≥60 mL/beat]")

        print(f"  By RF ({lvot_mv_result['regurgitant_fraction']:.1f}%): ", end="")
        if lvot_mv_result['regurgitant_fraction'] >= 50:
            print("Severe")
        elif lvot_mv_result['regurgitant_fraction'] >= 30:
            print("Moderate")
        else:
            print("Mild")
        print(f"    [Mild <30%, Moderate 30–49%, Severe ≥50%]")
        print()

        print(f"  ▶ CALCULATED AR SEVERITY (LVOT-MV): {lvot_mv_result['severity'].upper()}")
        print()

    # --- Secondary Method: Teichholz (for comparison) ---
    if teichholz_result is not None:
        print("━" * 50)
        print("  COMPARISON: Teichholz Method")
        print("━" * 50)
        print()
        print(f"  LVEDD:                 {teichholz_result['lvedd_cm']:.1f} cm ({measurements['lvedd_mm']:.0f} mm)")
        print(f"  LVESD:                 {teichholz_result['lvesd_cm']:.1f} cm ({measurements['lvesd_mm']:.0f} mm)")
        print(f"  LVEDV (Teichholz):     {teichholz_result['lvedv']:.1f} mL")
        print(f"  LVESV (Teichholz):     {teichholz_result['lvesv']:.1f} mL")
        print(f"  Total SV (Teichholz):  {teichholz_result['total_sv']:.1f} mL/beat")
        print(f"  LVEF (Teichholz):      {teichholz_result['lvef']:.1f}%")
        print(f"  Forward SV (LVOT):     {teichholz_result['forward_sv']:.1f} mL/beat")
        print()

        # Check for Teichholz invalidity
        if teichholz_result['total_sv'] < teichholz_result['forward_sv']:
            print("  ⚠ INVALID: Teichholz Total SV < LVOT Forward SV")
            print(f"    Teichholz Total SV = {teichholz_result['total_sv']:.1f} mL < LVOT SV = {teichholz_result['forward_sv']:.1f} mL")
            print("  This is physiologically impossible. Teichholz method underestimates")
            print("  volumes in dilated ventricles with systolic dysfunction.")
            print("  → The LVOT-MV method is the RELIABLE volumetric approach here.")
        else:
            print(f"  RV (Teichholz):        {teichholz_result['regurgitant_volume']:.1f} mL")
            print(f"  RF (Teichholz):        {teichholz_result['regurgitant_fraction']:.1f}%")
            print(f"  Severity (Teichholz):  {teichholz_result['severity']}")
        print()

    # --- Cross-validation with PISA EROA ---
    eroa = measurements.get('eroa')
    lvef_reported = measurements.get('lvef_reported')

    if lvot_mv_result is not None or eroa is not None:
        print("━" * 50)
        print("  CROSS-VALIDATION SUMMARY")
        print("━" * 50)
        print()
        if lvot_mv_result is not None:
            print(f"  LVOT-MV Volumetric:   RV {lvot_mv_result['regurgitant_volume']:.1f} mL, RF {lvot_mv_result['regurgitant_fraction']:.1f}% → {lvot_mv_result['severity']}")
        if eroa is not None:
            eroa_sev = 'Severe' if eroa >= 0.30 else 'Moderate' if eroa >= 0.10 else 'Mild'
            print(f"  PISA EROA:            {eroa:.2f} cm² → {eroa_sev}  [Mild <0.10, Moderate 0.10–0.29, Severe ≥0.30 cm²]")
        if lvef_reported is not None:
            print(f"  Reported LVEF:        ~{lvef_reported:.0f}%")
        print()

        # Concordance check
        all_severe = []
        if lvot_mv_result is not None:
            all_severe.append(lvot_mv_result['severity'] == 'Severe')
        if eroa is not None:
            all_severe.append(eroa >= 0.30)
        if all(len(set(all_severe)) == 1 and all_severe[0] for _ in [1]):
            print("  ✅ Both methods CONCORDANT for SEVERE AR")
            print("  → High confidence in severe AR diagnosis")
            print("  → Supports urgent surgical intervention")
        elif all(len(set(all_severe)) == 1 for _ in [1]):
            print("  Both methods concordant — confidence in classification")
        else:
            print("  ⚠ Methods DISCORDANT — consider additional data or Simpson's biplane")
        print()

        print("  Important: This method assumes NO significant mitral regurgitation.")
        print("  If concomitant MR is present, the LVOT-MV comparison is invalid;")
        print("  use Teichholz or Simpson's biplane vs LVOT forward SV instead.")
        print()

    print("=" * 70)

    # JSON output
    print()
    print("JSON_OUTPUT:")
    output = {
        "patient_id": patient_id,
        "calculator": "AR: Quantification (Volumetric)",
        "primary_method": primary_method,
        "inputs": {},
        "outputs": {}
    }

    if lvot_mv_result is not None:
        output["inputs"]["lvot_diameter_cm"] = lvot_mv_result['lvot_diameter']
        output["inputs"]["lvot_vti_cm"] = lvot_mv_result['lvot_vti']
        output["inputs"]["mv_diameter_cm"] = lvot_mv_result['mv_diameter']
        output["inputs"]["mv_vti_cm"] = lvot_mv_result['mv_vti']
        output["outputs"]["lvot_mv_method"] = {
            "total_sv_ml": lvot_mv_result['total_sv'],
            "forward_sv_ml": lvot_mv_result['forward_sv'],
            "regurgitant_volume_ml": lvot_mv_result['regurgitant_volume'],
            "regurgitant_fraction_pct": lvot_mv_result['regurgitant_fraction'],
            "severity": lvot_mv_result['severity']
        }

    if teichholz_result is not None:
        output["inputs"]["lvedd_mm"] = measurements['lvedd_mm']
        output["inputs"]["lvesd_mm"] = measurements['lvesd_mm']
        output["outputs"]["teichholz_method"] = {
            "lvedv_ml": teichholz_result['lvedv'],
            "lvesv_ml": teichholz_result['lvesv'],
            "total_sv_ml": teichholz_result['total_sv'],
            "lvef_pct": teichholz_result['lvef'],
            "valid": teichholz_result['total_sv'] >= teichholz_result['forward_sv']
        }

    if forward_co and heart_rate:
        output["outputs"]["forward_co_l_min"] = round(forward_co, 2)
        output["outputs"]["heart_rate_bpm"] = heart_rate

    if eroa is not None:
        output["outputs"]["pisa_eroa_cm2"] = eroa

    print(json.dumps(output, indent=2))

    return lvot_mv_result or teichholz_result


def main():
    parser = argparse.ArgumentParser(
        description='AR Quantification (Volumetric) Calculator'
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
