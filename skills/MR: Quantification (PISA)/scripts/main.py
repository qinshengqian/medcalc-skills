#!/usr/bin/env python3
"""
MR Quantification (PISA) Calculator

Calculates mitral regurgitation severity using the Proximal Isovelocity Surface Area
(PISA) method. Computes EROA, regurgitant volume, forward stroke volume,
cardiac output, and cardiac index.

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


def parse_numeric(value):
    """Parse a numeric value from a string that may include units (e.g., '175.3 cm')."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    match = re.search(r'([\d.]+)', s)
    if match:
        return float(match.group(1))
    return None


def extract_echo_params(exam_findings: str, intact_report: str) -> dict:
    """Extract echocardiographic parameters from report text."""
    combined_text = (exam_findings or "") + " " + (intact_report or "")
    params = {}

    # LVOT diameter
    match = re.search(r'LVOT\s+diameter\s+[~]?([\d.]+)\s*cm', combined_text, re.IGNORECASE)
    if match:
        params['lvot_diameter'] = float(match.group(1))

    # LVOT VTI
    match = re.search(r'LVOT\s+VTI\s+[~]?([\d.]+)\s*cm', combined_text, re.IGNORECASE)
    if match:
        params['lvot_vti'] = float(match.group(1))

    # PISA radius - look for explicit mention
    match = re.search(r'PISA\s+(?:radius|r)\s*[~:]?\s*([\d.]+)\s*cm', combined_text, re.IGNORECASE)
    if match:
        params['pisa_radius'] = float(match.group(1))

    # Aliasing velocity
    match = re.search(r'aliasing\s+velocity\s*[~:]?\s*([\d.]+)\s*cm/s', combined_text, re.IGNORECASE)
    if match:
        params['aliasing_velocity'] = float(match.group(1))

    # MR peak velocity (CW Doppler)
    match = re.search(r'MR\s+(?:Vmax|peak\s+velocity)\s*[~:]?\s*([\d.]+)\s*(?:m/s|cm/s)', combined_text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        # If value < 10, assume m/s and convert to cm/s
        if val < 10:
            params['mr_peak_velocity'] = val * 100
        else:
            params['mr_peak_velocity'] = val

    # MR VTI
    match = re.search(r'MR\s+VTI\s*[~:]?\s*([\d.]+)\s*cm', combined_text, re.IGNORECASE)
    if match:
        params['mr_vti'] = float(match.group(1))

    # Check for flail leaflet (important for severity classification)
    if re.search(r'flail', combined_text, re.IGNORECASE):
        params['flail_leaflet'] = True

    # Check for eccentric MR
    if re.search(r'eccentric', combined_text, re.IGNORECASE):
        params['eccentric_mr'] = True

    # Check for perforation
    if re.search(r'perforation', combined_text, re.IGNORECASE):
        params['perforation'] = True

    # TR Vmax for RVSP calculation - multiple patterns
    match = re.search(r'TR\s+Vmax\s*([\d.]+)\s*m/s', combined_text, re.IGNORECASE)
    if not match:
        match = re.search(r'(?:TR|tricuspid)\s*(?:regurgitation\s*)?(?:peak\s+(?:jet\s+)?velocity|Vmax)\s*[:~]?\s*([\d.]+)\s*m/s', combined_text, re.IGNORECASE)
    if not match:
        match = re.search(r'tricuspid\s+regurgitation[^;]*?velocity\s*[:~]?\s*([\d.]+)\s*m/s', combined_text, re.IGNORECASE)
    if match:
        params['tr_vmax'] = float(match.group(1))

    # Estimated RA pressure - multiple patterns
    match = re.search(r'estimated\s+RA\s+pressure\s*([\d.]+)\s*mmHg', combined_text, re.IGNORECASE)
    if not match:
        match = re.search(r'estimated\s+right\s+atrial\s+pressure\s*[:~]?\s*([\d.]+)\s*mmHg', combined_text, re.IGNORECASE)
    if not match:
        match = re.search(r'RA\s+pressure\s*[:~]?\s*([\d.]+)\s*mmHg', combined_text, re.IGNORECASE)
    if match:
        params['ra_pressure'] = float(match.group(1))

    # Direct RVSP extraction if already reported
    match = re.search(r'(?:RVSP|RV\s+systolic\s+pressure)\s*[~≈:]?\s*([\d.]+)\s*mmHg', combined_text, re.IGNORECASE)
    if match:
        params['rvsp_reported'] = float(match.group(1))

    # Mitral E velocity
    match = re.search(r'(?:Mitral\s+inflow\s+)?E\s*([\d.]+)\s*cm/s', combined_text, re.IGNORECASE)
    if match:
        params['mitral_e'] = float(match.group(1))

    # Lateral e'
    match = re.search(r"lateral\s+e'\s*([\d.]+)\s*cm/s", combined_text, re.IGNORECASE)
    if match:
        params['lateral_e_prime'] = float(match.group(1))

    # LVIDd and LVIDs (support both cm and mm)
    match = re.search(r'LVIDd\s*([\d.]+)\s*(cm|mm)', combined_text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        if match.group(2).lower() == 'mm':
            val = val / 10  # convert to cm
        params['lvidd'] = val
    match = re.search(r'LVIDs\s*([\d.]+)\s*(cm|mm)', combined_text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        if match.group(2).lower() == 'mm':
            val = val / 10  # convert to cm
        params['lvids'] = val

    # EF estimate
    match = re.search(r'L?EF\s*[~]?\s*([\d.]+)\s*[\-–]?\s*([\d.]+)?\s*%', combined_text, re.IGNORECASE)
    if match:
        ef_low = float(match.group(1))
        ef_high = float(match.group(2)) if match.group(2) else ef_low
        params['ef_estimate'] = (ef_low + ef_high) / 2

    # Vegetation size
    match = re.search(r'([\d]+)\s*[×x]\s*([\d]+)\s*mm\s+mobile\s+vegetation', combined_text, re.IGNORECASE)
    if not match:
        match = re.search(r'vegetation[^.]*?([\d]+)\s*[×x]\s*([\d]+)\s*mm', combined_text, re.IGNORECASE)
    if match:
        params['vegetation_size_mm'] = f"{match.group(1)}×{match.group(2)}"

    # Pre-computed EROA from report (e.g., "EROA ~0.50 cm²")
    match = re.search(r'EROA\s*[~]?\s*([\d.]+)\s*cm[²2]', combined_text, re.IGNORECASE)
    if match:
        params['reported_eroa'] = float(match.group(1))

    # Pre-computed regurgitant volume from report (e.g., "regurgitant volume ~60 mL")
    match = re.search(r'regurgitant\s+volume\s*[~]?\s*([\d.]+)\s*mL', combined_text, re.IGNORECASE)
    if match:
        params['reported_rvol'] = float(match.group(1))

    # Aortic regurgitation orifice area if present
    match = re.search(r'aortic[^.]*?(?:regurgitant\s+orifice|EROA)\s*area\s*[~]?\s*([\d.]+)\s*cm[²2]', combined_text, re.IGNORECASE)
    if not match:
        match = re.search(r'(?:AR|aortic)[^.]*?orifice\s*area\s*[~]?\s*([\d.]+)\s*cm[²2]', combined_text, re.IGNORECASE)
    if match:
        params['ar_eroa'] = float(match.group(1))

    return params


def calculate_bsa_du_bois(height_cm: float, weight_kg: float) -> float:
    """Calculate BSA using Du Bois formula."""
    return 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)


def calculate_pisa(pisa_radius: float, aliasing_velocity: float,
                   mr_peak_velocity: float, mr_vti: float) -> dict:
    """Calculate MR severity using PISA method."""
    # Step 1: Instantaneous regurgitant flow rate
    # Q = 2 × π × r² × Va
    flow_rate = 2 * math.pi * (pisa_radius ** 2) * aliasing_velocity  # mL/s

    # Step 2: Effective Regurgitant Orifice Area
    # EROA = Q / Vmax_MR
    eroa = flow_rate / mr_peak_velocity  # cm²

    # Step 3: Regurgitant Volume
    # RVol = EROA × VTI_MR
    regurgitant_volume = eroa * mr_vti  # mL/beat

    return {
        'flow_rate_mL_s': round(flow_rate, 1),
        'eroa_cm2': round(eroa, 3),
        'regurgitant_volume_mL': round(regurgitant_volume, 1)
    }


def calculate_forward_hemodynamics(lvot_diameter: float, lvot_vti: float,
                                    heart_rate: int, height_cm: float,
                                    weight_kg: float) -> dict:
    """Calculate forward stroke volume, cardiac output, and cardiac index."""
    # LVOT Area
    lvot_area = math.pi * (lvot_diameter / 2) ** 2  # cm²

    # Forward Stroke Volume
    forward_sv = lvot_area * lvot_vti  # mL

    # Cardiac Output
    co = (forward_sv * heart_rate) / 1000  # L/min

    # BSA
    bsa = calculate_bsa_du_bois(height_cm, weight_kg)

    # Cardiac Index
    ci = co / bsa

    return {
        'lvot_area_cm2': round(lvot_area, 2),
        'forward_sv_mL': round(forward_sv, 1),
        'cardiac_output_L_min': round(co, 2),
        'bsa_m2': round(bsa, 2),
        'cardiac_index_L_min_m2': round(ci, 2)
    }


def classify_mr_severity(eroa: float, rvol: float, flail: bool = False) -> str:
    """Classify MR severity based on EROA and RVol.
    
    For flail leaflet, lower thresholds apply as even EROA >= 0.20 cm²
    and RVol >= 30 mL/beat indicate severe MR.
    """
    if flail:
        if eroa >= 0.20 or rvol >= 30:
            return 'Severe (flail leaflet — lower thresholds apply)'
    
    if eroa >= 0.40 or rvol >= 60:
        return 'Severe'
    elif eroa >= 0.20 or rvol >= 30:
        return 'Moderate'
    else:
        return 'Mild'


def parse_sql_result(raw_result) -> list:
    """Parse SQL result from MCP manager into a list of row dicts."""
    # Handle string results (need to parse JSON)
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except json.JSONDecodeError:
            print(f"DEBUG: Could not parse as JSON: {raw_result[:200]}")
            return []
    else:
        data = raw_result

    # Navigate common result structures
    # Structure 1: list of dicts with 'result' key
    if isinstance(data, list) and len(data) > 0:
        item = data[0]
        if isinstance(item, dict) and 'result' in item:
            inner = item['result']
            # inner might be a string (JSON) or a list
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    pass
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict):
                return [inner]
            return []
        # Structure 2: list of row dicts directly
        if isinstance(item, dict) and ('exam_findings' in item or 'height' in item or 'heart_rate' in item):
            return data
    # Structure 3: dict with 'result' key
    if isinstance(data, dict):
        if 'result' in data:
            return parse_sql_result(data['result'])

    print(f"DEBUG: Unrecognized result structure: {type(data)}")
    return []


async def main(patient_id: str):
    """Main function to compute MR quantification using PISA method."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Step 1: Query examination_report for echo data
    echo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT report_id, exam_findings, intact_exam_report, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_type ILIKE '%cardiac%' OR exam_item_name ILIKE '%echo%'
                 OR exam_method ILIKE '%TEE%' OR exam_method ILIKE '%TTE%')
            ORDER BY exam_time DESC LIMIT 5"""
        }
    )

    echo_rows = parse_sql_result(echo_result)

    if not echo_rows:
        print(f"ERROR: No echocardiography reports found for patient {patient_id}")
        await manager.cleanup()
        return

    # Get the first (most recent) echo report
    echo_row = echo_rows[0]
    exam_findings = echo_row.get('exam_findings', '') or ''
    intact_report = echo_row.get('intact_exam_report', '') or ''

    # Step 2: Query vital_signs for height, weight, heart rate
    # Try with height/weight first
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT height, weight, heart_rate, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC LIMIT 1"""
        }
    )

    vitals_rows = parse_sql_result(vitals_result)

    height_cm = None
    weight_kg = None
    heart_rate = None

    if vitals_rows:
        vitals_row = vitals_rows[0]
        height_cm = parse_numeric(vitals_row.get('height'))
        weight_kg = parse_numeric(vitals_row.get('weight'))
        heart_rate = int(parse_numeric(vitals_row.get('heart_rate'))) if parse_numeric(vitals_row.get('heart_rate')) else None

    # Fallback: query vital_signs without height/weight filter for heart_rate at least
    if not heart_rate:
        vitals_fallback = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT height, weight, heart_rate, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                ORDER BY measure_time DESC LIMIT 1"""
            }
        )
        fallback_rows = parse_sql_result(vitals_fallback)
        if fallback_rows:
            fb_row = fallback_rows[0]
            heart_rate = int(parse_numeric(fb_row.get('heart_rate'))) if parse_numeric(fb_row.get('heart_rate')) else None
            if not height_cm and fb_row.get('height'):
                height_cm = parse_numeric(fb_row['height'])
            if not weight_kg and fb_row.get('weight'):
                weight_kg = parse_numeric(fb_row['weight'])

    # Step 3: Extract echo parameters from report text
    echo_params = extract_echo_params(exam_findings, intact_report)

    # Step 4: Calculate forward hemodynamics
    lvot_diameter = echo_params.get('lvot_diameter')
    lvot_vti = echo_params.get('lvot_vti')

    if lvot_diameter and lvot_vti and heart_rate and height_cm and weight_kg:
        forward_hemo = calculate_forward_hemodynamics(
            lvot_diameter, lvot_vti, heart_rate, height_cm, weight_kg
        )
    else:
        forward_hemo = {
            'error': 'Missing LVOT diameter, LVOT VTI, or vitals for forward hemodynamics'
        }

    # Step 5: Calculate PISA-based MR quantification
    pisa_radius = echo_params.get('pisa_radius')
    aliasing_velocity = echo_params.get('aliasing_velocity')
    mr_peak_velocity = echo_params.get('mr_peak_velocity')
    mr_vti = echo_params.get('mr_vti')
    flail = echo_params.get('flail_leaflet', False)
    eccentric = echo_params.get('eccentric_mr', False)
    perforation = echo_params.get('perforation', False)

    pisa_results = {}
    severity = 'Cannot determine — missing PISA parameters'

    if pisa_radius and aliasing_velocity and mr_peak_velocity and mr_vti:
        pisa_results = calculate_pisa(pisa_radius, aliasing_velocity, mr_peak_velocity, mr_vti)
        severity = classify_mr_severity(
            pisa_results['eroa_cm2'],
            pisa_results['regurgitant_volume_mL'],
            flail=flail
        )
    else:
        # Check for reported EROA and RVol from echo report text
        reported_eroa = echo_params.get('reported_eroa')
        reported_rvol = echo_params.get('reported_rvol')

        missing_raw = []
        if not pisa_radius:
            missing_raw.append('PISA radius')
        if not aliasing_velocity:
            missing_raw.append('Aliasing velocity')
        if not mr_peak_velocity:
            missing_raw.append('MR peak velocity')
        if not mr_vti:
            missing_raw.append('MR VTI')

        if reported_eroa and reported_rvol:
            # Use reported values from echo analysis
            pisa_results = {
                'eroa_cm2': reported_eroa,
                'regurgitant_volume_mL': reported_rvol,
                'source': 'Reported from echocardiographic flow-convergence analysis (raw PISA inputs not documented)',
                'missing_raw_inputs': missing_raw
            }
            severity = classify_mr_severity(reported_eroa, reported_rvol, flail=flail)
        else:
            pisa_results = {
                'note': f'PISA calculation cannot be performed — missing: {", ".join(missing_raw)}',
                'clinical_context': {
                    'flail_leaflet': flail,
                    'eccentric_mr': eccentric,
                    'perforation': perforation
                }
            }

            # If flail leaflet with severe MR described, provide clinical classification
            if flail and eccentric:
                severity = 'Severe (clinical — flail leaflet with eccentric MR; quantitative PISA data unavailable)'

    # Step 6: Compile additional echo parameters
    additional_params = {}
    if 'tr_vmax' in echo_params:
        additional_params['tr_vmax_m_s'] = echo_params['tr_vmax']
        if 'ra_pressure' in echo_params:
            rvsp = 4 * (echo_params['tr_vmax'] ** 2) + echo_params['ra_pressure']
            additional_params['rvsp_mmhg'] = round(rvsp, 0)
    elif 'rvsp_reported' in echo_params:
        additional_params['rvsp_mmhg'] = echo_params['rvsp_reported']
    if 'mitral_e' in echo_params and 'lateral_e_prime' in echo_params:
        additional_params['e_e_prime_ratio'] = round(
            echo_params['mitral_e'] / echo_params['lateral_e_prime'], 1
        )
    if 'ef_estimate' in echo_params:
        additional_params['ef_estimate_pct'] = echo_params['ef_estimate']
    if 'vegetation_size_mm' in echo_params:
        additional_params['vegetation_size_mm'] = echo_params['vegetation_size_mm']
    if 'lvidd' in echo_params:
        additional_params['lvidd_cm'] = echo_params['lvidd']
    if 'lvids' in echo_params:
        additional_params['lvids_cm'] = echo_params['lvids']
    if 'ar_eroa' in echo_params:
        additional_params['ar_eroa_cm2'] = echo_params['ar_eroa']

    # Step 7: Assemble final output
    output = {
        'patient_id': patient_id,
        'vitals': {
            'height_cm': height_cm,
            'weight_kg': weight_kg,
            'heart_rate_bpm': heart_rate
        },
        'forward_hemodynamics': forward_hemo,
        'pisa_quantification': pisa_results,
        'mr_severity': severity,
        'additional_echo_parameters': additional_params
    }

    # Print formatted output
    print("\n" + "=" * 70)
    print("MR QUANTIFICATION (PISA) — PATIENT {}".format(patient_id))
    print("=" * 70)

    print("\n--- PATIENT VITALS ---")
    print(f"  Height: {height_cm or 'N/A'} cm | Weight: {weight_kg or 'N/A'} kg | HR: {heart_rate or 'N/A'} bpm")

    print("\n--- FORWARD HEMODYNAMICS ---")
    for key, val in forward_hemo.items():
        print(f"  {key}: {val}")

    print("\n--- PISA QUANTIFICATION ---")
    for key, val in pisa_results.items():
        if isinstance(val, dict):
            print(f"  {key}:")
            for k, v in val.items():
                print(f"    {k}: {v}")
        else:
            print(f"  {key}: {val}")

    print(f"\n--- MR SEVERITY ---")
    print(f"  Classification: {severity}")

    print("\n--- ADDITIONAL ECHO PARAMETERS ---")
    for key, val in additional_params.items():
        print(f"  {key}: {val}")

    print("\n" + "=" * 70)

    # Also output JSON for programmatic use
    print("\nJSON_OUTPUT:")
    print(json.dumps(output, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="MR Quantification (PISA) Calculator"
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID for MR PISA quantification'
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
