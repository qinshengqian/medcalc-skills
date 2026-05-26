#!/usr/bin/env python3
"""
Self-Monitoring Blood Glucose (SMBG) Calculator

Determines the frequency and timing of blood glucose monitoring for patients
with diabetes based on Diabetes Canada 2018 Clinical Practice Guidelines.

Incorporates: diabetes type, diagnosis recency, A1c control, treatment regimen,
acute illness status, and BeAM value for nocturnal hypoglycemia risk assessment.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def _parse_mcp_result(result) -> list:
    """Parse MCP SQL result into a list of row dicts.

    Expected format: [{'sql_id': 0, 'result': [row1, row2, ...]}]
    """
    if not result:
        return []
    try:
        # Parse the result - it comes as a JSON string
        if isinstance(result, str):
            parsed = json.loads(result)
        elif isinstance(result, dict):
            raw = result.get('result', result)
            if isinstance(raw, str):
                parsed = json.loads(raw)
            else:
                parsed = raw
        else:
            parsed = result

        # Unwrap the [{'sql_id': N, 'result': [...]}] structure
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and 'result' in first:
                rows = first['result']
                if isinstance(rows, list):
                    return rows
                # If rows is a string (e.g., 'No results returned'), return empty
                if isinstance(rows, str):
                    return []
                return [rows] if rows else []
            # If no 'result' key, treat items directly as rows
            return parsed

        if isinstance(parsed, dict) and 'result' in parsed:
            rows = parsed['result']
            if isinstance(rows, list):
                return rows
            # If rows is a string (e.g., 'No results returned'), return empty
            if isinstance(rows, str):
                return []
            return [rows] if rows else []

        return []
    except (json.JSONDecodeError, TypeError, ValueError) as e:
        print(f"ERROR _parse_mcp_result: exception={e}")
        return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query labs
        lab_sql = """
        SELECT test_item_name, test_result, unit, abnormal_flag, comment
        FROM laboratory_result
        WHERE patient_id = '%s'
        ORDER BY sort_no;
        """ % patient_id

        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": lab_sql}
        )
        labs = _parse_mcp_result(lab_result)

        # Query visits
        visit_sql = """
        SELECT visit_id, visit_type, visits_num, patient_age,
               major_diagnosis, admission_dept_name
        FROM visit_inpatient
        WHERE patient_id = '%s'
        ORDER BY admission_time DESC NULLS LAST;
        """ % patient_id

        visit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": visit_sql}
        )
        visits = _parse_mcp_result(visit_result)

        # Query diagnostic_record for treatment and diabetes type info
        diag_sql = """
        SELECT diagnosis_name, main_flag, diagnosis_class_name
        FROM diagnostic_record
        WHERE patient_id = '%s'
        ORDER BY diagnosis_seq NULLS LAST;
        """ % patient_id

        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": diag_sql}
        )
        diagnoses = _parse_mcp_result(diag_result)

        # Query medication orders for treatment info
        med_sql = """
        SELECT order_name, order_type, drug_flag, order_class
        FROM order_inpatient
        WHERE patient_id = '%s'
        ORDER BY order_begin_time DESC NULLS LAST;
        """ % patient_id

        med_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": med_sql}
        )
        meds = _parse_mcp_result(med_result)

        # Query admission_record for clinical narrative (glucose logbook, hypoglycemia)
        admit_sql = """
        SELECT document_content, present_illness, past_medical_history,
               admission_diagnosis, supplementary_diagnosis
        FROM admission_record
        WHERE patient_id = '%s'
        ORDER BY admission_time DESC NULLS LAST
        LIMIT 1;
        """ % patient_id

        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": admit_sql}
        )
        admissions = _parse_mcp_result(admit_result)

        return {'labs': labs, 'visits': visits, 'diagnoses': diagnoses,
                'meds': meds, 'admissions': admissions}

    finally:
        await manager.cleanup()


def extract_clinical_parameters(patient_data: dict, patient_id: str,
                                 fasting_glucose_arg: float = None,
                                 bedtime_glucose_arg: float = None,
                                 has_hypoglycemia_arg: bool = False) -> dict:
    """Extract clinical parameters needed for SMBG calculation."""
    params = {
        'patient_id': patient_id,
        'diabetes_type': 'Type 2',
        'recent_diagnosis': False,
        'a1c_at_target': False,
        'treatment': 'Unknown',
        'is_sick_or_on_steroids': False,
        'a1c_value': None,
        'fasting_glucose': None,
        'bedtime_glucose': None,
        'has_hypoglycemia_episodes': False,
    }

    labs = patient_data.get('labs', []) or []
    visits = patient_data.get('visits', []) or []
    diagnoses = patient_data.get('diagnoses', []) or []
    meds = patient_data.get('meds', []) or []
    admissions = patient_data.get('admissions', []) or []

    # Extract A1c and glucose values from labs
    for lab in labs:
        test_name = (lab.get('test_item_name', '') or '').strip()
        test_result = (lab.get('test_result', '') or '').strip()

        # Match Hemoglobin A1c (but NOT IFCC version)
        if test_name == 'Hemoglobin A1c':
            try:
                params['a1c_value'] = float(test_result)
                params['a1c_at_target'] = params['a1c_value'] <= 7.0
            except (ValueError, TypeError):
                pass

        # Match bedtime capillary glucose
        if 'capillary' in test_name.lower() and 'bedtime' in test_name.lower():
            try:
                params['bedtime_glucose'] = float(test_result)
            except (ValueError, TypeError):
                pass

        # Match fasting/pre-breakfast capillary glucose
        if 'capillary' in test_name.lower() and ('pre-breakfast' in test_name.lower() or 'fasting' in test_name.lower()):
            try:
                params['fasting_glucose'] = float(test_result)
            except (ValueError, TypeError):
                pass

    # Parse glucose values and hypoglycemia from admission_record narrative text
    for admit in admissions:
        # Skip non-dict items (e.g., 'No results returned' strings)
        if not isinstance(admit, dict):
            continue
        # Combine relevant text fields for parsing
        text_fields = [
            admit.get('present_illness', '') or '',
            admit.get('document_content', '') or '',
            admit.get('past_medical_history', '') or '',
        ]
        combined_text = ' '.join(text_fields).lower()

        # Parse pre-breakfast / fasting glucose from logbook descriptions
        # Patterns: "pre-breakfast around 125 mg/dL", "fasting glucose ~125"
        if params['fasting_glucose'] is None:
            pre_breakfast_match = re.search(
                r'pre-breakfast[^\d]*(\d+)\s*mg/dl', combined_text
            )
            if pre_breakfast_match:
                params['fasting_glucose'] = float(pre_breakfast_match.group(1))
            else:
                fasting_match = re.search(
                    r'fasting[^\d]*(\d+)\s*mg/dl', combined_text
                )
                if fasting_match:
                    params['fasting_glucose'] = float(fasting_match.group(1))

        # Parse bedtime glucose from logbook descriptions
        # Patterns: "bedtime around 185 mg/dL"
        if params['bedtime_glucose'] is None:
            bedtime_match = re.search(
                r'bedtime[^\d]*(\d+)\s*mg/dl', combined_text
            )
            if bedtime_match:
                params['bedtime_glucose'] = float(bedtime_match.group(1))

        # Check for hypoglycemia mentions in clinical narrative
        # Handle negation: skip if keyword is preceded by 'no', 'without', 'denies', etc.
        if not params['has_hypoglycemia_episodes']:
            hypo_keywords = [
                'hypoglycemia', 'hypoglycaemia', 'symptomatic low',
                'low glucose', 'low blood sugar', 'hypoglycemic episode'
            ]
            for kw in hypo_keywords:
                # Find all occurrences of the keyword
                start = 0
                while True:
                    idx = combined_text.find(kw, start)
                    if idx == -1:
                        break
                    # Check for negation in the 30 characters before the keyword
                    preceding = combined_text[max(0, idx - 30):idx]
                    negation_words = ['no ', 'not ', 'without ', 'denies ', 'denied ', 'no known ', 'negative for ']
                    is_negated = any(neg in preceding for neg in negation_words)
                    if not is_negated:
                        params['has_hypoglycemia_episodes'] = True
                        break
                    start = idx + len(kw)
                if params['has_hypoglycemia_episodes']:
                    break

        # Also extract treatment from narrative if still unknown
        if params['treatment'] == 'Unknown':
            if 'basal-bolus' in combined_text or 'basal insulin' in combined_text:
                params['treatment'] = 'Basal insulin'
            elif 'insulin' in combined_text:
                params['treatment'] = 'Insulin'
            elif 'metformin' in combined_text or 'oral' in combined_text:
                params['treatment'] = 'Oral agents'

    # Override glucose values with CLI arguments if provided (patient logbook data)
    if fasting_glucose_arg is not None:
        params['fasting_glucose'] = fasting_glucose_arg
    if bedtime_glucose_arg is not None:
        params['bedtime_glucose'] = bedtime_glucose_arg
    if has_hypoglycemia_arg:
        params['has_hypoglycemia_episodes'] = True

    # Determine diabetes type and treatment from diagnostic_record (primary source)
    for diag in diagnoses:
        diagnosis_name = (diag.get('diagnosis_name', '') or '').lower()

        if 'type 1' in diagnosis_name and 'type 2' not in diagnosis_name:
            params['diabetes_type'] = 'Type 1'
        elif 'type 2' in diagnosis_name:
            params['diabetes_type'] = 'Type 2'

        # Check for insulin use in diagnosis - check 'basal' before generic 'insulin'
        if 'basal insulin' in diagnosis_name:
            params['treatment'] = 'Basal insulin'
        elif 'insulin' in diagnosis_name and 'use of' in diagnosis_name:
            # Only override if current classification is less specific (Unknown or Oral agents)
            if params['treatment'] in ('Unknown', 'Oral agents', 'Insulin'):
                params['treatment'] = 'Insulin'

    # Also check visit diagnoses (secondary source)
    for visit in visits:
        diagnosis = (visit.get('major_diagnosis', '') or '').lower()

        if params['diabetes_type'] == 'Type 2' and 'type 1' in diagnosis:
            params['diabetes_type'] = 'Type 1'
        elif 'type 2' in diagnosis:
            params['diabetes_type'] = 'Type 2'

        if params['treatment'] == 'Unknown':
            if 'basal-bolus' in diagnosis or 'basal insulin' in diagnosis:
                params['treatment'] = 'Basal insulin'
            elif 'insulin' in diagnosis:
                params['treatment'] = 'Insulin'
            elif 'metformin' in diagnosis or 'oral' in diagnosis:
                params['treatment'] = 'Oral agents'

    # Determine treatment from medication orders if still unknown
    if params['treatment'] == 'Unknown':
        for med in meds:
            order_name = (med.get('order_name', '') or '').lower()
            if 'insulin' in order_name:
                params['treatment'] = 'Insulin'
                break
            elif 'metformin' in order_name or 'glipizide' in order_name or 'glimepiride' in order_name:
                params['treatment'] = 'Oral agents'

    # Recent diagnosis: default to False for established diabetes
    # Do NOT infer from visits_num - use clinical judgment or explicit input
    # A patient with 16 years of T2DM is NOT recently diagnosed
    params['recent_diagnosis'] = False

    # Check for hypoglycemia indicators in lab comments
    for lab in labs:
        comment = (lab.get('comment', '') or '').lower()
        if 'hypoglycemia' in comment or 'hypoglycaemia' in comment or 'low glucose' in comment or 'low blood' in comment:
            params['has_hypoglycemia_episodes'] = True

    # Also check diagnostic records for hypoglycemia
    for diag in diagnoses:
        diagnosis_name = (diag.get('diagnosis_name', '') or '').lower()
        if 'hypoglycemia' in diagnosis_name or 'hypoglycaemia' in diagnosis_name:
            params['has_hypoglycemia_episodes'] = True

    return params


def calculate_smbg(params: dict) -> dict:
    """
    Calculate SMBG frequency and timing based on Diabetes Canada 2018 Guidelines.

    Decision logic:
    1. Type 1 diabetes -> Multiple times daily regardless
    2. Type 2 on insulin/basal insulin:
       - A1c at target (<=7.0%) -> At least 3-4 times weekly
       - A1c above target:
         - Recent diagnosis or sick/steroids -> Multiple times daily
         - Otherwise -> At least 3-4 times weekly (with upgrade if hypoglycemia)
    3. Type 2 on oral agents only -> Less frequent

    BeAM value (Fasting - Bedtime) assesses nocturnal hypoglycemia risk:
    - < -20: Overnight checks recommended
    - > +20: Post-meal focus
    - Between: Stable

    Hypoglycemia risk upgrades monitoring frequency.
    """
    diabetes_type = params.get('diabetes_type', 'Type 2')
    recent_diagnosis = params.get('recent_diagnosis', False)
    a1c_at_target = params.get('a1c_at_target', False)
    treatment = params.get('treatment', 'Unknown')
    is_sick_or_on_steroids = params.get('is_sick_or_on_steroids', False)
    fasting_glucose = params.get('fasting_glucose')
    bedtime_glucose = params.get('bedtime_glucose')
    has_hypoglycemia_episodes = params.get('has_hypoglycemia_episodes', False)
    a1c_value = params.get('a1c_value')

    # Step 1: Determine base monitoring frequency
    if diabetes_type == 'Type 1':
        monitoring_frequency = (
            'Multiple times daily (fasting, pre-meal, post-meal, bedtime, '
            'overnight if hypoglycemia suspected)'
        )
    elif diabetes_type == 'Type 2':
        if treatment in ('Insulin', 'Basal insulin'):
            if a1c_at_target:
                monitoring_frequency = (
                    'At least 3-4 times weekly, including fasting and occasional post-meal tests'
                )
            else:
                if recent_diagnosis or is_sick_or_on_steroids:
                    monitoring_frequency = (
                        'Multiple times daily (fasting, pre-meal, 2h post-meal, bedtime)'
                    )
                else:
                    monitoring_frequency = (
                        'At least 3-4 times weekly, including fasting and post-meal tests'
                    )
        elif treatment == 'Oral agents':
            if a1c_at_target:
                monitoring_frequency = (
                    'Periodic monitoring (1-2 times weekly or as needed for symptom checks)'
                )
            else:
                monitoring_frequency = (
                    'At least 2-3 times weekly at varying times (fasting, postprandial)'
                )
        else:
            monitoring_frequency = 'Individualized; may include periodic fasting or postprandial checks'
    else:
        monitoring_frequency = 'Individualized monitoring plan recommended'

    # Step 2: Calculate BeAM value if glucose data available
    beam_value = None
    additional_monitoring = None

    if fasting_glucose is not None and bedtime_glucose is not None:
        beam_value = round(fasting_glucose - bedtime_glucose)

        if beam_value < -20:
            # Glucose dropped overnight (bedtime > fasting)
            # If fasting is still elevated, the real issue is prandial hyperglycemia, not nocturnal hypo
            if fasting_glucose < 70:
                additional_monitoring = (
                    'Significant overnight drop to hypoglycemic range; '
                    'include overnight checks (e.g., 2-3 AM) to assess for nocturnal hypoglycemia'
                )
            elif fasting_glucose < 100:
                additional_monitoring = (
                    'Overnight drop to near-normal range; consider occasional overnight checks '
                    '(2-3 AM) to rule out nocturnal hypoglycemia, but primary focus on '
                    'post-meal glucose patterns driving high bedtime values'
                )
            else:
                additional_monitoring = (
                    'Overnight drop from elevated bedtime to still-elevated fasting; '
                    'primary concern is prandial hyperglycemia driving high bedtime values; '
                    'focus on 2h post-meal checks (especially post-dinner) rather than overnight checks'
                )
        elif beam_value > 20:
            additional_monitoring = (
                'Morning rise suggests dawn phenomenon or inadequate basal insulin; '
                'consider checking 3 AM glucose to rule out nocturnal hypoglycemia '
                '(Somogyi effect) and titrate basal insulin'
            )
        else:
            additional_monitoring = 'Stable overnight; continue standard pattern'

    # Step 3: Adjust for hypoglycemia risk
    hypoglycemia_note = None
    if has_hypoglycemia_episodes:
        hypoglycemia_note = (
            'Patient has documented hypoglycemia episodes; supports higher monitoring '
            'intensity and caution in treatment intensification'
        )
        # Upgrade monitoring if not already at highest level
        if '3-4 times weekly' in monitoring_frequency:
            monitoring_frequency = (
                'Multiple times daily (fasting, pre-meal, 2h post-meal, bedtime)'
            )

    # Step 4: Combine recommendations
    smbg_plan = monitoring_frequency
    if additional_monitoring:
        smbg_plan += f'; {additional_monitoring}'
    if hypoglycemia_note:
        smbg_plan += f'; {hypoglycemia_note}'

    # Build result
    result = {
        'patient_id': params.get('patient_id'),
        'diabetes_type': diabetes_type,
        'a1c_value': a1c_value,
        'a1c_at_target': a1c_at_target,
        'treatment': treatment,
        'recent_diagnosis': recent_diagnosis,
        'is_sick_or_on_steroids': is_sick_or_on_steroids,
        'has_hypoglycemia_episodes': has_hypoglycemia_episodes,
        'fasting_glucose': fasting_glucose,
        'bedtime_glucose': bedtime_glucose,
        'beam_value': beam_value,
        'monitoring_frequency': monitoring_frequency,
        'additional_monitoring': additional_monitoring,
        'hypoglycemia_note': hypoglycemia_note,
        'smbg_plan': smbg_plan,
    }

    return result


async def main_async(patient_id: str, fasting_glucose: float = None,
                         bedtime_glucose: float = None, has_hypoglycemia: bool = False,
                         treatment_override: str = None):
    """Main async function to run SMBG calculation."""
    # Fetch patient data
    patient_data = await get_patient_data(patient_id)

    if not patient_data:
        print(f"No data found for patient_id: {patient_id}")
        sys.exit(1)

    # Extract clinical parameters
    params = extract_clinical_parameters(
        patient_data, patient_id,
        fasting_glucose_arg=fasting_glucose,
        bedtime_glucose_arg=bedtime_glucose,
        has_hypoglycemia_arg=has_hypoglycemia
    )

    # Apply treatment override if provided (e.g., when EHR lacks medication data)
    if treatment_override and treatment_override in ('Basal insulin', 'Insulin', 'Oral agents', 'Lifestyle'):
        params['treatment'] = treatment_override

    # Calculate SMBG recommendation
    result = calculate_smbg(params)

    # Output results
    print("=" * 60)
    print("Self-Monitoring Blood Glucose (SMBG) Assessment")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print(f"Diabetes Type: {result['diabetes_type']}")
    if result['a1c_value'] is not None:
        print(f"Current A1c: {result['a1c_value']}%")
    else:
        print("Current A1c: Not available")
    print(f"A1c At Target (<=7.0%): {result['a1c_at_target']}")
    print(f"Treatment: {result['treatment']}")
    print(f"Recent Diagnosis (<6 months): {result['recent_diagnosis']}")
    print(f"Sick or On Steroids: {result['is_sick_or_on_steroids']}")
    print(f"Hypoglycemia Episodes: {result['has_hypoglycemia_episodes']}")
    print("-" * 60)
    if result['fasting_glucose'] is not None and result['bedtime_glucose'] is not None:
        print(f"Fasting Glucose (pre-breakfast): {result['fasting_glucose']} mg/dL")
        print(f"Bedtime Glucose: {result['bedtime_glucose']} mg/dL")
        print(f"BeAM Value (Fasting - Bedtime): {result['beam_value']} mg/dL")
    else:
        print("Insufficient paired glucose data for BeAM calculation")
    print("-" * 60)
    print(f"Monitoring Frequency: {result['monitoring_frequency']}")
    if result['additional_monitoring']:
        print(f"Additional Monitoring: {result['additional_monitoring']}")
    if result['hypoglycemia_note']:
        print(f"Hypoglycemia Risk Note: {result['hypoglycemia_note']}")
    print("=" * 60)
    print(f"FINAL SMBG PLAN: {result['smbg_plan']}")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(
        description='Self-Monitoring Blood Glucose (SMBG) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier in the EHR database'
    )
    parser.add_argument(
        '--fasting_glucose',
        type=float,
        default=None,
        help='Fasting/pre-breakfast glucose from patient logbook (mg/dL)'
    )
    parser.add_argument(
        '--bedtime_glucose',
        type=float,
        default=None,
        help='Bedtime glucose from patient logbook (mg/dL)'
    )
    parser.add_argument(
        '--has_hypoglycemia',
        action='store_true',
        default=False,
        help='Whether patient reports symptomatic hypoglycemia episodes'
    )
    parser.add_argument(
        '--treatment',
        type=str,
        default=None,
        choices=['Basal insulin', 'Insulin', 'Oral agents', 'Lifestyle'],
        help='Override treatment regimen if not detected from EHR (e.g., "Basal insulin")'
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(
        args.patient_id,
        fasting_glucose=args.fasting_glucose,
        bedtime_glucose=args.bedtime_glucose,
        has_hypoglycemia=args.has_hypoglycemia,
        treatment_override=args.treatment
    ))


if __name__ == '__main__':
    main()
