#!/usr/bin/env python3
"""
IMDC (International Metastatic RCC Database Consortium) Risk Model
for Metastatic Renal Cell Carcinoma (Heng Criteria)

Predicts survival in patients with metastatic renal cell carcinoma
treated with systemic therapy.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP execute result into list of row dicts.
    Format: [{"sql_id": 0, "result": [...rows...]}]
    """
    if not raw_result:
        return []
    try:
        if isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        elif isinstance(raw_result, dict):
            parsed = raw_result
        else:
            return []
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                return first_item["result"]
            return parsed
        return []
    except (json.JSONDecodeError, TypeError, KeyError, IndexError):
        return []


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for all data needed for IMDC calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for IMDC factors
    lab_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC;
    """

    result_labs = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Query diagnostic records for diagnosis timing and metastatic status
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_code, diagnosis_time, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC;
    """

    result_diag = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    # Query admission record for clinical context and performance status
    admission_query = f"""
    SELECT document_content, admission_diagnosis, chief_complaints,
           present_illness, physical_examination, accessory_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY create_time DESC
    LIMIT 1;
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_query}
    )

    # Query examination reports for metastatic disease confirmation
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, summary_note, exam_type, exam_item_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC;
    """

    result_exam = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query visit_inpatient for admission/discharge timing
    visit_query = f"""
    SELECT admission_time, discharge_time, major_diagnosis
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC;
    """

    result_visit = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": visit_query}
    )

    # Query order_inpatient for systemic therapy timing
    order_query = f"""
    SELECT order_name, order_type, order_begin_time, execution_time,
           submit_time, order_state_name, dept_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    ORDER BY submit_time DESC;
    """

    result_order = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": order_query}
    )

    await manager.cleanup()

    # Parse all results
    lab_rows = parse_mcp_result(result_labs)
    diag_rows = parse_mcp_result(result_diag)
    admission_rows = parse_mcp_result(result_admission)
    exam_rows = parse_mcp_result(result_exam)
    visit_rows = parse_mcp_result(result_visit)
    order_rows = parse_mcp_result(result_order)

    return {
        "labs": lab_rows if isinstance(lab_rows, list) else [],
        "diagnoses": diag_rows if isinstance(diag_rows, list) else [],
        "admissions": admission_rows if isinstance(admission_rows, list) else [],
        "exams": exam_rows if isinstance(exam_rows, list) else [],
        "visits": visit_rows if isinstance(visit_rows, list) else [],
        "orders": order_rows if isinstance(order_rows, list) else []
    }


def extract_lab_values(labs: list) -> dict:
    """Extract relevant lab values from laboratory results.
    Returns a dict keyed by lowercase test_item_name.
    """
    lab_values = {}
    for row in labs:
        if not isinstance(row, dict):
            continue
        item_name = (row.get('test_item_name') or '').strip().lower()
        try:
            value = float(row.get('test_result', ''))
        except (ValueError, TypeError):
            continue
        normal_low = row.get('normal_low')
        normal_high = row.get('normal_high')
        unit = row.get('unit', '')

        lab_values[item_name] = {
            'value': value,
            'unit': unit,
            'normal_low': float(normal_low) if normal_low is not None else None,
            'normal_high': float(normal_high) if normal_high is not None else None
        }
    return lab_values


def correct_calcium(calcium_val: float, albumin_val: float = None) -> float:
    """Correct calcium for albumin using Payne's formula.
    Corrected Ca = measured Ca + 0.8 * (4.0 - albumin) [albumin in g/dL]
    """
    if albumin_val is not None:
        return calcium_val + 0.8 * (4.0 - albumin_val)
    return calcium_val


