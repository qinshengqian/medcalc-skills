#!/usr/bin/env python3
"""
Direct-Acting Oral Anticoagulants (DOAC) Score Calculator

Predicts bleeding risk in patients with atrial fibrillation on DOACs.
Developed by Aggarwal et al. (2023), Circulation.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


def unwrap_mcp_result(result):
    """Unwrap MCP result to get the actual data list."""
    data = result
    # If it's a string, try to parse as JSON
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return []
    # If it's a dict with 'result' key, unwrap
    if isinstance(data, dict) and 'result' in data:
        inner = data['result']
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        data = inner
    # MCP may return a list containing dicts with 'sql_id' and 'result' keys
    if isinstance(data, list):
        # Check if the list wraps sql_id/result dicts
        if len(data) == 1 and isinstance(data[0], dict) and 'result' in data[0]:
            inner = data[0]['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(inner, list):
                return inner
        # Otherwise, check if items are sql_id/result dicts and merge
        if all(isinstance(item, dict) and 'result' in item for item in data):
            merged = []
            for item in data:
                inner = item['result']
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        continue
                if isinstance(inner, list):
                    merged.extend(inner)
            return merged
        # Already a flat list of data rows
        return data
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch examination report (age, medical history)
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, patient_age, medical_history, clinic_diag_name
                    FROM examination_report
                    WHERE patient_id = '{patient_id}'
                    ORDER BY report_time DESC LIMIT 1"""
        }
    )

    # Fetch visit_inpatient for age (fallback)
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_age, patient_age_unit
                    FROM visit_inpatient
                    WHERE patient_id = '{patient_id}'
                    ORDER BY admission_time DESC LIMIT 1"""
        }
    )

    # Fetch vital signs (height, weight)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, height, weight
                    FROM vital_signs
                    WHERE patient_id = '{patient_id}'
                    ORDER BY measure_time DESC LIMIT 1"""
        }
    )

    # Fetch lab values (eGFR, liver function)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, abnormal_flag
                    FROM laboratory_result
                    WHERE patient_id = '{patient_id}'
                      AND (test_item_name IN ('eGFR', 'AST', 'ALT', 'ALP', 'Total Bilirubin',
                                             'Creatinine', 'Hemoglobin', 'Platelet Count')
                           OR test_item_name ILIKE 'eGFR%')
                    ORDER BY report_time DESC"""
        }
    )

    # Fetch diagnoses
    diagnoses_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_code, main_flag
                    FROM diagnostic_record
                    WHERE patient_id = '{patient_id}'
                      AND is_valid IS DISTINCT FROM FALSE"""
        }
    )

    # Fetch medication orders
    orders_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, order_class, drug_flag, order_state_name
                    FROM order_inpatient
                    WHERE patient_id = '{patient_id}'
                      AND is_valid IS DISTINCT FROM FALSE"""
        }
    )

    await manager.cleanup()

    exams_data = unwrap_mcp_result(exams_result)
    visit_data = unwrap_mcp_result(visit_result)
    vitals_data = unwrap_mcp_result(vitals_result)
    labs_data = unwrap_mcp_result(labs_result)
    diagnoses_data = unwrap_mcp_result(diagnoses_result)
    orders_data = unwrap_mcp_result(orders_result)

    data = {
        'exams': exams_data,
        'visit': visit_data,
        'vitals': vitals_data,
        'labs': labs_data,
        'diagnoses': diagnoses_data,
        'orders': orders_data,
    }

    return data


def extract_parameters(data: dict) -> dict:
    """Extract DOAC Score parameters from fetched EHR data."""
    params = {
        'age': None,
        'egfr': None,
        'bmi': None,
        'underweight': False,
        'stroke_tia_embolism': False,
        'diabetes': False,
        'hypertension': False,
        'antiplatelet_use': 'none',
        'nsaid_use': False,
        'bleeding_history': False,
        'liver_disease': False
    }

    # Extract age from examination report first, then visit_inpatient as fallback
    exams = data.get('exams', [])
    for exam in exams:
        if isinstance(exam, dict) and exam.get('patient_age') is not None:
            try:
                params['age'] = int(exam['patient_age'])
                break
            except (ValueError, TypeError):
                pass

    # Fallback: get age from visit_inpatient
    if params['age'] is None:
        visit = data.get('visit', [])
        for v in visit:
            if isinstance(v, dict) and v.get('patient_age') is not None:
                try:
                    age_val = int(v['patient_age'])
                    age_unit = (v.get('patient_age_unit') or '').lower()
                    if 'year' in age_unit or age_unit == '':
                        params['age'] = age_val
                    elif 'month' in age_unit:
                        params['age'] = 0  # infant
                    elif 'day' in age_unit:
                        params['age'] = 0  # newborn
                    break
                except (ValueError, TypeError):
                    pass

    # Extract height and weight from vitals
    vitals = data.get('vitals', [])
    for v in vitals:
        if isinstance(v, dict):
            height = v.get('height')
            weight = v.get('weight')
            if height and weight:
                try:
                    h = float(height)
                    w = float(weight)
                    if h > 0:
                        params['bmi'] = w / (h / 100) ** 2
                        params['underweight'] = params['bmi'] < 18.5
                except (ValueError, TypeError, ZeroDivisionError):
                    pass
            break

    # Extract lab values - use the most recent eGFR
    labs = data.get('labs', [])
    egfr_found = False
    for lab in labs:
        if isinstance(lab, dict):
            item_name = lab.get('test_item_name', '')
            result_val = lab.get('test_result')
            if item_name.upper().startswith('EGFR') and result_val and not egfr_found:
                try:
                    params['egfr'] = float(result_val)
                    egfr_found = True
                except (ValueError, TypeError):
                    pass

    # Extract diagnoses
    nsaid_found = False
    diagnoses = data.get('diagnoses', [])
    for diag in diagnoses:
        if isinstance(diag, dict):
            diag_name = (diag.get('diagnosis_name', '') or '').lower()
            diag_code = (diag.get('diagnosis_code', '') or '').upper()

            # Stroke/TIA/embolism (use word-boundary-aware matching to avoid 'tia' matching 'Essential')
            import re
            if any(re.search(r'\b' + re.escape(kw) + r'\b', diag_name) for kw in ['stroke', 'tia', 'transient ischemic', 'cerebrovascular']):
                params['stroke_tia_embolism'] = True
            if diag_code.startswith('I63') or diag_code.startswith('I64') or diag_code.startswith('G45'):
                params['stroke_tia_embolism'] = True
            # Systemic embolism (arterial, e.g. from AF) — NOT VTE/PE/DVT
            # The DOAC Score's 'embolism' refers to arterial systemic embolism
            if 'systemic embolism' in diag_name:
                params['stroke_tia_embolism'] = True
            if diag_code.startswith('I74'):  # Arterial embolism and thrombosis
                params['stroke_tia_embolism'] = True

            # Diabetes
            if 'diabetes' in diag_name or diag_code.startswith('E1'):
                params['diabetes'] = True

            # Hypertension
            if 'hypertension' in diag_name or diag_code.startswith('I1'):
                params['hypertension'] = True

            # Bleeding history
            if any(kw in diag_name for kw in ['bleeding', 'hemorrhage', 'haemorrhage']):
                params['bleeding_history'] = True

            # Liver disease
            if any(kw in diag_name for kw in ['liver disease', 'cirrhosis', 'hepatic failure']):
                params['liver_disease'] = True

            # NSAID use (from diagnosis, e.g. Z79.1)
            if 'nsaid' in diag_name or diag_code == 'Z79.1':
                nsaid_found = True

    # Extract medication orders for antiplatelet/NSAID use
    orders = data.get('orders', [])
    aspirin_found = False
    other_antiplatelet_found = False

    for order in orders:
        if isinstance(order, dict):
            order_name = (order.get('order_name', '') or '').lower()
            order_class = (order.get('order_class', '') or '').lower()
            drug_flag = (order.get('drug_flag', '') or '').lower()

            # Check if this is a medication order
            is_med = ('medication' in order_class or drug_flag == 'true' or drug_flag == '1')

            # Aspirin
            if 'aspirin' in order_name or 'asa' in order_name:
                aspirin_found = True

            # Other antiplatelets
            if any(name in order_name for name in ['clopidogrel', 'ticagrelor', 'prasugrel', 'plavix', 'effient', 'brilinta']):
                other_antiplatelet_found = True

            # NSAIDs
            if any(name in order_name for name in ['ibuprofen', 'naproxen', 'ketorolac', 'diclofenac', 'celecoxib', 'meloxicam', 'indomethacin']):
                nsaid_found = True

    # Determine antiplatelet category
    if aspirin_found and other_antiplatelet_found:
        params['antiplatelet_use'] = 'dual'
    elif aspirin_found:
        params['antiplatelet_use'] = 'aspirin'
    elif other_antiplatelet_found:
        params['antiplatelet_use'] = 'aspirin'
    else:
        params['antiplatelet_use'] = 'none'

    # Also check medical_history from examination report for NSAID use
    if not nsaid_found:
        nsaid_keywords = ['nsaid', 'ibuprofen', 'naproxen', 'ketorolac', 'diclofenac',
                          'celecoxib', 'meloxicam', 'indomethacin', 'advil', 'motrin',
                          'aleve', 'voltaren', 'mobic', 'toradol']
        for exam in data.get('exams', []):
            if isinstance(exam, dict):
                med_hist = (exam.get('medical_history', '') or '').lower()
                if any(kw in med_hist for kw in nsaid_keywords):
                    nsaid_found = True
                    break

    params['nsaid_use'] = nsaid_found

    return params


def calculate_doac_score(params: dict) -> dict:
    """Calculate the DOAC Score based on extracted parameters."""
    score = 0
    details = []

    # Age (years)
    age = params.get('age') or 0
    if age >= 80:
        age_pts = 5
    elif 75 <= age <= 79:
        age_pts = 4
    elif 70 <= age <= 74:
        age_pts = 3
    elif 65 <= age <= 69:
        age_pts = 2
    else:
        age_pts = 0
    score += age_pts
    details.append(f"Age {age} years: +{age_pts}")

    # eGFR (mL/min)
    egfr = params.get('egfr')
    if egfr is not None:
        if egfr > 60:
            egfr_pts = 0
        elif 30 <= egfr <= 60:
            egfr_pts = 1
        else:
            egfr_pts = 2
        score += egfr_pts
        details.append(f"eGFR {egfr} mL/min: +{egfr_pts}")
    else:
        details.append("eGFR: not available (assuming 0 pts)")

    # Underweight (BMI < 18.5)
    if params.get('underweight', False):
        score += 1
        bmi_val = params.get('bmi')
        details.append(f"Underweight (BMI {bmi_val:.1f}): +1")
    else:
        bmi_val = params.get('bmi')
        bmi_display = f"{bmi_val:.1f}" if bmi_val else "N/A"
        details.append(f"Not underweight (BMI {bmi_display}): +0")

    # Stroke/TIA/embolism history
    if params.get('stroke_tia_embolism', False):
        score += 1
        details.append("Stroke/TIA/embolism history: +1")
    else:
        details.append("No stroke/TIA/embolism history: +0")

    # Diabetes
    if params.get('diabetes', False):
        score += 1
        details.append("Diabetes: +1")
    else:
        details.append("No diabetes: +0")

    # Hypertension
    if params.get('hypertension', False):
        score += 1
        details.append("Hypertension: +1")
    else:
        details.append("No hypertension: +0")

    # Antiplatelet use
    antiplatelet = params.get('antiplatelet_use', 'none')
    if antiplatelet == 'dual':
        apt_pts = 3
    elif antiplatelet == 'aspirin':
        apt_pts = 2
    else:
        apt_pts = 0
    score += apt_pts
    details.append(f"Antiplatelet use ({antiplatelet}): +{apt_pts}")

    # NSAID use
    if params.get('nsaid_use', False):
        score += 1
        details.append("NSAID use: +1")
    else:
        details.append("No NSAID use: +0")

    # Bleeding history
    if params.get('bleeding_history', False):
        score += 3
        details.append("Bleeding history: +3")
    else:
        details.append("No bleeding history: +0")

    # Liver disease
    if params.get('liver_disease', False):
        score += 2
        details.append("Liver disease: +2")
    else:
        details.append("No liver disease: +0")

    # Risk category
    if score <= 7:
        risk_category = "Low to Moderate Risk"
    elif 8 <= score <= 9:
        risk_category = "High Risk"
    else:
        risk_category = "Very High Risk"

    return {
        'doac_score': score,
        'risk_category': risk_category,
        'details': details,
        'parameters': params
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Direct-Acting Oral Anticoagulants (DOAC) Score Calculator"
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()

    print("=" * 60)
    print("DOAC Score Calculator")
    print(f"Patient ID: {args.patient_id}")
    print("=" * 60)

    # Fetch patient data
    print("\nFetching patient data from EHR...")
    data = await fetch_patient_data(args.patient_id)

    # Debug: show data types
    for k, v in data.items():
        print(f"  {k}: {len(v) if isinstance(v, list) else 'N/A'} records fetched")

    # Extract parameters
    print("\nExtracting clinical parameters...")
    params = extract_parameters(data)

    print(f"  Age: {params.get('age', 'N/A')} years")
    print(f"  eGFR: {params.get('egfr', 'N/A')} mL/min")
    bmi_val = params.get('bmi')
    bmi_display = f"{bmi_val:.1f}" if bmi_val else "N/A"
    print(f"  BMI: {bmi_display} kg/m²")
    print(f"  Underweight: {params.get('underweight', False)}")
    print(f"  Stroke/TIA/Embolism: {params.get('stroke_tia_embolism', False)}")
    print(f"  Diabetes: {params.get('diabetes', False)}")
    print(f"  Hypertension: {params.get('hypertension', False)}")
    print(f"  Antiplatelet use: {params.get('antiplatelet_use', 'none')}")
    print(f"  NSAID use: {params.get('nsaid_use', False)}")
    print(f"  Bleeding history: {params.get('bleeding_history', False)}")
    print(f"  Liver disease: {params.get('liver_disease', False)}")

    # Calculate DOAC Score
    print("\nCalculating DOAC Score...")
    result = calculate_doac_score(params)

    print("\nScoring Breakdown:")
    for detail in result['details']:
        print(f"  - {detail}")

    print(f"\n{'=' * 60}")
    print(f"DOAC Score: {result['doac_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print("=" * 60)

    # Interpretation
    print("\nInterpretation:")
    if result['doac_score'] <= 7:
        print("  Low to moderate bleeding risk with DOAC therapy.")
        print("  DOAC therapy is generally appropriate; standard monitoring recommended.")
    elif result['doac_score'] <= 9:
        print("  High bleeding risk with DOAC therapy.")
        print("  Consider dose adjustment, closer monitoring, and addressing modifiable risk factors.")
    else:
        print("  Very high bleeding risk with DOAC therapy.")
        print("  Strongly consider alternative strategies; address all modifiable risk factors.")

    print("\nNote: This score should not be the sole determinant of treatment planning.")
    print("Clinical context and shared decision-making are essential.")


if __name__ == '__main__':
    asyncio.run(main())