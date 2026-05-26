#!/usr/bin/env python3
"""
CDC Weight for Age Percentiles for Boys (2-20 years)
Calculates weight-for-age z-scores and percentiles using CDC 2000 Growth Chart LMS parameters.
For children >= 24 months, chronological age is used without correction for prematurity.
"""

import argparse
import math
import os
import asyncio
from datetime import datetime
from mymcp.manager import MCPManager


# CDC LMS parameters for boys: Weight-for-age (2-20 years)
# Source: CDC 2000 Growth Charts, NHANES data
# Key: age in months, Value: {L, M, S}
LMS_DATA = {
    24.0: {'L': -0.1773, 'M': 12.5906, 'S': 0.1103},
    24.5: {'L': -0.1826, 'M': 12.6943, 'S': 0.1096},
    25.0: {'L': -0.1879, 'M': 12.7977, 'S': 0.1090},
    25.5: {'L': -0.1932, 'M': 12.9001, 'S': 0.1084},
    26.0: {'L': -0.1985, 'M': 13.0022, 'S': 0.1078},
    26.5: {'L': -0.2038, 'M': 13.1033, 'S': 0.1072},
    27.0: {'L': -0.2090, 'M': 13.2043, 'S': 0.1066},
    27.5: {'L': -0.2142, 'M': 13.3042, 'S': 0.1060},
    28.0: {'L': -0.2194, 'M': 13.4038, 'S': 0.1055},
    28.5: {'L': -0.2246, 'M': 13.5025, 'S': 0.1049},
    29.0: {'L': -0.2297, 'M': 13.6009, 'S': 0.1044},
    29.5: {'L': -0.2348, 'M': 13.6984, 'S': 0.1039},
    30.0: {'L': -0.2754, 'M': 13.7713, 'S': 0.1033},
    36.0: {'L': -0.3947, 'M': 14.8152, 'S': 0.0991},
    42.0: {'L': -0.5159, 'M': 15.8251, 'S': 0.0961},
    48.0: {'L': -0.6339, 'M': 16.8243, 'S': 0.0941},
    54.0: {'L': -0.7429, 'M': 17.8429, 'S': 0.0929},
    60.0: {'L': -0.8407, 'M': 18.8845, 'S': 0.0923},
    72.0: {'L': -1.0123, 'M': 20.9426, 'S': 0.0925},
    84.0: {'L': -1.1286, 'M': 23.1267, 'S': 0.0944},
    96.0: {'L': -1.1937, 'M': 25.5615, 'S': 0.0976},
    108.0: {'L': -1.2215, 'M': 28.2340, 'S': 0.1016},
    120.0: {'L': -1.2312, 'M': 31.1788, 'S': 0.1059},
    132.0: {'L': -1.2343, 'M': 34.4399, 'S': 0.1103},
    144.0: {'L': -1.2389, 'M': 38.0491, 'S': 0.1146},
    156.0: {'L': -1.2502, 'M': 41.9503, 'S': 0.1184},
    168.0: {'L': -1.2654, 'M': 46.0515, 'S': 0.1216},
    180.0: {'L': -1.2793, 'M': 50.2361, 'S': 0.1240},
    192.0: {'L': -1.2883, 'M': 54.3905, 'S': 0.1256},
    204.0: {'L': -1.2913, 'M': 58.4038, 'S': 0.1265},
    216.0: {'L': -1.2890, 'M': 62.1836, 'S': 0.1268},
    228.0: {'L': -1.2833, 'M': 65.6968, 'S': 0.1267},
    240.0: {'L': -1.2762, 'M': 68.9590, 'S': 0.1264},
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


def parse_mcp_result(result):
    """Parse MCP tool execution result to extract the data rows."""
    import json
    # Handle string result
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except:
            return []
    # Handle list with sql_id/result format: [{"sql_id": 0, "result": [...]}]
    if isinstance(result, list) and len(result) > 0:
        item = result[0]
        if isinstance(item, dict) and 'result' in item:
            return item['result']
        # Already a list of dicts
        return result
    if isinstance(result, dict) and 'result' in result:
        return result['result']
    return result if result else []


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
        await manager.cleanup()
        raise ValueError(f"Patient {patient_id} not found")

    # Get vital signs with weight measurements
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, measure_time, weight FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL ORDER BY measure_time"
        }
    )
    vitals = parse_mcp_result(result) or []

    # Also check visit_inpatient for corrected age info
    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, patient_age, patient_age_unit, admission_time FROM visit_inpatient WHERE patient_id = '{patient_id}' LIMIT 1"
        }
    )
    visit_rows = parse_mcp_result(result2) or []
    visit_info = visit_rows[0] if visit_rows else None

    # Also check admission_record for gestational age / prematurity info
    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, past_medical_history, admission_time FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
        }
    )
    adm_rows = parse_mcp_result(result3) or []
    adm_info = adm_rows[0] if adm_rows else None

    await manager.cleanup()
    return patient_info, vitals, visit_info, adm_info


