#!/usr/bin/env python3
"""
Systemic Vascular Resistance (SVR) Calculator

Calculates SVR from invasive hemodynamic data:
  Perfusion Gradient = MAP - CVP
  SVR (Wood units) = (MAP - CVP) / CO
  SVR (dynes·sec·cm⁻⁵) = SVR_WU × 80

Classifies SVR as low, normal, or elevated to help differentiate
shock etiology (cardiogenic vs distributive).
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query all required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
SELECT exam_findings, exam_conclusion, intact_exam_report
FROM examination_report
WHERE patient_id = '{patient_id}'
  AND (exam_type ILIKE '%cath%' OR exam_type ILIKE '%swan%'
       OR exam_type ILIKE '%hemodynamic%' OR exam_type ILIKE '%pulmonary%'
       OR exam_type ILIKE '%cardiac%' OR exam_type ILIKE '%monitoring%')
ORDER BY exam_time DESC NULLS LAST
LIMIT 5;
"""
        }
    )

    await manager.cleanup()

    # Parse the result - handle the MCP result format
    data = None
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            print(f"ERROR: Failed to parse result as JSON", file=sys.stderr)
            return None
    elif isinstance(result, (dict, list)):
        data = result
    else:
        print(f"ERROR: Unexpected result type: {type(result)}", file=sys.stderr)
        return None

    # Navigate through the nested structure
    exams = []
    try:
        if isinstance(data, list) and len(data) > 0:
            first_result = data[0]
            if isinstance(first_result, dict) and 'result' in first_result:
                exams = first_result['result']
            else:
                exams = data
    except (KeyError, IndexError) as e:
        print(f"ERROR: Failed to navigate result structure: {e}", file=sys.stderr)

    return {"exams": exams}


