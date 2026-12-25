#!/usr/bin/env python3
"""
MR Quantification using PISA (Proximal Isovelocity Surface Area) Method

Calculates:
- PISA Area (cm²)
- Regurgitant Flow (mL/s)
- Effective Regurgitant Orifice Area - EROA (cm²)
- Regurgitant Volume (mL/beat)
- MR Severity Classification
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
    """Fetch echo report data from the EHR database for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%echo%' OR exam_item_name ILIKE '%echo%')
    LIMIT 1;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse result - handle various possible formats from MCP manager
    parsed = None
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            print(f"DEBUG: Could not parse result as JSON: {result[:200]}")
            return {}
    elif isinstance(result, dict):
        parsed = result
    elif isinstance(result, list):
        parsed = result
    else:
        print(f"DEBUG: Unexpected result type: {type(result)}")
        return {}

    # Navigate the nested structure: [{"sql_id": 0, "result": [{"col": "val"}]}]
    rows = None
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict):
            # Check if it has a 'result' key (SQL wrapper format)
            if "result" in first:
                rows = first["result"]
            else:
                # Maybe the list itself is the rows
                rows = parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            rows = parsed["result"]
        else:
            rows = [parsed]

    if rows and isinstance(rows, list) and len(rows) > 0:
        row = rows[0]
        if isinstance(row, dict):
            return row

    return {}


def extract_pisa_params(findings: str) -> dict:
    """Extract PISA parameters from echo findings text."""
    params = {}

    # Extract PISA radius
    radius_match = re.search(
        r'(?:proximal flow convergence radius|PISA radius|flow convergence radius)\s*[:\-]?\s*(\d+\.?\d*)\s*cm',
        findings, re.IGNORECASE
    )
    if radius_match:
        params['pisa_radius'] = float(radius_match.group(1))

    # Extract aliasing velocity
    aliasing_match = re.search(
        r'(?:aliasing velocity|Nyquist limit)\s*[:\-]?\s*(\d+\.?\d*)\s*cm/s',
        findings, re.IGNORECASE
    )
    if aliasing_match:
        params['aliasing_velocity'] = float(aliasing_match.group(1))

    # Extract MR peak velocity
    mr_vel_match = re.search(
        r'(?:MR jet peak velocity|MR peak velocity|mitral regurg.*?peak velocity)\s*[:\-]?\s*(\d+\.?\d*)\s*m/s',
        findings, re.IGNORECASE
    )
    if mr_vel_match:
        params['mr_peak_velocity'] = float(mr_vel_match.group(1))

    # Extract MR VTI
    mr_vti_match = re.search(
        r'(?:MR VTI|MR jet.*?VTI|mitral regurg.*?VTI)\s*[:\-]?\s*(\d+\.?\d*)\s*cm',
        findings, re.IGNORECASE
    )
    if mr_vti_match:
        params['mr_vti'] = float(mr_vti_match.group(1))

    return params


def calculate_pisa(pisa_radius: float, aliasing_velocity: float,
                   mr_peak_velocity_ms: float, mr_vti: float) -> dict:
    """
    Calculate MR severity using the PISA method.

    Parameters:
        pisa_radius: Proximal flow convergence radius in cm
        aliasing_velocity: Aliasing velocity in cm/s
        mr_peak_velocity_ms: MR peak velocity in m/s
        mr_vti: MR velocity-time integral in cm

    Returns:
        Dictionary with calculated values and severity classification.
    """
    # Step 1: PISA Area (hemispheric shell)
    pisa_area = 2 * math.pi * pisa_radius ** 2  # cm²

    # Step 2: Instantaneous Regurgitant Flow
    regurgitant_flow = pisa_area * aliasing_velocity  # cm³/s = mL/s

    # Step 3: EROA (Effective Regurgitant Orifice Area)
    mr_peak_velocity_cms = mr_peak_velocity_ms * 100  # convert m/s to cm/s
    eroa = regurgitant_flow / mr_peak_velocity_cms  # cm²

    # Step 4: Regurgitant Volume
    regurgitant_volume = eroa * mr_vti  # mL/beat

    # Step 5: Severity Classification
    # Based on ASE/EACVI guidelines for primary MR
    if eroa >= 0.40 and regurgitant_volume >= 60:
        severity = "Severe"
    elif eroa >= 0.40 or regurgitant_volume >= 60:
        severity = "Severe (by one criterion)"
    elif eroa >= 0.20 and regurgitant_volume >= 30:
        severity = "Moderate"
    elif eroa >= 0.20 or regurgitant_volume >= 30:
        severity = "Mild-to-Moderate"
    else:
        severity = "Mild"

    return {
        "pisa_area_cm2": round(pisa_area, 2),
        "regurgitant_flow_mL_s": round(regurgitant_flow, 2),
        "eroa_cm2": round(eroa, 2),
        "regurgitant_volume_mL": round(regurgitant_volume, 2),
        "mr_severity": severity,
        "inputs": {
            "pisa_radius_cm": pisa_radius,
            "aliasing_velocity_cm_s": aliasing_velocity,
            "mr_peak_velocity_m_s": mr_peak_velocity_ms,
            "mr_vti_cm": mr_vti
        }
    }


