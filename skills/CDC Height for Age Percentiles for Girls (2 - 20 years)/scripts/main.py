#!/usr/bin/env python3
"""
CDC Height for Age Percentiles for Girls (2 - 20 years)
Calculates height-for-age z-scores and percentiles using CDC 2000 Growth Chart LMS parameters.
For children >= 24 months, chronological age (not corrected age) is applied.
"""

import argparse
import json
import math
import os
import asyncio
from datetime import datetime
from mymcp.manager import MCPManager


# CDC LMS parameters for girls: Height-for-age (2-20 years)
# Source: CDC 2000 Growth Charts, NHANES data
# Key: age in months, Value: {L, M, S}
LMS_DATA = {
    24.0: {'L': 1.0271, 'M': 86.3867, 'S': 0.03717},
    24.5: {'L': 1.0205, 'M': 87.2329, 'S': 0.03724},
    25.0: {'L': 1.0140, 'M': 88.0601, 'S': 0.03731},
    25.5: {'L': 1.0078, 'M': 88.8691, 'S': 0.03739},
    26.0: {'L': 1.0018, 'M': 89.6604, 'S': 0.03747},
    26.5: {'L': 0.9961, 'M': 90.4348, 'S': 0.03755},
    27.0: {'L': 0.9906, 'M': 91.1930, 'S': 0.03764},
    27.5: {'L': 0.9854, 'M': 91.9357, 'S': 0.03773},
    28.0: {'L': 0.9805, 'M': 92.6635, 'S': 0.03782},
    28.5: {'L': 0.9759, 'M': 93.3771, 'S': 0.03791},
    29.0: {'L': 0.9715, 'M': 94.0771, 'S': 0.03800},
    29.5: {'L': 0.9675, 'M': 94.7643, 'S': 0.03810},
    30.0: {'L': 0.9797, 'M': 91.1527, 'S': 0.03800},
    36.0: {'L': 0.9286, 'M': 95.8896, 'S': 0.03915},
    42.0: {'L': 0.8843, 'M': 100.2678, 'S': 0.04031},
    48.0: {'L': 0.8431, 'M': 104.5540, 'S': 0.04146},
    54.0: {'L': 0.8049, 'M': 108.7697, 'S': 0.04257},
    60.0: {'L': 0.7693, 'M': 112.9252, 'S': 0.04363},
}


def z_to_percentile(z):
    """Convert z-score to percentile using the standard normal CDF approximation."""
    t = 1 / (1 + 0.2316419 * abs(z))
    cdf = 1 - (0.3989423 * math.exp(-z * z / 2)) * \
          (t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274)))))
    if z < 0:
        cdf = 1 - cdf
    percentile = cdf * 100
    return round(percentile, 1)


def interpolate_lms(age_months):
    """Interpolate LMS parameters for a given age in months."""
    ages = sorted(LMS_DATA.keys())
    if age_months <= ages[0]:
        return LMS_DATA[ages[0]]
    if age_months >= ages[-1]:
        return LMS_DATA[ages[-1]]

    for i in range(len(ages) - 1):
        if ages[i] <= age_months <= ages[i + 1]:
            lower = LMS_DATA[ages[i]]
            upper = LMS_DATA[ages[i + 1]]
            fraction = (age_months - ages[i]) / (ages[i + 1] - ages[i])
            return {
                'L': lower['L'] + fraction * (upper['L'] - lower['L']),
                'M': lower['M'] + fraction * (upper['M'] - lower['M']),
                'S': lower['S'] + fraction * (upper['S'] - lower['S']),
            }
    return LMS_DATA[ages[-1]]


def calculate_height_percentile(age_months, height_cm):
    """Calculate height-for-age z-score and percentile using LMS method."""
    params = interpolate_lms(age_months)
    L, M, S = params['L'], params['M'], params['S']

    if L == 0:
        z = math.log(height_cm / M) / S
    else:
        z = ((height_cm / M) ** L - 1) / (L * S)

    percentile = z_to_percentile(z)
    return round(z, 2), percentile


