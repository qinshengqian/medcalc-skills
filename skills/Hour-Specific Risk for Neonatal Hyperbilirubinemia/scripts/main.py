#!/usr/bin/env python3
"""
Hour-Specific Risk for Neonatal Hyperbilirubinemia (Bhutani Nomogram)

Classifies neonatal bilirubin levels into low, intermediate, or high-risk zones
using the Bhutani nomogram and calculates the rate of bilirubin rise from
serial measurements.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from mymcp.manager import MCPManager


# Bhutani Nomogram Thresholds: (hour, low_risk_upper, high_risk_lower)
# Low-risk: TSB < low_risk_upper (40th percentile)
# Intermediate-risk: low_risk_upper <= TSB <= high_risk_lower (40th-95th percentile)
# High-risk: TSB > high_risk_lower (>95th percentile)
BHUTANI_THRESHOLDS = [
    (12,  4.0,  7.5),
    (18,  5.0,  9.0),
    (24,  6.0, 10.5),
    (30,  7.0, 11.5),
    (36,  8.0, 13.0),
    (42,  8.5, 14.0),
    (48,  9.0, 14.5),
    (60, 10.0, 15.5),
    (72, 10.5, 16.0),
    (84, 11.0, 16.5),
    (96, 11.5, 17.0),
    (108, 12.0, 17.5),
    (120, 12.5, 18.0),
    (144, 13.0, 18.5),
    (168, 13.5, 19.0),
]


def interpolate_threshold(age_hours: float) -> Tuple[float, float]:
    """Linearly interpolate Bhutani thresholds for a given age in hours."""
    if age_hours <= BHUTANI_THRESHOLDS[0][0]:
        return BHUTANI_THRESHOLDS[0][1], BHUTANI_THRESHOLDS[0][2]
    if age_hours >= BHUTANI_THRESHOLDS[-1][0]:
        return BHUTANI_THRESHOLDS[-1][1], BHUTANI_THRESHOLDS[-1][2]

    for i in range(len(BHUTANI_THRESHOLDS) - 1):
        h1, low1, high1 = BHUTANI_THRESHOLDS[i]
        h2, low2, high2 = BHUTANI_THRESHOLDS[i + 1]
        if h1 <= age_hours <= h2:
            fraction = (age_hours - h1) / (h2 - h1)
            low_interp = low1 + fraction * (low2 - low1)
            high_interp = high1 + fraction * (high2 - high1)
            return low_interp, high_interp

    return BHUTANI_THRESHOLDS[-1][1], BHUTANI_THRESHOLDS[-1][2]


def classify_risk(tsb: float, age_hours: float) -> str:
    """Classify TSB into a Bhutani risk zone."""
    low_threshold, high_threshold = interpolate_threshold(age_hours)
    if tsb < low_threshold:
        return 'Low-risk'
    elif tsb <= high_threshold:
        return 'Intermediate-risk'
    else:
        return 'High-risk'


def calculate_rate_of_rise(measurements: List[Dict]) -> Optional[float]:
    """Calculate the rate of bilirubin rise from serial measurements."""
    if len(measurements) < 2:
        return None
    first = measurements[0]
    last = measurements[-1]
    time_diff = last['age_hours'] - first['age_hours']
    if time_diff <= 0:
        return None
    return (last['tsb'] - first['tsb']) / time_diff


def parse_mcp_result(raw_result):
    """Parse MCP query results into a list of record dicts."""
    if not raw_result:
        return []
    parsed = raw_result
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and "result" in parsed[0]:
            inner = parsed[0].get("result", [])
            # Handle case where result is a string (e.g., "No results returned")
            if isinstance(inner, str):
                return []
            if isinstance(inner, list):
                return inner
            return []
        else:
            return parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed.get("result", [])
            if isinstance(inner, str):
                return []
            if isinstance(inner, list):
                return inner
            return []
        else:
            return [parsed]
    return []


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> Dict:
    """Fetch all relevant patient data from the EHR database."""
    import re

    # Query laboratory results for bilirubin
    lab_query = f"""
    SELECT test_item_name, test_result, unit, comment, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%bilirubin%'
           OR test_item_name ILIKE '%bilib%'
           OR test_item_name ILIKE '%tbil%')
    ORDER BY report_time
    """
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )
    labs = parse_mcp_result(lab_result)

    # Query diagnostic_record for birth/delivery time
    birth_query = f"""
    SELECT diagnosis_time, diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (diagnosis_name ILIKE '%liveborn%'
           OR diagnosis_name ILIKE '%delivery%'
           OR diagnosis_name ILIKE '%born%')
    ORDER BY diagnosis_time
    """
    birth_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": birth_query}
    )
    birth_records = parse_mcp_result(birth_result)

    birth_time = None
    if birth_records:
        rec = birth_records[0]
        if isinstance(rec, dict):
            bt = rec.get('diagnosis_time')
        if bt:
            if isinstance(bt, str):
                birth_time = datetime.fromisoformat(bt.replace('Z', '+00:00'))
            elif isinstance(bt, datetime):
                birth_time = bt

    # Query admission record for gestational age and clinical context
    admit_query = f"""
    SELECT present_illness, physical_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    """
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )
    admissions = parse_mcp_result(admit_result)

    # Query diagnostic records for gestational age
    ga_query = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND diagnosis_name ILIKE '%weeks%'
    """
    ga_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ga_query}
    )
    ga_records = parse_mcp_result(ga_result)

    # Extract gestational age
    gestational_age = None
    for rec in ga_records:
        if not isinstance(rec, dict):
            continue
        text = rec.get('diagnosis_name', '') or ''
        ga_match = re.search(r'(\d+)\s*weeks?', text, re.IGNORECASE)
        if ga_match:
            gestational_age = int(ga_match.group(1))
            break
    if gestational_age is None:
        for rec in admissions:
            if not isinstance(rec, dict):
                continue
            for field in ['present_illness', 'admission_diagnosis']:
                text = rec.get(field, '') or ''
                ga_match = re.search(r'(\d+)w(\d+)d', text, re.IGNORECASE)
                if ga_match:
                    gestational_age = int(ga_match.group(1))
                    break
                ga_match = re.search(r'(\d+)\s*weeks?', text, re.IGNORECASE)
                if ga_match:
                    gestational_age = int(ga_match.group(1))
                    break
            if gestational_age:
                break

    return {
        'labs': labs,
        'birth_time': birth_time,
        'gestational_age': gestational_age
    }