def detect_metastatic_disease(data: dict) -> bool:
    """Detect M1 (metastatic) disease from diagnostic records and exam reports."""
    # Check diagnostic records
    for diag in data.get('diagnoses', []):
        if not isinstance(diag, dict):
            continue
        name = (diag.get('diagnosis_name') or '').lower()
        code = (diag.get('diagnosis_code') or '').upper()
        if 'metasta' in name or 'm1' in name:
            return True
        if code.startswith('C7'):  # Secondary malignant neoplasms (C78-C80)
            return True

    # Check exam reports
    for exam in data.get('exams', []):
        if not isinstance(exam, dict):
            continue
        for key in ['exam_findings', 'exam_conclusion', 'summary_note']:
            text = (exam.get(key) or '').lower()
            if re.search(r'\bm1\b', text):
                return True
            if 'metasta' in text:
                return True

    # Check admission text
    for adm in data.get('admissions', []):
        if not isinstance(adm, dict):
            continue
        for key in ['document_content', 'admission_diagnosis', 'present_illness']:
            text = (adm.get(key) or '').lower()
            if re.search(r'\bm1\b', text):
                return True
            if 'metasta' in text:
                return True

    return False


def extract_ecog_ps(data: dict) -> int:
    """Extract ECOG Performance Status from clinical text.
    Returns the ECOG PS value (0-4) or None if not found.
    """
    ecog_patterns = [
        r'ECOG\s*(?:performance\s*status)?\s*(\d)',
        r'performance\s*status\s*(\d)',
        r'PS\s*(\d)',
    ]
    # Check admission records
    for adm in data.get('admissions', []):
        if not isinstance(adm, dict):
            continue
        for key in ['document_content', 'present_illness', 'physical_examination']:
            text = adm.get(key) or ''
            for pattern in ecog_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    val = int(match.group(1))
                    if 0 <= val <= 4:
                        return val
    return None


def extract_karnofsky_ps(data: dict) -> int:
    """Extract Karnofsky Performance Status from clinical text.
    Returns the KPS value (0-100) or None if not found.
    """
    kps_patterns = [
        r'Karnofsky\s*(?:performance\s*status)?\s*(\d{2,3})',
        r'KPS\s*(\d{2,3})',
    ]
    for adm in data.get('admissions', []):
        if not isinstance(adm, dict):
            continue
        for key in ['document_content', 'present_illness', 'physical_examination']:
            text = adm.get(key) or ''
            for pattern in kps_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    val = int(match.group(1))
                    if 0 <= val <= 100:
                        return val
    return None


