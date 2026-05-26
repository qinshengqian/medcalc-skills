#!/usr/bin/env python3
"""
Pulmonary Vascular Resistance (PVR) Calculator

Calculates PVR from right heart catheterization data:
  TPG = mPAP - PCWP
  PVR (Wood units) = (mPAP - PCWP) / CO
  PVR (dynes·sec·cm⁻⁵) = PVR_WU × 80

Classifies PH as isolated postcapillary (IpcPH) vs combined postcapillary
and precapillary (CpcPH) per ESC/ERS 2022 guidelines.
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
       OR exam_type ILIKE '%echo%' OR exam_type ILIKE '%cardiac%')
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


def extract_mpap(data: dict) -> float:
    """Extract mean pulmonary artery pressure from report text."""
    exams = data.get('exams', []) or []
    for exam in exams:
        text = " ".join([
            str(exam.get("exam_findings", "") or ""),
            str(exam.get("exam_conclusion", "") or ""),
            str(exam.get("intact_exam_report", "") or ""),
        ])
        patterns = [
            r"mPAP\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"mean\s+(?:pulmonary\s+artery\s+)?pressure\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"mean\s+PAP\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"mPAP\s*[:=]?\s*([0-9]+\.?[0-9]*)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def extract_pcwp(data: dict) -> float:
    """Extract pulmonary capillary wedge pressure from report text."""
    exams = data.get('exams', []) or []
    for exam in exams:
        text = " ".join([
            str(exam.get("exam_findings", "") or ""),
            str(exam.get("exam_conclusion", "") or ""),
            str(exam.get("intact_exam_report", "") or ""),
        ])
        patterns = [
            r"PCWP\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"pulmonary\s+capillary\s+wedge\s+pressure\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"wedge\s+pressure\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*mmHg",
            r"PCWP\s*[:=]?\s*([0-9]+\.?[0-9]*)",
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


def calculate_pvr(mpap: float, pcwp: float, co: float) -> dict:
    """Calculate PVR, TPG, and classify PH subtype."""
    tpg = mpap - pcwp
    pvr_wu = tpg / co
    pvr_dynes = pvr_wu * 80

    # Classify PH subtype per ESC/ERS 2022
    if pcwp > 15:
        if pvr_wu <= 3:
            ph_class = "Isolated Postcapillary PH (IpcPH)"
        else:
            ph_class = "Combined Postcapillary and Precapillary PH (CpcPH)"
    else:
        ph_class = "Precapillary PH (Group 1, 3, 4, or 5)"

    return {
        "mpap_mmHg": mpap,
        "pcwp_mmHg": pcwp,
        "co_L_min": co,
        "tpg_mmHg": round(tpg, 1),
        "pvr_WU": round(pvr_wu, 2),
        "pvr_dynes": round(pvr_dynes, 1),
        "ph_classification": ph_class,
    }


def interpret_pvr(pvr_wu: float, tpg: float) -> str:
    """Provide clinical interpretation of PVR results."""
    if pvr_wu < 3:
        return (
            "Normal or isolated postcapillary PH. "
            "Pulmonary hypertension is likely passive from elevated left-sided filling pressures. "
            "Aggressive decongestion and afterload reduction should improve pulmonary pressures."
        )
    elif pvr_wu <= 5:
        return (
            "Mildly elevated PVR — combined postcapillary and precapillary PH. "
            "Suggests reactive pulmonary vasoconstriction or early vascular remodeling beyond "
            "passive congestion. May partially respond to left-sided unloading; consider "
            "pulmonary vasodilators if persistent after decongestion."
        )
    else:
        return (
            "Significantly elevated PVR — advanced combined PH. "
            "Significant fixed or reactive pulmonary vascular disease. "
            "Less likely to respond to left-sided unloading alone. "
            "Consider pulmonary vasodilators; evaluate for RV failure. "
            "May affect candidacy for LVAD or heart transplant."
        )


async def main(patient_id: str):
    """Main function to compute PVR for a patient."""
    # Query patient data
    data = await query_patient_data(patient_id)

    if not data:
        print(f"No data found for patient_id: {patient_id}")
        return

    # Extract parameters
    mpap = extract_mpap(data)
    pcwp = extract_pcwp(data)
    co = extract_cardiac_output(data)

    missing = []
    if mpap is None:
        missing.append("Mean Pulmonary Artery Pressure (mPAP, mmHg)")
    if pcwp is None:
        missing.append("Pulmonary Capillary Wedge Pressure (PCWP, mmHg)")
    if co is None:
        missing.append("Cardiac Output (CO, L/min)")

    if missing:
        print(f"ERROR: Could not extract required parameters for patient {patient_id}")
        for m in missing:
            print(f"  - Missing: {m}")
        sys.exit(1)

    # Calculate PVR
    result = calculate_pvr(mpap, pcwp, co)
    interpretation = interpret_pvr(result["pvr_WU"], result["tpg_mmHg"])

    # Output
    print("=" * 60)
    print("Pulmonary Vascular Resistance (PVR) Calculation")
    print("=" * 60)
    print(f"Patient ID:                  {patient_id}")
    print(f"Mean PAP (mPAP):             {result['mpap_mmHg']} mmHg")
    print(f"PCWP:                        {result['pcwp_mmHg']} mmHg")
    print(f"Cardiac Output (CO):         {result['co_L_min']} L/min")
    print("-" * 60)
    print(f"Transpulmonary Gradient (TPG) = {result['mpap_mmHg']} - {result['pcwp_mmHg']} = {result['tpg_mmHg']} mmHg")
    print(f"PVR (Wood Units) = ({result['mpap_mmHg']} - {result['pcwp_mmHg']}) / {result['co_L_min']} = {result['pvr_WU']} WU")
    print(f"PVR (dynes·sec·cm⁻⁵) = {result['pvr_WU']} × 80 = {result['pvr_dynes']} dynes·sec·cm⁻⁵")
    print("-" * 60)
    print(f"PVR:                         {result['pvr_WU']} Wood units")
    print(f"PVR:                         {result['pvr_dynes']} dynes·sec·cm⁻⁵")
    print(f"TPG:                         {result['tpg_mmHg']} mmHg")
    print(f"PH Classification:           {result['ph_classification']}")
    print("-" * 60)
    print(f"Interpretation: {interpretation}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pulmonary Vascular Resistance Calculator")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))