def parse_bilirubin_measurements(labs: List[Dict], birth_time: Optional[datetime] = None) -> List[Dict]:
    """Parse bilirubin lab results into structured measurements.

    Extracts TSB values and postnatal ages. If birth_time is provided,
    calculates postnatal age from report_time. Otherwise tries to extract
    age from comments.
    """
    import re

    measurements = []
    for lab in labs:
        if not isinstance(lab, dict):
            continue
        test_name = lab.get('test_item_name', '') or ''
        # Accept any bilirubin test that contains 'total' or just 'bilirubin'
        if 'total' not in test_name.lower() and 'bilirubin' not in test_name.lower():
            continue

        try:
            tsb = float(lab.get('test_result', '0'))
        except (ValueError, TypeError):
            continue

        if tsb <= 0:
            continue

        age_hours = None
        comment = lab.get('comment', '') or ''

        # Method 1: Try to extract age from comment or test name
        age_patterns = [
            r'age\s+at\s+collection\s*:?\s*(\d+)\s*hours?',
            r'(\d+)\s*hours?\s*of\s*age',
            r'(\d+)\s*hours?\s*of\s*life',
            r'(\d+)\s*hours?\s*old',
            r'(\d+)\s*hr\s*of\s*age',
            r'at\s*(\d+)\s*hours?',
        ]
        search_text = f"{comment} {test_name}"
        for pattern in age_patterns:
            age_match = re.search(pattern, search_text, re.IGNORECASE)
            if age_match:
                age_hours = float(age_match.group(1))
                break

        # Method 2: Calculate from report_time - birth_time
        if age_hours is None and birth_time is not None:
            report_time = lab.get('report_time')
            if report_time:
                rt = report_time
                if isinstance(rt, str):
                    try:
                        rt = datetime.fromisoformat(rt.replace('Z', '+00:00'))
                    except ValueError:
                        rt = None
                if rt and isinstance(rt, datetime):
                    delta = rt - birth_time
                    age_hours = delta.total_seconds() / 3600.0

        if age_hours is not None and age_hours > 0:
            measurements.append({
                'tsb': tsb,
                'age_hours': age_hours,
                'report_time': str(lab.get('report_time', ''))
            })

    measurements.sort(key=lambda x: x['age_hours'])
    return measurements


