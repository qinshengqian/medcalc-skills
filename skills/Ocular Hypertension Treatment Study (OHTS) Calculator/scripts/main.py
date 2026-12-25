#!/usr/bin/env python3
"""
Ocular Hypertension Treatment Study (OHTS) Calculator

Estimates a patient's 5-year risk of developing primary open-angle glaucoma (POAG)
from ocular hypertension using the OHTS simplified point system.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import argparse
import asyncio
import json
import re
from mymcp.manager import MCPManager


def calculate_ohts_score(age, iop, cct, vcd_ratio, psd):
    """Calculate OHTS point score and return score with recommendation."""
    # Age points
    if age < 45:
        age_points = 0
    elif age < 55:
        age_points = 1
    elif age < 65:
        age_points = 2
    elif age < 75:
        age_points = 3
    else:
        age_points = 4

    # IOP points (mean of measurements)
    if iop < 22:
        iop_points = 0
    elif iop < 24:
        iop_points = 1
    elif iop < 26:
        iop_points = 2
    elif iop < 28:
        iop_points = 3
    else:
        iop_points = 4

    # CCT points (central corneal thickness in microns)
    if cct > 600:
        cct_points = 0
    elif cct >= 576:
        cct_points = 1
    elif cct >= 551:
        cct_points = 2
    elif cct >= 526:
        cct_points = 3
    else:
        cct_points = 4

    # Vertical cup-to-disc ratio points
    if vcd_ratio < 0.3:
        vcd_points = 0
    elif vcd_ratio < 0.4:
        vcd_points = 1
    elif vcd_ratio < 0.5:
        vcd_points = 2
    elif vcd_ratio < 0.6:
        vcd_points = 3
    else:
        vcd_points = 4

    # Pattern standard deviation (PSD) points
    if psd < 1.8:
        psd_points = 0
    elif psd < 2.0:
        psd_points = 1
    elif psd < 2.4:
        psd_points = 2
    elif psd < 2.8:
        psd_points = 3
    else:
        psd_points = 4

    # Total OHTS score
    total_score = age_points + iop_points + cct_points + vcd_points + psd_points

    # Risk-based recommendation
    if total_score <= 6:
        recommendation = 'Observe every 6 months'
    elif total_score <= 12:
        recommendation = 'Counsel about starting treatment vs. close observation'
    else:
        recommendation = 'Strongly consider initiating treatment'

    return {
        'total_score': total_score,
        'age_points': age_points,
        'iop_points': iop_points,
        'cct_points': cct_points,
        'vcd_ratio_points': vcd_points,
        'psd_points': psd_points,
        'recommendation': recommendation
    }


def extract_iop_from_findings(exam_findings, comment=None):
    """Extract IOP values from exam findings text and return mean IOP."""
    iop_values = []
    # Look for patterns like 'OD 25 mmHg, OS 26 mmHg' or 'OU: 25 mmHg'
    od_match = re.search(r'OD\s*(\d+(?:\.\d+)?)\s*mmHg', exam_findings, re.IGNORECASE)
    os_match = re.search(r'OS\s*(\d+(?:\.\d+)?)\s*mmHg', exam_findings, re.IGNORECASE)
    if od_match:
        iop_values.append(float(od_match.group(1)))
    if os_match:
        iop_values.append(float(os_match.group(1)))

    # Also check comment for mean IOP
    if comment:
        mean_match = re.search(r'Mean IOP[^0-9]*(\d+(?:\.\d+)?)\s*mmHg', comment, re.IGNORECASE)
        if mean_match and not iop_values:
            return float(mean_match.group(1))

    if iop_values:
        return sum(iop_values) / len(iop_values)
    return None


def extract_cct_from_findings(exam_findings, summary_note=None):
    """Extract central corneal thickness from exam findings text."""
    # Look for 'CCT 560 um' or 'Central corneal thickness: 560 um'
    cct_match = re.search(r'(?:CCT|central corneal thickness)[^0-9]*(\d+)\s*(?:um|µm|microns?)', 
                          exam_findings, re.IGNORECASE)
    if cct_match:
        return int(cct_match.group(1))
    if summary_note:
        cct_match2 = re.search(r'CCT\s*(\d+)\s*(?:um|µm)?', summary_note, re.IGNORECASE)
        if cct_match2:
            return int(cct_match2.group(1))
    return None


def extract_vcd_ratio_from_findings(exam_findings, summary_note=None):
    """Extract vertical cup-to-disc ratio from exam findings text."""
    # Look for 'VCDR 0.55' or 'cup-to-disc ratio ~0.55' or 'C/D 0.55'
    vcd_match = re.search(r'(?:VCDR|cup-to-disc ratio|C/D)[^0-9]*([0-9]\.[0-9]+)', 
                          exam_findings, re.IGNORECASE)
    if vcd_match:
        return float(vcd_match.group(1))
    if summary_note:
        vcd_match2 = re.search(r'VCDR\s*([0-9]\.[0-9]+)', summary_note, re.IGNORECASE)
        if vcd_match2:
            return float(vcd_match2.group(1))
    return None


def extract_psd_from_findings(exam_findings, summary_note=None):
    """Extract pattern standard deviation from exam findings text."""
    # Look for 'PSD 1.9 dB' or 'Pattern standard deviation (PSD): 1.9 dB'
    psd_match = re.search(r'PSD[^0-9]*([0-9]+\.?[0-9]*)\s*dB', exam_findings, re.IGNORECASE)
    if psd_match:
        return float(psd_match.group(1))
    if summary_note:
        psd_match2 = re.search(r'PSD\s*([0-9]+\.?[0-9]*)\s*dB', summary_note, re.IGNORECASE)
        if psd_match2:
            return float(psd_match2.group(1))
    return None


async def main():
    parser = argparse.ArgumentParser(description='OHTS Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for ophthalmology data
    query = f"""
    SELECT 
        e.exam_item_name,
        e.exam_findings,
        e.summary_note,
        e.comment,
        e.patient_age,
        e.clinic_diag_name
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
    AND e.exam_type = 'Ophthalmology'
    ORDER BY e.report_time DESC
    """

    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': query}
    )

    # Parse the result
    # MCP result format can vary: string JSON, dict, or list
    data = result
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            print(f'ERROR: Could not parse result as JSON: {result[:200]}')
            sys.exit(1)

    # Extract rows from the nested structure
    # Common formats:
    # 1. [{"sql_id": 0, "result": [...rows...]}]
    # 2. {"result": [...rows...]}
    # 3. [...rows...]
    rows = []
    if isinstance(data, list):
        if len(data) > 0 and isinstance(data[0], dict):
            # Format 1: [{sql_id, result}]
            if 'result' in data[0]:
                rows = data[0]['result']
            else:
                rows = data
        else:
            rows = data
    elif isinstance(data, dict):
        # Format 2: {result: [...]} or content nested
        if 'result' in data:
            inner = data['result']
            if isinstance(inner, str):
                inner = json.loads(inner)
            if isinstance(inner, list) and len(inner) > 0 and isinstance(inner[0], dict) and 'result' in inner[0]:
                rows = inner[0]['result']
            elif isinstance(inner, list):
                rows = inner
            else:
                rows = [inner]
        elif 'content' in data:
            content = data['content']
            if isinstance(content, str):
                content = json.loads(content)
            rows = content if isinstance(content, list) else [content]
        else:
            rows = [data]

    # Handle case where rows might still be a string
    if isinstance(rows, str):
        try:
            rows = json.loads(rows)
        except json.JSONDecodeError:
            print(f'ERROR: Could not parse rows as JSON')
            sys.exit(1)

    # Initialize variables
    age = None
    mean_iop = None
    mean_cct = None
    mean_vcd_ratio = None
    mean_psd = None

    for row in rows:
        if isinstance(row, dict):
            exam_item = row.get('exam_item_name', '')
            findings = row.get('exam_findings', '') or ''
            summary = row.get('summary_note', '') or ''
            comment = row.get('comment', '') or ''
            patient_age = row.get('patient_age')

            # Get age from any ophthalmology exam
            if patient_age and age is None:
                age = patient_age

            # Extract IOP from tonometry
            if 'Tonometry' in exam_item or 'tonometry' in exam_item.lower():
                mean_iop = extract_iop_from_findings(findings, comment)

            # Extract CCT from pachymetry
            if 'Pachymetry' in exam_item or 'pachymetry' in exam_item.lower() or 'Corneal Thickness' in exam_item:
                mean_cct = extract_cct_from_findings(findings, summary)

            # Extract VCD ratio from optic nerve evaluation
            if 'Optic Nerve' in exam_item or 'optic nerve' in exam_item.lower():
                mean_vcd_ratio = extract_vcd_ratio_from_findings(findings, summary)

            # Extract PSD from visual field
            if 'Perimetry' in exam_item or 'Visual Field' in exam_item or 'perimetry' in exam_item.lower():
                mean_psd = extract_psd_from_findings(findings, summary)

    await manager.cleanup()

    # Validate we have all required inputs
    missing = []
    if age is None:
        missing.append('age')
    if mean_iop is None:
        missing.append('mean IOP')
    if mean_cct is None:
        missing.append('mean CCT')
    if mean_vcd_ratio is None:
        missing.append('mean vertical cup-to-disc ratio')
    if mean_psd is None:
        missing.append('mean PSD')

    if missing:
        missing_str = ', '.join(missing)
        print(f'ERROR: Missing required inputs: {missing_str}')
        sys.exit(1)

    # Calculate OHTS score
    result = calculate_ohts_score(age, mean_iop, mean_cct, mean_vcd_ratio, mean_psd)

    # Print results
    print('=' * 60)
    print('OCULAR HYPERTENSION TREATMENT STUDY (OHTS) CALCULATOR')
    print('=' * 60)
    print(f'Patient ID: {patient_id}')
    print(f'')
    print('INPUT PARAMETERS:')
    print(f'  Age:                           {age} years')
    print(f'  Mean IOP:                      {mean_iop} mmHg')
    print(f'  Mean CCT:                      {mean_cct} µm')
    print(f'  Mean Vertical C/D Ratio:       {mean_vcd_ratio}')
    print(f'  Mean PSD:                      {mean_psd} dB')
    print(f'')
    print('POINT BREAKDOWN:')
    print(f'  Age points:                    +{result["age_points"]}')
    print(f'  IOP points:                    +{result["iop_points"]}')
    print(f'  CCT points:                    +{result["cct_points"]}')
    print(f'  VCD Ratio points:              +{result["vcd_ratio_points"]}')
    print(f'  PSD points:                    +{result["psd_points"]}')
    print(f'  ─────────────────────────────────')
    print(f'  TOTAL OHTS SCORE:              {result["total_score"]}')
    print(f'')
    print('RECOMMENDATION:')
    print(f'  {result["recommendation"]}')
    print('=' * 60)


if __name__ == '__main__':
    asyncio.run(main())