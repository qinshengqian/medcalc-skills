#!/usr/bin/env python3
"""
qSOFA (Quick SOFA) Score for Sepsis Calculator

Calculates the qSOFA score for a given patient using data from the EHR database.
qSOFA components:
  1. Respiratory rate >= 22: +1 point
  2. Altered mentation (GCS < 15): +1 point
  3. Systolic BP <= 100 mmHg: +1 point

Score >= 2 indicates high risk of poor outcome in patients with suspected infection.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_records(result):
    """Extract records from MCP executor result, handling various formats."""
    if result is None:
        return []

    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return extract_records(parsed)
        except json.JSONDecodeError:
            return []

    # If it's a list, check its structure
    if isinstance(result, list):
        if len(result) == 0:
            return []
        first = result[0]
        # If first element is a dict with sql_id/result pattern
        if isinstance(first, dict) and 'result' in first:
            inner = first['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict):
                return [inner]
            return []
        # If first element looks like a record dict (has patient_id or similar)
        if isinstance(first, dict) and any(k in first for k in ['patient_id', 'breathe', 'physical_examination']):
            return result
        return result

    # If it's a dict
    if isinstance(result, dict):
        if 'result' in result:
            return extract_records(result['result'])
        return [result]

    return []


async def get_vital_signs(manager, patient_id):
    """Query vital signs data for the patient."""
    query = f"""
    SELECT breathe, systolic_pressure, diastolic_pressure, temperature, heart_rate, pulse
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC NULLS LAST
    LIMIT 5
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    records = extract_records(result)
    # Merge data across records: find the most recent usable value for each field
    # For 'breathe', prefer numeric-parseable values (e.g., '34 /min') over
    # non-numeric descriptors (e.g., 'Ventilated') that don't convey a rate.
    if records and len(records) > 0:
        merged = {}
        for key in ['breathe', 'systolic_pressure', 'diastolic_pressure', 'temperature', 'heart_rate', 'pulse']:
            for record in records:
                val = record.get(key)
                if val is not None and val != '':
                    if key not in merged or merged[key] is None or merged[key] == '':
                        merged[key] = val
                    elif key == 'breathe':
                        # If current merged value is non-numeric (e.g. 'Ventilated'),
                        # replace with a numeric-parseable value from an earlier record
                        if parse_numeric_value(merged[key]) is None and parse_numeric_value(val) is not None:
                            merged[key] = val
        return merged
    return None


async def get_gcs_from_admission(manager, patient_id):
    """Query GCS data from admission record for the patient.
    
    Returns (gcs_value, gcs_source) where gcs_source describes how the value was obtained.
    For text-based detection of altered mentation, gcs_value is set to 14 (<15) to flag it.
    """
    query = f"""
    SELECT physical_examination, intact_physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC NULLS LAST
    LIMIT 3
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    records = extract_records(result)

    # Keywords indicating altered mental status (GCS < 15)
    altered_mentation_keywords = [
        'disoriented', 'confused', 'confusion', 'altered mental', 'obtunded',
        'lethargic', 'lethargy', 'somnolent', 'somnolence', 'stuporous',
        'comatose', 'unresponsive', 'delirious', 'delirium', 'agitated',
        'drowsy', 'decreased consciousness', 'loss of consciousness',
        'not alert', 'minimally responsive', 'difficulty arousing'
    ]

    gcs = None
    gcs_source = None
    if records:
        for record in records:
            for field in ['physical_examination', 'intact_physical_examination']:
                text = record.get(field, '') or ''
                if text:
                    # Search for GCS pattern in the text (allow ~, ≈, /, -, or words between GCS and number)
                    match = re.search(r'GCS\s*[~≈/\-]?\s*(\d+)', text, re.IGNORECASE)
                    if match:
                        gcs = int(match.group(1))
                        gcs_source = 'numeric'
                        return gcs, gcs_source
                    # Also search for Glasgow Coma Scale pattern
                    match = re.search(r'Glasgow\s+Coma\s+(Scale|Score)\s*[~≈/\-]?\s*(\d+)', text, re.IGNORECASE)
                    if match:
                        gcs = int(match.group(2))
                        gcs_source = 'numeric'
                        return gcs, gcs_source
                    # Check for text-based altered mentation keywords
                    if gcs is None:
                        text_lower = text.lower()
                        for keyword in altered_mentation_keywords:
                            if keyword in text_lower:
                                gcs = 14  # Set to any value < 15 to flag altered mentation
                                gcs_source = f'inferred from clinical text: "{keyword}"'
                                break
                if gcs is not None:
                    break
            if gcs is not None:
                break
    return gcs, gcs_source


async def get_gcs_from_exam_report(manager, patient_id):
    """Query GCS/mentation data from examination_report for the patient.

    Returns (gcs_value, gcs_source) where gcs_source describes how the value was obtained.
    For text-based detection of altered mentation, gcs_value is set to 14 (<15) to flag it.
    """
    query = f"""
    SELECT medical_history, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY exam_time DESC NULLS LAST
    LIMIT 5
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    records = extract_records(result)

    # Keywords indicating altered mental status (GCS < 15)
    altered_mentation_keywords = [
        'disoriented', 'confused', 'confusion', 'altered mental', 'obtunded',
        'lethargic', 'lethargy', 'somnolent', 'somnolence', 'stuporous',
        'comatose', 'unresponsive', 'delirious', 'delirium', 'agitated',
        'drowsy', 'decreased consciousness', 'loss of consciousness',
        'not alert', 'minimally responsive', 'difficulty arousing'
    ]

    gcs = None
    gcs_source = None
    if records:
        for record in records:
            for field in ['medical_history', 'exam_findings', 'exam_conclusion']:
                text = record.get(field, '') or ''
                if text:
                    # Search for GCS pattern
                    match = re.search(r'GCS\s*[~≈/\-]?\s*(\d+)', text, re.IGNORECASE)
                    if match:
                        gcs = int(match.group(1))
                        gcs_source = 'numeric (exam report)'
                        return gcs, gcs_source
                    match = re.search(r'Glasgow\s+Coma\s+(Scale|Score)\s*[~≈/\-]?\s*(\d+)', text, re.IGNORECASE)
                    if match:
                        gcs = int(match.group(2))
                        gcs_source = 'numeric (exam report)'
                        return gcs, gcs_source
                    # Check for text-based altered mentation keywords
                    if gcs is None:
                        text_lower = text.lower()
                        for keyword in altered_mentation_keywords:
                            if keyword in text_lower:
                                gcs = 14
                                gcs_source = f'inferred from exam report text: "{keyword}"'
                                break
                if gcs is not None:
                    break
            if gcs is not None:
                break
    return gcs, gcs_source


