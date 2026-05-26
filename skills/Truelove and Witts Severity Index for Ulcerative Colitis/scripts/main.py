#!/usr/bin/env python3
"""
Truelove and Witts Severity Index for Ulcerative Colitis Calculator

Classifies UC flare severity (Mild, Moderate, Severe) based on:
1. Stool frequency per day
2. Visible blood in stool
3. Temperature
4. Pulse rate
5. Hemoglobin
6. ESR (Erythrocyte Sedimentation Rate)
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_vital_signs(manager, patient_id):
    """Query vital signs for temperature, pulse, and stool frequency."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, measure_time, temperature, pulse, heart_rate, defecate_frequency
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 20
            """
        }
    )
    rows = json.loads(result) if isinstance(result, str) else result
    if isinstance(rows, list) and len(rows) > 0:
        # Parse the result - could be list of dicts with 'result' key
        if isinstance(rows, list) and len(rows) > 0 and 'result' in rows[0]:
            data = rows[0]['result']
            if isinstance(data, str):
                data = json.loads(data)
        else:
            data = rows
        return data
    return []


async def query_labs(manager, patient_id):
    """Query laboratory results for hemoglobin, ESR, and albumin."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, report_time, test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%血红蛋白%' OR test_item_name ILIKE '%Hemoglobin%' OR test_item_name ILIKE '%Hb%'
                 OR test_item_name ILIKE '%沉%' OR test_item_name ILIKE '%ESR%' OR test_item_name ILIKE '%erythrocyte%'
                 OR test_item_name ILIKE '%白蛋白%' OR test_item_name ILIKE '%Albumin%' OR test_item_name ILIKE '%ALB%')
            ORDER BY report_time DESC
            LIMIT 30
            """
        }
    )
    rows = json.loads(result) if isinstance(result, str) else result
    if isinstance(rows, list) and len(rows) > 0 and 'result' in rows[0]:
        data = rows[0]['result']
        if isinstance(data, str):
            data = json.loads(data)
        return data
    return rows if isinstance(rows, list) else []


async def query_admission(manager, patient_id):
    """Query admission record for bloody stool documentation."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, chief_complaints, present_illness, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 5
            """
        }
    )
    rows = json.loads(result) if isinstance(result, str) else result
    if isinstance(rows, list) and len(rows) > 0 and 'result' in rows[0]:
        data = rows[0]['result']
        if isinstance(data, str):
            data = json.loads(data)
        return data
    return rows if isinstance(rows, list) else []


def parse_vital_signs(vitals_data):
    """Parse vital signs data and return the most relevant (earliest/admission) values."""
    temperature = None
    pulse = None
    stool_freq = None

    for row in vitals_data:
        if isinstance(row, dict):
            # Get stool frequency - prefer the highest value (represents worst state during flare)
            defecate_val = row.get('defecate_frequency')
            if defecate_val is not None and stool_freq is None:
                try:
                    raw = str(defecate_val).strip()
                    if raw:
                        # Extract number from strings like '10/day with visible blood' or '10 per day'
                        match = re.search(r'(\d+)', raw)
                        if match:
                            stool_freq = int(match.group(1))
                except (ValueError, TypeError):
                    pass
            # Get temperature - prefer admission value
            if row.get('temperature') and temperature is None:
                try:
                    temperature = float(row['temperature'])
                except (ValueError, TypeError):
                    pass
            # Get pulse - prefer admission value
            if row.get('pulse') and pulse is None:
                try:
                    pulse = int(float(row['pulse']))
                except (ValueError, TypeError):
                    pass
            if row.get('heart_rate') and pulse is None:
                try:
                    pulse = int(float(row['heart_rate']))
                except (ValueError, TypeError):
                    pass

    return temperature, pulse, stool_freq


def parse_labs(labs_data):
    """Parse laboratory results and return the most relevant values."""
    hemoglobin = None
    esr = None
    albumin = None

    for row in labs_data:
        if isinstance(row, dict):
            item_name = (row.get('test_item_name') or '').lower()
            try:
                test_val = float(row.get('test_result'))
            except (ValueError, TypeError):
                continue

            if 'hemoglobin' in item_name or item_name == 'hb' or '血红蛋白' in item_name:
                if hemoglobin is None:
                    hemoglobin = test_val
            elif 'sedimentation' in item_name or 'esr' in item_name or '沉' in item_name:
                if esr is None:
                    esr = test_val
            elif 'albumin' in item_name or 'alb' in item_name or '白蛋白' in item_name:
                if albumin is None:
                    albumin = test_val

    return hemoglobin, esr, albumin


def parse_stool_freq_from_admission(admission_data):
    """Fallback: extract stool frequency from admission record text."""
    text = ""
    for row in admission_data:
        if isinstance(row, dict):
            for field in ['chief_complaints', 'present_illness', 'admission_diagnosis']:
                val = row.get(field, '') or ''
                text += val.lower() + " "

    # Try patterns like '10 stools', '10 bloody stools/24 h', '10/day', '~10 stools'
    patterns = [
        r'(\d+)\s*(?:bloody\s*)?stools?\s*/\s*(?:24\s*h|day)',
        r'(\d+)\s*(?:bloody\s*)?stools?\s+per\s+day',
        r'(\d+)\s*(?:bloody\s*)?stools?\s+in\s+(?:the\s+)?(?:last\s+)?24',
        r'~?(\d+)\s*(?:bloody\s*)?stools',
        r'(\d+)/day',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    return None


def detect_bloody_stools(admission_data):
    """Detect whether the patient has visible blood in stool from admission documentation."""
    text = ""
    for row in admission_data:
        if isinstance(row, dict):
            for field in ['chief_complaints', 'present_illness', 'admission_diagnosis']:
                val = row.get(field, '') or ''
                text += val.lower() + " "

    # Check for blood-related keywords
    blood_keywords = ['blood', 'bloody', 'hematochezia', '便血', '血便', '出血']
    for keyword in blood_keywords:
        if keyword in text:
            return True
    return False


def calculate_truelove_witts(stool_freq, visible_blood, temperature, pulse, hemoglobin, esr):
    """
    Calculate Truelove and Witts Severity Index.

    Severe criteria (ALL must be met for 'Severe'):
    - Stool frequency > 6/day
    - Visible blood in stool
    - Temperature > 37.5°C
    - Pulse > 90 bpm
    - Hemoglobin < 10.5 g/dL
    - ESR > 30 mm/hr

    Mild criteria (ALL must be met for 'Mild'):
    - Stool frequency < 4/day
    - No visible blood (or trace)
    - Normal temperature
    - Normal pulse
    - Normal hemoglobin
    - ESR < 20 mm/hr

    Moderate = neither mild nor severe
    """
    criteria = {
        "stool_frequency": {
            "value": stool_freq,
            "severe": stool_freq is not None and stool_freq > 6,
            "mild": stool_freq is not None and stool_freq < 4,
            "threshold_severe": ">6 stools/day",
            "threshold_mild": "<4 stools/day"
        },
        "visible_blood": {
            "value": visible_blood,
            "severe": visible_blood is True,
            "mild": visible_blood is False,
            "threshold_severe": "Blood visible in stool",
            "threshold_mild": "No visible blood"
        },
        "temperature": {
            "value": temperature,
            "severe": temperature is not None and temperature > 37.5,
            "mild": temperature is not None and temperature <= 37.5,
            "threshold_severe": ">37.5°C",
            "threshold_mild": "≤37.5°C (afebrile)"
        },
        "pulse": {
            "value": pulse,
            "severe": pulse is not None and pulse > 90,
            "mild": pulse is not None and pulse <= 90,
            "threshold_severe": ">90 bpm",
            "threshold_mild": "≤90 bpm (normal)"
        },
        "hemoglobin": {
            "value": hemoglobin,
            "severe": hemoglobin is not None and hemoglobin < 10.5,
            "mild": hemoglobin is not None and hemoglobin >= 10.5,
            "threshold_severe": "<10.5 g/dL",
            "threshold_mild": "≥10.5 g/dL (normal)"
        },
        "esr": {
            "value": esr,
            "severe": esr is not None and esr > 30,
            "mild": esr is not None and esr < 20,
            "threshold_severe": ">30 mm/hr",
            "threshold_mild": "<20 mm/hr"
        }
    }

    # Check severe: ALL 6 criteria must be met
    all_severe = all(c["severe"] for c in criteria.values())

    # Check mild: ALL 6 criteria must be met
    all_mild = all(c["mild"] for c in criteria.values())

    if all_severe:
        classification = "Severe"
    elif all_mild:
        classification = "Mild"
    else:
        classification = "Moderate"

    # Count severe criteria met
    severe_count = sum(1 for c in criteria.values() if c["severe"])

    return classification, criteria, severe_count


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query all data
        vitals_data = await query_vital_signs(manager, patient_id)
        labs_data = await query_labs(manager, patient_id)
        admission_data = await query_admission(manager, patient_id)

        # Parse data
        temperature, pulse, stool_freq = parse_vital_signs(vitals_data)
        hemoglobin, esr, albumin = parse_labs(labs_data)
        visible_blood = detect_bloody_stools(admission_data)

        # Fallback: if stool_freq not found in vital signs, try admission record text
        if stool_freq is None:
            stool_freq = parse_stool_freq_from_admission(admission_data)

        # Calculate severity
        classification, criteria, severe_count = calculate_truelove_witts(
            stool_freq, visible_blood, temperature, pulse, hemoglobin, esr
        )

        # Print results
        print("="*60)
        print("Truelove and Witts Severity Index for Ulcerative Colitis")
        print("="*60)
        print(f"\nPatient ID: {patient_id}")
        print(f"\n--- Clinical Parameters ---")
        print(f"Stool frequency: {stool_freq} stools/day" + (" (>6 = severe)" if stool_freq and stool_freq > 6 else ""))
        print(f"Visible blood in stool: {'Yes' if visible_blood else 'No'}" + (" (severe criterion)" if visible_blood else ""))
        print(f"Temperature: {temperature}°C" + (" (>37.5 = severe)" if temperature and temperature > 37.5 else ""))
        print(f"Pulse: {pulse} bpm" + (" (>90 = severe)" if pulse and pulse > 90 else ""))
        print(f"Hemoglobin: {hemoglobin} g/dL" + (" (<10.5 = severe)" if hemoglobin and hemoglobin < 10.5 else ""))
        print(f"ESR: {esr} mm/hr" + (" (>30 = severe)" if esr and esr > 30 else ""))
        if albumin:
            print(f"Albumin: {albumin} g/dL (supportive data)")

        print(f"\n--- Criteria Breakdown ---")
        print(f"Severe criteria met: {severe_count} of 6")
        for name, c in criteria.items():
            status = "✓ SEVERE" if c["severe"] else ("✓ mild" if c["mild"] else "○ moderate")
            print(f"  {name}: {c['value']} -> {status}")

        print(f"\n{'='*60}")
        print(f"CLASSIFICATION: {classification.upper()} ULCERATIVE COLITIS")
        print(f"{'='*60}")

        if classification == "Severe":
            print("\n⚠️  This patient meets ALL criteria for ACUTE SEVERE UC.")
            print("    Recommended: Inpatient IV corticosteroids.")
            print("    If no improvement in 3-5 days, consider rescue therapy")
            print("    (cyclosporine, infliximab) or surgical consultation.")
        elif classification == "Moderate":
            print("\nModerate flare. Consider hospitalization if failing outpatient therapy.")
            print("Treatment: Oral prednisone or IV steroids depending on clinical status.")
        else:
            print("\nMild flare. Typically managed as outpatient.")
            print("Treatment: Oral/topical 5-ASAs with or without topical steroids.")

        # Output structured result
        result = {
            "patient_id": patient_id,
            "classification": classification,
            "severe_criteria_met": severe_count,
            "total_severe_criteria": 6,
            "parameters": {
                "stool_frequency": stool_freq,
                "visible_blood": visible_blood,
                "temperature_c": temperature,
                "pulse_bpm": pulse,
                "hemoglobin_g_dl": hemoglobin,
                "esr_mm_hr": esr,
                "albumin_g_dl": albumin
            },
            "criteria_detail": {k: {"value": v["value"], "severe": v["severe"], "mild": v["mild"]} for k, v in criteria.items()}
        }
        print(f"\n--- JSON Output ---")
        print(json.dumps(result, indent=2, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Truelove and Witts Severity Index Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