async def main_async(patient_id: str):
    """Main async function to run PISA calculation."""
    print(f"=" * 60)
    print(f"MR Quantification (PISA Method) for Patient: {patient_id}")
    print(f"=" * 60)

    # Fetch echo data
    echo_data = await fetch_echo_data(patient_id)

    if not echo_data:
        print("ERROR: No echocardiography data found for this patient.")
        return

    findings = echo_data.get("exam_findings", "")
    if not findings:
        print("ERROR: No exam findings in the echo report.")
        return

    print(f"\nExtracted echo findings (truncated):")
    print(f"{findings[:300]}...\n")

    # Extract PISA parameters
    params = extract_pisa_params(findings)

    if not all(k in params for k in ['pisa_radius', 'aliasing_velocity', 'mr_peak_velocity', 'mr_vti']):
        print("ERROR: Could not extract all required PISA parameters from the echo report.")
        print(f"Found parameters: {params}")
        missing = [k for k in ['pisa_radius', 'aliasing_velocity', 'mr_peak_velocity', 'mr_vti'] if k not in params]
        print(f"Missing: {missing}")
        return

    pisa_radius = params['pisa_radius']
    aliasing_velocity = params['aliasing_velocity']
    mr_peak_velocity = params['mr_peak_velocity']
    mr_vti = params['mr_vti']

    print(f"Extracted PISA Parameters:")
    print(f"  Proximal flow convergence radius: {pisa_radius} cm")
    print(f"  Aliasing velocity:                {aliasing_velocity} cm/s")
    print(f"  MR peak velocity:                 {mr_peak_velocity} m/s")
    print(f"  MR VTI:                           {mr_vti} cm")
    print()

    # Perform calculation
    results = calculate_pisa(pisa_radius, aliasing_velocity, mr_peak_velocity, mr_vti)

    # Display results
    print(f"PISA Method Calculation Results:")
    print(f"-" * 40)
    print(f"  Step 1 - PISA Area:")
    print(f"    PISA = 2 × π × r²")
    print(f"    PISA = 2 × π × {pisa_radius}²")
    print(f"    PISA = {results['pisa_area_cm2']} cm²")
    print()
    print(f"  Step 2 - Regurgitant Flow:")
    print(f"    Q = PISA × Va")
    print(f"    Q = {results['pisa_area_cm2']} × {aliasing_velocity}")
    print(f"    Q = {results['regurgitant_flow_mL_s']} mL/s")
    print()
    print(f"  Step 3 - Effective Regurgitant Orifice Area (EROA):")
    print(f"    EROA = Q / V_MR")
    print(f"    EROA = {results['regurgitant_flow_mL_s']} / {mr_peak_velocity * 100}")
    print(f"    EROA = {results['eroa_cm2']} cm²")
    print()
    print(f"  Step 4 - Regurgitant Volume:")
    print(f"    RV = EROA × VTI_MR")
    print(f"    RV = {results['eroa_cm2']} × {mr_vti}")
    print(f"    RV = {results['regurgitant_volume_mL']} mL/beat")
    print()
    print(f"  Severity Classification: {results['mr_severity']}")
    print(f"-" * 40)
    print()
    print(f"Reference Ranges (Primary MR, ASE/EACVI Guidelines):"  )
    print(f"  Mild:          EROA < 0.20 cm², RV < 30 mL")
    print(f"  Moderate:      EROA 0.20-0.39 cm², RV 30-59 mL")
    print(f"  Severe:        EROA ≥ 0.40 cm², RV ≥ 60 mL")
    print()

    # Output JSON for programmatic use
    print(f"=" * 60)
    print("JSON OUTPUT:")
    print(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="MR Quantification using PISA Method"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
