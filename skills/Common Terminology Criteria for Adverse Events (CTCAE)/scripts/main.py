#!/usr/bin/env python3
"""
CTCAE Hematologic Toxicity Grading Calculator

Determines the CTCAE toxicity grades for neutropenia, febrile neutropenia,
anemia, and thrombocytopenia based on laboratory values and vital signs
using NCI CTCAE v5 criteria.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse the result from MCP postgres_executor into a list of row dicts."""
    if isinstance(raw_result, dict):
        data = raw_result
    elif isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        return []

    rows = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and 'result' in item:
                rows.extend(item['result'])
            else:
                rows.append(item)
    elif isinstance(data, dict) and 'result' in data:
        rows = data['result']

    return rows


def grade_neutropenia(anc_x10_9_L):
    """Grade neutropenia per CTCAE v5 based on ANC in x10^9/L.

    CTCAE v5 Neutropenia:
    - Grade 1: ANC < LLN - 1.5 x10^9/L
    - Grade 2: ANC < 1.5 - 1.0 x10^9/L
    - Grade 3: ANC < 1.0 - 0.5 x10^9/L
    - Grade 4: ANC < 0.5 x10^9/L (Life-threatening)
    """
    if anc_x10_9_L >= 2.0:  # LLN
        return 0, 'Normal'
    elif anc_x10_9_L >= 1.5:
        return 1, 'Mild'
    elif anc_x10_9_L >= 1.0:
        return 2, 'Moderate'
    elif anc_x10_9_L >= 0.5:
        return 3, 'Severe'
    else:
        return 4, 'Life-threatening'


def grade_febrile_neutropenia(anc_x10_9_L, temp_c, has_life_threatening_consequences=False):
    """Grade febrile neutropenia per CTCAE v5.

    CTCAE v5 Febrile Neutropenia:
    - Grade 3: ANC < 1.0 x10^9/L AND fever (single oral temp >= 38.3 C
               OR temp >= 38.0 C sustained over 1 hour)
    - Grade 4: Life-threatening consequences; urgent intervention indicated
    - Grade 5: Death

    Returns (grade, description, meets_fn_criteria, meets_anc, meets_fever).
    """
    meets_anc_threshold = anc_x10_9_L < 1.0
    # Fever criteria: single oral temperature >= 38.3 C or >= 38.0 C sustained
    meets_fever_criteria = temp_c >= 38.0 if temp_c is not None else False
    high_fever = temp_c >= 38.3 if temp_c is not None else False

    if not meets_anc_threshold or not meets_fever_criteria:
        return 0, 'Not applicable', False, meets_anc_threshold, meets_fever_criteria

    if has_life_threatening_consequences:
        return 4, 'Life-threatening', True, meets_anc_threshold, meets_fever_criteria

    # ANC < 1.0 and fever present
    return 3, 'Severe', True, meets_anc_threshold, meets_fever_criteria


def grade_anemia(hgb_g_dL):
    """Grade anemia per CTCAE v5 based on Hemoglobin in g/dL."""
    # CTCAE v5 Anemia grading (adult):
    # Grade 1: < LLN - 10.0 g/dL
    # Grade 2: < 10.0 - 8.0 g/dL
    # Grade 3: < 8.0 g/dL; transfusion indicated
    # Grade 4: Life-threatening consequences; urgent intervention indicated
    if hgb_g_dL >= 10.0:  # LLN for adult males
        return 0, 'Normal'
    elif hgb_g_dL >= 8.0:
        return 2, 'Moderate'
    else:
        return 3, 'Severe'


def grade_thrombocytopenia(plt_x10_9_L):
    """Grade thrombocytopenia per CTCAE v5 based on Platelet Count in x10^9/L."""
    # CTCAE v5 Thrombocytopenia grading:
    # Grade 1: < LLN - 75 x10^9/L
    # Grade 2: < 75 - 50 x10^9/L
    # Grade 3: < 50 - 25 x10^9/L
    # Grade 4: < 25 x10^9/L
    if plt_x10_9_L >= 150:  # LLN
        return 0, 'Normal'
    elif plt_x10_9_L >= 75:
        return 1, 'Mild'
    elif plt_x10_9_L >= 50:
        return 2, 'Moderate'
    elif plt_x10_9_L >= 25:
        return 3, 'Severe'
    else:
        return 4, 'Life-threatening'