def extract_map(data: dict) -> float:
    """Extract mean arterial pressure from report text."""
    exams = data.get('exams', []) or []
    for exam in exams:
        text = " ".join([
            str(exam.get("exam_findings", "") or ""),
            str(exam.get("exam_conclusion", "") or ""),
            str(exam.get("intact_exam_report", "") or ""),
        ])
        patterns = [
            r"MAP\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"mean\s+arterial\s+pressure\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"arterial\s+mean\s+pressure\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"MAP\s*[:=]?\s*([0-9]+\.?[0-9]*)",
            r"\(MAP\s*([0-9]+\.?[0-9]*)\)",
            r"ABP[^)]*\(MAP\s*([0-9]+\.?[0-9]*)\)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def extract_cvp(data: dict) -> float:
    """Extract central venous pressure (right atrial pressure) from report text."""
    exams = data.get('exams', []) or []
    for exam in exams:
        text = " ".join([
            str(exam.get("exam_findings", "") or ""),
            str(exam.get("exam_conclusion", "") or ""),
            str(exam.get("intact_exam_report", "") or ""),
        ])
        patterns = [
            r"(?:RA|CVP|right\s+atrial|central\s+venous)\s*(?:pressure)?\s*(?:/|\\\\)?\s*(?:CVP|RA)?\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"RA/CVP\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"CVP\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"right\s+atrial\s+pressure\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"central\s+venous\s+pressure\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def extract_cardiac_output(data: dict) -> float:
    """Extract cardiac output from report text."""
    exams = data.get('exams', []) or []
    for exam in exams:
        text = " ".join([
            str(exam.get("exam_findings", "") or ""),
            str(exam.get("exam_conclusion", "") or ""),
            str(exam.get("intact_exam_report", "") or ""),
        ])
        patterns = [
            r"CO\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*L/min",
            r"cardiac\s+output\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*L/min",
            r"CO\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*L",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def calculate_svr(map_val: float, cvp: float, co: float) -> dict:
    """Calculate SVR, perfusion gradient, and classify vascular tone."""
    gradient = map_val - cvp
    svr_wu = gradient / co
    svr_dynes = svr_wu * 80

    # Classify SVR
    if svr_dynes < 800:
        svr_class = "Low (vasodilatory/distributive pattern)"
    elif svr_dynes <= 1200:
        svr_class = "Normal"
    elif svr_dynes <= 2000:
        svr_class = "Elevated (compensatory vasoconstriction — cardiogenic pattern)"
    else:
        svr_class = "Markedly elevated (severe compensatory vasoconstriction — high risk of end-organ hypoperfusion)"

    return {
        "map_mmHg": map_val,
        "cvp_mmHg": cvp,
        "co_L_min": co,
        "perfusion_gradient_mmHg": round(gradient, 1),
        "svr_WU": round(svr_wu, 2),
        "svr_dynes": round(svr_dynes, 1),
        "svr_classification": svr_class,
    }


def interpret_svr(svr_dynes: float, gradient: float) -> str:
    """Provide clinical interpretation of SVR results."""
    if svr_dynes < 800:
        interpretation = (
            "Low systemic vascular resistance. "
            "Suggests vasodilatory/distributive shock (septic, anaphylactic, neurogenic). "
            "Primary therapy: vasopressors to restore vascular tone. "
            "Consider additional causes: adrenal insufficiency, liver failure, vasodilator medications."
        )
    elif svr_dynes <= 1200:
        interpretation = (
            "Normal systemic vascular resistance. "
            "Vascular tone is appropriate; hypotension likely from other mechanisms. "
            "Consider hypovolemia or mixed shock states."
        )
    elif svr_dynes <= 2000:
        interpretation = (
            "Elevated systemic vascular resistance. "
            "Indicates compensatory vasoconstriction in response to low cardiac output — "
            "classic cardiogenic shock pattern. "
            "Primary therapy: inotropes and/or mechanical circulatory support. "
            "Avoid excessive vasopressors which may further compromise forward flow and tissue perfusion."
        )
    else:
        interpretation = (
            "Markedly elevated systemic vascular resistance. "
            "Severe compensatory vasoconstriction with high risk of end-organ hypoperfusion. "
            "Classic cardiogenic shock with profound low-output state. "
            "Urgent need for inotropic support and/or mechanical circulatory support. "
            "Vasopressors should be used cautiously and at lowest effective doses. "
            "Consider intra-aortic balloon pump or other MCS if not already in place."
        )

    # Add perfusion gradient interpretation
    if gradient < 60:
        perfusion_note = (
            f"\n\nPerfusion gradient (MAP - CVP = {gradient} mmHg) is below 60 mmHg, "
            "indicating inadequate driving pressure for organ perfusion. "
            "Consider vasopressor support to maintain MAP while addressing the underlying cause."
        )
    elif gradient < 70:
        perfusion_note = (
            f"\n\nPerfusion gradient (MAP - CVP = {gradient} mmHg) is borderline (60-70 mmHg). "
            "Monitor closely for signs of end-organ hypoperfusion."
        )
    else:
        perfusion_note = (
            f"\n\nPerfusion gradient (MAP - CVP = {gradient} mmHg) is adequate (>70 mmHg), "
            "but cardiac output must also be sufficient for tissue oxygen delivery."
        )

    return interpretation + perfusion_note


async def main(patient_id: str):
    """Main function to compute SVR for a patient."""
    # Query patient data
    data = await query_patient_data(patient_id)

    if not data:
        print(f"No data found for patient_id: {patient_id}")
        return

    # Extract parameters
    map_val = extract_map(data)
    cvp = extract_cvp(data)
    co = extract_cardiac_output(data)

    missing = []
    if map_val is None:
        missing.append("Mean Arterial Pressure (MAP, mmHg)")
    if cvp is None:
        missing.append("Central Venous Pressure (CVP, mmHg)")
    if co is None:
        missing.append("Cardiac Output (CO, L/min)")

    if missing:
        print(f"ERROR: Could not extract required parameters for patient {patient_id}")
        for m in missing:
            print(f"  - Missing: {m}")
        sys.exit(1)

    # Calculate SVR
    result = calculate_svr(map_val, cvp, co)
    interpretation = interpret_svr(result["svr_dynes"], result["perfusion_gradient_mmHg"])

    # Output
    print("=" * 60)
    print("Systemic Vascular Resistance (SVR) Calculation")
    print("=" * 60)
    print(f"Patient ID:                    {patient_id}")
    print(f"Mean Arterial Pressure (MAP):  {result['map_mmHg']} mmHg")
    print(f"Central Venous Pressure (CVP):  {result['cvp_mmHg']} mmHg")
    print(f"Cardiac Output (CO):           {result['co_L_min']} L/min")
    print("-" * 60)
    print(f"Perfusion Gradient = MAP - CVP = {result['map_mmHg']} - {result['cvp_mmHg']} = {result['perfusion_gradient_mmHg']} mmHg")
    print(f"SVR (Wood Units) = ({result['map_mmHg']} - {result['cvp_mmHg']}) / {result['co_L_min']} = {result['svr_WU']} WU")
    print(f"SVR (dynes·sec·cm⁻⁵) = {result['svr_WU']} × 80 = {result['svr_dynes']} dynes·sec·cm⁻⁵")
    print("-" * 60)
    print(f"SVR:                           {result['svr_dynes']} dynes·sec·cm⁻⁵")
    print(f"SVR:                           {result['svr_WU']} Wood units")
    print(f"Perfusion Gradient:            {result['perfusion_gradient_mmHg']} mmHg")
    print(f"SVR Classification:            {result['svr_classification']}")
    print("-" * 60)
    print(f"Interpretation: {interpretation}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Systemic Vascular Resistance Calculator")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))