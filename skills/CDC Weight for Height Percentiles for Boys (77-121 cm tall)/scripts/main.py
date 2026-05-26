#!/usr/bin/env python3
"""
CDC Weight for Height Percentiles for Boys (77-121 cm tall)

Calculates weight-for-height z-score and percentile for boys
using CDC 2000 Growth Charts LMS parameters (weight-for-stature).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import math
import os
import urllib.request
import csv
import io
from datetime import date

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP result into a list of row dicts, handling various formats."""
    import json

    if result is None:
        return []

    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return parse_mcp_result(parsed)
        except json.JSONDecodeError:
            return []

    # If it's a list, check for sql_id/result structure
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict):
            # Check if it's the [{"sql_id": ..., "result": [...]}] format
            if 'result' in result[0] and isinstance(result[0]['result'], list):
                return result[0]['result']
            # It might be direct row dicts
            return result
        return result

    # If it's a dict, check for nested 'result' key
    if isinstance(result, dict):
        if 'result' in result:
            return parse_mcp_result(result['result'])
        # It might be a single row dict
        return [result]

    return []


def extract_field(row, field_name: str, index: int = None):
    """Extract a field from a row that could be a dict or list."""
    if isinstance(row, dict):
        return row.get(field_name)
    elif isinstance(row, (list, tuple)) and index is not None:
        return row[index] if len(row) > index else None
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient birth date and gender
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )

    rows = parse_mcp_result(result)
    birth_date = None
    gender = None

    if rows and len(rows) > 0:
        row = rows[0]
        birth_date = extract_field(row, 'birth_date', 2)
        gender = extract_field(row, 'gender', 1)

    # Get vital signs (height, weight, and visit date)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, measure_time, height, weight FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 1"
        }
    )

    vs_rows = parse_mcp_result(vs_result)
    measure_time = None
    height = None
    weight = None

    if vs_rows and len(vs_rows) > 0:
        row = vs_rows[0]
        measure_time = extract_field(row, 'measure_time', 1)
        height = extract_field(row, 'height', 2)
        weight = extract_field(row, 'weight', 3)

    await manager.cleanup()

    return {
        'birth_date': birth_date,
        'gender': gender,
        'measure_time': measure_time,
        'height': float(height) if height else None,
        'weight': float(weight) if weight else None
    }


def load_cdc_wtstat_data() -> list:
    """Download and parse CDC weight-for-stature LMS data for boys."""
    url = 'https://www.cdc.gov/growthcharts/data/zscore/wtstat.csv'
    response = urllib.request.urlopen(url, timeout=60)
    data = response.read().decode('utf-8')

    reader = csv.DictReader(io.StringIO(data))
    boys_data = []
    for r in reader:
        if r['Sex'] == '1':  # Boys
            boys_data.append({
                'height': float(r['Height']),
                'L': float(r['L']),
                'M': float(r['M']),
                'S': float(r['S']),
            })
    return boys_data


def interpolate_lms(height_cm: float, data: list) -> dict:
    """Interpolate LMS values at a given height in cm."""
    lower = None
    upper = None

    for d in data:
        if d['height'] <= height_cm:
            lower = d
        if d['height'] >= height_cm and upper is None:
            upper = d

    if lower is None or upper is None:
        raise ValueError(f"Height {height_cm} cm is outside the data range")

    if lower['height'] == upper['height']:
        return {'L': lower['L'], 'M': lower['M'], 'S': lower['S']}

    frac = (height_cm - lower['height']) / (upper['height'] - lower['height'])

    L = lower['L'] + frac * (upper['L'] - lower['L'])
    M = lower['M'] + frac * (upper['M'] - lower['M'])
    S = lower['S'] + frac * (upper['S'] - lower['S'])

    return {'L': L, 'M': M, 'S': S}


def calculate_z_score(weight: float, L: float, M: float, S: float) -> float:
    """Calculate z-score using the LMS method."""
    if abs(L) > 0.001:
        z = (((weight / M) ** L) - 1) / (L * S)
    else:
        z = math.log(weight / M) / S
    return z


def z_to_percentile(z: float) -> float:
    """Convert z-score to percentile using the standard normal CDF."""
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def main():
    parser = argparse.ArgumentParser(description='CDC Weight for Height Percentiles for Boys (77-121 cm tall)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data
    patient_data = asyncio.run(get_patient_data(patient_id))

    if patient_data['gender'] != 'Male':
        print(f"Error: This calculator is for boys only. Patient gender: {patient_data['gender']}")
        return

    if patient_data['height'] is None:
        print("Error: No height measurement found for this patient.")
        return

    if patient_data['weight'] is None:
        print("Error: No weight measurement found for this patient.")
        return

    height = patient_data['height']
    weight = patient_data['weight']

    # Parse dates for context
    birth_date = patient_data['birth_date']
    measure_time = patient_data['measure_time']

    if isinstance(birth_date, str):
        birth_date = date.fromisoformat(birth_date.split('T')[0])
    if isinstance(measure_time, str):
        measure_date = date.fromisoformat(measure_time.split('T')[0].split(' ')[0])
    elif isinstance(measure_time, date):
        measure_date = measure_time
    else:
        measure_date = date.fromisoformat(str(measure_time).split('T')[0].split(' ')[0])

    # Calculate chronological age for context
    chrono_days = (measure_date - birth_date).days
    chrono_months = chrono_days / 30.4375

    print(f"=" * 60)
    print(f"CDC Weight for Height Percentiles for Boys (77-121 cm tall)")
    print(f"=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Birth Date: {birth_date}")
    print(f"Visit Date: {measure_date}")
    print(f"Chronological Age: {chrono_days} days ({chrono_months:.2f} months)")
    print(f"Standing Height: {height} cm")
    print(f"Weight: {weight} kg")
    print()

    # Validate height range
    if height < 77 or height > 121.5:
        print(f"Warning: Height ({height} cm) is outside the 77-121 cm range for this chart.")
        print(f"The CDC weight-for-stature chart covers heights from 77 to 121 cm.")
        return

    # Load CDC LMS data and interpolate
    boys_data = load_cdc_wtstat_data()
    lms = interpolate_lms(height, boys_data)

    print(f"LMS Parameters at height {height} cm:")
    print(f"  L (Box-Cox) = {lms['L']:.9f}")
    print(f"  M (Median)  = {lms['M']:.4f} kg")
    print(f"  S (CV)      = {lms['S']:.9f}")
    print()

    # Calculate z-score
    z_score = calculate_z_score(weight, lms['L'], lms['M'], lms['S'])

    # Calculate percentile
    percentile = z_to_percentile(z_score) * 100

    print(f"Results:")
    print(f"  Z-score:    {z_score:.4f}")
    print(f"  Percentile: {percentile:.2f}%")
    print()

    # Interpretation
    if percentile < 3:
        interpretation = "Below 3rd percentile - possible wasting/underweight; further evaluation recommended"
    elif percentile < 5:
        interpretation = "3rd-5th percentile - borderline underweight; close monitoring recommended"
    elif percentile <= 95:
        interpretation = "5th-95th percentile - within normal weight-for-height range"
    elif percentile <= 97:
        interpretation = "95th-97th percentile - borderline overweight; monitoring recommended"
    else:
        interpretation = "Above 97th percentile - possible overweight; further evaluation recommended"

    print(f"Interpretation: {interpretation}")
    print(f"Median weight at this height: {lms['M']:.2f} kg")
    print(f"Difference from median: {weight - lms['M']:.2f} kg")


if __name__ == '__main__':
    main()