def calculate_imdc(data: dict, ecog_ps_override: int = None,
                   time_dx_to_tx_lt_1yr_override: bool = None) -> dict:
    """
    Calculate the IMDC Risk Score based on patient data.

    Six prognostic factors (each abnormal = 1 point):
    1. Time from diagnosis to systemic therapy < 1 year
    2. Karnofsky Performance Status < 80% (ECOG >= 2)
    3. Hemoglobin < lower limit of normal
    4. Corrected calcium > upper limit of normal
    5. Neutrophils > upper limit of normal
    6. Platelets > upper limit of normal

    Risk groups:
    - Favorable: 0 points (median OS ~43.2 months)
    - Intermediate: 1-2 points (median OS ~22.5 months)
    - Poor: >= 3 points (median OS ~7.3 months)
    """
    labs = data.get('labs', [])
    lab_values = extract_lab_values(labs)
    imdc_score = 0
    factor_details = {}
    evaluable_count = 0
    missing_factors = []

    # ---- Factor 1: Time from diagnosis to systemic therapy < 1 year ----
    time_lt_1yr = time_dx_to_tx_lt_1yr_override
    time_source = 'override'

    if time_lt_1yr is None:
        # Try to determine from diagnosis and treatment timing
        # Check if we have diagnosis_time and treatment start time
        diagnosis_time = None
        treatment_start = None

        for diag in data.get('diagnoses', []):
            if isinstance(diag, dict) and diag.get('diagnosis_time'):
                diagnosis_time = diag['diagnosis_time']
                break

        for order in data.get('orders', []):
            if isinstance(order, dict):
                order_type = (order.get('order_type') or '').lower()
                order_name = (order.get('order_name') or '').lower()
                if 'drug' in order_type or 'chemo' in order_name or 'immunother' in order_name:
                    if order.get('order_begin_time') or order.get('execution_time'):
                        treatment_start = order.get('order_begin_time') or order.get('execution_time')
                        break

        if diagnosis_time and treatment_start:
            try:
                from datetime import datetime
                if isinstance(diagnosis_time, str):
                    dx_dt = datetime.fromisoformat(diagnosis_time.replace('Z', '+00:00'))
                else:
                    dx_dt = diagnosis_time
                if isinstance(treatment_start, str):
                    tx_dt = datetime.fromisoformat(treatment_start.replace('Z', '+00:00'))
                else:
                    tx_dt = treatment_start
                diff_days = (tx_dt - dx_dt).days
                time_lt_1yr = diff_days < 365
                time_source = 'calculated from EHR dates'
            except (ValueError, TypeError):
                pass

    if time_lt_1yr is not None:
        evaluable_count += 1
        if time_lt_1yr:
            imdc_score += 1
        factor_details['time_from_diagnosis_to_treatment_lt_1yr'] = {
            'value': 'Yes' if time_lt_1yr else 'No',
            'abnormal': time_lt_1yr,
            'points': 1 if time_lt_1yr else 0,
            'source': time_source
        }
    else:
        missing_factors.append('time_from_diagnosis_to_treatment_lt_1yr')
        factor_details['time_from_diagnosis_to_treatment_lt_1yr'] = {
            'value': 'Unknown - dates not available',
            'abnormal': None,
            'points': 'N/A',
            'source': 'missing'
        }

    # ---- Factor 2: Karnofsky Performance Status < 80% ----
    karnofsky_ps = extract_karnofsky_ps(data)
    ecog_ps = extract_ecog_ps(data)

    # Use override if provided
    if ecog_ps_override is not None:
        ecog_ps = ecog_ps_override
        ps_source = 'override'
    else:
        ps_source = 'EHR'

    # Convert ECOG to Karnofsky equivalent if needed
    # ECOG 0 = KPS 100, ECOG 1 = KPS 80-90, ECOG 2 = KPS 60-70
    # IMDC uses KPS < 80% which equals ECOG >= 2
    ps_adverse = None
    if karnofsky_ps is not None:
        ps_adverse = karnofsky_ps < 80
        ps_source = 'Karnofsky from EHR'
    elif ecog_ps is not None:
        ps_adverse = ecog_ps >= 2
        ps_source = f'ECOG={ecog_ps} mapped to Karnofsky'

    if ps_adverse is not None:
        evaluable_count += 1
        if ps_adverse:
            imdc_score += 1
        factor_details['karnofsky_ps_lt_80'] = {
            'value': f'KPS <80% (ECOG >=2)' if ps_adverse else f'KPS >=80% (ECOG 0-1)',
            'ecog_ps': ecog_ps,
            'karnofsky_ps': karnofsky_ps,
            'abnormal': ps_adverse,
            'points': 1 if ps_adverse else 0,
            'source': ps_source
        }
    else:
        missing_factors.append('karnofsky_ps_lt_80')
        factor_details['karnofsky_ps_lt_80'] = {
            'value': 'Unknown - not documented in structured data',
            'abnormal': None,
            'points': 'N/A',
            'source': 'missing'
        }

    # ---- Factor 3: Hemoglobin < lower limit of normal ----
    hb_data = lab_values.get('hemoglobin')
    if hb_data:
        evaluable_count += 1
        hb_val = hb_data['value']
        hb_lln = hb_data.get('normal_low') if hb_data.get('normal_low') is not None else 13.5
        hb_adverse = hb_val < hb_lln
        if hb_adverse:
            imdc_score += 1
        factor_details['hemoglobin_below_lln'] = {
            'value': f"{hb_val} {hb_data.get('unit', 'g/dL')}",
            'reference': f"LLN: {hb_lln} g/dL",
            'abnormal': hb_adverse,
            'points': 1 if hb_adverse else 0
        }
    else:
        missing_factors.append('hemoglobin_below_lln')
        factor_details['hemoglobin_below_lln'] = {
            'value': 'Not available',
            'abnormal': None,
            'points': 'N/A'
        }

    # ---- Factor 4: Corrected calcium > upper limit of normal ----
    ca_data = lab_values.get('calcium')
    albumin_data = lab_values.get('albumin')
    if ca_data:
        evaluable_count += 1
        ca_val = ca_data['value']
        albumin_val = albumin_data['value'] if albumin_data else None
        corrected_ca = correct_calcium(ca_val, albumin_val)
        ca_uln = ca_data.get('normal_high') if ca_data.get('normal_high') is not None else 10.2
        ca_adverse = corrected_ca > ca_uln
        if ca_adverse:
            imdc_score += 1
        factor_details['corrected_calcium_above_uln'] = {
            'value': f"{corrected_ca:.1f} mg/dL",
            'reference': f"ULN: {ca_uln} mg/dL",
            'abnormal': ca_adverse,
            'points': 1 if ca_adverse else 0,
            'note': 'Corrected for albumin' if albumin_val is not None else 'Albumin not available; using uncorrected calcium'
        }
    else:
        missing_factors.append('corrected_calcium_above_uln')
        factor_details['corrected_calcium_above_uln'] = {
            'value': 'Not available',
            'abnormal': None,
            'points': 'N/A'
        }

    # ---- Factor 5: Neutrophils > upper limit of normal ----
    neut_data = lab_values.get('neutrophils (absolute)')
    if neut_data:
        evaluable_count += 1
        neut_val = neut_data['value']
        neut_uln = neut_data.get('normal_high') if neut_data.get('normal_high') is not None else 7.0
        neut_adverse = neut_val > neut_uln
        if neut_adverse:
            imdc_score += 1
        factor_details['neutrophils_above_uln'] = {
            'value': f"{neut_val} x10^9/L",
            'reference': f"ULN: {neut_uln} x10^9/L",
            'abnormal': neut_adverse,
            'points': 1 if neut_adverse else 0
        }
    else:
        missing_factors.append('neutrophils_above_uln')
        factor_details['neutrophils_above_uln'] = {
            'value': 'Not available',
            'abnormal': None,
            'points': 'N/A'
        }

    # ---- Factor 6: Platelets > upper limit of normal ----
    plt_data = lab_values.get('platelet count')
    if plt_data:
        evaluable_count += 1
        plt_val = plt_data['value']
        plt_uln = plt_data.get('normal_high') if plt_data.get('normal_high') is not None else 400.0
        plt_adverse = plt_val > plt_uln
        if plt_adverse:
            imdc_score += 1
        factor_details['platelets_above_uln'] = {
            'value': f"{plt_val} x10^9/L",
            'reference': f"ULN: {plt_uln} x10^9/L",
            'abnormal': plt_adverse,
            'points': 1 if plt_adverse else 0
        }
    else:
        missing_factors.append('platelets_above_uln')
        factor_details['platelets_above_uln'] = {
            'value': 'Not available',
            'abnormal': None,
            'points': 'N/A'
        }

    # ---- Determine risk group ----
    if len(missing_factors) == 0:
        if imdc_score == 0:
            risk_group = 'Favorable'
            median_os = 43.2
        elif imdc_score <= 2:
            risk_group = 'Intermediate'
            median_os = 22.5
        else:
            risk_group = 'Poor'
            median_os = 7.3
    else:
        # Partial assessment possible
        if imdc_score >= 3:
            risk_group = 'Poor (at minimum)'
            median_os = 7.3
        elif imdc_score >= 1:
            risk_group = 'At least Intermediate (cannot fully classify - missing factors)'
            median_os = None
        else:
            risk_group = 'Cannot determine (insufficient data)'
            median_os = None

    return {
        'imdc_score': imdc_score,
        'evaluable_factors': evaluable_count,
        'missing_factors': missing_factors,
        'risk_group': risk_group,
        'median_overall_survival_months': median_os,
        'factor_details': factor_details,
        'metastatic_disease_confirmed': detect_metastatic_disease(data)
    }


