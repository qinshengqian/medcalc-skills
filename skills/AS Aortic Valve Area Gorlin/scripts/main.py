#!/usr/bin/env python3
"""
Aortic Valve Area Calculator using the Gorlin Formula.

Calculates AVA from cardiac catheterization hemodynamic data.
AVA = CO (mL/min) / (HR * SEP * 44.3 * sqrt(mean_gradient))

This script:
1. Queries the EHR database for patient data
2. Calculates cardiac output using Fick's method
3. Calculates AVA using the Gorlin formula
4. Reports severity classification
"""

import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse SQL result which may be nested with 'result' key."""
    if isinstance(result, str):
        result = json.loads(result)
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return result
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all necessary patient data from the EHR database."""
    data = {}

    # --- Vital Signs: weight, height, heart_rate ---
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT weight, height, heart_rate
                       FROM vital_signs
                       WHERE patient_id = '{patient_id}'
                         AND weight IS NOT NULL
                       ORDER BY measure_time DESC LIMIT 1"""
        }
    )
    def parse_numeric(val):
        """Extract numeric value from a string that may contain units (e.g., '78.0 kg')."""
        if val is None:
            return 0
        if isinstance(val, (int, float)):
            return float(val)
        m = re.search(r'([\d.]+)', str(val))
        return float(m.group(1)) if m else 0

    vs_rows = parse_sql_result(vs_result)
    if vs_rows and len(vs_rows) > 0:
        row = vs_rows[0]
        if isinstance(row, dict):
            data["weight_kg"] = parse_numeric(row.get("weight"))
            data["height_cm"] = parse_numeric(row.get("height"))
            try:
                data["heart_rate"] = int(parse_numeric(row.get("heart_rate"))) if row.get("heart_rate") else None
            except (ValueError, TypeError):
                data["heart_rate"] = None

    # --- Laboratory Results: Hemoglobin ---
    hb_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result, unit
                       FROM laboratory_result
                       WHERE patient_id = '{patient_id}'
                         AND (test_item_name ILIKE '%hemoglobin%'
                              OR test_item_name ILIKE '%HGB%')
                       ORDER BY report_time DESC LIMIT 1"""
        }
    )
    hb_rows = parse_sql_result(hb_result)
    if hb_rows and len(hb_rows) > 0:
        row = hb_rows[0]
        if isinstance(row, dict):
            try:
                data["hemoglobin"] = float(row.get("test_result", 0))
            except (ValueError, TypeError):
                data["hemoglobin"] = 0
            data["hb_unit"] = row.get("unit", "g/dL")

    # --- Examination Reports: Echo and Catheterization data ---
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
                       FROM examination_report
                       WHERE patient_id = '{patient_id}'
                         AND (exam_type ILIKE '%cardiac%'
                              OR exam_type ILIKE '%ultrasound%'
                              OR exam_type ILIKE '%echo%'
                              OR exam_type ILIKE '%tte%'
                              OR exam_item_name ILIKE '%echo%'
                              OR exam_item_name ILIKE '%cath%'
                              OR exam_item_name ILIKE '%hemodynamic%'
                              OR exam_item_name ILIKE '%tte%')
                       ORDER BY report_time DESC LIMIT 5"""
        }
    )
    exam_rows = parse_sql_result(exam_result)
    data["exams"] = exam_rows if exam_rows else []

    return data


def parse_exam_findings(exams: list) -> dict:
    """Parse relevant values from examination report text."""
    parsed = {}
    all_text = ""
    for exam in exams:
        if isinstance(exam, dict):
            all_text += " " + (exam.get("exam_findings", "") or "")
            all_text += " " + (exam.get("exam_conclusion", "") or "")

    # Extract cardiac output from cath lab
    co_match = re.search(r'[Cc]ardiac\s+output\s+[~≈:]?\s*(\d+(?:\.\d+)?)', all_text)
    if co_match:
        parsed["cath_co"] = float(co_match.group(1))

    # Extract mean gradient
    mg_match = re.search(r'mean\s+(?:transvalvular\s+)?gradient\s+[~≈]?\s*(\d+(?:\.\d+)?)', all_text, re.IGNORECASE)
    if mg_match:
        parsed["mean_gradient"] = float(mg_match.group(1))

    # Extract systolic ejection period
    sep_match = re.search(r'systolic\s+ejection\s+period\s+[~≈]?\s*(\d+(?:\.\d+)?)', all_text, re.IGNORECASE)
    if sep_match:
        parsed["sep"] = float(sep_match.group(1))

    # Extract arterial oxygen saturation (e.g., "Arterial O2 saturation 97%")
    sao2_match = re.search(r'[Aa]rterial\s+(?:O2\s+|oxygen\s+)?saturation[s]?\s*[~≈:]?\s*(\d+(?:\.\d+)?)', all_text)
    if sao2_match:
        parsed["sao2"] = float(sao2_match.group(1))

    # Extract mixed venous saturation (e.g., "mixed venous O2 saturation 64%")
    svo2_match = re.search(r'mixed\s+venous\s+(?:O2\s+|oxygen\s+)?saturation[s]?\s*[~≈:]?\s*(\d+(?:\.\d+)?)', all_text, re.IGNORECASE)
    if svo2_match:
        parsed["svo2"] = float(svo2_match.group(1))

    # Extract echo AVA
    ava_match = re.search(r'aortic\s+valve\s+area\s+[~≈]?\s*(?:approximately\s+)?(\d+(?:\.\d+)?)', all_text, re.IGNORECASE)
    if ava_match:
        parsed["echo_ava"] = float(ava_match.group(1))

    return parsed


def calculate_bsa(weight_kg: float, height_cm: float) -> float:
    """Calculate BSA using Du Bois formula."""
    return 0.007184 * (weight_kg ** 0.425) * (height_cm ** 0.725)


def calculate_fick_co(
    hemoglobin: float,
    sao2: float,
    svo2: float,
    weight_kg: float,
    height_cm: float = 0
) -> tuple:
    """
    Calculate cardiac output using Fick's formula.

    Returns (CO in L/min, VO2 in mL/min, CaO2, CvO2, C(a-v)O2)
    """
    # Assumed VO2: 125 mL/min/m2 * BSA, or 3 mL/min/kg as fallback
    bsa = calculate_bsa(weight_kg, height_cm) if height_cm else None
    if bsa:
        vo2 = 125.0 * bsa
    else:
        vo2 = 3.0 * weight_kg

    # Oxygen capacity: 1.34 mL O2/g Hb * Hb(g/dL) * 10 dL/L
    o2_capacity = 1.34 * hemoglobin * 10  # mL O2/L blood

    # Arterial and venous O2 content
    cao2 = o2_capacity * (sao2 / 100.0)
    cvo2 = o2_capacity * (svo2 / 100.0)
    cav_o2 = cao2 - cvo2

    # Fick CO = VO2 / C(a-v)O2
    if cav_o2 > 0:
        co = (vo2 / cav_o2)  # L/min
    else:
        co = 0

    return co, vo2, cao2, cvo2, cav_o2


def calculate_gorlin_ava(
    co_lmin: float,
    heart_rate: int,
    sep: float,
    mean_gradient: float
) -> dict:
    """
    Calculate aortic valve area using the Gorlin formula.

    AVA = CO (mL/min) / (HR * SEP * 44.3 * sqrt(mean_gradient))
    """
    co_mlmin = co_lmin * 1000  # Convert to mL/min

    gorlin_constant = 44.3  # Empirical constant for aortic valve

    denominator = heart_rate * sep * gorlin_constant * math.sqrt(mean_gradient)

    if denominator > 0:
        ava = co_mlmin / denominator
    else:
        ava = 0

    # Severity classification
    if ava < 0.6:
        severity = "Very Severe / Critical"
    elif ava < 1.0:
        severity = "Severe"
    elif ava < 1.5:
        severity = "Moderate"
    else:
        severity = "Mild"

    return {
        "aortic_valve_area_cm2": round(ava, 3),
        "severity": severity,
        "calculation_details": {
            "co_ml_min": round(co_mlmin, 1),
            "heart_rate_bpm": heart_rate,
            "sep_sec_per_beat": sep,
            "mean_gradient_mmhg": mean_gradient,
            "gorlin_constant": gorlin_constant,
            "denominator": round(denominator, 2),
        }
    }


async def main_async(patient_id: str):
    """Main async function to run the Gorlin AVA calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Retrieve patient data
        data = await get_patient_data(patient_id, manager)

        weight_kg = data.get("weight_kg", 0)
        height_cm = data.get("height_cm", 0)
        heart_rate = data.get("heart_rate")
        hemoglobin = data.get("hemoglobin", 0)

        # Parse exam findings for hemodynamic data
        parsed = parse_exam_findings(data.get("exams", []))
        sao2 = parsed.get("sao2", 95.0)
        svo2 = parsed.get("svo2", 55.0)
        mean_gradient = parsed.get("mean_gradient")
        sep = parsed.get("sep")
        cath_co = parsed.get("cath_co")  # CO from invasive hemodynamic assessment

        # Step 2: Calculate BSA
        bsa = calculate_bsa(weight_kg, height_cm) if weight_kg and height_cm else 0

        # Step 3: Calculate Fick CO as reference
        fick_co, vo2, cao2, cvo2, cav_o2 = calculate_fick_co(
            hemoglobin=hemoglobin,
            sao2=sao2,
            svo2=svo2,
            weight_kg=weight_kg,
            height_cm=height_cm
        )

        # Use cath lab CO if available, otherwise fall back to Fick CO
        co_source = "Catheterization (measured)"
        if cath_co and cath_co > 0:
            co = cath_co
        else:
            co = fick_co
            co_source = "Fick (calculated)"

        # Step 4: Calculate Gorlin AVA
        if co > 0 and heart_rate and sep and mean_gradient:
            result = calculate_gorlin_ava(
                co_lmin=co,
                heart_rate=heart_rate,
                sep=sep,
                mean_gradient=mean_gradient
            )
        else:
            result = {"error": "Insufficient data for Gorlin calculation",
                      "aortic_valve_area_cm2": None,
                      "severity": "N/A"}

        # Calculate additional indices
        ci = co / bsa if bsa > 0 else 0
        sv = (co * 1000) / heart_rate if heart_rate else 0
        svi = sv / bsa if bsa > 0 else 0

        # Print comprehensive results
        print("=" * 60)
        print("AORTIC VALVE AREA - GORLIN FORMULA")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("--- Patient Parameters ---")
        print(f"Weight: {weight_kg} kg")
        print(f"Height: {height_cm} cm")
        print(f"BSA: {bsa:.2f} m²")
        print(f"Heart Rate: {heart_rate} bpm")
        print(f"Hemoglobin: {hemoglobin} g/dL")
        print()
        print("--- Fick Cardiac Output ---")
        print(f"SaO2: {sao2}%")
        print(f"SvO2: {svo2}%")
        print(f"CaO2: {cao2:.1f} mL O2/L")
        print(f"CvO2: {cvo2:.1f} mL O2/L")
        print(f"C(a-v)O2: {cav_o2:.1f} mL O2/L")
        print(f"Assumed VO2: {vo2:.0f} mL/min")
        print(f"Cardiac Output (Fick): {fick_co:.2f} L/min")
        print(f"Cardiac Output (Used): {co:.2f} L/min  [{co_source}]")
        print(f"Cardiac Index: {ci:.2f} L/min/m²")
        print(f"Stroke Volume: {sv:.1f} mL/beat")
        print(f"Stroke Volume Index: {svi:.1f} mL/m²")
        print()
        print("--- Gorlin Formula ---")
        print(f"CO: {co * 1000:.0f} mL/min")
        print(f"HR: {heart_rate} bpm")
        print(f"SEP: {sep} s/beat")
        print(f"Mean Gradient: {mean_gradient} mmHg")
        print(f"Gorlin Constant: 44.3")
        print()
        ava_value = result.get('aortic_valve_area_cm2')
        if ava_value is not None:
            print(f">>> Aortic Valve Area: {ava_value} cm²")
        else:
            print(">>> Aortic Valve Area: N/A")
        print(f">>> AS Severity: {result.get('severity', 'N/A')}")
        print()
        print("--- Clinical Interpretation ---")
        if ava_value is not None and ava_value < 1.0:
            print("AVA < 1.0 cm² confirms SEVERE aortic stenosis.")
        if svi < 35 and svi > 0:
            print(f"SVI = {svi:.1f} mL/m² (< 35 mL/m²) confirms LOW-FLOW physiology.")
        if ci < 2.2 and ci > 0:
            print(f"CI = {ci:.2f} L/min/m² (< 2.2) indicates reduced cardiac output.")
        if mean_gradient is not None and mean_gradient < 40 and ava_value is not None and ava_value < 1.0:
            print("This is a LOW-FLOW, LOW-GRADIENT severe AS pattern.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Aortic Valve Area using Gorlin Formula")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
