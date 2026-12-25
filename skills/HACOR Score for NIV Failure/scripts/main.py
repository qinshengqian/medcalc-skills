#!/usr/bin/env python3
"""
HACOR Score Calculator for NIV Failure Prediction

Predicts failure of noninvasive ventilation (NIV) in hypoxemic patients.
Should be applied 1 hour after initiating NIV.

HACOR = Heart rate, Acidosis (pH), Consciousness (GCS),
        Oxygenation (PaO2/FiO2), Respiratory rate
"""

import os
import re
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


def extract_number(val):
    """Extract the leading numeric value from a string that may contain units.
    Examples: '124 /min' -> 124, '36' -> 36, '7.28' -> 7.28
    Returns the number as a float, or None if parsing fails.
    """
    if val is None:
        return None
    s = str(val).strip()
    m = re.match(r'^[+-]?\d+(?:\.\d+)?', s)
    if m:
        return float(m.group())
    return None


def calculate_hacor_score(heart_rate, ph, gcs, pao2, fio2, respiratory_rate):
    """
    Calculate the HACOR score based on clinical parameters.

    Parameters:
        heart_rate (int): Heart rate in beats per minute
        ph (float): Arterial pH
        gcs (int): Glasgow Coma Scale score
        pao2 (float): PaO2 in mm Hg
        fio2 (float): FiO2 as a fraction (e.g., 0.80 for 80%)
        respiratory_rate (int): Respiratory rate in breaths per minute

    Returns:
        dict: Score breakdown and total with interpretation
    """
    # Calculate PaO2/FiO2 ratio
    pao2_fio2 = pao2 / fio2 if fio2 > 0 else 0

    score_breakdown = {}
    total = 0

    # H - Heart rate (beats/min)
    if heart_rate <= 120:
        hr_points = 0
    else:  # >= 121
        hr_points = 1
    score_breakdown['Heart rate'] = {'value': heart_rate, 'unit': 'bpm', 'points': hr_points}
    total += hr_points

    # A - Acidosis (pH)
    if ph >= 7.35:
        ph_points = 0
    elif 7.30 <= ph <= 7.34:
        ph_points = 2
    elif 7.25 <= ph <= 7.29:
        ph_points = 3
    else:  # < 7.25
        ph_points = 4
    score_breakdown['Acidosis (pH)'] = {'value': ph, 'unit': '', 'points': ph_points}
    total += ph_points

    # C - Consciousness (GCS)
    if gcs == 15:
        gcs_points = 0
    elif 13 <= gcs <= 14:
        gcs_points = 2
    elif 11 <= gcs <= 12:
        gcs_points = 5
    else:  # <= 10
        gcs_points = 10
    score_breakdown['Consciousness (GCS)'] = {'value': gcs, 'unit': '', 'points': gcs_points}
    total += gcs_points

    # O - Oxygenation (PaO2/FiO2, mm Hg)
    if pao2_fio2 >= 201:
        o2_points = 0
    elif 176 <= pao2_fio2 <= 200:
        o2_points = 2
    elif 151 <= pao2_fio2 <= 175:
        o2_points = 3
    elif 126 <= pao2_fio2 <= 150:
        o2_points = 4
    elif 101 <= pao2_fio2 <= 125:
        o2_points = 5
    else:  # <= 100
        o2_points = 6
    score_breakdown['Oxygenation (PaO2/FiO2)'] = {
        'value': round(pao2_fio2, 2), 'unit': 'mm Hg', 'points': o2_points
    }
    total += o2_points

    # R - Respiratory rate (breaths/min)
    if respiratory_rate <= 30:
        rr_points = 0
    elif 31 <= respiratory_rate <= 35:
        rr_points = 1
    elif 36 <= respiratory_rate <= 40:
        rr_points = 2
    elif 41 <= respiratory_rate <= 45:
        rr_points = 3
    else:  # >= 46
        rr_points = 4
    score_breakdown['Respiratory rate'] = {
        'value': respiratory_rate, 'unit': 'breaths/min', 'points': rr_points
    }
    total += rr_points

    # Interpretation
    if total <= 5:
        risk = 'Low risk'
        interpretation = 'Low risk of NIV failure. Continue NIV with close monitoring.'
    else:
        risk = 'High risk'
        interpretation = 'High risk of NIV failure (>80% probability). Early intubation should be considered.'

    return {
        'score_breakdown': score_breakdown,
        'total_score': total,
        'pao2_fio2_ratio': round(pao2_fio2, 2),
        'risk_category': risk,
        'interpretation': interpretation
    }


def parse_mcp_result(raw_result):
    """Parse MCP manager result, handling various formats."""
    try:
        data = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    except (json.JSONDecodeError, TypeError):
        return []
    # Format: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        item = data[0]
        if isinstance(item, dict) and 'result' in item:
            result = item['result']
            if isinstance(result, list):
                return result
            return []
    # Format: {"result": [...]}
    if isinstance(data, dict) and 'result' in data:
        result = data['result']
        if isinstance(result, list):
            return result
        return []
    return []