async def main(patient_id: str, ecog_ps_override: int = None,
               time_dx_to_tx_lt_1yr_override: bool = None):
    """Main function to calculate IMDC risk score for a patient."""
    # Step 1: Query patient data
    data = await query_patient_data(patient_id)

    # Step 2: Check for metastatic disease
    is_metastatic = detect_metastatic_disease(data)

    # Step 3: Calculate IMDC score
    result = calculate_imdc(data, ecog_ps_override, time_dx_to_tx_lt_1yr_override)

    # Step 4: Output
    print("=" * 70)
    print("IMDC (International Metastatic RCC Database Consortium)")
    print("Risk Model for Metastatic Renal Cell Carcinoma (Heng Criteria)")
    print("=" * 70)
    print(f"\nPatient ID: {patient_id}")
    print(f"Metastatic disease: {'Confirmed' if is_metastatic else 'Not confirmed'}")

    print(f"\n--- IMDC Prognostic Factors ---")

    for factor_name, details in result["factor_details"].items():
        label = factor_name.replace("_", " ").title()
        value = details.get("value", "N/A")
        reference = details.get("reference", "")
        abnormal = details.get("abnormal")
        note = details.get("note", "")
        source = details.get("source", "")

        if abnormal is True:
            status = "ADNORMAL (+1 point)"
        elif abnormal is False:
            status = "Normal (0 points)"
        else:
            status = "Unknown"

        print(f"\n  {label}:")
        print(f"    Value: {value}")
        if reference:
            print(f"    Reference: {reference}")
        print(f"    Status: {status}")
        if note:
            print(f"    Note: {note}")
        if source:
            print(f"    Source: {source}")

    print(f"\n--- Results ---")
    print(f"IMDC Score: {result['imdc_score']} (from {result['evaluable_factors']} of 6 evaluable factors)")
    if result['missing_factors']:
        print(f"WARNING: {len(result['missing_factors'])} factor(s) could not be evaluated: {', '.join(result['missing_factors'])}")
    print(f"Risk Group: {result['risk_group']}")
    if result['median_overall_survival_months'] is not None:
        print(f"Estimated Median Overall Survival: {result['median_overall_survival_months']} months")
    else:
        print("Estimated Median Overall Survival: Cannot determine with incomplete data")
    print("=" * 70)

    # Also output JSON for programmatic use
    result['patient_id'] = patient_id
    print(f"\n{json.dumps(result, indent=2, default=str)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="IMDC Risk Model for Metastatic Renal Cell Carcinoma (Heng Criteria)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    parser.add_argument(
        "--ecog_ps",
        type=int,
        required=False,
        default=None,
        choices=[0, 1, 2, 3, 4],
        help="ECOG Performance Status (0-4). Used if not found in EHR. ECOG >=2 = KPS <80%."
    )
    parser.add_argument(
        "--time_dx_to_tx_lt_1yr",
        type=str,
        required=False,
        default=None,
        choices=['true', 'false'],
        help="Time from diagnosis to systemic treatment < 1 year. Used if dates not available in EHR."
    )
    args = parser.parse_args()

    ecog_override = args.ecog_ps
    time_override = None
    if args.time_dx_to_tx_lt_1yr is not None:
        time_override = args.time_dx_to_tx_lt_1yr.lower() == 'true'

    asyncio.run(main(args.patient_id, ecog_override, time_override))
