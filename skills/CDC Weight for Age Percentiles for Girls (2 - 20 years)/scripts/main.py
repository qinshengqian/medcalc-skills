#!/usr/bin/env python3
"""
CDC Weight for Age Percentiles for Girls (2 - 20 years)
Calculates weight-for-age z-scores and percentiles using CDC 2000 Growth Chart LMS parameters.
For children >= 24 months, chronological age (not corrected age) is applied.
"""

import argparse
import json
import math
import os
import asyncio
from mymcp.manager import MCPManager


# CDC LMS parameters for girls: Weight-for-age (2-20 years)
# Source: CDC 2000 Growth Charts, NHANES data
# Key: age in months, Value: {L, M, S}
LMS_DATA = {
    24.0: {'L': -0.0180, 'M': 12.0408, 'S': 0.11453},
    24.5: {'L': -0.0218, 'M': 12.1816, 'S': 0.11482},
    25.0: {'L': -0.0255, 'M': 12.3196, 'S': 0.11512},
    25.5: {'L': -0.0291, 'M': 12.4550, 'S': 0.11541},
    26.0: {'L': -0.0326, 'M': 12.5881, 'S': 0.11571},
    26.5: {'L': -0.0360, 'M': 12.7190, 'S': 0.11600},
    27.0: {'L': -0.0392, 'M': 12.8478, 'S': 0.11630},
    27.5: {'L': -0.0424, 'M': 12.9746, 'S': 0.11659},
    28.0: {'L': -0.0454, 'M': 13.0995, 'S': 0.11689},
    28.5: {'L': -0.0483, 'M': 13.2226, 'S': 0.11718},
    29.0: {'L': -0.0511, 'M': 13.3440, 'S': 0.11748},
    29.5: {'L': -0.0538, 'M': 13.4637, 'S': 0.11777},
    30.0: {'L': -0.0565, 'M': 13.5819, 'S': 0.11807},
    30.5: {'L': -0.0590, 'M': 13.6985, 'S': 0.11836},
    31.0: {'L': -0.0615, 'M': 13.8136, 'S': 0.11866},
    36.0: {'L': -0.0941, 'M': 14.7162, 'S': 0.12325},
    42.0: {'L': -0.1375, 'M': 15.8418, 'S': 0.12869},
    48.0: {'L': -0.1779, 'M': 16.9658, 'S': 0.13359},
    54.0: {'L': -0.2146, 'M': 18.0773, 'S': 0.13791},
    60.0: {'L': -0.2478, 'M': 19.1681, 'S': 0.14171},
    66.0: {'L': -0.2780, 'M': 20.2503, 'S': 0.14508},
    72.0: {'L': -0.3054, 'M': 21.3402, 'S': 0.14806},
    78.0: {'L': -0.3303, 'M': 22.4588, 'S': 0.15072},
    84.0: {'L': -0.3530, 'M': 23.6349, 'S': 0.15311},
    90.0: {'L': -0.3737, 'M': 24.9003, 'S': 0.15527},
    96.0: {'L': -0.3927, 'M': 26.2817, 'S': 0.15724},
    102.0: {'L': -0.4101, 'M': 27.8000, 'S': 0.15906},
    108.0: {'L': -0.4261, 'M': 29.4664, 'S': 0.16077},
    114.0: {'L': -0.4409, 'M': 31.2880, 'S': 0.16240},
    120.0: {'L': -0.4545, 'M': 33.2667, 'S': 0.16398},
    126.0: {'L': -0.4671, 'M': 35.3972, 'S': 0.16553},
    132.0: {'L': -0.4789, 'M': 37.6676, 'S': 0.16708},
    138.0: {'L': -0.4898, 'M': 40.0569, 'S': 0.16864},
    144.0: {'L': -0.5001, 'M': 42.5305, 'S': 0.17022},
    150.0: {'L': -0.5097, 'M': 45.0402, 'S': 0.17183},
    156.0: {'L': -0.5188, 'M': 47.5288, 'S': 0.17347},
    162.0: {'L': -0.5273, 'M': 49.9331, 'S': 0.17514},
    168.0: {'L': -0.5353, 'M': 52.1890, 'S': 0.17682},
    174.0: {'L': -0.5429, 'M': 54.2497, 'S': 0.17852},
    180.0: {'L': -0.5500, 'M': 56.0885, 'S': 0.18021},
    186.0: {'L': -0.5568, 'M': 57.7022, 'S': 0.18189},
    192.0: {'L': -0.5631, 'M': 59.1139, 'S': 0.18354},
    198.0: {'L': -0.5691, 'M': 60.3634, 'S': 0.18514},
    204.0: {'L': -0.5747, 'M': 61.5080, 'S': 0.18668},
    210.0: {'L': -0.5800, 'M': 62.6127, 'S': 0.18815},
    216.0: {'L': -0.5850, 'M': 63.7390, 'S': 0.18955},
    222.0: {'L': -0.5897, 'M': 64.9399, 'S': 0.19087},
    228.0: {'L': -0.5942, 'M': 66.2589, 'S': 0.19211},
    234.0: {'L': -0.5984, 'M': 67.7324, 'S': 0.19327},
    240.0: {'L': -0.6024, 'M': 69.3898, 'S': 0.19434},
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


def calculate_weight_percentile(age_months, weight_kg):
    """Calculate weight-for-age z-score and percentile using LMS method."""
    params = interpolate_lms(age_months)
    L, M, S = params['L'], params['M'], params['S']

    if L == 0:
        z = math.log(weight_kg / M) / S
    else:
        z = ((weight_kg / M) ** L - 1) / (L * S)

    percentile = z_to_percentile(z)
    return round(z, 2), percentile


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

    # Parse result - handle both string and dict formats
    if isinstance(result, str):
        result = json.loads(result)
    if isinstance(result, list) and len(result) > 0:
        result = result[0]
    if isinstance(result, dict) and 'result' in result:
        inner = result['result']
        if isinstance(inner, str):
            inner = json.loads(inner)
        patient_rows = inner if isinstance(inner, list) else []
    else:
        patient_rows = result if isinstance(result, list) else []

    patient_info = patient_rows[0] if patient_rows else None
    if not patient_info:
        raise ValueError(f"Patient {patient_id} not found")

    # Get vital signs with weight measurements
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, measure_time, weight FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL ORDER BY measure_time"
        }
    )

    # Parse result - handle both string and dict formats
    if isinstance(result, str):
        result = json.loads(result)
    if isinstance(result, list) and len(result) > 0:
        result = result[0]
    if isinstance(result, dict) and 'result' in result:
        inner = result['result']
        if isinstance(inner, str):
            inner = json.loads(inner)
        vitals = inner if isinstance(inner, list) else []
    else:
        vitals = result if isinstance(result, list) else []

    await manager.cleanup()
    return patient_info, vitals


