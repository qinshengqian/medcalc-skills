#!/usr/bin/env python3
"""
Cairo-Bishop Tumor Lysis Syndrome Criteria Calculator

Classifies TLS into Laboratory TLS and Clinical TLS based on:
- Cairo MS, Bishop M. Br J Haematol. 2004;127(1):3-11
- Howard SC et al. N Engl J Med. 2011;364(19):1844-1854

Laboratory TLS: >=2 of (UA>=8, K>=6.0, Phos>=4.5, Ca<=7.0) OR 25% change from baseline
Clinical TLS: Laboratory TLS + (AKI with Cr>=1.5xULN or >=0.5 rise, arrhythmia, seizure, or death)
"""

import os
import sys
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


async def query_lab_results(manager, patient_id):
    """Query laboratory results from EHR for Cairo-Bishop criteria."""
    
    lab_items = [
        'Uric Acid', 'Potassium', 'Phosphorus', 'Calcium, total',
        'Creatinine', 'Lactate Dehydrogenase (LDH)', 'Albumin',
        'Bicarbonate (CO2)', 'BUN', 'Sodium', 'Glucose'
    ]
    
    item_list = ", ".join([f"'{item}'" for item in lab_items])
    
    sql = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN ({item_list})
    ORDER BY test_item_name, report_time DESC
    """
    
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    
    # Parse result
    rows = []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            parsed = None
    else:
        parsed = result
    
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict) and 'result' in item:
                rows.extend(item['result'])
            else:
                rows.append(item)
    elif isinstance(parsed, dict) and 'result' in parsed:
        rows = parsed['result']
    
    return rows


async def query_patient_info(manager, patient_id):
    """Query patient demographics."""
    sql = f"""
    SELECT patient_id, gender, birth_date
    FROM patient_information
    WHERE patient_id = '{patient_id}'
    """
    
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    
    rows = []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            parsed = None
    else:
        parsed = result
    
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict) and 'result' in item:
                rows.extend(item['result'])
            else:
                rows.append(item)
    elif isinstance(parsed, dict) and 'result' in parsed:
        rows = parsed['result']
    
    return rows[0] if rows else {}


def organize_lab_data(rows):
    """Organize lab results by test item, separating baseline and most recent."""
    labs = {}
    for row in rows:
        item_name = row.get('test_item_name', row.get(0, ''))
        test_result = row.get('test_result', row.get(1, ''))
        normal_low = row.get('normal_low', row.get(3, None))
        normal_high = row.get('normal_high', row.get(4, None))
        
        if item_name not in labs:
            labs[item_name] = {'values': [], 'normal_low': normal_low, 'normal_high': normal_high}
        
        try:
            val = float(test_result)
            labs[item_name]['values'].append(val)
        except (ValueError, TypeError):
            pass
    
    # For each lab, determine baseline and current (most abnormal / most recent)
    # If multiple values exist, the more abnormal value (in TLS direction) is post-chemo
    result = {}
    for item, data in labs.items():
        values = data['values']
        if len(values) == 0:
            continue
        elif len(values) == 1:
            result[item] = {
                'baseline': values[0],
                'current': values[0],
                'normal_low': data['normal_low'],
                'normal_high': data['normal_high']
            }
        else:
            # Sort by TLS-relevant abnormality
            # For UA, K, Phos: higher = more abnormal; for Ca: lower = more abnormal
            sorted_vals = sorted(values)
            if item == 'Calcium, total':
                # Lower is more abnormal for TLS
                current = sorted_vals[0]  # lowest value = most recent/post-chemo
                baseline = sorted_vals[-1]  # highest value = baseline
            else:
                # Higher is more abnormal for TLS (UA, K, Phos, Cr, LDH, etc.)
                current = sorted_vals[-1]  # highest value = most recent/post-chemo
                baseline = sorted_vals[0]  # lowest value = baseline
            
            result[item] = {
                'baseline': baseline,
                'current': current,
                'normal_low': data['normal_low'],
                'normal_high': data['normal_high']
            }
    
    return result


def calculate_cairo_bishop(labs, gender='Male'):
    """
    Calculate Cairo-Bishop TLS criteria.
    
    Laboratory TLS: >=2 of the following within 3 days before to 7 days after cytotoxic therapy:
    - Uric acid >= 8 mg/dL OR >= 25% increase from baseline
    - Potassium >= 6.0 mEq/L OR >= 25% increase from baseline
    - Phosphorus >= 4.5 mg/dL OR >= 25% increase from baseline
    - Calcium <= 7.0 mg/dL OR >= 25% decrease from baseline
    
    Clinical TLS: Laboratory TLS PLUS >=1 of:
    - Creatinine >= 1.5x ULN (age/gender adjusted)
    - Cardiac arrhythmia or sudden death
    - Seizure
    - Death
    """
    
    # Creatinine ULN by age and gender
    # Adult male: 1.2 mg/dL; Adult female: 1.0 mg/dL
    if gender == 'Male':
        cr_uln = 1.2
    else:
        cr_uln = 1.0
    
    # Laboratory TLS criteria
    lab_criteria = {}
    lab_criteria_met = 0
    
    # Uric Acid
    ua_data = labs.get('Uric Acid', {})
    ua_current = ua_data.get('current', None)
    ua_baseline = ua_data.get('baseline', None)
    ua_absolute = False
    ua_percent = False
    if ua_current is not None:
        ua_absolute = ua_current >= 8.0
        if ua_baseline and ua_baseline > 0:
            ua_percent = (ua_current - ua_baseline) / ua_baseline >= 0.25
        ua_met = ua_absolute or ua_percent
        if ua_met:
            lab_criteria_met += 1
        lab_criteria['Uric Acid'] = {
            'value': ua_current,
            'baseline': ua_baseline,
            'absolute_threshold': 8.0,
            'absolute_met': ua_absolute,
            'percent_change_met': ua_percent,
            'criterion_met': ua_met
        }
    
    # Potassium
    k_data = labs.get('Potassium', {})
    k_current = k_data.get('current', None)
    k_baseline = k_data.get('baseline', None)
    k_absolute = False
    k_percent = False
    if k_current is not None:
        k_absolute = k_current >= 6.0
        if k_baseline and k_baseline > 0:
            k_percent = (k_current - k_baseline) / k_baseline >= 0.25
        k_met = k_absolute or k_percent
        if k_met:
            lab_criteria_met += 1
        lab_criteria['Potassium'] = {
            'value': k_current,
            'baseline': k_baseline,
            'absolute_threshold': 6.0,
            'absolute_met': k_absolute,
            'percent_change_met': k_percent,
            'criterion_met': k_met
        }
    
    # Phosphorus
    phos_data = labs.get('Phosphorus', {})
    phos_current = phos_data.get('current', None)
    phos_baseline = phos_data.get('baseline', None)
    phos_absolute = False
    phos_percent = False
    if phos_current is not None:
        phos_absolute = phos_current >= 4.5
        if phos_baseline and phos_baseline > 0:
            phos_percent = (phos_current - phos_baseline) / phos_baseline >= 0.25
        phos_met = phos_absolute or phos_percent
        if phos_met:
            lab_criteria_met += 1
        lab_criteria['Phosphorus'] = {
            'value': phos_current,
            'baseline': phos_baseline,
            'absolute_threshold': 4.5,
            'absolute_met': phos_absolute,
            'percent_change_met': phos_percent,
            'criterion_met': phos_met
        }
    
    # Calcium
    ca_data = labs.get('Calcium, total', {})
    ca_current = ca_data.get('current', None)
    ca_baseline = ca_data.get('baseline', None)
    ca_absolute = False
    ca_percent = False
    if ca_current is not None:
        ca_absolute = ca_current <= 7.0
        if ca_baseline and ca_baseline > 0:
            ca_percent = (ca_baseline - ca_current) / ca_baseline >= 0.25
        ca_met = ca_absolute or ca_percent
        if ca_met:
            lab_criteria_met += 1
        lab_criteria['Calcium'] = {
            'value': ca_current,
            'baseline': ca_baseline,
            'absolute_threshold': 7.0,
            'absolute_met': ca_absolute,
            'percent_change_met': ca_percent,
            'criterion_met': ca_met
        }
    
    # Determine Laboratory TLS
    laboratory_tls = lab_criteria_met >= 2
    
    # Clinical TLS criteria
    clinical_criteria = {}
    clinical_criteria_met = 0
    
    # AKI criterion: Creatinine >= 1.5x ULN OR >= 0.5 mg/dL rise from baseline
    cr_data = labs.get('Creatinine', {})
    cr_current = cr_data.get('current', None)
    cr_baseline = cr_data.get('baseline', None)
    cr_uln_met = False
    cr_rise_met = False
    if cr_current is not None:
        cr_uln_met = cr_current >= 1.5 * cr_uln
        if cr_baseline is not None:
            cr_rise_met = (cr_current - cr_baseline) >= 0.5
        aki_met = cr_uln_met or cr_rise_met
        if aki_met:
            clinical_criteria_met += 1
        clinical_criteria['AKI (Creatinine)'] = {
            'value': cr_current,
            'baseline': cr_baseline,
            'uln': cr_uln,
            'uln_threshold': 1.5 * cr_uln,
            'uln_met': cr_uln_met,
            'rise_threshold': 0.5,
            'rise_met': cr_rise_met,
            'criterion_met': aki_met
        }
    
    # Cardiac, Neurologic, Death - these require clinical documentation
    # We flag these as needing clinical assessment
    clinical_criteria['Cardiac (Arrhythmia/Sudden Death)'] = {
        'note': 'Requires clinical assessment - not available from lab data alone',
        'criterion_met': False  # Cannot determine from labs
    }
    clinical_criteria['Neurologic (Seizure)'] = {
        'note': 'Requires clinical assessment - not available from lab data alone',
        'criterion_met': False  # Cannot determine from labs
    }
    clinical_criteria['Death'] = {
        'note': 'Requires clinical assessment - not available from lab data alone',
        'criterion_met': False  # Cannot determine from labs
    }
    
    # Determine Clinical TLS
    # Clinical TLS = Lab TLS + >=1 clinical criterion (that can be assessed)
    clinical_tls = laboratory_tls and clinical_criteria_met >= 1
    
    # Classification
    if clinical_tls:
        classification = "Clinical TLS"
    elif laboratory_tls:
        classification = "Laboratory TLS"
    else:
        classification = "No TLS"
    
    return {
        'lab_criteria_met_count': lab_criteria_met,
        'lab_criteria': lab_criteria,
        'laboratory_tls': laboratory_tls,
        'clinical_criteria_met_count': clinical_criteria_met,
        'clinical_criteria': clinical_criteria,
        'clinical_tls': clinical_tls,
        'classification': classification,
        'creatinine_uln': cr_uln,
        'note': 'Cardiac, neurologic, and death criteria require clinical documentation not available in lab data. If any of these are present, Clinical TLS classification would be further supported.'
    }


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Query patient info
        patient_info = await query_patient_info(manager, patient_id)
        gender = patient_info.get('gender', 'Male')
        
        # Query lab results
        lab_rows = await query_lab_results(manager, patient_id)
        
        # Organize lab data
        labs = organize_lab_data(lab_rows)
        
        # Calculate Cairo-Bishop criteria
        result = calculate_cairo_bishop(labs, gender)
        
        # Format output
        print("=" * 70)
        print("CAIRO-BISHOP TUMOR LYSIS SYNDROME CRITERIA")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print(f"Gender: {gender}")
        print()
        
        print("-" * 70)
        print("LABORATORY TLS CRITERIA (need >= 2 of 4):")
        print("-" * 70)
        for criterion, details in result['lab_criteria'].items():
            status = "MET" if details['criterion_met'] else "NOT MET"
            print(f"  {criterion}:")
            print(f"    Current value: {details['value']}")
            print(f"    Baseline value: {details['baseline']}")
            if criterion == 'Calcium':
                print(f"    Absolute threshold: <= {details['absolute_threshold']} mg/dL -> {'Yes' if details['absolute_met'] else 'No'}")
                if details.get('percent_change_met') is not None:
                    pct_decrease = ((details['baseline'] - details['value']) / details['baseline'] * 100) if details['baseline'] else 0
                    print(f"    25% decrease from baseline: {pct_decrease:.1f}% -> {'Yes' if details['percent_change_met'] else 'No'}")
            else:
                print(f"    Absolute threshold: >= {details['absolute_threshold']} -> {'Yes' if details['absolute_met'] else 'No'}")
                if details.get('percent_change_met') is not None:
                    pct_increase = ((details['value'] - details['baseline']) / details['baseline'] * 100) if details['baseline'] else 0
                    print(f"    25% increase from baseline: {pct_increase:.1f}% -> {'Yes' if details['percent_change_met'] else 'No'}")
            print(f"    Criterion: {status}")
        print(f"\n  Laboratory criteria met: {result['lab_criteria_met_count']} of 4")
        print(f"  Laboratory TLS: {'YES' if result['laboratory_tls'] else 'NO'}")
        print()
        
        print("-" * 70)
        print("CLINICAL TLS CRITERIA (Lab TLS + >= 1 clinical criterion):")
        print("-" * 70)
        for criterion, details in result['clinical_criteria'].items():
            if 'note' in details and 'value' not in details:
                print(f"  {criterion}: {details['note']}")
            else:
                status = "MET" if details['criterion_met'] else "NOT MET"
                print(f"  {criterion}:")
                print(f"    Current Creatinine: {details['value']} mg/dL")
                print(f"    Baseline Creatinine: {details['baseline']} mg/dL")
                print(f"    Cr ULN ({gender}): {details['uln']} mg/dL")
                print(f"    1.5x ULN threshold: {details['uln_threshold']} mg/dL -> {'Yes' if details['uln_met'] else 'No'}")
                print(f"    >= 0.5 mg/dL rise from baseline: {details['value'] - details['baseline']:.1f} mg/dL rise -> {'Yes' if details['rise_met'] else 'No'}")
                print(f"    Criterion: {status}")
        print(f"\n  Clinical criteria met (assessable): {result['clinical_criteria_met_count']}")
        print(f"  Clinical TLS: {'YES' if result['clinical_tls'] else 'NO'}")
        print()
        
        print("=" * 70)
        print(f"CLASSIFICATION: {result['classification']}")
        print("=" * 70)
        print()
        print(result['note'])
        
        # Return structured result
        return result
        
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cairo-Bishop TLS Criteria Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient identifier")
    args = parser.parse_args()
    
    result = asyncio.run(main(args.patient_id))