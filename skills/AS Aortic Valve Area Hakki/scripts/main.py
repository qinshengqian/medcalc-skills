#!/usr/bin/env python3
"""
AS: Aortic Valve Area (Hakki) Calculator

Calculates aortic valve area using the Hakki simplified equation:
    AVA = CO / sqrt(gradient)

The original Hakki equation uses peak-to-peak gradient from catheterization.
If only mean gradient is available, that can be used as a substitute.
"""

import argparse
import math
import os
import json
import re
import asyncio
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve cardiac output and gradient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for echo and hemodynamic data
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    data = {
        "cardiac_output": None,
        "mean_gradient": None,
        "peak_gradient": None,
        "peak_velocity": None,
        "peak_to_peak_gradient": None,
        "echo_findings": None,
        "cath_findings": None,
        "mean_gradient_source": None,
        "cardiac_output_source": "reported",
    }

    # Parse results
    rows = []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                inner = parsed[0]
                if isinstance(inner, dict) and "result" in inner:
                    rows = inner["result"]
            elif isinstance(parsed, dict) and "result" in parsed:
                rows = parsed["result"]
        except (json.JSONDecodeError, TypeError) as e:
            print(f"Warning: Could not parse result: {e}")
    elif isinstance(result, list):
        for item in result:
            if isinstance(item, dict) and "result" in item:
                rows.extend(item["result"])
    elif isinstance(result, dict) and "result" in result:
        inner = result["result"]
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
                if isinstance(parsed, list):
                    rows = parsed
            except (json.JSONDecodeError, TypeError):
                pass
        elif isinstance(inner, list):
            rows = inner

    # Also query laboratory results for Fick calculation inputs
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT lab_item_name, lab_value, lab_unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    lab_rows = []
    if isinstance(lab_result, str):
        try:
            parsed = json.loads(lab_result)
            if isinstance(parsed, list) and len(parsed) > 0:
                inner = parsed[0]
                if isinstance(inner, dict) and "result" in inner:
                    lab_rows = inner["result"]
            elif isinstance(parsed, dict) and "result" in parsed:
                lab_rows = parsed["result"]
        except (json.JSONDecodeError, TypeError):
            pass
    elif isinstance(lab_result, list):
        for item in lab_result:
            if isinstance(item, dict) and "result" in item:
                lab_rows.extend(item["result"])
    elif isinstance(lab_result, dict) and "result" in lab_result:
        inner = lab_result["result"]
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
                if isinstance(parsed, list):
                    lab_rows = parsed
            except (json.JSONDecodeError, TypeError):
                pass
        elif isinstance(inner, list):
            lab_rows = inner

    data["hemoglobin"] = None
    data["arterial_saturation"] = None
    data["venous_saturation"] = None
    data["height_cm"] = None
    data["weight_kg"] = None

    for row in lab_rows:
        if isinstance(row, dict):
            item_name = (row.get("lab_item_name", "") or "").lower()
            lab_value = row.get("lab_value", None)
            if lab_value is not None:
                try:
                    val = float(lab_value)
                except (ValueError, TypeError):
                    continue
                if "hemoglobin" in item_name or "hb" in item_name:
                    data["hemoglobin"] = val
                elif "sao2" in item_name or "arterial" in item_name:
                    data["arterial_saturation"] = val / 100.0 if val > 1 else val
                elif "svo2" in item_name or "venous" in item_name:
                    data["venous_saturation"] = val / 100.0 if val > 1 else val

    # Query patient info for BSA
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    patient_rows = []
    if isinstance(patient_result, str):
        try:
            parsed = json.loads(patient_result)
            if isinstance(parsed, list) and len(parsed) > 0:
                inner = parsed[0]
                if isinstance(inner, dict) and "result" in inner:
                    patient_rows = inner["result"]
            elif isinstance(parsed, dict) and "result" in parsed:
                patient_rows = parsed["result"]
        except (json.JSONDecodeError, TypeError):
            pass
    elif isinstance(patient_result, list):
        for item in patient_result:
            if isinstance(item, dict) and "result" in item:
                patient_rows.extend(item["result"])
    elif isinstance(patient_result, dict) and "result" in patient_result:
        inner = patient_result["result"]
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
                if isinstance(parsed, list):
                    patient_rows = parsed
            except (json.JSONDecodeError, TypeError):
                pass
        elif isinstance(inner, list):
            patient_rows = inner

    for row in patient_rows:
        if isinstance(row, dict):
            h = row.get("height", None)
            w = row.get("weight", None)
            if h is not None:
                try:
                    data["height_cm"] = float(h)
                except (ValueError, TypeError):
                    pass
            if w is not None:
                try:
                    data["weight_kg"] = float(w)
                except (ValueError, TypeError):
                    pass

    # If height/weight not in patient_information, check vital_signs
    if data["height_cm"] is None or data["weight_kg"] is None:
        vital_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT height, weight
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                AND height IS NOT NULL AND weight IS NOT NULL
                LIMIT 1
                """
            }
        )

        vital_rows = []
        if isinstance(vital_result, str):
            try:
                parsed = json.loads(vital_result)
                if isinstance(parsed, list) and len(parsed) > 0:
                    inner = parsed[0]
                    if isinstance(inner, dict) and "result" in inner:
                        vital_rows = inner["result"]
                elif isinstance(parsed, dict) and "result" in parsed:
                    vital_rows = parsed["result"]
            except (json.JSONDecodeError, TypeError):
                pass
        elif isinstance(vital_result, list):
            for item in vital_result:
                if isinstance(item, dict) and "result" in item:
                    vital_rows.extend(item["result"])
        elif isinstance(vital_result, dict) and "result" in vital_result:
            inner = vital_result["result"]
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        vital_rows = parsed
                except (json.JSONDecodeError, TypeError):
                    pass
            elif isinstance(inner, list):
                vital_rows = inner

        for row in vital_rows:
            if isinstance(row, dict):
                h = row.get("height", None)
                w = row.get("weight", None)
                if h is not None and data["height_cm"] is None:
                    try:
                        data["height_cm"] = float(h)
                    except (ValueError, TypeError):
                        pass
                if w is not None and data["weight_kg"] is None:
                    try:
                        data["weight_kg"] = float(w)
                    except (ValueError, TypeError):
                        pass

    # Parse echo and cath data
    for row in rows:
        if isinstance(row, dict):
            exam_type = row.get("exam_type", "")
            findings = row.get("exam_findings", "") or ""

            if "Echocardiography" in exam_type or "echo" in exam_type.lower() or "Ultrasound" in exam_type or "ultrasound" in exam_type.lower():
                data["echo_findings"] = findings
                # Extract mean gradient from echo findings
                mg_match = re.search(r'mean gradient\s*[:~]?\s*(\d+(?:\.\d+)?)\s*mmHg', findings, re.IGNORECASE)
                if mg_match:
                    data["mean_gradient"] = float(mg_match.group(1))
                # Extract peak gradient from echo
                pg_match = re.search(r'peak gradient\s*[:~]?\s*(\d+(?:\.\d+)?)\s*mmHg', findings, re.IGNORECASE)
                if pg_match:
                    data["peak_gradient"] = float(pg_match.group(1))
                # Extract peak velocity
                pv_match = re.search(r'peak jet velocity\s*(\d+(?:\.\d+)?)\s*m/s', findings, re.IGNORECASE)
                if pv_match:
                    data["peak_velocity"] = float(pv_match.group(1))
                # Extract LVOT diameter and VTIs
                lvot_d_match = re.search(r'LVOT diameter\s*(\d+(?:\.\d+)?)\s*cm', findings, re.IGNORECASE)
                if lvot_d_match:
                    data["lvot_diameter"] = float(lvot_d_match.group(1))
                lvot_vti_match = re.search(r'LVOT VTI\s*(\d+(?:\.\d+)?)\s*cm', findings, re.IGNORECASE)
                if lvot_vti_match:
                    data["lvot_vti"] = float(lvot_vti_match.group(1))
                av_vti_match = re.search(r'aortic valve VTI\s*(\d+(?:\.\d+)?)\s*cm', findings, re.IGNORECASE)
                if av_vti_match:
                    data["aortic_vti"] = float(av_vti_match.group(1))

            if "cath" in exam_type.lower() or "Hemodynamics" in exam_type or "hemodynamic" in exam_type.lower() or "Cardiology" in exam_type:
                data["cath_findings"] = findings
                # Extract cardiac output from cath findings
                co_match = re.search(r'[Cc]ardiac output\s*[:~]?\s*(\d+(?:\.\d+)?)\s*L/min', findings)
                if co_match:
                    data["cardiac_output"] = float(co_match.group(1))
                # Extract peak-to-peak gradient - multiple patterns
                ptp_match = re.search(r'peak-to-peak gradient\s*[:~]?\s*(\d+(?:\.\d+)?)\s*mmHg', findings, re.IGNORECASE)
                if ptp_match:
                    data["peak_to_peak_gradient"] = float(ptp_match.group(1))
                else:
                    # Try alternative pattern: "peak LV–aortic gradient ~70 mmHg"
                    ptp_match2 = re.search(r'peak LV.s?aortic gradient\s*[:~]?\s*(\d+(?:\.\d+)?)\s*mmHg', findings, re.IGNORECASE)
                    if ptp_match2:
                        data["peak_to_peak_gradient"] = float(ptp_match2.group(1))
                # Extract mixed venous sat from cath
                svo2_match = re.search(r'[Mm]ixed venous.*?(\d+(?:\.\d+)?)\s*%', findings)
                if svo2_match:
                    data["venous_saturation"] = float(svo2_match.group(1)) / 100.0
                # Extract arterial sat from cath
                sao2_match = re.search(r'[Aa]rterial.*?(\d+(?:\.\d+)?)\s*%', findings)
                if sao2_match:
                    data["arterial_saturation"] = float(sao2_match.group(1)) / 100.0

    # Also search for CO in echo findings if not found in hemodynamics
    if data["cardiac_output"] is None and data["echo_findings"]:
        co_match = re.search(r'[Cc]ardiac output\s*[:~]?\s*(\d+(?:\.\d+)?)\s*L/min', data["echo_findings"])
        if co_match:
            data["cardiac_output"] = float(co_match.group(1))

    # Also search for mean gradient in cath findings if not found in echo
    if data.get("mean_gradient") is None and data["cath_findings"]:
        mg_match = re.search(r'mean gradient\s*[:~]?\s*(\d+(?:\.\d+)?)\s*mmHg', data["cath_findings"], re.IGNORECASE)
        if mg_match:
            data["mean_gradient"] = float(mg_match.group(1))

    # Also search for peak-to-peak gradient in echo findings if not already found
    if data["peak_to_peak_gradient"] is None and data["echo_findings"]:
        ptp_match = re.search(r'peak-to-peak gradient\s*[:~]?\s*(\d+(?:\.\d+)?)\s*mmHg', data["echo_findings"], re.IGNORECASE)
        if ptp_match:
            data["peak_to_peak_gradient"] = float(ptp_match.group(1))

    # Estimate mean gradient if not explicitly found
    # Mean gradient ≈ 2/3 of peak instantaneous gradient (standard approximation for AS)
    if data.get("mean_gradient") is None:
        if data.get("peak_gradient") is not None:
            data["mean_gradient"] = round(data["peak_gradient"] * 2.0 / 3.0, 1)
            data["mean_gradient_source"] = "estimated from peak gradient (×2/3)"
        elif data.get("peak_velocity") is not None:
            peak_grad = 4 * data["peak_velocity"] ** 2
            data["mean_gradient"] = round(peak_grad * 2.0 / 3.0, 1)
            data["mean_gradient_source"] = f"estimated from peak velocity {data['peak_velocity']} m/s (Bernoulli peak ×2/3)"
    else:
        data["mean_gradient_source"] = "reported"

    # Calculate Fick CO if we have the inputs but no CO
    if data["cardiac_output"] is None and data["hemoglobin"] is not None and data["arterial_saturation"] is not None and data["venous_saturation"] is not None:
        # Calculate BSA
        if data["height_cm"] is not None and data["weight_kg"] is not None:
            bsa = 0.007184 * (data["height_cm"] ** 0.725) * (data["weight_kg"] ** 0.425)
        else:
            bsa = 1.86  # default
        vo2 = 125 * bsa  # mL/min
        ca_cv = 1.34 * data["hemoglobin"] * (data["arterial_saturation"] - data["venous_saturation"])  # mL/dL
        if ca_cv > 0:
            data["cardiac_output"] = round(vo2 / (ca_cv * 10), 2)
            data["cardiac_output_source"] = "Fick calculation"

    await manager.cleanup()
    return data


def calculate_hakki_ava(cardiac_output: float, gradient: float, gradient_type: str = "peak-to-peak") -> dict:
    """
    Calculate aortic valve area using the Hakki equation.

    AVA = CO / sqrt(gradient)

    The original Hakki equation uses peak-to-peak gradient from catheterization.
    If only mean gradient is available, that can be used as a substitute.

    Args:
        cardiac_output: Cardiac output in L/min
        gradient: Transvalvular gradient in mmHg (peak-to-peak or mean)
        gradient_type: "peak-to-peak" or "mean" to label the gradient correctly

    Returns:
        Dictionary with AVA and severity classification
    """
    ava = cardiac_output / math.sqrt(gradient)

    if ava < 0.7:
        severity = "Very severe"
        severity_detail = "AVA < 0.7 cm² (very severe AS)"
    elif ava < 1.0:
        severity = "Severe"
        severity_detail = "AVA < 1.0 cm² (severe AS)"
    elif ava <= 1.5:
        severity = "Moderate"
        severity_detail = "AVA 1.0–1.5 cm² (moderate AS)"
    else:
        severity = "Mild"
        severity_detail = "AVA > 1.5 cm² (mild AS)"

    return {
        "aortic_valve_area_cm2": round(ava, 2),
        "cardiac_output_L_min": cardiac_output,
        "gradient_mmHg": gradient,
        "gradient_type": gradient_type,
        "sqrt_gradient": round(math.sqrt(gradient), 4),
        "severity": severity,
        "severity_detail": severity_detail,
    }


async def main_async(patient_id: str):
    """Main async entry point."""
    data = await get_patient_data(patient_id)

    co = data["cardiac_output"]
    ptp_gradient = data.get("peak_to_peak_gradient")
    mean_gradient = data.get("mean_gradient")
    mean_gradient_source = data.get("mean_gradient_source", "unknown")
    co_source = data.get("cardiac_output_source", "reported")

    if co is None:
        print("ERROR: Cardiac output not found in patient records.")
        return

    # Prefer peak-to-peak gradient (original Hakki equation uses P-P gradient)
    gradient = None
    gradient_type = None
    gradient_source = None
    if ptp_gradient is not None:
        gradient = ptp_gradient
        gradient_type = "peak-to-peak"
        gradient_source = "catheterization (reported)"
    elif mean_gradient is not None:
        gradient = mean_gradient
        gradient_type = "mean"
        gradient_source = mean_gradient_source
    else:
        print("ERROR: No transvalvular gradient (peak-to-peak or mean) found in patient records.")
        return

    result = calculate_hakki_ava(co, gradient, gradient_type)

    print("=" * 60)
    print("AS: Aortic Valve Area (Hakki Equation)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Cardiac Output (CO): {result['cardiac_output_L_min']} L/min [{co_source}]")
    print(f"Gradient ({gradient_type}): {result['gradient_mmHg']} mmHg [{gradient_source}]")
    print(f"√(Gradient): {result['sqrt_gradient']}")
    print("-" * 60)
    print(f"AVA = CO / √(Gradient)")
    print(f"AVA = {result['cardiac_output_L_min']} / {result['sqrt_gradient']}")
    print(f"AVA = {result['aortic_valve_area_cm2']} cm²")
    print("-" * 60)
    print(f"Severity: {result['severity_detail']}")

    # Print comparison context if both gradients available
    if ptp_gradient is not None and mean_gradient is not None:
        result_pp = calculate_hakki_ava(co, ptp_gradient, "peak-to-peak")
        result_mg = calculate_hakki_ava(co, mean_gradient, "mean")
        print("\n--- Cross-check with alternative gradient ---")
        print(f"Using peak-to-peak gradient ({ptp_gradient} mmHg): AVA = {result_pp['aortic_valve_area_cm2']} cm² ({result_pp['severity']})")
        print(f"Using mean gradient ({mean_gradient} mmHg): AVA = {result_mg['aortic_valve_area_cm2']} cm² ({result_mg['severity']})")

    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Aortic Valve Area using the Hakki equation"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval",
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