def parse_weight(weight_str):
    """Parse weight string like '12.6 kg' to float."""
    if isinstance(weight_str, (int, float)):
        return float(weight_str)
    return float(weight_str.replace(' kg', '').replace('kg', '').strip())


def calculate_age_months(birth_date_str, measure_time_str):
    """Calculate age in months from birth date and measurement time."""
    from datetime import datetime
    if isinstance(birth_date_str, str):
        birth_date_str_clean = birth_date_str.split('T')[0].split(' ')[0]
        birth_date = datetime.strptime(birth_date_str_clean, '%Y-%m-%d')
    else:
        birth_date = birth_date_str
    if isinstance(measure_time_str, str):
        measure_time_str_clean = measure_time_str.split('T')[0].split(' ')[0]
        measure_time = datetime.strptime(measure_time_str_clean, '%Y-%m-%d')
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
    print(f"\nCDC Weight-for-Age Percentiles for Girls (2-20 years)")
    print("=" * 65)
    print(f"{'Age (mo)':<12} {'Weight (kg)':<14} {'Z-Score':<10} {'Percentile':<12} {'Interpretation'}")
    print("-" * 65)

    for v in vitals:
        measure_time = v['measure_time']
        weight_kg = parse_weight(v['weight'])
        age_months = calculate_age_months(birth_date, measure_time)

        # Only calculate for ages >= 24 months (this calculator is for 2-20 years)
        if age_months < 24:
            print(f"{age_months:<12} {weight_kg:<14} {'N/A':<10} {'N/A':<12} Use infant weight-for-age chart (<24 mo)")
            continue

        if age_months > 240:
            print(f"{age_months:<12} {weight_kg:<14} {'N/A':<10} {'N/A':<12} Age exceeds chart range (>20 yr)")
            continue

        z_score, percentile = calculate_weight_percentile(age_months, weight_kg)

        if percentile < 3:
            interp = "Underweight (<3rd %ile)"
        elif percentile < 5:
            interp = "Below normal (<5th %ile)"
        elif percentile > 97:
            interp = "Overweight (>97th %ile)"
        elif percentile > 95:
            interp = "Above normal (>95th %ile)"
        else:
            interp = "Normal range"

        print(f"{age_months:<12} {weight_kg:<14} {z_score:<10} {percentile:<12} {interp}")

    print("\nNote: For children >= 24 months, chronological age is used without correction for prematurity.")
    print("Reference: CDC 2000 Growth Charts, NHANES data.")


def main():
    parser = argparse.ArgumentParser(description='CDC Weight for Age Percentiles for Girls (2-20 years)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()