async def main(patient_id: str, tsb_override: float = None, age_hours_override: float = None, ga_weeks_override: int = None):
    """Main calculation function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(manager, patient_id)

        birth_time = data.get('birth_time')
        gestational_age = data.get('gestational_age')
        if ga_weeks_override is not None:
            gestational_age = ga_weeks_override

        measurements = parse_bilirubin_measurements(data.get('labs', []), birth_time)

        # If no database measurements found, use manual overrides if provided
        if not measurements and tsb_override is not None and age_hours_override is not None:
            measurements = [{
                'tsb': tsb_override,
                'age_hours': age_hours_override,
                'report_time': 'manual_override'
            }]

        if not measurements:
            print(json.dumps({
                'error': 'No bilirubin measurements found for this patient',
                'patient_id': patient_id,
                'birth_time': str(birth_time) if birth_time else None,
                'labs_raw_count': len(data.get('labs', [])),
                'hint': 'Use --tsb, --age_hours, and --ga_weeks to provide manual values'
            }, indent=2))
            return

        # Use the most recent measurement for risk classification
        latest = measurements[-1]
        current_tsb = latest['tsb']
        current_age_hours = latest['age_hours']

        # Validate nomogram age range (12-168 hours)
        age_warning = None
        if current_age_hours < 12 or current_age_hours > 168:
            age_warning = f'Age {current_age_hours:.1f}h is outside the Bhutani nomogram range (12-168h). Results may not be reliable.'

        # Classify risk zone
        risk_zone = classify_risk(current_tsb, current_age_hours)

        # Calculate rate of rise
        rate_of_rise = calculate_rate_of_rise(measurements)

        # Get interpolated thresholds for context
        low_thresh, high_thresh = interpolate_threshold(current_age_hours)

        # Build result
        result = {
            'patient_id': patient_id,
            'birth_time': str(birth_time) if birth_time else None,
            'current_tsb_mg_dL': current_tsb,
            'postnatal_age_hours': round(current_age_hours, 1),
            'gestational_age_weeks': gestational_age,
            'risk_zone': risk_zone,
            'nomogram_thresholds': {
                'low_risk_below': round(low_thresh, 1),
                'intermediate_range': f'{round(low_thresh, 1)} - {round(high_thresh, 1)}',
                'high_risk_above': round(high_thresh, 1)
            },
            'serial_measurements': [
                {
                    'tsb_mg_dL': m['tsb'],
                    'age_hours': round(m['age_hours'], 1),
                    'risk_zone_at_time': classify_risk(m['tsb'], m['age_hours'])
                }
                for m in measurements
            ],
        }

        if age_warning:
            result['age_warning'] = age_warning

        if rate_of_rise is not None:
            result['rate_of_rise_mg_dL_per_hour'] = round(rate_of_rise, 4)
            result['rate_of_rise_clinical'] = (
                f'{measurements[-1]["tsb"] - measurements[0]["tsb"]:.1f} mg/dL '
                f'over {measurements[-1]["age_hours"] - measurements[0]["age_hours"]:.1f} hours'
            )
            if rate_of_rise >= 0.5:
                result['rate_of_rise_flag'] = 'CONCERNING - Rate >= 0.5 mg/dL/hr suggests possible hemolysis; consider additional workup'
            else:
                result['rate_of_rise_flag'] = 'Not concerning (<0.5 mg/dL/hr)'

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='Hour-Specific Risk for Neonatal Hyperbilirubinemia (Bhutani Nomogram)'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier in the EHR database'
    )
    parser.add_argument(
        '--tsb',
        type=float,
        default=None,
        help='Manual override: Total serum bilirubin in mg/dL'
    )
    parser.add_argument(
        '--age_hours',
        type=float,
        default=None,
        help='Manual override: Postnatal age in hours'
    )
    parser.add_argument(
        '--ga_weeks',
        type=int,
        default=None,
        help='Manual override: Gestational age in weeks'
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id, tsb_override=args.tsb, age_hours_override=args.age_hours, ga_weeks_override=args.ga_weeks))
