#!/usr/bin/env python3
"""
Emory Model (TIPSS) Calculator - Post-TIPS Survival Prediction

Predicts short-term mortality risk after Transjugular Intrahepatic
Portosystemic Shunt (TIPS) placement based on total bilirubin, ALT,
pre-TIPS hepatic encephalopathy, and procedural urgency.

References:
- Chalasani N et al. Gastroenterology 2000; 118(1):138-44.
- Schepke M et al. Am J Gastroenterol 2003; 98(5):1167-74.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def extract_rows_from_mcp_result(raw_result):
    """Extract data rows from MCP result format."""
    data = raw_result

    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    if isinstance(data, dict):
        if 'result' in data:
            inner = data['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner

    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict):
            if 'result' in first:
                all_rows = []
                for item in data:
                    result_inner = item.get('result', [])
                    if isinstance(result_inner, str):
                        try:
                            result_inner = json.loads(result_inner)
                        except json.JSONDecodeError:
                            result_inner = []
                    if isinstance(result_inner, list):
                        all_rows.extend(result_inner)
                return all_rows
            elif 'test_item_name' in first or 'diagnosis_name' in first or 'document_content' in first:
                return data

    return data if isinstance(data, list) else []


def parse_float_safe(val):
    """Safely parse a float from a string, returning None on failure."""
    if val is None:
        return None
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None


def extract_bilirubin(lab_data):
    """Extract the most recent total bilirubin value from lab results."""
    rows = extract_rows_from_mcp_result(lab_data)
    best = None
    best_time = None

    for row in rows:
        if not isinstance(row, dict):
            continue
        name = (row.get('test_item_name') or '').lower()
        if 'bilirubin' in name and 'total' in name:
            val = parse_float_safe(row.get('test_result'))
            if val is not None:
                report_time = row.get('report_time', '')
                if best_time is None or (report_time and report_time > best_time):
                    best = val
                    best_time = report_time
        elif 'bilirubin' in name and 'direct' not in name and 'indirect' not in name:
            val = parse_float_safe(row.get('test_result'))
            if val is not None and best is None:
                best = val
                best_time = row.get('report_time', '')

    return best


def extract_alt(lab_data):
    """Extract the most recent ALT value from lab results."""
    rows = extract_rows_from_mcp_result(lab_data)
    best = None
    best_time = None

    for row in rows:
        if not isinstance(row, dict):
            continue
        name = (row.get('test_item_name') or '').upper()
        if 'ALT' in name or 'SGPT' in name:
            val = parse_float_safe(row.get('test_result'))
            if val is not None:
                report_time = row.get('report_time', '')
                if best_time is None or (report_time and report_time > best_time):
                    best = val
                    best_time = report_time

    return best


def extract_hepatic_encephalopathy(diagnosis_data, admission_data):
    """
    Determine if pre-TIPS hepatic encephalopathy is present.
    
    Checks diagnostic records for HE diagnoses and admission records
    for clinical documentation of encephalopathy.
    """
    # Check diagnostic records
    diag_rows = extract_rows_from_mcp_result(diagnosis_data)
    for row in diag_rows:
        if not isinstance(row, dict):
            continue
        diag_name = (row.get('diagnosis_name') or '').lower()
        if 'encephalopathy' in diag_name and 'hepatic' in diag_name:
            return True
        if 'encephalopathy' in diag_name and 'liver' in diag_name:
            return True

    # Check admission records for clinical documentation
    adm_rows = extract_rows_from_mcp_result(admission_data)
    for row in adm_rows:
        if not isinstance(row, dict):
            continue
        fields_to_search = [
            row.get('document_content', '') or '',
            row.get('present_illness', '') or '',
            row.get('admission_diagnosis', '') or '',
            row.get('initial_diagnosis', '') or '',
            row.get('physical_examination', '') or '',
        ]
        combined = ' '.join(fields_to_search).lower()
        
        # Look for hepatic encephalopathy mentions
        if re.search(r'hepatic\s+encephalopathy', combined):
            return True
        if re.search(r'encephalopathy.*(?:grade|asterixis)', combined):
            return True
        if 'asterixis' in combined and 'encephalopathy' in combined:
            return True

    return False


def extract_tips_urgency(order_data, admission_data):
    """
    Determine the urgency of TIPS procedure.
    
    Checks for urgent/emergent indicators in orders and admission records.
    Returns 'Elective' or 'Urgent/Emergent'.
    """
    # Check order records for urgency flags
    order_rows = extract_rows_from_mcp_result(order_data)
    for row in order_rows:
        if not isinstance(row, dict):
            continue
        order_name = (row.get('order_name') or '').lower()
        order_advice = (row.get('order_advice') or '').lower()
        urgent_flag = (row.get('urgent_flag') or '').lower()
        
        if 'tips' in order_name or 'shunt' in order_name or 'portosystemic' in order_name:
            if urgent_flag in ['1', 'true', 'yes', 'urgent', 'emergent']:
                return 'Urgent/Emergent'
            if 'urgent' in order_name or 'emergent' in order_name or 'emergency' in order_name:
                return 'Urgent/Emergent'
            if 'urgent' in order_advice or 'emergent' in order_advice or 'emergency' in order_advice:
                return 'Urgent/Emergent'
            # If TIPS order is found but no urgency markers, it's likely elective
            if 'elective' in order_name or 'elective' in order_advice:
                return 'Elective'

    # Check admission records for urgency indicators
    adm_rows = extract_rows_from_mcp_result(admission_data)
    for row in adm_rows:
        if not isinstance(row, dict):
            continue
        doc = (row.get('document_content', '') or '').lower()
        if 'urgent tips' in doc or 'emergency tips' in doc or 'emergent tips' in doc:
            return 'Urgent/Emergent'
        if 'variceal bleed' in doc or 'active bleeding' in doc:
            # Active variceal bleeding often necessitates urgent TIPS
            return 'Urgent/Emergent'

    # Default to elective if no urgency indicators found
    return 'Elective'


def calculate_emory_score(bilirubin, alt, has_he, urgency):
    """
    Calculate the Emory Model (TIPSS) score.

    Parameters:
        bilirubin: Total bilirubin in mg/dL (float or None)
        alt: ALT in U/L (float or None)
        has_he: Boolean indicating pre-TIPS hepatic encephalopathy
        urgency: 'Elective' or 'Urgent/Emergent'

    Returns:
        tuple: (score, max_score, risk_category, details)
    """
    score = 0
    max_score = 8
    details = []

    # 1. Total Bilirubin > 3 mg/dL -> 2 points
    if bilirubin is not None:
        if bilirubin > 3:
            score += 2
            details.append(f'Total Bilirubin {bilirubin} mg/dL > 3: +2')
        else:
            details.append(f'Total Bilirubin {bilirubin} mg/dL <= 3: +0')
    else:
        details.append('Total Bilirubin: Not available (default +0)')

    # 2. ALT > 80 U/L -> 2 points
    if alt is not None:
        if alt > 80:
            score += 2
            details.append(f'ALT {alt} U/L > 80: +2')
        else:
            details.append(f'ALT {alt} U/L <= 80: +0')
    else:
        details.append('ALT: Not available (default +0)')

    # 3. Pre-TIPS Hepatic Encephalopathy (any grade) -> 2 points
    if has_he:
        score += 2
        details.append('Pre-TIPS Hepatic Encephalopathy present: +2')
    else:
        details.append('Pre-TIPS Hepatic Encephalopathy absent: +0')

    # 4. Urgency of TIPS: Urgent/Emergent -> 2 points
    if urgency == 'Urgent/Emergent':
        score += 2
        details.append('TIPS Urgency Urgent/Emergent: +2')
    else:
        details.append('TIPS Urgency Elective: +0')

    # Risk stratification
    if score <= 2:
        risk_category = 'Low'
    elif score <= 6:
        risk_category = 'Intermediate'
    else:
        risk_category = 'High'

    return score, max_score, risk_category, details


async def query_lab_results(manager, patient_id):
    """Query laboratory results for bilirubin and ALT."""
    query = f"""
    SELECT test_item_name, test_result, unit, report_time, abnormal_flag,
           reference_range, sample_name, test_report_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY report_time DESC
    """
    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': query}
    )
    return result


async def query_diagnoses(manager, patient_id):
    """Query diagnostic records for hepatic encephalopathy."""
    query = f"""
    SELECT diagnosis_name, diagnosis_code, diagnosis_seq, main_flag,
           diagnosis_class_name, diagnosis_source
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY diagnosis_time DESC
    """
    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': query}
    )
    return result


async def query_admission_records(manager, patient_id):
    """Query admission records for clinical documentation."""
    query = f"""
    SELECT document_content, present_illness, admission_diagnosis,
           initial_diagnosis, physical_examination, chief_complaints
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY admission_time DESC
    LIMIT 5
    """
    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': query}
    )
    return result


async def query_orders(manager, patient_id):
    """Query inpatient orders for TIPS-related procedures."""
    query = f"""
    SELECT order_name, order_type, order_class, urgent_flag,
           order_advice, procedure_name, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY order_begin_time DESC
    """
    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': query}
    )
    return result


async def main(patient_id):
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query all required data
        lab_result = await query_lab_results(manager, patient_id)
        diag_result = await query_diagnoses(manager, patient_id)
        admit_result = await query_admission_records(manager, patient_id)
        order_result = await query_orders(manager, patient_id)

        # Extract clinical variables
        bilirubin = extract_bilirubin(lab_result)
        alt = extract_alt(lab_result)
        has_he = extract_hepatic_encephalopathy(diag_result, admit_result)
        urgency = extract_tips_urgency(order_result, admit_result)

        # Validate required data
        missing = []
        if bilirubin is None:
            missing.append('Total Bilirubin')
        if alt is None:
            missing.append('ALT')

        if missing:
            print(f'WARNING: Missing laboratory data for patient {patient_id}:')
            for m in missing:
                print(f'  - Missing: {m}')
            print('Proceeding with available data (missing items scored as 0 points)...')
            print()

        # Calculate Emory score
        score, max_score, risk_category, details = calculate_emory_score(
            bilirubin, alt, has_he, urgency
        )

        # Output results
        print()
        print('=' * 65)
        print('EMORY MODEL (TIPSS) - Post-TIPS Survival Prediction')
        print('=' * 65)
        print(f'Patient ID:                      {patient_id}')
        bili_str = f'{bilirubin} mg/dL' if bilirubin is not None else 'Not available'
        alt_str = f'{alt} U/L' if alt is not None else 'Not available'
        print(f'Total Bilirubin:                 {bili_str}')
        print(f'ALT:                             {alt_str}')
        print(f'Pre-TIPS Hepatic Encephalopathy: {"Yes" if has_he else "No"}')
        print(f'TIPS Urgency:                    {urgency}')
        print('-' * 65)
        print('Scoring Breakdown:')
        for detail in details:
            print(f'  {detail}')
        print('-' * 65)
        print(f'Emory Score:                     {score}/{max_score}')
        print(f'Short-term Mortality Risk:       {risk_category}')
        print('=' * 65)

        # Interpretation guidance
        print()
        print('Clinical Interpretation:')
        if score <= 2:
            print('  - Low post-TIPS mortality risk.')
            print('  - Acceptable expected survival after TIPS placement.')
            print('  - TIPS is a reasonable therapeutic option.')
            print('  - Proceed with interventional radiology consultation.')
        elif score <= 6:
            print('  - Intermediate post-TIPS mortality risk.')
            print('  - Moderately increased risk of post-procedural death.')
            print('  - TIPS may be considered with caution.')
            print('  - Optimize medical management before procedure if possible.')
            print('  - Consider continued medical management and serial paracenteses.')
        else:
            print('  - High post-TIPS mortality risk.')
            print('  - Substantial risk of post-procedural mortality.')
            print('  - TIPS is generally not recommended in this setting.')
            print('  - Continue medical management and serial paracenteses.')
            print('  - If TIPS deemed necessary, ensure careful monitoring and')
            print('    discuss high-risk nature with patient and family.')

        # Output as JSON
        result = {
            'patient_id': patient_id,
            'total_bilirubin_mg_dL': bilirubin,
            'alt_u_L': alt,
            'pre_tips_hepatic_encephalopathy': has_he,
            'tips_urgency': urgency,
            'emory_score': score,
            'emory_max_score': max_score,
            'mortality_risk': risk_category
        }
        print()
        print('JSON Output:')
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Emory Model (TIPSS) - Post-TIPS Survival Prediction')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