def parse_weight(weight_str):
    """Parse weight string like '12.0 kg' or '12.0' to float."""
    if isinstance(weight_str, (int, float)):
        return float(weight_str)
    return float(str(weight_str).replace(' kg', '').replace('kg', '').strip())


def calculate_age_months(birth_date_str, measure_time_str):
    """Calculate age in months from birth date and measurement time."""
    if isinstance(birth_date_str, str):
        birth_date = datetime.strptime(birth_date_str.split('T')[0].split(' ')[0], '%Y-%m-%d')
    else:
        birth_date = birth_date_str
    if isinstance(measure_time_str, str):
        measure_time = datetime.strptime(measure_time_str.split('T')[0].split(' ')[0], '%Y-%m-%d')
    else:
        measure_time = measure_time_str

    delta_days = (measure_time - birth_date).days
    return round(delta_days / 30.4375, 1)


def determine_corrected_age(visit_info, adm_info, birth_date, measure_time_str):
    """Determine the corrected age for the patient."""
    # First check if visit_inpatient has corrected age
    if visit_info:
        age_val = visit_info.get('patient_age')
        age_unit = str(visit_info.get('patient_age_unit', '')).lower()
        if age_val and 'corrected' in age_unit:
            return float(age_val), True  # corrected age, is_corrected=True

    # If birth_date available, calculate chronological age
    if birth_date:
        chrono_age = calculate_age_months(birth_date, measure_time_str)
        # Check for prematurity in admission history
        if adm_info:
            pmh = str(adm_info.get('past_medical_history', '')).lower()
            if 'prematur' in pmh or 'preterm' in pmh or 'week' in pmh:
                # For children < 24 months, we'd correct, but >= 24 months use chronological
                return chrono_age, False
        return chrono_age, False

    return None, False


async def main_async(patient_id):
    """Main async function."""
    patient_info, vitals, visit_info, adm_info = await get_patient_data(patient_id)

    birth_date = patient_info.get('birth_date')
    gender = patient_info.get('gender', '')

    print(f"Patient: {patient_info.get('patient_name', 'N/A')} ({gender})")
    if birth_date:
        print(f"Birth Date: {birth_date}")
    else:
        print(f"Birth Date: Not available in patient_information")

    print(f"\nCDC Weight-for-Age Percentiles for Boys (2-20 years)")
    print("=" * 70)
    print(f"{'Age (mo)':<12} {'Weight (kg)':<14} {'Z-Score':<10} {'Percentile':<12} {'Interpretation'}")
    print("-" * 70)

    for v in vitals:
        measure_time = v['measure_time']
        weight_kg = parse_weight(v['weight'])

        # Determine age in months
        age_months, is_corrected = determine_corrected_age(
            visit_info, adm_info, birth_date, measure_time
        )

        if age_months is None:
            print(f"{'N/A':<12} {weight_kg:<14} {'N/A':<10} {'N/A':<12} Cannot determine age")
            continue

        age_label = f"{age_months}{'*' if is_corrected else ''}"

        # Only calculate for ages >= 24 months (this calculator is for 2-20 years)
        if age_months < 24:
            print(f"{age_label:<12} {weight_kg:<14} {'N/A':<10} {'N/A':<12} Use infant weight-for-age chart (<24 mo)")
            continue

        if age_months > 240:
            print(f"{age_label:<12} {weight_kg:<14} {'N/A':<10} {'N/A':<12} Age exceeds chart range (>20 yr)")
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

        print(f"{age_label:<12} {weight_kg:<14} {z_score:<10} {percentile:<12} {interp}")

    print("\n* = corrected age for prematurity")
    print("Note: For children >= 24 months, chronological age is used without correction for prematurity.")
    print("Reference: CDC 2000 Growth Charts, NHANES data.")


def main():
    parser = argparse.ArgumentParser(description='CDC Weight for Age Percentiles for Boys (2-20 years)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()