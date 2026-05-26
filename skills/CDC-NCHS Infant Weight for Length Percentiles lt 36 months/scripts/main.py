#!/usr/bin/env python3
"""
CDC/NCHS Infant Weight for Length Percentiles Calculator (< 36 months)

Calculates weight-for-length Z-score and percentile for infants under 36 months
using CDC/NCHS 2000 growth chart LMS parameters.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os

from mymcp.manager import MCPManager


# CDC 2000 LMS Parameters for Weight-for-Length
# Format: (length_cm, L, M, S)
# Source: CDC/NCHS Growth Charts, 2000

LMS_BOYS_WFL = [
    (45.0, 1.4341, 2.4437, 0.14203),
    (46.0, 1.3475, 2.5887, 0.14034),
    (47.0, 1.2672, 2.7404, 0.13870),
    (48.0, 1.1927, 2.8990, 0.13710),
    (49.0, 1.1234, 3.0646, 0.13555),
    (50.0, 1.0590, 3.2371, 0.13404),
    (51.0, 0.9990, 3.4164, 0.13256),
    (52.0, 0.9432, 3.6024, 0.13112),
    (53.0, 0.8912, 3.7947, 0.12971),
    (54.0, 0.8427, 3.9931, 0.12834),
    (55.0, 0.7975, 4.1971, 0.12700),
    (56.0, 0.7552, 4.4064, 0.12569),
    (57.0, 0.7157, 4.6204, 0.12441),
    (58.0, 0.6789, 4.8387, 0.12316),
    (59.0, 0.6445, 5.0608, 0.12194),
    (60.0, 0.6123, 5.2863, 0.12074),
    (61.0, 0.5823, 5.5147, 0.11957),
    (62.0, 0.5543, 5.7455, 0.11843),
    (63.0, 0.5281, 5.9785, 0.11731),
    (64.0, 0.5037, 6.2131, 0.11621),
    (65.0, 0.4809, 6.4490, 0.11514),
    (66.0, 0.4597, 6.6858, 0.11409),
    (67.0, 0.4398, 6.9232, 0.11306),
    (68.0, 0.4214, 7.1607, 0.11206),
    (69.0, 0.4042, 7.3981, 0.11107),
    (70.0, 0.3882, 7.6350, 0.11011),
    (71.0, 0.3733, 7.8712, 0.10916),
    (72.0, 0.3595, 8.1064, 0.10823),
    (73.0, 0.3467, 8.3405, 0.10733),
    (74.0, 0.3348, 8.5732, 0.10644),
    (75.0, 0.3237, 8.8044, 0.10557),
    (76.0, 0.3135, 9.0339, 0.10472),
    (77.0, 0.3041, 9.2616, 0.10388),
    (78.0, 0.2953, 9.4873, 0.10307),
    (79.0, 0.2873, 9.7110, 0.10227),
    (80.0, 0.2799, 9.9326, 0.10149),
    (81.0, 0.2732, 10.1519, 0.10072),
    (82.0, 0.2670, 10.3690, 0.09997),
    (83.0, 0.2614, 10.5836, 0.09924),
    (84.0, 0.2563, 10.7957, 0.09852),
    (85.0, 0.2517, 11.0053, 0.09782),
    (86.0, 0.2475, 11.2122, 0.09713),
    (87.0, 0.2438, 11.4163, 0.09646),
    (88.0, 0.2405, 11.6176, 0.09580),
    (89.0, 0.2375, 11.8160, 0.09516),
    (90.0, 0.2349, 12.0116, 0.09453),
    (91.0, 0.2327, 12.2042, 0.09391),
    (92.0, 0.2307, 12.3938, 0.09331),
    (93.0, 0.2291, 12.5805, 0.09272),
    (94.0, 0.2277, 12.7643, 0.09214),
    (95.0, 0.2265, 12.9452, 0.09157),
    (96.0, 0.2256, 13.1232, 0.09102),
    (97.0, 0.2249, 13.2982, 0.09047),
    (98.0, 0.2243, 13.4704, 0.08994),
    (99.0, 0.2240, 13.6397, 0.08942),
    (100.0, 0.2238, 13.8062, 0.08890),
    (101.0, 0.2237, 13.9699, 0.08840),
    (102.0, 0.2238, 14.1309, 0.08791),
    (103.0, 0.2240, 14.2892, 0.08742),
]

LMS_GIRLS_WFL = [
    (45.0, 1.5174, 2.4290, 0.14077),
    (46.0, 1.4289, 2.5769, 0.13926),
    (47.0, 1.3466, 2.7324, 0.13779),
    (48.0, 1.2702, 2.8957, 0.13635),
    (49.0, 1.1991, 3.0669, 0.13495),
    (50.0, 1.1330, 3.2460, 0.13358),
    (51.0, 1.0716, 3.4329, 0.13224),
    (52.0, 1.0145, 3.6276, 0.13093),
    (53.0, 0.9615, 3.8299, 0.12965),
    (54.0, 0.9122, 4.0398, 0.12839),
    (55.0, 0.8664, 4.2570, 0.12716),
    (56.0, 0.8239, 4.4814, 0.12596),
    (57.0, 0.7844, 4.7126, 0.12478),
    (58.0, 0.7479, 4.9506, 0.12363),
    (59.0, 0.7140, 5.1950, 0.12250),
    (60.0, 0.6827, 5.4457, 0.12139),
    (61.0, 0.6537, 5.7025, 0.12031),
    (62.0, 0.6270, 5.9650, 0.11925),
    (63.0, 0.6023, 6.2330, 0.11821),
    (64.0, 0.5795, 6.5062, 0.11719),
    (65.0, 0.5585, 6.7844, 0.11620),
    (66.0, 0.5392, 7.0673, 0.11523),
    (67.0, 0.5214, 7.3547, 0.11428),
    (68.0, 0.5050, 7.6463, 0.11335),
    (69.0, 0.4900, 7.9418, 0.11244),
    (70.0, 0.4761, 8.2409, 0.11155),
    (71.0, 0.4635, 8.5434, 0.11069),
    (72.0, 0.4518, 8.8490, 0.10984),
    (73.0, 0.4412, 9.1574, 0.10901),
    (74.0, 0.4315, 9.4685, 0.10820),
    (75.0, 0.4226, 9.7820, 0.10741),
    (76.0, 0.4145, 10.0976, 0.10664),
    (77.0, 0.4072, 10.4152, 0.10589),
    (78.0, 0.4005, 10.7344, 0.10515),
    (79.0, 0.3945, 11.0551, 0.10443),
    (80.0, 0.3891, 11.3770, 0.10373),
    (81.0, 0.3842, 11.6999, 0.10304),
    (82.0, 0.3799, 12.0236, 0.10237),
    (83.0, 0.3760, 12.3479, 0.10172),
    (84.0, 0.3726, 12.6726, 0.10108),
    (85.0, 0.3696, 12.9975, 0.10046),
    (86.0, 0.3669, 13.3225, 0.09985),
    (87.0, 0.3646, 13.6474, 0.09925),
    (88.0, 0.3627, 13.9720, 0.09867),
    (89.0, 0.3610, 14.2963, 0.09810),
    (90.0, 0.3597, 14.6201, 0.09754),
    (91.0, 0.3586, 14.9433, 0.09700),
    (92.0, 0.3577, 15.2658, 0.09647),
    (93.0, 0.3571, 15.5874, 0.09594),
    (94.0, 0.3567, 15.9082, 0.09543),
    (95.0, 0.3565, 16.2280, 0.09493),
    (96.0, 0.3564, 16.5467, 0.09444),
    (97.0, 0.3565, 16.8643, 0.09396),
    (98.0, 0.3568, 17.1808, 0.09349),
    (99.0, 0.3571, 17.4961, 0.09303),
    (100.0, 0.3576, 17.8102, 0.09257),
    (101.0, 0.3583, 18.1230, 0.09212),
    (102.0, 0.3590, 18.4345, 0.09168),
    (103.0, 0.3598, 18.7447, 0.09125),
]


def interpolate_lms(length_cm, lms_table):
    """Linearly interpolate L, M, S values for a given length."""
    lengths = [row[0] for row in lms_table]
    if length_cm < min(lengths) or length_cm > max(lengths):
        raise ValueError(
            f"Length {length_cm} cm is out of range "
            f"({min(lengths)}-{max(lengths)} cm) for Weight-for-Length chart"
        )
    for i in range(len(lengths) - 1):
        if lengths[i] <= length_cm <= lengths[i + 1]:
            x0, x1 = lengths[i], lengths[i + 1]
            y0_L, y1_L = lms_table[i][1], lms_table[i + 1][1]
            y0_M, y1_M = lms_table[i][2], lms_table[i + 1][2]
            y0_S, y1_S = lms_table[i][3], lms_table[i + 1][3]
            break
    w = (length_cm - x0) / (x1 - x0)
    L = y0_L + w * (y1_L - y0_L)
    M = y0_M + w * (y1_M - y0_M)
    S = y0_S + w * (y1_S - y0_S)
    return L, M, S


def calculate_z_score(weight_kg, L, M, S):
    """Calculate Z-score using LMS method."""
    if L == 0:
        return math.log(weight_kg / M) / S
    else:
        return ((weight_kg / M) ** L - 1) / (L * S)


def z_to_percentile(z):
    """Convert Z-score to percentile using Abramowitz & Stegun approximation."""
    if z < -3.09:
        return 0.1
    if z > 3.09:
        return 99.9
    t = 1.0 / (1.0 + 0.2316419 * abs(z))
    poly = t * (
        0.319381530
        + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429)))
    )
    cdf = 1.0 - (1.0 / math.sqrt(2.0 * math.pi)) * math.exp(-z * z / 2.0) * poly
    if z < 0:
        cdf = 1.0 - cdf
    return round(cdf * 100, 1)


def compute_weight_for_length_percentile(sex, length_cm, weight_kg):
    """
    Compute weight-for-length Z-score and percentile.

    Args:
        sex: 'Male' or 'Female'
        length_cm: recumbent length in centimeters
        weight_kg: weight in kilograms

    Returns:
        dict with z_score and percentile
    """
    lms_table = LMS_BOYS_WFL if sex == 'Male' else LMS_GIRLS_WFL
    L, M, S = interpolate_lms(length_cm, lms_table)
    z = calculate_z_score(weight_kg, L, M, S)
    pctl = z_to_percentile(z)
    return {
        'z_score': round(z, 2),
        'percentile': pctl,
        'sex': sex,
        'length_cm': length_cm,
        'weight_kg': weight_kg,
    }


async def main_async(patient_id):
    """Main async function to query EHR and compute weight-for-length percentile."""
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    patient_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        },
    )
    patient_data = json.loads(patient_result)
    if not patient_data or len(patient_data) == 0:
        print(f'No patient found with ID: {patient_id}')
        await manager.cleanup()
        return

    # Handle nested result format: [{"sql_id": 0, "result": [...]}]
    if 'result' in patient_data[0]:
        patient_rows = patient_data[0]['result']
    else:
        patient_rows = patient_data

    if not patient_rows or len(patient_rows) == 0:
        print(f'No patient found with ID: {patient_id}')
        await manager.cleanup()
        return

    gender = patient_rows[0]['gender']
    birth_date = patient_rows[0]['birth_date']

    # Query vital signs (most recent with both height and weight)
    vitals_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT height, weight, measure_time FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL AND height IS NOT NULL ORDER BY measure_time DESC LIMIT 1"
        },
    )
    vitals_data = json.loads(vitals_result)
    if not vitals_data or len(vitals_data) == 0:
        print(f'No vital signs found for patient: {patient_id}')
        await manager.cleanup()
        return

    # Handle nested result format: [{"sql_id": 0, "result": [...]}]
    if 'result' in vitals_data[0]:
        vitals_rows = vitals_data[0]['result']
    else:
        vitals_rows = vitals_data

    if not vitals_rows or len(vitals_rows) == 0:
        print(f'No vital signs found for patient: {patient_id}')
        await manager.cleanup()
        return

    length_cm = float(vitals_rows[0]['height'])
    weight_kg = float(vitals_rows[0]['weight'])
    measure_time = vitals_rows[0]['measure_time']

    # Compute weight-for-length percentile
    result = compute_weight_for_length_percentile(gender, length_cm, weight_kg)
    result['patient_id'] = patient_id
    result['birth_date'] = birth_date
    result['measure_time'] = measure_time

    # Output results
    sep = '=' * 40
    print(sep)
    print('CDC/NCHS Infant Weight for Length Percentiles (< 36 months)')
    print(sep)
    print(f"Patient ID:       {result['patient_id']}")
    print(f"Sex:              {result['sex']}")
    print(f"Birth Date:       {result['birth_date']}")
    print(f"Measurement Time: {result['measure_time']}")
    print(f"Length:           {result['length_cm']} cm")
    print(f"Weight:           {result['weight_kg']} kg")
    print('-' * 40)
    print(f"Z-score:          {result['z_score']}")
    print(f"Percentile:       {result['percentile']}th")
    print(sep)

    # Interpretation
    pctl = result['percentile']
    if pctl < 3:
        interp = 'Below 3rd percentile - Possible underweight/wasting; consider nutritional intervention'
    elif pctl < 5:
        interp = '3rd-5th percentile - Borderline low; close monitoring recommended'
    elif pctl <= 85:
        interp = '5th-85th percentile - Normal weight-for-length range'
    elif pctl <= 95:
        interp = '85th-95th percentile - Above average; monitor for potential overnutrition'
    else:
        interp = 'Above 95th percentile - Possible overweight; dietary assessment may be needed'
    print(f'Interpretation:   {interp}')

    await manager.cleanup()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='CDC/NCHS Infant Weight for Length Percentiles Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database',
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))