def parse_numeric_value(value_str):
    """Extract numeric value from a string like '34 /min' or '88 mmHg'."""
    if not value_str:
        return None
    match = re.match(r'([\d.]+)', str(value_str).strip())
    if match:
        return float(match.group(1))
    return None


def calculate_qsofa(respiratory_rate, gcs, systolic_bp, gcs_source=None):
    """Calculate the qSOFA score."""
    score = 0
    details = []

    # Component 1: Respiratory rate >= 22
    if respiratory_rate is not None:
        if respiratory_rate >= 22:
            score += 1
            details.append(f"Respiratory rate {int(respiratory_rate)}/min >= 22: +1")
        else:
            details.append(f"Respiratory rate {int(respiratory_rate)}/min < 22: +0")
    else:
        details.append("Respiratory rate: data unavailable")

    # Component 2: Altered mentation (GCS < 15)
    if gcs is not None:
        if gcs < 15:
            score += 1
            if gcs_source and gcs_source != 'numeric':
                details.append(f"Altered mentation ({gcs_source}): +1")
            else:
                details.append(f"GCS {int(gcs)} < 15 (altered mentation): +1")
        else:
            details.append(f"GCS {int(gcs)} = 15 (normal mentation): +0")
    else:
        details.append("GCS/Altered mentation: data unavailable")

    # Component 3: Systolic BP <= 100 mmHg
    if systolic_bp is not None:
        if systolic_bp <= 100:
            score += 1
            details.append(f"Systolic BP {int(systolic_bp)} mmHg <= 100: +1")
        else:
            details.append(f"Systolic BP {int(systolic_bp)} mmHg > 100: +0")
    else:
        details.append("Systolic BP: data unavailable")

    # Interpretation
    if score >= 2:
        interpretation = ("HIGH RISK - qSOFA score >= 2 suggests high risk of poor outcome "
                         "in patients with suspected infection. Consistent with sepsis. "
                         "Escalate care, initiate sepsis bundle (blood cultures, "
                         "broad-spectrum antibiotics, fluid resuscitation, lactate measurement).")
    else:
        interpretation = ("LOWER RISK - qSOFA score < 2 suggests lower risk of poor outcome. "
                         "Continue monitoring and clinical assessment.")

    return score, details, interpretation


async def main(patient_id):
    """Main function to calculate qSOFA score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch vital signs
        vitals = await get_vital_signs(manager, patient_id)

        # Extract respiratory rate and systolic BP
        respiratory_rate = None
        systolic_bp = None
        if vitals:
            respiratory_rate = parse_numeric_value(vitals.get('breathe'))
            systolic_bp = parse_numeric_value(vitals.get('systolic_pressure'))

        # Fetch GCS from admission record
        gcs, gcs_source = await get_gcs_from_admission(manager, patient_id)

        # If no GCS found in admission record, check examination_report as fallback
        if gcs is None:
            gcs, gcs_source = await get_gcs_from_exam_report(manager, patient_id)

        # Calculate qSOFA score
        score, details, interpretation = calculate_qsofa(respiratory_rate, gcs, systolic_bp, gcs_source)

        # Output results
        print("=" * 40)
        print("qSOFA (Quick SOFA) Score for Sepsis")
        print("=" * 40)
        print(f"Patient ID: {patient_id}")
        print()
        print("Component Scores:")
        for detail in details:
            print(f"  - {detail}")
        print()
        print(f"Total qSOFA Score: {score}")
        print()
        print(f"Interpretation: {interpretation}")
        print("=" * 40)

        # Also output as JSON for programmatic use
        result = {
            "patient_id": patient_id,
            "qsofa_score": score,
            "components": {
                "respiratory_rate": respiratory_rate,
                "gcs": gcs,
                "gcs_source": gcs_source,
                "systolic_bp": systolic_bp
            },
            "details": details,
            "interpretation": interpretation,
            "high_risk": score >= 2
        }
        print()
        print("JSON Output:")
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate qSOFA Score for Sepsis")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