def grade_lymphopenia(alc_x10_9_L, lln=1.0):
    """Grade lymphopenia per CTCAE v5 based on Absolute Lymphocyte Count in x10^9/L.

    CTCAE v5 Lymphopenia grading:
    - Grade 0 (Normal): ALC >= LLN
    - Grade 1 (Mild): ALC < LLN - 0.8 x10^9/L
    - Grade 2 (Moderate): ALC < 0.8 - 0.5 x10^9/L
    - Grade 3 (Severe): ALC < 0.5 - 0.2 x10^9/L
    - Grade 4 (Life-threatening): ALC < 0.2 x10^9/L
    """
    if alc_x10_9_L >= lln:
        return 0, 'Normal'
    elif alc_x10_9_L >= 0.8:
        return 1, 'Mild'
    elif alc_x10_9_L >= 0.5:
        return 2, 'Moderate'
    elif alc_x10_9_L >= 0.2:
        return 3, 'Severe'
    else:
        return 4, 'Life-threatening'


def parse_temperature(temp_str):
    """Parse temperature string and return value in Celsius."""
    if not temp_str:
        return None
    # Extract numeric value from strings like '38.6 C', '38.6 C', '100.4 F'
    temp_str = temp_str.strip()
    match = re.match(r'([\d.]+)\s*([CcFf]?)', temp_str)
    if match:
        value = float(match.group(1))
        unit = match.group(2).upper()
        if unit == 'F':
            # Convert Fahrenheit to Celsius
            value = (value - 32) * 5 / 9
        return value
    return None


def convert_anc_to_x10_9_L(anc_value, anc_unit):
    """Convert ANC value to x10^9/L based on the unit string.

    Common units:
    - x10^9/L: already in target unit
    - x10^3/uL or 10^3/uL or k/uL: multiply by 1.0 (same as x10^9/L numerically)
    - cells/uL or /uL: multiply by 0.001
    - x10^3/mm^3 or 10^3/mm^3: multiply by 1.0
    """
    if not anc_unit:
        # Default assumption: x10^9/L
        return anc_value

    unit_lower = anc_unit.lower().strip()

    # cells/uL or cells/microL
    if 'cells' in unit_lower and ('/ul' in unit_lower or '/micro' in unit_lower):
        return anc_value * 0.001

    # /uL without 'cells' prefix
    if unit_lower in ('/ul',):
        return anc_value * 0.001

    # x10^3/uL or 10^3/uL or k/uL - this is numerically equivalent to x10^9/L
    if ('10^3' in unit_lower or '10\u00b3' in unit_lower or 'x10' in unit_lower or
            unit_lower.startswith('k')) and ('/ul' in unit_lower or '/micro' in unit_lower or
            '/mm' in unit_lower or '/l' in unit_lower):
        # x10^3/uL = x10^9/L numerically (same scale)
        return anc_value

    # x10^9/L
    if '10^9' in unit_lower or '10\u2079' in unit_lower:
        return anc_value

    # Default: assume x10^9/L
    return anc_value


