#!/usr/bin/env python3
"""
Relative Fat Mass (RFM) Calculator

Estimates body fat percentage using height and waist circumference.
Formula:
  Males:   RFM = 64 - (20 * height / waist_circumference)
  Females: RFM = 76 - (20 * height / waist_circumference)

Reference:
  Woolcott OO, Bergman RN. Sci Rep. 2018;8(1):10980.
"""

import argparse
import asyncio
import json
import re
import os
import sys

from mymcp.manager import MCPManager


def unwrap_sql_result(result):
    """Unwrap the nested SQL result structure.

    The run_read_only_sql tool returns:
    [{'sql_id': 0, 'result': [{'column': 'value', ...}]}]
    We need to extract the inner list of rows.
    When no results are found, result may be a string like
    'Query executed successfully. No results returned.' instead of a list.
    """
    if isinstance(result, str):
        result = json.loads(result)
    if isinstance(result, list) and len(result) > 0:
        item = result[0]
        if isinstance(item, dict) and 'result' in item:
            inner = item['result']
            # Handle case where no rows returned (result is a string message)
            if isinstance(inner, str):
                return []
            return inner
    return result


def parse_waist_cm(text):
    """Extract waist circumference in cm from clinical text.
    Supports both cm and inch measurements, converting inches to cm (1 in = 2.54 cm).
    """
    if not text:
        return None
    # Try pattern: 'Waist circumference XX in (YY.Y cm)'
    m = re.search(r'[Ww]aist\s*(?:circumference)?\s*[\d.]+\s*(?:in|inch|inches)\s*\(?([\d.]+)\s*cm\)?', text)
    if m:
        return float(m.group(1))
    # Try pattern: 'Waist XX cm' or 'Waist circumference XX cm'
    m = re.search(r'[Ww]aist\s*(?:circumference)?\s*([\d.]+)\s*cm', text)
    if m:
        return float(m.group(1))
    # Try pattern: 'Waist circumference XX in' (convert inches to cm)
    m = re.search(r'[Ww]aist\s*(?:circumference)?\s*([\d.]+)\s*(?:in|inch|inches)', text)
    if m:
        return round(float(m.group(1)) * 2.54, 1)
    return None


def classify_rfm(rfm, gender):
    """Classify body fat percentage based on RFM result."""
    gender_lower = gender.lower()
    if gender_lower == 'male':
        if rfm < 6:
            return 'Essential fat'
        elif rfm < 14:
            return 'Athletes'
        elif rfm < 18:
            return 'Fitness'
        elif rfm < 25:
            return 'Average'
        else:
            return 'Obese'
    else:  # Female
        if rfm < 14:
            return 'Essential fat'
        elif rfm < 21:
            return 'Athletes'
        elif rfm < 25:
            return 'Fitness'
        elif rfm < 32:
            return 'Average'
        else:
            return 'Obese'


def calculate_rfm(gender, height_cm, waist_cm):
    """Calculate Relative Fat Mass."""
    gender_lower = gender.lower()
    ratio = height_cm / waist_cm

    if gender_lower == 'male':
        rfm = 64 - (20 * ratio)
    else:
        rfm = 76 - (20 * ratio)

    classification = classify_rfm(rfm, gender)

    return {
        'gender': gender,
        'height_cm': height_cm,
        'weight_kg': None,
        'waist_circumference_cm': waist_cm,
        'height_to_waist_ratio': round(ratio, 4),
        'rfm_percentage': round(rfm, 1),
        'classification': classification
    }


