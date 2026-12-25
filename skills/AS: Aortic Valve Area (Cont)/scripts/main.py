#!/usr/bin/env python3
"""
Aortic Valve Area Calculator using the Continuity Equation.

AVA = (π × (LVOT_d/2)² × LVOT_VTI) / AV_VTI

Where:
- LVOT_d: LVOT diameter (cm)
- LVOT_VTI: LVOT velocity-time integral (cm)
- AV_VTI: Aortic valve velocity-time integral (cm)

Usage:
    python "AS: Aortic Valve Area (Cont)/scripts/main.py" --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result, all_rows=False):
    """Parse the MCP result format: [{"sql_id": 0, "result": [{...}]}]"""
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        parsed = raw_result

    # Extract the rows from the result structure
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            rows = inner["result"]
            if isinstance(rows, list) and len(rows) > 0:
                if all_rows:
                    return rows
                else:
                    return rows[0]
    return [] if all_rows else {}


def extract_value(text: str, patterns: list) -> float:
    """Extract a numeric value using a list of regex patterns."""
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def extract_value_with_unit(text: str, patterns: list, target_unit: str = 'cm') -> float:
    """Extract a numeric value with unit conversion.
    
    Patterns should have two capture groups: (value)(unit).
    Converts mm to cm if target_unit is 'cm'.
    """
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = float(match.group(1))
            unit = match.group(2).strip().lower() if match.lastindex >= 2 else ''
            if target_unit == 'cm' and unit == 'mm':
                value = value / 10.0
            elif target_unit == 'mm' and unit == 'cm':
                value = value * 10.0
            return value
    return None


async def fetch_echo_data(manager: MCPManager, patient_id: str) -> list:
    """Query the database for echocardiogram data for the given patient."""
    query = f"""
    SELECT exam_findings, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%echo%' OR exam_item_name ILIKE '%echo%' OR exam_item_name ILIKE '%heart%')
    ORDER BY exam_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    return parse_mcp_result(result, all_rows=True)


def parse_echo_parameters(rows: list) -> dict:
    """Parse echo report rows to extract LVOT diameter, LVOT VTI, and AV VTI."""
    if not rows:
        return None

    # Combine all text fields for searching
    combined_text = ""
    for row in rows:
        if isinstance(row, dict):
            combined_text += " " + (row.get("exam_findings") or "")
            combined_text += " " + (row.get("intact_exam_report") or "")

    if not combined_text.strip():
        return None

    # Extract LVOT diameter (handle both mm and cm units)
    lvot_d = None
    # First try to find with cm unit
    lvot_d_cm_match = re.search(r"LVOT diameter\s+(\d+\.?\d*)\s*cm", combined_text, re.IGNORECASE)
    if lvot_d_cm_match:
        lvot_d = float(lvot_d_cm_match.group(1))
    else:
        # Try mm unit and convert
        lvot_d_mm_match = re.search(r"LVOT diameter\s+(\d+\.?\d*)\s*mm", combined_text, re.IGNORECASE)
        if lvot_d_mm_match:
            lvot_d = float(lvot_d_mm_match.group(1)) / 10.0  # Convert mm to cm
        else:
            # Fallback: extract number, assume mm if >= 10 (unrealistic for cm)
            lvot_d = extract_value(combined_text, [
                r"LVOT\s+diameter[^\d]*(\d+\.?\d*)",
            ])
            if lvot_d is not None and lvot_d >= 10:
                lvot_d = lvot_d / 10.0  # Convert mm to cm

    # Extract LVOT VTI
    lvot_vti = extract_value(combined_text, [
        r"LVOT VTI\s+(\d+\.?\d*)\s*cm",
        r"LVOT\s+VTI[^\d]*(\d+\.?\d*)",
    ])

    # Extract Aortic Valve VTI
    av_vti = extract_value(combined_text, [
        r"[Aa]ortic valve VTI\s+(\d+\.?\d*)\s*cm",
        r"[Aa]ortic\s+valve\s+VTI[^\d]*(\d+\.?\d*)",
        r"AV VTI[^\d]*(\d+\.?\d*)",
    ])

    return {
        "lvot_diameter": lvot_d,
        "lvot_vti": lvot_vti,
        "av_vti": av_vti,
    }


def calculate_ava(lvot_diameter: float, lvot_vti: float, av_vti: float) -> dict:
    """
    Calculate aortic valve area using the continuity equation.

    AVA = (π × (LVOT_d/2)² × LVOT_VTI) / AV_VTI
    """
    # Step 1: Calculate LVOT cross-sectional area
    lvot_radius = lvot_diameter / 2
    lvot_area = math.pi * (lvot_radius ** 2)

    # Step 2: Calculate LVOT stroke volume
    lvot_stroke_volume = lvot_area * lvot_vti

    # Step 3: Calculate aortic valve area
    ava = lvot_stroke_volume / av_vti

    # Determine severity
    if ava > 1.5:
        severity = "Mild aortic stenosis"
    elif ava >= 1.0:
        severity = "Moderate aortic stenosis"
    elif ava >= 0.7:
        severity = "Severe aortic stenosis"
    else:
        severity = "Very severe / critical aortic stenosis"

    return {
        "lvot_diameter_cm": lvot_diameter,
        "lvot_radius_cm": round(lvot_radius, 4),
        "lvot_area_cm2": round(lvot_area, 4),
        "lvot_vti_cm": lvot_vti,
        "av_vti_cm": av_vti,
        "lvot_stroke_volume_cm3": round(lvot_stroke_volume, 4),
        "aortic_valve_area_cm2": round(ava, 2),
        "severity": severity,
    }


async def calculate_aortic_valve_area(patient_id: str) -> dict:
    """Main calculation function for Aortic Valve Area."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Fetch echo data from database
        rows = await fetch_echo_data(manager, patient_id)

        # Step 2: Parse echo parameters
        echo_data = parse_echo_parameters(rows)

        if not echo_data or echo_data["lvot_diameter"] is None or echo_data["lvot_vti"] is None or echo_data["av_vti"] is None:
            return {"error": "Could not extract required echo parameters (LVOT diameter, LVOT VTI, AV VTI) from examination reports."}

        # Step 3: Calculate AVA
        result = calculate_ava(
            lvot_diameter=echo_data["lvot_diameter"],
            lvot_vti=echo_data["lvot_vti"],
            av_vti=echo_data["av_vti"]
        )

        result["patient_id"] = patient_id
        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate Aortic Valve Area using Continuity Equation")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(calculate_aortic_valve_area(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