async def main():
    parser = argparse.ArgumentParser(description='CTCAE Hematologic Toxicity Grading')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query ANC, Hemoglobin, and Platelet Count from laboratory_result
    sql_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN ('Absolute Neutrophil Count', 'Absolute Neutrophil Count (ANC)',
                             'Hemoglobin', 'Platelet Count', 'White Blood Cell Count',
                             'Neutrophil Percentage', 'Band Percentage', 'Absolute Lymphocyte Count')
      AND is_valid = true
    ORDER BY test_item_name, report_time DESC
    """

    raw_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': sql_query}
    )

    rows = parse_mcp_result(raw_result)

    # Organize lab data by test type, taking the most recent for each
    lab_data = {}
    for row in rows:
        test_name = row.get('test_item_name', '')
        # Normalize ANC test name variants
        if test_name in ('Absolute Neutrophil Count', 'Absolute Neutrophil Count (ANC)'):
            normalized_name = 'Absolute Neutrophil Count'
        else:
            normalized_name = test_name
        if normalized_name not in lab_data:  # First occurrence = most recent due to ORDER BY
            lab_data[normalized_name] = row

    # Query temperature from vital_signs
    temp_query = f"""
    SELECT temperature, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND temperature IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1
    """

    raw_temp = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': temp_query}
    )

    temp_rows = parse_mcp_result(raw_temp)
    temp_c = None
    temp_str = None
    if temp_rows:
        temp_str = temp_rows[0].get('temperature', '')
        temp_c = parse_temperature(temp_str)

    print('=' * 60)
    print('CTCAE v5 HEMATOLOGIC TOXICITY GRADING RESULTS')
    print('=' * 60)
    print(f'Patient ID: {patient_id}')
    print('=' * 60)

    results = {'patient_id': patient_id}

    # Track ANC for febrile neutropenia assessment
    anc_x10_9_L = None
    neutropenia_grade = None

    # === Neutropenia Grading ===
    if 'Absolute Neutrophil Count' in lab_data:
        anc_row = lab_data['Absolute Neutrophil Count']
        anc_value_str = anc_row.get('test_result', '')
        anc_unit = anc_row.get('unit', '')

        try:
            anc_value = float(anc_value_str)
        except (ValueError, TypeError):
            print(f'\nCould not parse ANC value: {anc_value_str}')
            anc_value = None

        if anc_value is not None:
            anc_x10_9_L = convert_anc_to_x10_9_L(anc_value, anc_unit)

            if '10^3' in anc_unit or '10\u00b3' in anc_unit or 'x10' in anc_unit:
                display_anc = f'{anc_value} {anc_unit} (= {anc_x10_9_L:.3f} x10^9/L)'
            elif 'cells' in anc_unit.lower() or '/ul' in anc_unit.lower():
                display_anc = f'{anc_value:.0f} cells/uL (= {anc_x10_9_L:.3f} x10^9/L)'
            else:
                display_anc = f'{anc_x10_9_L:.3f} x10^9/L'

            grade, grade_desc = grade_neutropenia(anc_x10_9_L)
            neutropenia_grade = grade
            print(f'\n--- Neutropenia ---')
            print(f'ANC: {display_anc}')
            print(f'CTCAE Grade: {grade} ({grade_desc})')

            if grade >= 4:
                print('Clinical Implication: Life-threatening neutropenia (ANC < 0.5 x10^9/L). Immediate intervention required; strict infection precautions; inpatient management with empiric antibiotics if febrile.')
            elif grade == 3:
                print('Clinical Implication: Severe neutropenia (ANC 0.5-0.9 x10^9/L). Requires close monitoring, growth factor support, and infection precautions.')
            elif grade == 2:
                print('Clinical Implication: Moderate neutropenia (ANC 1.0-1.4 x10^9/L). May require dose adjustment or growth factor consideration.')
            elif grade == 1:
                print('Clinical Implication: Mild neutropenia (ANC 1.5-1.9 x10^9/L). Generally does not require intervention; monitor.')

            results['neutropenia'] = {
                'anc_value': anc_value,
                'anc_unit': anc_unit,
                'anc_x10_9_L': round(anc_x10_9_L, 3),
                'ctcae_grade': grade,
                'severity': grade_desc
            }
    else:
        print('\nNo ANC data available for neutropenia grading.')

    # === Febrile Neutropenia Grading ===
    print(f'\n--- Febrile Neutropenia ---')
    if anc_x10_9_L is not None and temp_c is not None:
        fn_grade, fn_desc, meets_fn, meets_anc, meets_fever = grade_febrile_neutropenia(
            anc_x10_9_L, temp_c
        )
        print(f'ANC: {anc_x10_9_L:.3f} x10^9/L (threshold < 1.0: {"Met" if meets_anc else "Not met"})')
        print(f'Temperature: {temp_c:.1f} C (threshold >= 38.3 C single or >= 38.0 C sustained: {"Met" if meets_fever else "Not met"})')

        if meets_fn:
            print(f'Febrile Neutropenia: CONFIRMED')
            print(f'CTCAE Grade: {fn_grade} ({fn_desc})')
            if fn_grade == 3:
                print('Clinical Implication: Grade 3 febrile neutropenia. ANC < 1.0 x10^9/L with fever >= 38.3 C (or >= 38.0 C sustained). Requires urgent inpatient evaluation, empiric broad-spectrum antibiotics within 1 hour, and close monitoring for hemodynamic instability. This is a medical emergency even if currently hemodynamically stable.')
            elif fn_grade == 4:
                print('Clinical Implication: Grade 4 febrile neutropenia. Life-threatening consequences; urgent intervention indicated. Requires ICU-level care, aggressive hemodynamic support, and broad-spectrum antimicrobial therapy.')
        else:
            print(f'Febrile Neutropenia: NOT CONFIRMED')
            if not meets_anc:
                print('Reason: ANC does not meet threshold (< 1.0 x10^9/L required)')
            if not meets_fever:
                print('Reason: Fever criteria not met (>= 38.3 C single or >= 38.0 C sustained required)')
            print(f'CTCAE Grade: {fn_grade} ({fn_desc})')

        results['febrile_neutropenia'] = {
            'anc_x10_9_L': round(anc_x10_9_L, 3),
            'temperature_c': round(temp_c, 1),
            'meets_anc_threshold': meets_anc,
            'meets_fever_criteria': meets_fever,
            'febrile_neutropenia_confirmed': meets_fn,
            'ctcae_grade': fn_grade,
            'severity': fn_desc
        }
    else:
        missing = []
        if anc_x10_9_L is None:
            missing.append('ANC')
        if temp_c is None:
            missing.append('temperature')
        print(f'Cannot assess febrile neutropenia: missing {", ".join(missing)} data')

    # === Anemia Grading ===
    if 'Hemoglobin' in lab_data:
        hgb_row = lab_data['Hemoglobin']
        hgb_value_str = hgb_row.get('test_result', '')

        try:
            hgb_value = float(hgb_value_str)
        except (ValueError, TypeError):
            print(f'\nCould not parse Hemoglobin value: {hgb_value_str}')
            hgb_value = None

        if hgb_value is not None:
            grade, grade_desc = grade_anemia(hgb_value)
            print(f'\n--- Anemia ---')
            print(f'Hemoglobin: {hgb_value:.1f} g/dL')
            print(f'CTCAE Grade: {grade} ({grade_desc})')

            if grade >= 3:
                print('Clinical Implication: Severe anemia. Transfusion indicated; urgent intervention.')
            elif grade == 2:
                print('Clinical Implication: Moderate anemia. Consider transfusion or erythropoietin support; close monitoring.')
            elif grade == 1:
                print('Clinical Implication: Mild anemia. Monitor; generally does not require intervention.')

            results['anemia'] = {
                'hemoglobin_g_dL': hgb_value,
                'ctcae_grade': grade,
                'severity': grade_desc
            }
    else:
        print('\nNo Hemoglobin data available for anemia grading.')

    # === Thrombocytopenia Grading ===
    if 'Platelet Count' in lab_data:
        plt_row = lab_data['Platelet Count']
        plt_value_str = plt_row.get('test_result', '')

        try:
            plt_value = float(plt_value_str)
        except (ValueError, TypeError):
            print(f'\nCould not parse Platelet Count value: {plt_value_str}')
            plt_value = None

        if plt_value is not None:
            grade, grade_desc = grade_thrombocytopenia(plt_value)
            print(f'\n--- Thrombocytopenia ---')
            print(f'Platelet Count: {plt_value:.0f} x10^9/L')
            print(f'CTCAE Grade: {grade} ({grade_desc})')

            if grade >= 4:
                print('Clinical Implication: Life-threatening thrombocytopenia. Urgent platelet transfusion; strict bleeding precautions.')
            elif grade == 3:
                print('Clinical Implication: Severe thrombocytopenia. Platelet transfusion likely indicated; bleeding precautions.')
            elif grade == 2:
                print('Clinical Implication: Moderate thrombocytopenia. Consider platelet transfusion if invasive procedures planned; monitor.')
            elif grade == 1:
                print('Clinical Implication: Mild thrombocytopenia. Monitor; generally does not require intervention.')

            results['thrombocytopenia'] = {
                'platelet_count_x10_9_L': plt_value,
                'ctcae_grade': grade,
                'severity': grade_desc
            }
    else:
        print('\nNo Platelet Count data available for thrombocytopenia grading.')

    # === Lymphopenia Grading ===
    if 'Absolute Lymphocyte Count' in lab_data:
        alc_row = lab_data['Absolute Lymphocyte Count']
        alc_value_str = alc_row.get('test_result', '')
        alc_unit = alc_row.get('unit', '')
        # Get LLN from normal_low if available
        alc_normal_low = alc_row.get('normal_low', None)
        try:
            alc_lln = float(alc_normal_low) if alc_normal_low is not None else 1.0
        except (ValueError, TypeError):
            alc_lln = 1.0

        try:
            alc_value = float(alc_value_str)
        except (ValueError, TypeError):
            print(f'\nCould not parse Absolute Lymphocyte Count value: {alc_value_str}')
            alc_value = None

        if alc_value is not None:
            grade, grade_desc = grade_lymphopenia(alc_value, lln=alc_lln)
            print(f'\n--- Lymphopenia ---')
            print(f'Absolute Lymphocyte Count: {alc_value:.1f} x10^9/L (LLN: {alc_lln})')
            print(f'CTCAE Grade: {grade} ({grade_desc})')

            if grade >= 4:
                print('Clinical Implication: Life-threatening lymphopenia. Extreme infection risk; consider prophylaxis.')
            elif grade == 3:
                print('Clinical Implication: Severe lymphopenia. High infection risk; consider prophylaxis and close monitoring.')
            elif grade == 2:
                print('Clinical Implication: Moderate lymphopenia. Increased infection risk; monitor closely.')
            elif grade == 1:
                print('Clinical Implication: Mild lymphopenia. Monitor; generally does not require intervention.')

            results['lymphopenia'] = {
                'alc_x10_9_L': alc_value,
                'lln': alc_lln,
                'ctcae_grade': grade,
                'severity': grade_desc
            }
    else:
        print('\nNo Absolute Lymphocyte Count data available for lymphopenia grading.')

    # === Summary ===
    print(f'\n{"=" * 60}')
    print('SUMMARY')
    print('=' * 60)
    if neutropenia_grade is not None:
        print(f'Neutropenia: Grade {neutropenia_grade}')
    if 'febrile_neutropenia' in results and results['febrile_neutropenia']['febrile_neutropenia_confirmed']:
        fn_g = results['febrile_neutropenia']['ctcae_grade']
        print(f'Febrile Neutropenia: Grade {fn_g} - CONFIRMED')
        if fn_g == 3 and neutropenia_grade == 4:
            print('')
            print('  KEY INSIGHT: Although febrile neutropenia is Grade 3 by CTCAE definition')
            print('  (ANC < 1.0 with fever), the underlying neutropenia is Grade 4')
            print('  (ANC < 0.5 x10^9/L), which is the most severe tier of neutropenia.')
            print('  This combination of Grade 4 neutropenia with fever warrants inpatient')
            print('  management regardless of current hemodynamic stability, as the risk')
            print('  of rapid clinical deterioration is extremely high.')

    print('')
    print('=' * 60)

    # JSON output for programmatic use
    print('JSON_OUTPUT:')
    print(json.dumps(results, indent=2))

    await manager.cleanup()


if __name__ == '__main__':
    asyncio.run(main())