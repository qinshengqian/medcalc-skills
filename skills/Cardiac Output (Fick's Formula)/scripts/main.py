#!/usr/bin/env python3
"""
Cardiac Output Calculator using Fick's Formula

Calculates cardiac output and cardiac index from patient data retrieved
from the EHR database, including height, weight, hemoglobin,
arterial oxygen saturation, and mixed venous oxygen saturation.

Fick's Principle: CO = VO2 / (CaO2 - CvO2)
Where:
  CaO2 = Hb × 1.36 × SaO2
  CvO2 = Hb × 1.36 × SvO2
  VO2 = 125 mL/min/m² × BSA (assumed)
  BSA = 0.007184 × height^0.725 × weight^0.425 (Du Bois)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP query result robustly, handling different formats."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # If it's a list with sql_id and result keys
    if isinstance(parsed, list) and len(parsed) > 0:
        item = parsed[0]
        if isinstance(item, dict) and "result" in item:
            return item["result"]
        return parsed

    # If it's a dict with result key
    if isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"]

    return parsed


def safe_get_float(row, key, default=None):
    """Safely extract a float value from a row that may be a dict or string."""
    if isinstance(row, dict):
        val = row.get(key, default)
    elif isinstance(row, str):
        val = row
    else:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def extract_o2_sats_from_text(text):
    """Extract arterial and mixed venous oxygen saturations from catheterization report text."""
    sao2 = None
    svo2 = None

    # Patterns for SaO2
    sao2_patterns = [
        r'[Ss]aO2\s*(?:[:=]?)\s*(\d+(?:\.\d+)?)\s*%?',
        r'[Aa]rterial\s+(?:oxygen\s+)?saturation\s*(?:[:=]?)\s*(\d+(?:\.\d+)?)\s*%?',
        r'[Aa]rterial\s+(?:[:=]?)\s*(\d+(?:\.\d+)?)\s*%',
    ]

    # Patterns for SvO2
    svo2_patterns = [
        r'[Ss]vO2\s*(?:[:=]?)\s*(\d+(?:\.\d+)?)\s*%?',
        r'[Mm]ixed\s+venous\s+(?:oxygen\s+)?saturation\s*(?:[:=]?)\s*(\d+(?:\.\d+)?)\s*%?',
        r'[Mm]ixed\s+venous\s+(?:[:=]?)\s*(\d+(?:\.\d+)?)\s*%',
    ]

    for pattern in sao2_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            sao2 = float(match.group(1))
            break

    for pattern in svo2_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            svo2 = float(match.group(1))
            break

    return sao2, svo2


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # Query height and weight from vital_signs
    vs_query = f"""
    SELECT height, weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    AND height IS NOT NULL AND weight IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )
    vs_rows = parse_mcp_result(result)
    if vs_rows and len(vs_rows) > 0:
        row = vs_rows[0]
        if isinstance(row, dict):
            height_str = str(row.get("height", ""))
            height_match = re.match(r"([\d.]+)", height_str)
            data["height_cm"] = float(height_match.group(1)) if height_match else None

            weight_str = str(row.get("weight", ""))
            weight_match = re.match(r"([\d.]+)", weight_str)
            data["weight_kg"] = float(weight_match.group(1)) if weight_match else None

    # Query hemoglobin from laboratory_result
    hb_query = f"""
    SELECT test_result
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    AND test_item_name ILIKE '%hemoglobin%'
    ORDER BY report_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": hb_query}
    )
    hb_rows = parse_mcp_result(result)
    if hb_rows and len(hb_rows) > 0:
        data["hemoglobin"] = safe_get_float(hb_rows[0], "test_result")

    # Try to get SaO2 and SvO2 from laboratory_result
    for sat_patterns, sat_key in [
        (['%oxyhemoglobin%arterial%', '%arterial oxygen saturation%', '%arterial o2 saturation%', '%saturation%arterial%', '%oxygen saturation%sao2%', '%saturation%sao2%', '%sao2%'], 'sao2'),
        (['%mixed venous o2 saturation%', '%mixed venous oxygen saturation%', '%mixed venous%saturation%', '%saturation%mixed venous%', '%saturation%venous%', '%svo2%'], 'svo2'),
    ]:
        if sat_key in data:
            continue
        for pattern in sat_patterns:
            sat_query = f"""
            SELECT test_result
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND test_item_name ILIKE '{pattern}'
            ORDER BY report_time DESC
            LIMIT 1
            """
            result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={"query": sat_query}
            )
            sat_rows = parse_mcp_result(result)
            if sat_rows and len(sat_rows) > 0:
                val = safe_get_float(sat_rows[0], "test_result")
                if val is not None:
                    data[sat_key] = val
                    break

    # If SaO2 or SvO2 not found in laboratory_result, check examination_report (catheterization)
    if 'sao2' not in data or 'svo2' not in data:
        cath_query = f"""
        SELECT exam_findings, intact_exam_report
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND (exam_type ILIKE '%catheterization%'
             OR exam_item_name ILIKE '%hemodynamic%'
             OR exam_item_name ILIKE '%catheter%')
        ORDER BY report_time DESC
        LIMIT 1
        """
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": cath_query}
        )
        cath_rows = parse_mcp_result(result)
        if cath_rows and len(cath_rows) > 0:
            row = cath_rows[0]
            if isinstance(row, dict):
                text = (row.get("intact_exam_report", "") or "") + " " + (row.get("exam_findings", "") or "")
            else:
                text = str(row)
            extracted_sao2, extracted_svo2 = extract_o2_sats_from_text(text)
            if 'sao2' not in data and extracted_sao2 is not None:
                data["sao2"] = extracted_sao2
            if 'svo2' not in data and extracted_svo2 is not None:
                data["svo2"] = extracted_svo2

    await manager.cleanup()
    return data


def calculate_fick_cardiac_output(height_cm, weight_kg, hemoglobin, sao2_pct, svo2_pct):
    """
    Calculate cardiac output using Fick's formula.

    Parameters:
        height_cm: Height in centimeters
        weight_kg: Weight in kilograms
        hemoglobin: Hemoglobin in g/dL
        sao2_pct: Arterial oxygen saturation in percent (0-100)
        svo2_pct: Mixed venous oxygen saturation in percent (0-100)

    Returns:
        Dictionary with all calculated values
    """
    # Step 1: BSA using Du Bois formula
    bsa = 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)

    # Step 2: Arterial oxygen content (CaO2)
    # Using 1.36 mL O2/g Hb as the O2 binding capacity
    sao2_frac = sao2_pct / 100.0
    cao2 = hemoglobin * 1.36 * sao2_frac

    # Step 3: Venous oxygen content (CvO2)
    svo2_frac = svo2_pct / 100.0
    cvo2 = hemoglobin * 1.36 * svo2_frac

    # Step 4: AV oxygen difference
    av_o2_diff = cao2 - cvo2

    # Step 5: Estimated VO2 (125 mL/min/m² × BSA)
    vo2 = 125.0 * bsa

    # Step 6: Cardiac Output (Fick's formula)
    # CO = VO2 / (C(a-v)O2 × 10) — the ×10 converts mL/dL to mL/L
    cardiac_output = vo2 / (av_o2_diff * 10)

    # Step 7: Cardiac Index
    cardiac_index = cardiac_output / bsa

    return {
        "bsa_m2": round(bsa, 2),
        "cao2_ml_dl": round(cao2, 2),
        "cvo2_ml_dl": round(cvo2, 2),
        "av_o2_difference_ml_dl": round(av_o2_diff, 2),
        "vo2_ml_min": round(vo2, 1),
        "cardiac_output_l_min": round(cardiac_output, 2),
        "cardiac_index_l_min_m2": round(cardiac_index, 2)
    }


async def main_async(patient_id: str):
    """Main async function."""
    data = await get_patient_data(patient_id)

    # Validate required data
    required = ["height_cm", "weight_kg", "hemoglobin", "sao2", "svo2"]
    missing = [k for k in required if k not in data or data[k] is None]
    if missing:
        print(f"ERROR: Missing required data: {', '.join(missing)}")
        return

    results = calculate_fick_cardiac_output(
        height_cm=data["height_cm"],
        weight_kg=data["weight_kg"],
        hemoglobin=data["hemoglobin"],
        sao2_pct=data["sao2"],
        svo2_pct=data["svo2"]
    )

    print("=" * 55)
    print("Cardiac Output (Fick's Formula)")
    print("=" * 55)
    print(f"Patient ID:         {patient_id}")
    print(f"Height:             {data['height_cm']} cm")
    print(f"Weight:             {data['weight_kg']} kg")
    print(f"Hemoglobin:         {data['hemoglobin']} g/dL")
    print(f"SaO2:               {data['sao2']}%")
    print(f"SvO2:               {data['svo2']}%")
    print("-" * 55)
    print(f"BSA (Du Bois):      {results['bsa_m2']} m²")
    print(f"CaO2:               {results['cao2_ml_dl']} mL O2/dL")
    print(f"CvO2:               {results['cvo2_ml_dl']} mL O2/dL")
    print(f"C(a-v)O2:           {results['av_o2_difference_ml_dl']} mL O2/dL")
    print(f"VO2 (assumed):      {results['vo2_ml_min']} mL/min")
    print("-" * 55)
    print(f"Cardiac Output:     {results['cardiac_output_l_min']} L/min")
    print(f"Cardiac Index:      {results['cardiac_index_l_min_m2']} L/min/m²")
    print("=" * 55)

    # Interpretation
    ci = results['cardiac_index_l_min_m2']
    if ci >= 2.5:
        interp = "Normal cardiac index (≥2.5 L/min/m²)"
    elif ci >= 2.2:
        interp = "Borderline low cardiac index (2.2-2.5 L/min/m²)"
    elif ci >= 1.8:
        interp = "Reduced cardiac index (<2.2 L/min/m²) — suggests cardiac impairment"
    else:
        interp = "Severely reduced cardiac index (<1.8 L/min/m²) — severe cardiac impairment"
    print(f"Interpretation:     {interp}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Cardiac Output using Fick's Formula")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))