def parse_mcp_result(result):
    """Parse MCP result which may be a string or dict."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return result
    else:
        parsed = result
    
    # Navigate the result structure: typically [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and 'result' in inner:
            return inner['result']
        return parsed
    elif isinstance(parsed, dict) and 'result' in parsed:
        return parsed['result']
    return parsed


async def get_patient_data(patient_id):
    """Retrieve patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )

    rows = parse_mcp_result(result)
    patient_info = rows[0] if rows else None
    if not patient_info:
        raise ValueError(f"Patient {patient_id} not found")

    # Get vital signs with height measurements
    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, measure_time, height FROM vital_signs WHERE patient_id = '{patient_id}' AND height IS NOT NULL ORDER BY measure_time"
        }
    )

    vitals = parse_mcp_result(result2)
    if not vitals:
        vitals = []

    await manager.cleanup()
    return patient_info, vitals


def parse_height(height_str):
    """Parse height string like '90.8 cm' to float."""
    if isinstance(height_str, (int, float)):
        return float(height_str)
    return float(height_str.replace(' cm', '').replace('cm', '').strip())


def calculate_age_months(birth_date_str, measure_time_str):
    """Calculate age in months from birth date and measurement time."""
    if isinstance(birth_date_str, str):
        # Handle both 'T' and space separators, and date-only strings
        date_part = birth_date_str.replace('T', ' ').split(' ')[0]
        birth_date = datetime.strptime(date_part, '%Y-%m-%d')
    else:
        birth_date = birth_date_str
    if isinstance(measure_time_str, str):
        # Handle both 'T' and space separators, and date-only strings
        date_part = measure_time_str.replace('T', ' ').split(' ')[0]
        measure_time = datetime.strptime(date_part, '%Y-%m-%d')
    else:
        measure_time = measure_time_str

    delta_days = (measure_time - birth_date).days
    return round(delta_days / 30.4375, 1)


async def main_async(patient_id):
    """Main async function."""
    patient_info, vitals = await get_patient_data(patient_id)

    birth_date = patient_info['birth_date']
    gender = patient_info['gender']

    print(f"Patient: {patient_info['patient_name']} ({gender})")
    print(f"Birth Date: {birth_date}")
    print(f"\nCDC Height-for-Age Percentiles for Girls (2-20 years)")
    print("=" * 65)
    print(f"{'Age (mo)':<12} {'Height (cm)':<14} {'Z-Score':<10} {'Percentile':<12} {'Interpretation'}")
    print("-" * 65)

    for v in vitals:
        measure_time = v['measure_time']
        height_cm = parse_height(v['height'])
        age_months = calculate_age_months(birth_date, measure_time)

        # Only calculate for ages >= 24 months (this calculator is for 2-20 years)
        if age_months < 24:
            print(f"{age_months:<12} {height_cm:<14} {'N/A':<10} {'N/A':<12} Use infant length-for-age chart (<24 mo)")
            continue

        if age_months > 240:
            print(f"{age_months:<12} {height_cm:<14} {'N/A':<10} {'N/A':<12} Age exceeds chart range (>20 yr)")
            continue

        z_score, percentile = calculate_height_percentile(age_months, height_cm)

        if percentile < 3:
            interp = "Short stature (<3rd %ile)"
        elif percentile < 5:
            interp = "Below normal (<5th %ile)"
        elif percentile > 97:
            interp = "Tall stature (>97th %ile)"
        elif percentile > 95:
            interp = "Above normal (>95th %ile)"
        else:
            interp = "Normal range"

        print(f"{age_months:<12} {height_cm:<14} {z_score:<10} {percentile:<12} {interp}")

    print("\nNote: For children >= 24 months, chronological age is used without correction for prematurity.")
    print("Reference: CDC 2000 Growth Charts, NHANES data.")


def main():
    parser = argparse.ArgumentParser(description='CDC Height for Age Percentiles for Girls (2-20 years)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
