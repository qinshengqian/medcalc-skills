#!/usr/bin/env python3
"""
Body Roundness Index (BRI) Calculator

Calculates BRI from height and waist circumference to quantify
visceral adiposity and body roundness for cardiometabolic risk assessment.

Formula: BRI = 364.2 - 365.5 * sqrt(1 - (WC / (pi * H))^2)
where WC = waist circumference (cm), H = height (cm)
"""

import argparse
import math
import os
import json
import re
import asyncio
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP tool result into a list of row dicts."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    if isinstance(parsed, list):
        row = parsed[0]
        if isinstance(row, dict) and "result" in row:
            inner = row["result"]
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            return inner if isinstance(inner, list) else []
        return parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                return json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        return inner if isinstance(inner, list) else []
    return [parsed]


def parse_numeric(value):
    """Extract numeric value from a string that may include units."""
    if value is None:
        return None
    match = re.search(r'[\d.]+', str(value))
    if match:
        return float(match.group())
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve height, weight, and waist circumference from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get height and weight from vital_signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT height, weight, systolic_pressure, diastolic_pressure
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                AND height IS NOT NULL AND weight IS NOT NULL
                ORDER BY measure_time DESC LIMIT 1
            """
        }
    )

    height = None
    weight = None
    systolic = None
    diastolic = None

    vs_rows = parse_mcp_result(vs_result)
    if vs_rows and len(vs_rows) > 0:
        row = vs_rows[0]
        height = parse_numeric(row.get("height"))
        weight = parse_numeric(row.get("weight"))
        systolic = row.get("systolic_pressure")
        diastolic = row.get("diastolic_pressure")

    # Get waist circumference from examination_report
    wc_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND (exam_findings ILIKE '%waist%'
                     OR exam_conclusion ILIKE '%waist%'
                     OR intact_exam_report ILIKE '%waist%')
                ORDER BY report_time DESC LIMIT 1
            """
        }
    )

    waist_circumference = None
    waist_unit = None

    wc_rows = parse_mcp_result(wc_result)
    if wc_rows and len(wc_rows) > 0:
        text = wc_rows[0].get("exam_findings", "") or ""
        if not text:
            text = wc_rows[0].get("exam_conclusion", "") or ""
        # Match patterns like "Waist circumference 110 cm" or "waist 110 cm"
        wc_match = re.search(r'[Ww]aist\s*(?:circumference)?\s*(\d+(?:\.\d+)?)\s*cm', text)
        if wc_match:
            waist_circumference = float(wc_match.group(1))
            waist_unit = 'cm'
        # Match inch patterns like "Waist circumference 44 in"
        if waist_circumference is None:
            wc_match_in = re.search(r'[Ww]aist\s*(?:circumference)?\s*(\d+(?:\.\d+)?)\s*in', text)
            if wc_match_in:
                waist_circumference = float(wc_match_in.group(1))
                waist_unit = 'in'

    # If not found in examination_report, try admission_record
    if waist_circumference is None:
        ar_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT physical_examination, intact_physical_examination
                    FROM admission_record
                    WHERE patient_id = '{patient_id}'
                    AND (physical_examination ILIKE '%waist%'
                         OR intact_physical_examination ILIKE '%waist%')
                    ORDER BY record_time DESC LIMIT 1
                """
            }
        )
        ar_rows = parse_mcp_result(ar_result)
        if ar_rows and len(ar_rows) > 0:
            text = ar_rows[0].get("physical_examination", "") or ""
            if not text:
                text = ar_rows[0].get("intact_physical_examination", "") or ""
            # Match cm patterns
            wc_match = re.search(r'[Ww]aist\s*(?:circumference)?\s*(\d+(?:\.\d+)?)\s*cm', text)
            if wc_match:
                waist_circumference = float(wc_match.group(1))
                waist_unit = 'cm'
            # Match inch patterns
            if waist_circumference is None:
                wc_match_in = re.search(r'[Ww]aist\s*(?:circumference)?\s*(\d+(?:\.\d+)?)\s*in', text)
                if wc_match_in:
                    waist_circumference = float(wc_match_in.group(1))
                    waist_unit = 'in'

    # Convert inches to cm if needed
    waist_circumference_original = waist_circumference
    if waist_circumference is not None and waist_unit == 'in':
        waist_circumference = waist_circumference * 2.54

    # Get gender from patient_information
    gender_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT gender
                FROM patient_information
                WHERE patient_id = '{patient_id}'
                LIMIT 1
            """
        }
    )

    gender = None
    gender_rows = parse_mcp_result(gender_result)
    if gender_rows and len(gender_rows) > 0:
        gender = gender_rows[0].get("gender")

    await manager.cleanup()

    return {
        "height": height,
        "weight": weight,
        "waist_circumference": waist_circumference,
        "waist_circumference_original": waist_circumference_original,
        "waist_unit": waist_unit,
        "systolic_pressure": systolic,
        "diastolic_pressure": diastolic,
        "gender": gender,
    }


