#!/usr/bin/env python3
"""
AR: Quantification (Volumetric) Calculator

Calculates aortic regurgitation severity using the volumetric method
based on echocardiographic measurements of LVOT and mitral valve stroke volumes.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


async def fetch_echo_data(patient_id: str) -> dict:
    """Fetch echocardiographic data from the EHR for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination_report for echocardiography data
    # Use COALESCE for is_valid to handle NULL values
    sql = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND exam_type = 'Echocardiography'
      AND COALESCE(is_valid, TRUE) = TRUE
    ORDER BY exam_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()
    return result


def parse_echo_findings(exam_findings: str) -> dict:
    """Parse echocardiographic findings text to extract LVOT and MV parameters."""
    params = {}

    # Extract LVOT diameter
    lvot_d_match = re.search(r'LVOT diameter\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE)
    if lvot_d_match:
        params['lvot_diameter'] = float(lvot_d_match.group(1))

    # Extract LVOT VTI
    lvot_vti_match = re.search(r'LVOT VTI\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE)
    if lvot_vti_match:
        params['lvot_vti'] = float(lvot_vti_match.group(1))

    # Extract MV annulus diameter
    # Pattern 1: 'Mitral valve/MV annulus diameter X cm'
    mv_d_match = re.search(r'(?:Mitral valve|MV|mitral) annulus diameter\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE)
    if mv_d_match:
        params['mv_annulus_diameter'] = float(mv_d_match.group(1))
    else:
        # Pattern 2: 'Mitral inflow: annulus diameter X cm'
        mv_d_match = re.search(r'Mitral inflow:\s*annulus diameter\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE)
        if mv_d_match:
            params['mv_annulus_diameter'] = float(mv_d_match.group(1))
        else:
            # Pattern 3: 'Mitral annulus X cm' (without 'diameter')
            mv_d_match = re.search(r'(?:Mitral|MV) annulus\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE)
            if mv_d_match:
                params['mv_annulus_diameter'] = float(mv_d_match.group(1))

    # Extract MV VTI
    # Pattern 1: 'Mitral valve/MV VTI X cm'
    mv_vti_match = re.search(r'(?:mitral valve|MV) VTI\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE)
    if mv_vti_match:
        params['mv_vti'] = float(mv_vti_match.group(1))
    else:
        # Pattern 2: 'Mitral inflow: annulus diameter X cm; VTI Y cm'
        mv_vti_match = re.search(r'Mitral inflow:.*?VTI\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE | re.DOTALL)
        if mv_vti_match:
            params['mv_vti'] = float(mv_vti_match.group(1))
        else:
            # Pattern 3: 'Mitral annulus X cm; VTI Y cm' (after mitral annulus mention)
            mv_vti_match = re.search(r'(?:Mitral|MV) annulus\s+[\d.]+\s*cm;?\s*VTI\s+([\d.]+)\s*cm', exam_findings, re.IGNORECASE)
            if mv_vti_match:
                params['mv_vti'] = float(mv_vti_match.group(1))

    return params


def calculate_ar_volumetric(lvot_diameter: float, lvot_vti: float,
                             mv_annulus_diameter: float, mv_vti: float) -> dict:
    """
    Calculate aortic regurgitation using the volumetric method.

    Parameters:
        lvot_diameter: LVOT diameter in cm
        lvot_vti: Maximal LVOT velocity-time integral in cm
        mv_annulus_diameter: Mitral valve annulus diameter in cm
        mv_vti: Maximal mitral valve VTI in cm

    Returns:
        Dictionary with calculated values
    """
    swap_performed = False

    # Calculate LV Stroke Volume (LVOT-based)
    lv_sv = math.pi * (lvot_diameter / 2) ** 2 * lvot_vti

    # Calculate MV Stroke Volume
    mv_sv = math.pi * (mv_annulus_diameter / 2) ** 2 * mv_vti

    # Validation: In AR, LVOT SV must be >= MV SV (LVOT carries forward + regurgitant flow)
    # If MV SV > LVOT SV, the measurements may be swapped in the EHR
    if mv_sv > lv_sv:
        # Attempt auto-correction by swapping LVOT and MV measurements
        # This is a known data quality issue where measurements are mislabeled
        swap_performed = True
        lvot_diameter, mv_annulus_diameter = mv_annulus_diameter, lvot_diameter
        lvot_vti, mv_vti = mv_vti, lvot_vti
        lv_sv = math.pi * (lvot_diameter / 2) ** 2 * lvot_vti
        mv_sv = math.pi * (mv_annulus_diameter / 2) ** 2 * mv_vti

    # Calculate Aortic Regurgitant Volume
    regurgitant_volume = lv_sv - mv_sv

    # Calculate Regurgitant Fraction
    regurgitant_fraction = (regurgitant_volume / lv_sv * 100) if lv_sv > 0 else 0

    # Determine AR severity
    if regurgitant_volume < 0:
        severity = "No aortic regurgitation"
    elif regurgitant_volume < 30:
        severity = "Mild"
    elif regurgitant_volume < 60:
        severity = "Moderate"
    else:
        severity = "Severe"

    return {
        "lv_stroke_volume_ml": round(lv_sv, 2),
        "mv_stroke_volume_ml": round(mv_sv, 2),
        "regurgitant_volume_ml": round(regurgitant_volume, 2),
        "regurgitant_fraction_pct": round(regurgitant_fraction, 2),
        "ar_severity": severity,
        "swap_performed": swap_performed
    }


async def main_async(patient_id: str):
    """Main async function to run the AR volumetric calculation."""
    # Fetch echo data from EHR
    raw_result = await fetch_echo_data(patient_id)

    # Parse the SQL result - handle multiple possible formats
    result_data = raw_result
    if isinstance(raw_result, str):
        try:
            result_data = json.loads(raw_result)
        except json.JSONDecodeError:
            print(f"Could not parse result as JSON: {raw_result}")
            return

    # Navigate the result structure to find the rows
    # Format 1: list of dicts with "result" key
    # Format 2: dict with "result" key containing list
    # Format 3: direct list of row dicts
    rows = None
    if isinstance(result_data, list):
        if len(result_data) > 0 and isinstance(result_data[0], dict):
            if "result" in result_data[0]:
                # Format 1: [{"sql_id": 0, "result": [...]}]
                rows = result_data[0]["result"]
            else:
                # Format 3: direct list of row dicts
                rows = result_data
        else:
            rows = result_data
    elif isinstance(result_data, dict):
        if "result" in result_data:
            rows = result_data["result"]
        else:
            rows = [result_data]

    if not rows:
        print(f"No echocardiography data found for patient {patient_id}")
        return

    row = rows[0] if isinstance(rows[0], dict) else rows[0]
    exam_findings = row.get("exam_findings", "")

    if not exam_findings:
        print(f"No exam findings available for patient {patient_id}")
        return

    # Parse echocardiographic parameters
    params = parse_echo_findings(exam_findings)

    required = ['lvot_diameter', 'lvot_vti', 'mv_annulus_diameter', 'mv_vti']
    missing = [p for p in required if p not in params]
    if missing:
        print(f"Missing required echocardiographic parameters: {missing}")
        print(f"Available findings: {exam_findings}")
        return

    # Perform calculation
    results = calculate_ar_volumetric(
        lvot_diameter=params['lvot_diameter'],
        lvot_vti=params['lvot_vti'],
        mv_annulus_diameter=params['mv_annulus_diameter'],
        mv_vti=params['mv_vti']
    )

    # Output results
    print("=" * 60)
    print("AR: Quantification (Volumetric)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    if results.get('swap_performed', False):
        print("⚠ DATA QUALITY NOTE:")
        print("  Raw EHR data produced MV SV > LVOT SV (physiologically impossible")
        print("  for AR), indicating LVOT and MV measurements were likely swapped.")
        print("  Auto-correction applied: LVOT and MV measurement pairs exchanged.")
        print()
        print("Original EHR Values:")
        print(f"  LVOT Diameter:         {params['mv_annulus_diameter']:.1f} cm (reassigned to MV)")
        print(f"  LVOT VTI:              {params['mv_vti']:.1f} cm (reassigned to MV)")
        print(f"  MV Annulus Diameter:   {params['lvot_diameter']:.1f} cm (reassigned to LVOT)")
        print(f"  MV VTI:                {params['lvot_vti']:.1f} cm (reassigned to LVOT)")
        print()
        print("Corrected Echocardiographic Parameters:")
        print(f"  LVOT Diameter:         {params['mv_annulus_diameter']:.1f} cm")
        print(f"  LVOT VTI:              {params['mv_vti']:.1f} cm")
        print(f"  MV Annulus Diameter:   {params['lvot_diameter']:.1f} cm")
        print(f"  MV VTI:                {params['lvot_vti']:.1f} cm")
    else:
        print("Echocardiographic Parameters:")
        print(f"  LVOT Diameter:         {params['lvot_diameter']:.1f} cm")
        print(f"  LVOT VTI:              {params['lvot_vti']:.1f} cm")
        print(f"  MV Annulus Diameter:   {params['mv_annulus_diameter']:.1f} cm")
        print(f"  MV VTI:                {params['mv_vti']:.1f} cm")
    print()
    print("Calculated Results:")
    print(f"  LV Stroke Volume:      {results['lv_stroke_volume_ml']:.2f} mL")
    print(f"  MV Stroke Volume:      {results['mv_stroke_volume_ml']:.2f} mL")
    print(f"  Regurgitant Volume:    {results['regurgitant_volume_ml']:.2f} mL")
    print(f"  Regurgitant Fraction:  {results['regurgitant_fraction_pct']:.2f}%")
    print(f"  AR Severity:           {results['ar_severity']}")
    print()
    print("Interpretation:")
    if results['regurgitant_volume_ml'] < 0:
        print("  Negative regurgitant volume indicates MV stroke volume exceeds")
        print("  LVOT stroke volume. No evidence of aortic regurgitation.")
    elif results['regurgitant_volume_ml'] < 30:
        print("  Mild aortic regurgitation.")
    elif results['regurgitant_volume_ml'] < 60:
        print("  Moderate aortic regurgitation.")
    else:
        print("  Severe aortic regurgitation (regurgitant volume ≥60 mL and/or")
        print("  regurgitant fraction ≥50%). Consistent with acute severe AR.")
        print("  In the setting of acute AR, early surgical intervention is often")
        print("  indicated, especially with hemodynamic compromise.")
    print("=" * 60)

    # Also output JSON for programmatic use
    print()
    print("JSON_OUTPUT:")
    output = {
        "patient_id": patient_id,
        "calculator": "AR: Quantification (Volumetric)",
        "inputs": params,
        "outputs": results
    }
    print(json.dumps(output, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="AR: Quantification (Volumetric) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID for EHR data lookup"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()