async def main(patient_id, override=None):
    """Main function to retrieve patient data and calculate HACOR score."""
    if override is None:
        override = {}
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs (heart rate, respiratory rate)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT heart_rate, pulse, breathe, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            AND is_valid IS NOT FALSE
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )

    # Query laboratory results (pH, PaO2, FiO2 from ABG)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, report_time, sample_name
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND is_valid IS NOT FALSE
            AND test_item_name IN ('pH', 'pH (arterial)', 'PaO2', 'PaO2 (arterial)', 'pO2', 'pO2 (arterial)', 'FiO2', 'FiO2 (reported)', 'FiO2 (at sampling)', 'PaCO2', 'pCO2', 'pCO2 (arterial)')
            AND sample_name = 'Arterial blood'
            ORDER BY report_time DESC
            LIMIT 20
            """
        }
    )

    # Query GCS from examination reports (search for GCS in findings/conclusions)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    # Query FiO2 from order_inpatient (order_advice field)
    fio2_order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_advice
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND is_valid IS NOT FALSE
            AND (order_name ILIKE '%blood gas%' OR order_name ILIKE '%arterial%'
                 OR order_name ILIKE '%ABG%' OR order_advice ILIKE '%FiO2%'
                 OR order_advice ILIKE '%fio2%')
            ORDER BY order_begin_time DESC
            LIMIT 10
            """
        }
    )

    # Query admission_record for GCS fallback (before cleanup)
    gcs_admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, intact_physical_examination, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            AND is_valid IS NOT FALSE
            ORDER BY create_time DESC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    # Parse results
    vitals_rows = parse_mcp_result(vitals_result)
    labs_rows = parse_mcp_result(labs_result)
    exam_rows = parse_mcp_result(exam_result)
    fio2_order_rows = parse_mcp_result(fio2_order_result)
    gcs_admission_rows = parse_mcp_result(gcs_admission_result)

    # Extract heart rate and respiratory rate
    # For HACOR (NIV failure assessment), we need spontaneous breathing vitals.
    # Post-intubation RR is typically low (controlled ventilation); NIV-era RR is elevated.
    # Strategy: among vitals near the ABG time, prefer entries with RR >= 25
    # (consistent with respiratory distress on NIV). If no such entry, use the
    # entry with the highest RR (most reflective of spontaneous effort).
    heart_rate = None
    respiratory_rate = None

    # Collect all vitals with both HR and RR
    vitals_with_both = []
    for row in vitals_rows:
        hr_raw = row.get('heart_rate') or row.get('pulse')
        rr_raw = row.get('breathe')
        hr = extract_number(hr_raw)
        rr = extract_number(rr_raw)
        if hr is not None and rr is not None:
            vitals_with_both.append({'hr': int(hr), 'rr': int(rr), 'row': row})

    if vitals_with_both:
        # First try: find entries with RR >= 25 (spontaneous breathing in distress)
        elevated_rr = [v for v in vitals_with_both if v['rr'] >= 25]
        if elevated_rr:
            # Pick the most recent one with elevated RR
            best = elevated_rr[0]
        else:
            # No elevated RR found; pick the one with the highest RR
            # (most likely spontaneous breathing vs controlled ventilation)
            best = max(vitals_with_both, key=lambda v: v['rr'])
        heart_rate = best['hr']
        respiratory_rate = best['rr']

    # Fallback: look for HR and RR separately
    if heart_rate is None:
        for row in vitals_rows:
            hr_raw = row.get('heart_rate') or row.get('pulse')
            hr = extract_number(hr_raw)
            if hr is not None:
                heart_rate = int(hr)
                break
    if respiratory_rate is None:
        for row in vitals_rows:
            rr_raw = row.get('breathe')
            rr = extract_number(rr_raw)
            if rr is not None:
                respiratory_rate = int(rr)
                break

    # Extract pH, PaO2, FiO2 from the most recent complete ABG
    ph = None
    pao2 = None
    fio2 = None
    if labs_rows:
        # First, try to get all values from the latest report_time group
        latest_report_time = labs_rows[0].get('report_time') if labs_rows else None
        for row in labs_rows:
            rt = row.get('report_time')
            if rt != latest_report_time:
                break
            item = row.get('test_item_name', '')
            val = row.get('test_result', '')
            num_val = extract_number(val)
            if item in ('pH', 'pH (arterial)') and num_val is not None:
                ph = num_val
            elif item in ('PaO2', 'PaO2 (arterial)', 'pO2', 'pO2 (arterial)') and num_val is not None:
                pao2 = num_val
            elif item in ('FiO2', 'FiO2 (reported)', 'FiO2 (at sampling)') and num_val is not None:
                fio2_val = num_val
                fio2 = fio2_val / 100.0 if fio2_val > 1 else fio2_val

        # Fallback: search all rows for any missing component
        for row in labs_rows:
            item = row.get('test_item_name', '')
            val = row.get('test_result', '')
            num_val = extract_number(val)
            if item in ('pH', 'pH (arterial)') and num_val is not None and ph is None:
                ph = num_val
            elif item in ('PaO2', 'PaO2 (arterial)', 'pO2', 'pO2 (arterial)') and num_val is not None and pao2 is None:
                pao2 = num_val
            elif item in ('FiO2', 'FiO2 (reported)', 'FiO2 (at sampling)') and num_val is not None and fio2 is None:
                fio2_val = num_val
                fio2 = fio2_val / 100.0 if fio2_val > 1 else fio2_val

    # If FiO2 not found in labs, try to extract from order_inpatient
    if fio2 is None and fio2_order_rows:
        for row in fio2_order_rows:
            if not isinstance(row, dict):
                continue
            advice = row.get('order_advice', '') or ''
            # Look for patterns like 'On FiO2 60%' or 'FiO2 60%'
            fio2_match = re.search(r'FiO2\s*(\d+(?:\.\d+)?)\s*%', advice, re.IGNORECASE)
            if fio2_match:
                fio2_val = float(fio2_match.group(1))
                fio2 = fio2_val / 100.0
                break
            # Also try without % sign
            fio2_match2 = re.search(r'FiO2\s*(\d+(?:\.\d+)?)', advice, re.IGNORECASE)
            if fio2_match2:
                fio2_val = float(fio2_match2.group(1))
                fio2 = fio2_val / 100.0 if fio2_val > 1 else fio2_val
                break

    # Try to extract GCS from exam reports; default to 15 if not found
    gcs = 15  # Default: normal consciousness
    for row in exam_rows:
        text = (row.get('exam_findings', '') or '') + ' ' + (row.get('exam_conclusion', '') or '')
        gcs_match = re.search(r'GCS\s*(\d+)', text, re.IGNORECASE)
        if gcs_match:
            gcs = int(gcs_match.group(1))
            break

    # If GCS not found in exam reports, try admission_record (pre-fetched)
    if gcs == 15:
        for row in gcs_admission_rows:
            for field in ('physical_examination', 'intact_physical_examination', 'document_content'):
                text = row.get(field, '') or ''
                gcs_match = re.search(r'GCS\s*(\d+)', text, re.IGNORECASE)
                if gcs_match:
                    gcs = int(gcs_match.group(1))
                    break
            if gcs != 15:
                break

    # Apply clinical overrides from command-line arguments
    if 'heart_rate' in override: heart_rate = override['heart_rate']
    if 'ph' in override: ph = override['ph']
    if 'gcs' in override: gcs = override['gcs']
    if 'pao2' in override: pao2 = override['pao2']
    if 'fio2' in override: fio2 = override['fio2']
    if 'respiratory_rate' in override: respiratory_rate = override['respiratory_rate']

    # Validate required inputs
    missing = []
    if heart_rate is None:
        missing.append('Heart rate')
    if ph is None:
        missing.append('pH')
    if pao2 is None:
        missing.append('PaO2')
    if fio2 is None:
        missing.append('FiO2')
    if respiratory_rate is None:
        missing.append('Respiratory rate')

    if missing:
        print(f"ERROR: Missing required parameters: {', '.join(missing)}")
        print(f"Heart rate: {heart_rate}, pH: {ph}, PaO2: {pao2}, FiO2: {fio2}, RR: {respiratory_rate}, GCS: {gcs}")
        return

    # Calculate HACOR score
    result = calculate_hacor_score(heart_rate, ph, gcs, pao2, fio2, respiratory_rate)

    # Print results
    print("=" * 60)
    print("HACOR Score for NIV Failure Prediction")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")
    print(f"\n--- Component Scores ---")
    for component, details in result['score_breakdown'].items():
        print(f"  {component}: {details['value']} {details['unit']} -> {details['points']} points")
    print(f"\n--- Results ---")
    print(f"  PaO2/FiO2 Ratio: {result['pao2_fio2_ratio']} mm Hg")
    print(f"  HACOR Score: {result['total_score']}")
    print(f"  Risk Category: {result['risk_category']}")
    print(f"  Interpretation: {result['interpretation']}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Calculate HACOR Score for NIV Failure Prediction')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    parser.add_argument('--heart_rate', type=int, default=None, help='Override heart rate (bpm)')
    parser.add_argument('--ph', type=float, default=None, help='Override arterial pH')
    parser.add_argument('--gcs', type=int, default=None, help='Override GCS score')
    parser.add_argument('--pao2', type=float, default=None, help='Override PaO2 (mm Hg)')
    parser.add_argument('--fio2', type=float, default=None, help='Override FiO2 as fraction (e.g. 0.60 for 60%%)')
    parser.add_argument('--respiratory_rate', type=int, default=None, help='Override respiratory rate (breaths/min)')
    args = parser.parse_args()
    override = {}
    if args.heart_rate is not None: override['heart_rate'] = args.heart_rate
    if args.ph is not None: override['ph'] = args.ph
    if args.gcs is not None: override['gcs'] = args.gcs
    if args.pao2 is not None: override['pao2'] = args.pao2
    if args.fio2 is not None: override['fio2'] = args.fio2
    if args.respiratory_rate is not None: override['respiratory_rate'] = args.respiratory_rate
    asyncio.run(main(args.patient_id, override))