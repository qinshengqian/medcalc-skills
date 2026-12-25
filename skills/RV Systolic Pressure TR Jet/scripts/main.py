#!/usr/bin/env python3
"""
RV Systolic Pressure (TR Jet) Calculator

Calculates right ventricular systolic pressure (RVSP) using:
  RVSP = 4 × (V_TR)² + RAP

where V_TR = peak tricuspid regurgitation velocity (m/s)
      RAP  = estimated right atrial pressure (mmHg)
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
  AND (exam_type ILIKE '%echo%' OR exam_type ILIKE '%cardiac%' OR exam_type ILIKE '%ultrasound%')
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
    # Expected format: [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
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


def extract_tr_velocity(data: dict) -> float:
    """Extract tricuspid regurgitation velocity from echo report text."""
    exams = data.get('exams', []) or []
    for exam in exams:
        text = " ".join([
            str(exam.get("exam_findings", "") or ""),
            str(exam.get("exam_conclusion", "") or ""),
            str(exam.get("intact_exam_report", "") or ""),
        ])
        patterns = [
            r"TR\s+(?:max\s+)?(?:jet\s+)?(?:velocity|Vmax|vel)\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*m/s",
            r"TR\s+(?:jet\s+)?Vmax\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*m/s",
            r"tricuspid\s+regurgit\w+[\s:]+(?:peak\s+)?(?:max\s+)?(?:jet\s+)?(?:velocity|Vmax)\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*m/s",
            r"tricuspid\s+regurgit\w+\s+(?:max\s+)?(?:jet\s+)?(?:velocity|Vmax)\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*m/s",
            r"tricuspid\s+regurgit\w+.*?(?:max\s+)?(?:jet\s+)?(?:velocity|Vmax)\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*m/s",
            r"tricuspid\s+regurgit\w+\s+jet\s+Vmax\s*[:=]?\s*([0-9]+\.?[0-9]*)\s*m/s",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def extract_rap(data: dict) -> int:
    """Extract right atrial pressure from echo report text."""
    exams = data.get('exams', []) or []
    for exam in exams:
        text = " ".join([
            str(exam.get("exam_findings", "") or ""),
            str(exam.get("exam_conclusion", "") or ""),
            str(exam.get("intact_exam_report", "") or ""),
        ])
        patterns = [
            r"R(?:A|ight\s+atrial)\s+pressure\s*[:=]?\s*([0-9]+)\s*mmHg",
            r"R(?:A|ight\s+atrial)\s+pressure\s*[:=]?\s*([0-9]+)",
            r"RAP\s*[:=]?\s*([0-9]+)\s*mmHg",
            r"RAP\s*[:=]?\s*([0-9]+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return int(match.group(1))
    return None


def calculate_rvsp(tr_velocity: float, rap: int) -> dict:
    """Calculate RVSP using the modified Bernoulli equation plus RAP."""
    tr_gradient = 4 * (tr_velocity ** 2)
    rvsp = tr_gradient + rap
    return {
        "tr_velocity_m_s": tr_velocity,
        "rap_mmHg": rap,
        "tr_gradient_mmHg": round(tr_gradient, 1),
        "rvsp_mmHg": round(rvsp, 1),
    }


def classify_rvsp(rvsp: float) -> str:
    """Classify pulmonary hypertension severity based on RVSP."""
    if rvsp <= 35:
        return "Normal"
    elif rvsp <= 50:
        return "Mild pulmonary hypertension"
    elif rvsp <= 65:
        return "Moderate pulmonary hypertension"
    else:
        return "Severe pulmonary hypertension"


async def main(patient_id: str):
    """Main function to compute RVSP for a patient."""
    # Query patient data
    data = await query_patient_data(patient_id)

    if not data:
        print(f"No data found for patient_id: {patient_id}")
        return

    # Extract parameters
    tr_velocity = extract_tr_velocity(data)
    rap = extract_rap(data)

    if tr_velocity is None or rap is None:
        print(f"ERROR: Could not extract TR velocity and/or RAP from echo reports for patient {patient_id}")
        if tr_velocity is None:
            print("  - Missing: TR velocity (m/s)")
        if rap is None:
            print("  - Missing: Right atrial pressure (mmHg)")
        sys.exit(1)

    # Calculate RVSP
    result = calculate_rvsp(tr_velocity, rap)
    classification = classify_rvsp(result["rvsp_mmHg"])

    # Output
    print("=" * 60)
    print("RV Systolic Pressure (TR Jet) Calculation")
    print("=" * 60)
    print(f"Patient ID:                  {patient_id}")
    print(f"TR Peak Velocity:            {result['tr_velocity_m_s']} m/s")
    print(f"Estimated RAP:               {result['rap_mmHg']} mmHg")
    print("-" * 60)
    print(f"TR Gradient = 4 × ({result['tr_velocity_m_s']})² = {result['tr_gradient_mmHg']} mmHg")
    print(f"RVSP = {result['tr_gradient_mmHg']} + {result['rap_mmHg']} = {result['rvsp_mmHg']} mmHg")
    print("-" * 60)
    print(f"RVSP:                        {result['rvsp_mmHg']} mmHg")
    print(f"Classification:              {classification}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RV Systolic Pressure (TR Jet) Calculator")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