async def main(patient_id, waist_cm_override=None):
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Get gender from patient_information
        result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}' AND is_valid = true LIMIT 1;"
            }
        )
        rows = unwrap_sql_result(result)
        if not rows or not rows[0].get('gender'):
            print(f'ERROR: Could not find gender for patient {patient_id}')
            sys.exit(1)
        gender = rows[0]['gender']

        # 2. Get height and weight from vital_signs
        result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT height, weight FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true AND height IS NOT NULL AND weight IS NOT NULL ORDER BY measure_time DESC LIMIT 1;"
            }
        )
        rows = unwrap_sql_result(result)
        if not rows:
            print(f'ERROR: Could not find height/weight for patient {patient_id}')
            sys.exit(1)
        height_cm = float(rows[0]['height'])
        weight_kg = float(rows[0]['weight'])

        # 3. Get waist circumference - check admission_record first, then examination_report
        waist_cm = None

        # 3a. Check admission_record.physical_examination
        result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT physical_examination, intact_physical_examination FROM admission_record WHERE patient_id = '{patient_id}' AND (physical_examination ILIKE '%waist%' OR physical_examination ILIKE '%腰围%' OR intact_physical_examination ILIKE '%waist%' OR intact_physical_examination ILIKE '%腰围%') ORDER BY create_time DESC LIMIT 5;"
            }
        )
        rows = unwrap_sql_result(result)
        for row in rows:
            text = row.get('physical_examination', '') or ''
            if not text:
                text = row.get('intact_physical_examination', '') or ''
            waist_cm = parse_waist_cm(text)
            if waist_cm is not None:
                break

        # 3b. If not found, check examination_report
        if waist_cm is None:
            result = await manager.execute(
                server_name='postgres_executor',
                tool_name='run_read_only_sql',
                arguments={
                    'query': f"SELECT exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true AND (exam_findings ILIKE '%waist%' OR exam_findings ILIKE '%circumference%' OR exam_conclusion ILIKE '%waist%') ORDER BY report_time DESC LIMIT 5;"
                }
            )
            rows = unwrap_sql_result(result)
            for row in rows:
                text = row.get('exam_findings', '') or ''
                if not text:
                    text = row.get('exam_conclusion', '') or ''
                waist_cm = parse_waist_cm(text)
                if waist_cm is not None:
                    break

        # 3c. If not found in EHR, use command-line override
        if waist_cm is None and waist_cm_override is not None:
            waist_cm = waist_cm_override
            print(f'NOTE: Waist circumference not found in EHR; using provided value: {waist_cm} cm')

        if waist_cm is None:
            print(f'ERROR: Could not find waist circumference for patient {patient_id}')
            sys.exit(1)

        # 4. Calculate RFM
        rfm_result = calculate_rfm(gender, height_cm, waist_cm)
        rfm_result['weight_kg'] = weight_kg

        # 5. Output
        print('=' * 60)
        print('RELATIVE FAT MASS (RFM) CALCULATION')
        print('=' * 60)
        print(f'Patient ID:          {patient_id}')
        print(f'Gender:              {rfm_result["gender"]}')
        print(f'Height:              {rfm_result["height_cm"]} cm')
        print(f'Weight:              {rfm_result["weight_kg"]} kg')
        print(f'Waist Circumference: {rfm_result["waist_circumference_cm"]} cm')
        print('-' * 60)
        print(f'Height/Waist Ratio:  {rfm_result["height_to_waist_ratio"]}')
        if gender.lower() == 'male':
            print(f'RFM Formula (Male):  64 - (20 x {rfm_result["height_cm"]}/{rfm_result["waist_circumference_cm"]})')
        else:
            print(f'RFM Formula (Female): 76 - (20 x {rfm_result["height_cm"]}/{rfm_result["waist_circumference_cm"]})')
        print(f'RFM (Body Fat %):    {rfm_result["rfm_percentage"]}%')
        print(f'Classification:      {rfm_result["classification"]}')
        print('=' * 60)
        print()
        if gender.lower() == 'male':
            print('Interpretation (Male reference ranges):')
            print('  Essential fat: 2-5%')
            print('  Athletes:      6-13%')
            print('  Fitness:       14-17%')
            print('  Average:       18-24%')
            print('  Obese:         >=25%')
        else:
            print('Interpretation (Female reference ranges):')
            print('  Essential fat: 10-13%')
            print('  Athletes:      14-20%')
            print('  Fitness:       21-24%')
            print('  Average:       25-31%')
            print('  Obese:         >=32%')

    finally:
        await manager.cleanup()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Calculate Relative Fat Mass (RFM)')
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    parser.add_argument('--waist_cm', type=float, default=None, help='Waist circumference in cm (fallback if not found in EHR)')
    args = parser.parse_args()
    asyncio.run(main(args.patient_id, waist_cm_override=args.waist_cm))