def calculate_bri(height_cm: float, waist_circumference_cm: float) -> dict:
    """
    Calculate Body Roundness Index (BRI).

    BRI = 364.2 - 365.5 * sqrt(1 - (WC / (pi * H))^2)

    Parameters:
        height_cm: Height in centimeters
        waist_circumference_cm: Waist circumference in centimeters

    Returns:
        Dictionary with BRI value and risk category
    """
    # Validate inputs
    if height_cm <= 0 or waist_circumference_cm <= 0:
        return {"error": "Height and waist circumference must be positive values."}

    # Calculate the ratio
    ratio = waist_circumference_cm / (math.pi * height_cm)

    # Check if the ratio is valid (must be < 1 for real eccentricity)
    if ratio >= 1:
        return {"error": f"Invalid ratio WC/(pi*H) = {ratio:.4f} >= 1. Check input values."}

    # Calculate eccentricity
    eccentricity = math.sqrt(1 - ratio ** 2)

    # Calculate BRI
    bri = 364.2 - 365.5 * eccentricity

    # Determine risk category
    if bri < 3.0:
        risk_category = "Low"
        interpretation = "Lean body habitus, low visceral adiposity"
    elif bri < 5.0:
        risk_category = "Moderate"
        interpretation = "Average body roundness, moderate visceral adiposity"
    elif bri < 7.0:
        risk_category = "High"
        interpretation = "Increased body roundness, high visceral adiposity"
    else:
        risk_category = "Very High"
        interpretation = "Marked central obesity, very high visceral adiposity"

    return {
        "bri": round(bri, 2),
        "eccentricity": round(eccentricity, 6),
        "ratio_wc_pi_h": round(ratio, 6),
        "risk_category": risk_category,
        "interpretation": interpretation,
    }


async def main(patient_id: str, provided_wc_cm: float = None):
    """Main calculation pipeline."""
    print("=" * 60)
    print("Body Roundness Index (BRI) Calculator")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Retrieve patient data
    data = await get_patient_data(patient_id)

    height = data.get("height")
    weight = data.get("weight")
    waist_circumference = data.get("waist_circumference")
    waist_circumference_original = data.get("waist_circumference_original")
    waist_unit = data.get("waist_unit")
    gender = data.get("gender", "unknown")

    # Use provided waist circumference if database doesn't have it
    if waist_circumference is None and provided_wc_cm is not None:
        waist_circumference = provided_wc_cm
        print(f"Note: Waist circumference from clinical input: {provided_wc_cm:.1f} cm")
        print()

    print("--- Patient Anthropometric Data ---")
    print(f"Height:              {height} cm" if height else "Height:              NOT FOUND")
    print(f"Weight:              {weight} kg" if weight else "Weight:              NOT FOUND")
    if waist_circumference:
        wc_display = f"Waist Circumference: {waist_circumference:.1f} cm"
        if waist_unit == 'in' and waist_circumference_original:
            wc_display += f" ({waist_circumference_original} in)"
        print(wc_display)
    else:
        print("Waist Circumference: NOT FOUND")
    print(f"Gender:              {gender}")
    if data.get("systolic_pressure") and data.get("diastolic_pressure"):
        print(f"Blood Pressure:      {data['systolic_pressure']}/{data['diastolic_pressure']} mmHg")
    print()

    # Validate required inputs
    if height is None:
        print("ERROR: Height not found in patient records.")
        return
    if waist_circumference is None:
        print("ERROR: Waist circumference not found in patient records.")
        return

    # Calculate BRI
    result = calculate_bri(height, waist_circumference)

    if "error" in result:
        print(f"ERROR: {result['error']}")
        return

    print("--- BRI Calculation ---")
    print(f"Ratio WC/(pi*H):     {result['ratio_wc_pi_h']}")
    print(f"Eccentricity:        {result['eccentricity']}")
    print(f"BRI:                 {result['bri']}")
    print()
    print("--- Interpretation ---")
    print(f"Risk Category:       {result['risk_category']}")
    print(f"Interpretation:      {result['interpretation']}")
    print()

    # Additional context
    if weight:
        bmi = weight / (height / 100) ** 2
        print("--- Additional Context ---")
        print(f"BMI:                 {bmi:.1f} kg/m2")
        if bmi >= 30:
            print("  -> Consistent with obesity classification")
        gender_lower = (gender or "").lower()
        if gender_lower == "male" and waist_circumference >= 102:
            print("  -> Waist circumference >= 102 cm (male threshold): high visceral adiposity")
        elif gender_lower == "female" and waist_circumference >= 88:
            print("  -> Waist circumference >= 88 cm (female threshold): high visceral adiposity")
        print()
        print("Note: BRI captures body shape/fat distribution beyond BMI alone.")
        print(f"A BRI of {result['bri']} indicates {result['interpretation'].lower()},")

    print()
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Body Roundness Index (BRI)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--waist_circumference", type=float, required=False, help="Waist circumference value (use --waist_unit to specify unit)")
    parser.add_argument("--waist_unit", type=str, default="cm", choices=["cm", "in", "inches"], help="Unit for waist circumference: cm (default) or in/inches")
    args = parser.parse_args()

    # Convert waist circumference to cm if provided in inches
    wc_cm = None
    if args.waist_circumference is not None:
        if args.waist_unit in ("in", "inches"):
            wc_cm = args.waist_circumference * 2.54
        else:
            wc_cm = args.waist_circumference

    asyncio.run(main(args.patient_id, wc_cm))
