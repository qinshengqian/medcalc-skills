#!/usr/bin/env python3
"""
Pediatric Trauma Score (PTS) Calculator

Calculates PTS for pediatric trauma patients based on six parameters:
Weight, Airway, Systolic BP, Consciousness, Wound Type, Skeletal Injury.

Score range: -6 to +12
Lower scores indicate higher mortality risk.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP result which can be a string, dict, or list.
    Handles the SQL executor wrapper format: [{"sql_id": 0, "result": [actual_rows...]}]
    """
    if result is None:
        return []
    if isinstance(result, list):
        # Check if it's the SQL wrapper format
        if len(result) > 0 and isinstance(result[0], dict) and "sql_id" in result[0] and "result" in result[0]:
            all_rows = []
            for item in result:
                inner = item.get("result", [])
                if isinstance(inner, list):
                    all_rows.extend(inner)
            return all_rows
        return result
    if isinstance(result, dict):
        raw = result.get("result", result)
    elif isinstance(result, str):
        raw = result
    else:
        return []
    if raw is None:
        return []
    if isinstance(raw, list):
        # Check if it's the SQL wrapper format
        if len(raw) > 0 and isinstance(raw[0], dict) and "sql_id" in raw[0] and "result" in raw[0]:
            all_rows = []
            for item in raw:
                inner = item.get("result", [])
                if isinstance(inner, list):
                    all_rows.extend(inner)
            return all_rows
        return raw
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(inner, list):
                # Check if it's the SQL wrapper format
                if len(inner) > 0 and isinstance(inner[0], dict) and "sql_id" in inner[0] and "result" in inner[0]:
                    all_rows = []
                    for item in inner:
                        rows = item.get("result", [])
                        if isinstance(rows, list):
                            all_rows.extend(rows)
                    return all_rows
                return inner
            return []
        if isinstance(parsed, list):
            # Check if it's the SQL wrapper format
            if len(parsed) > 0 and isinstance(parsed[0], dict) and "sql_id" in parsed[0] and "result" in parsed[0]:
                all_rows = []
                for item in parsed:
                    inner = item.get("result", [])
                    if isinstance(inner, list):
                        all_rows.extend(inner)
                return all_rows
            return parsed
        return []
    except (json.JSONDecodeError, TypeError):
        return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs (weight, systolic BP)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, systolic_pressure, heart_rate, patient_name
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )

    # Query examination report (airway, consciousness, wound type, skeletal injury)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, clinic_diag_name, patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 1
            """
        }
    )

    # Query diagnostic records for injury details
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query admission record for additional clinical context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, admission_diagnosis, physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    # Parse results
    data = {
        "vitals": {},
        "exam": {},
        "diagnoses": [],
        "admission": {}
    }

    # Parse vitals
    vitals_rows = parse_mcp_result(vitals_result)
    if vitals_rows and len(vitals_rows) > 0:
        data["vitals"] = vitals_rows[0]

    # Parse exam
    exam_rows = parse_mcp_result(exam_result)
    if exam_rows and len(exam_rows) > 0:
        data["exam"] = exam_rows[0]

    # Parse diagnoses
    diag_rows = parse_mcp_result(diag_result)
    data["diagnoses"] = [row.get("diagnosis_name", "") for row in diag_rows if isinstance(row, dict)]

    # Parse admission
    admit_rows = parse_mcp_result(admit_result)
    if admit_rows and len(admit_rows) > 0:
        data["admission"] = admit_rows[0]

    return data


def extract_weight_kg(vitals: dict) -> float:
    """Extract weight in kg from vital signs."""
    weight_str = vitals.get("weight")
    if not weight_str:
        return None
    match = re.search(r'[\d.]+', str(weight_str))
    if match:
        return float(match.group())
    return None


def extract_systolic_bp(vitals: dict) -> int:
    """Extract systolic blood pressure from vital signs."""
    sbp_str = vitals.get("systolic_pressure")
    if not sbp_str:
        return None
    match = re.search(r'(\d+)', str(sbp_str))
    if match:
        return int(match.group(1))
    return None


def score_weight(weight_kg: float) -> int:
    """Score weight parameter: >20kg=+2, 10-20kg=+1, <10kg=-1."""
    if weight_kg is None:
        return 0  # Unknown, default to middle
    if weight_kg > 20:
        return 2
    elif weight_kg >= 10:
        return 1
    else:
        return -1


def score_airway(clinical_text: str) -> int:
    """Score airway status based on clinical text."""
    text = clinical_text.lower()

    if any(kw in text for kw in ['unmaintainable', 'cannot maintain', 'obstructed', 'failed airway']):
        return -1
    elif any(kw in text for kw in ['maintainable', 'tenuous', 'jaw thrust', 'airway maintainable']):
        return 1
    elif any(kw in text for kw in ['patent', 'normal', 'clear', 'intact', 'no airway concern']):
        return 2
    else:
        return 1  # Default to maintainable if unclear


def score_systolic_bp(sbp: int) -> int:
    """Score systolic blood pressure parameter."""
    if sbp is None:
        return 0  # Unknown
    if sbp >= 90:
        return 2
    elif sbp >= 50:
        return 1
    else:
        return -1


def score_consciousness(clinical_text: str) -> int:
    """Score consciousness/CNS status based on clinical text."""
    text = clinical_text.lower()

    if any(kw in text for kw in ['coma', 'decerebrate', 'decorticate', 'no response',
                                  'unresponsive', 'withdraws to pain', 'withdrawal to pain',
                                  'incomprehensible', 'not following commands']):
        return -1
    elif any(kw in text for kw in ['obtunded', 'somnolent', 'confused', 'lethargic',
                                  'localizes to pain', 'intermittently somnolent']):
        return 1
    elif any(kw in text for kw in ['awake', 'alert', 'oriented', 'fully awake',
                                  'normal neurologic', 'follows commands']):
        # If also mentions somnolent/obtunded, score as 1
        if any(kw in text for kw in ['somnolent', 'obtunded', 'lethargic']):
            return 1
        return 2
    else:
        return 1  # Default to obtunded if unclear


def score_wound_type(clinical_text: str) -> int:
    """Score cutaneous wound type based on clinical text."""
    text = clinical_text.lower()

    if any(kw in text for kw in ['penetrating', 'open wound', 'gsw', 'gunshot',
                                  'stab', 'open injury']):
        return -1
    elif any(kw in text for kw in ['closed', 'contusion', 'abrasion', 'ecchymosis',
                                  'bruise', 'hematoma', 'blunt']):
        return 1
    elif any(kw in text for kw in ['none', 'minor', 'no wound', 'intact']):
        return 2
    else:
        return 1  # Default to minor/closed if unclear


def score_skeletal_injury(clinical_text: str) -> int:
    """Score skeletal injury based on clinical text."""
    text = clinical_text.lower()

    if any(kw in text for kw in ['open fracture', 'compound fracture', 'multiple fracture',
                                  'open fx', 'comminuted', 'amputat']):
        return -1
    elif any(kw in text for kw in ['fracture', 'fx', 'broken', 'suspected fracture']):
        return 1
    elif any(kw in text for kw in ['no fracture', 'no skeletal', 'intact skeleton']):
        return 2
    else:
        return 2  # Default to no fracture if no mention


def calculate_pts(data: dict) -> dict:
    """Calculate the Pediatric Trauma Score from patient data."""
    vitals = data.get("vitals", {})
    exam = data.get("exam", {})
    diagnoses = data.get("diagnoses", [])
    admission = data.get("admission", {})

    # Build combined clinical text for NLP-based scoring
    clinical_parts = []
    for field in ['exam_findings', 'exam_conclusion']:
        val = exam.get(field, '')
        if val:
            clinical_parts.append(str(val))
    for d in diagnoses:
        if d:
            clinical_parts.append(str(d))
    for field in ['chief_complaints', 'present_illness', 'admission_diagnosis', 'physical_examination']:
        val = admission.get(field, '')
        if val:
            clinical_parts.append(str(val))

    clinical_text = " ".join(clinical_parts)

    # Extract measurable values
    weight_kg = extract_weight_kg(vitals)
    sbp = extract_systolic_bp(vitals)

    # Score each parameter
    weight_score = score_weight(weight_kg)
    airway_score = score_airway(clinical_text)
    sbp_score = score_systolic_bp(sbp)
    cns_score = score_consciousness(clinical_text)
    wound_score = score_wound_type(clinical_text)
    skeletal_score = score_skeletal_injury(clinical_text)

    # Total PTS
    pts_total = weight_score + airway_score + sbp_score + cns_score + wound_score + skeletal_score

    # Interpretation
    if pts_total > 8:
        interpretation = "Low mortality risk; likely survival"
    elif pts_total > 0:
        interpretation = "Significant mortality risk; requires trauma center care"
    else:
        interpretation = "Very high mortality risk; CRITICAL - requires immediate pediatric trauma center"

    return {
        "weight_kg": weight_kg,
        "weight_score": weight_score,
        "airway_score": airway_score,
        "systolic_bp": sbp,
        "systolic_bp_score": sbp_score,
        "consciousness_score": cns_score,
        "wound_type_score": wound_score,
        "skeletal_injury_score": skeletal_score,
        "pts_total": pts_total,
        "interpretation": interpretation
    }


def format_output(result: dict) -> str:
    """Format the PTS result for display."""
    lines = []
    lines.append("=" * 60)
    lines.append("PEDIATRIC TRAUMA SCORE (PTS)")
    lines.append("=" * 60)
    lines.append(f"Weight: {result.get('weight_kg', 'N/A')} kg -> Score: {result['weight_score']:+d}")
    lines.append(f"Airway -> Score: {result['airway_score']:+d}")
    lines.append(f"Systolic BP: {result.get('systolic_bp', 'N/A')} mmHg -> Score: {result['systolic_bp_score']:+d}")
    lines.append(f"Consciousness -> Score: {result['consciousness_score']:+d}")
    lines.append(f"Wound Type -> Score: {result['wound_type_score']:+d}")
    lines.append(f"Skeletal Injury -> Score: {result['skeletal_injury_score']:+d}")
    lines.append("-" * 60)
    lines.append(f"PTS Total: {result['pts_total']}")
    lines.append(f"Interpretation: {result['interpretation']}")
    lines.append("=" * 60)
    return "\n".join(lines)


async def main_async(patient_id: str):
    """Main async entry point."""
    data = await get_patient_data(patient_id)
    result = calculate_pts(data)
    output = format_output(result)
    print(output)


def main():
    parser = argparse.ArgumentParser(description="Calculate Pediatric Trauma Score (PTS)")
    parser.add_argument("--patient_id", required=True, help="Patient ID for EHR lookup")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
