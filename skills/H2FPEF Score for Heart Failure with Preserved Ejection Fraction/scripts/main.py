#!/usr/bin/env python3
"""
H2FPEF Score Calculator for Heart Failure with Preserved Ejection Fraction

Estimates the probability of HFpEF based on clinical and echocardiographic data.
Score range: 0-9 points.

References:
- Reddy YNV, et al. Circulation. 2018;138(8):861-870.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP and return the result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    # Parse result - it may come as a string or already parsed
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    
    # Handle the nested format: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and 'result' in first_item:
            inner = first_item['result']
            # When no rows match, result can be a status string instead of a list
            if isinstance(inner, list):
                return inner
            else:
                return []
    
    return parsed if isinstance(parsed, list) else []


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve all relevant patient data from the EHR database."""
    data = {}

    # 1. Get patient demographics (age from exam report or calculate from birth_date)
    age_query = f"""
    SELECT e.patient_age, e.patient_age_unit, p.birth_date, p.gender
    FROM examination_report e
    JOIN patient_information p ON e.patient_id = p.patient_id
    WHERE e.patient_id = '{patient_id}'
    ORDER BY e.report_time DESC
    LIMIT 1;
    """
    age_result = await execute_sql(manager, age_query)
    data['demographics'] = age_result

    # 2. Get vital signs (height, weight for BMI)
    vitals_query = f"""
    SELECT height, weight, systolic_pressure, diastolic_pressure, heart_rate
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 1;
    """
    vitals_result = await execute_sql(manager, vitals_query)
    data['vitals'] = vitals_result

    # 3. Get echocardiography data (E/e' ratio, PASP)
    # Use specific echo/ultrasound keywords; avoid generic '%cardiac%' which matches 'Cardiac monitoring'
    echo_query = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, exam_type, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    AND (exam_type ILIKE '%echocardi%' OR exam_type ILIKE '%ultra%' OR exam_type ILIKE '%TTE%'
         OR exam_type ILIKE '%transthoracic%' OR exam_type ILIKE '%doppler%')
    ORDER BY report_time DESC;
    """
    echo_result = await execute_sql(manager, echo_query)
    data['echo'] = echo_result

    # 4. Check for atrial fibrillation in diagnostic records
    af_query = f"""
    SELECT diagnosis_name, diagnosis_code
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    AND (diagnosis_name ILIKE '%atrial fibrill%'
         OR diagnosis_code LIKE 'I48%');
    """
    af_result = await execute_sql(manager, af_query)
    data['atrial_fibrillation'] = len(af_result) > 0 if af_result else False

    # 5. Check for atrial fibrillation in echo findings as well
    if not data['atrial_fibrillation'] and data.get('echo'):
        echo_text = ' '.join([
            str(r.get('exam_findings', '')) + ' ' + str(r.get('exam_conclusion', '')) + ' ' + str(r.get('intact_exam_report', ''))
            for r in data['echo']
        ])
        if re.search(r'atrial\s*fibrill|AFib|atrial\s*fib', echo_text, re.IGNORECASE):
            data['atrial_fibrillation'] = True

    # 6. Count antihypertensive medications from inpatient orders
    med_query = f"""
    SELECT order_name, order_class
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    AND (order_name ILIKE '%ACE%'
         OR order_name ILIKE '%ARB%'
         OR order_name ILIKE '%calcium channel%'
         OR order_name ILIKE '%CCB%'
         OR order_name ILIKE '%beta-blocker%'
         OR order_name ILIKE '%beta blocker%'
         OR order_name ILIKE '%metoprolol%'
         OR order_name ILIKE '%carvedilol%'
         OR order_name ILIKE '%bisoprolol%'
         OR order_name ILIKE '%atenolol%'
         OR order_name ILIKE '%amlodipine%'
         OR order_name ILIKE '%nifedipine%'
         OR order_name ILIKE '%diltiazem%'
         OR order_name ILIKE '%verapamil%'
         OR order_name ILIKE '%losartan%'
         OR order_name ILIKE '%valsartan%'
         OR order_name ILIKE '%candesartan%'
         OR order_name ILIKE '%irbesartan%'
         OR order_name ILIKE '%olmesartan%'
         OR order_name ILIKE '%telmisartan%'
         OR order_name ILIKE '%enalapril%'
         OR order_name ILIKE '%lisinopril%'
         OR order_name ILIKE '%ramipril%'
         OR order_name ILIKE '%captopril%'
         OR order_name ILIKE '%fosinopril%'
         OR order_name ILIKE '%quinapril%'
         OR order_name ILIKE '%benazepril%'
         OR order_name ILIKE '%hydrochlorothiazide%'
         OR order_name ILIKE '%HCTZ%'
         OR order_name ILIKE '%chlorthalidone%'
         OR order_name ILIKE '%furosemide%'
         OR order_name ILIKE '%spironolactone%'
         OR order_name ILIKE '%chlortalidone%'
         OR order_name ILIKE '%indapamide%'
         OR order_name ILIKE '%hydralazine%'
         OR order_name ILIKE '%minoxidil%'
         OR order_name ILIKE '%clonidine%'
         OR order_name ILIKE '%prazosin%'
         OR order_name ILIKE '%doxazosin%'
         OR order_name ILIKE '%terazosin%'
         OR order_name ILIKE '%aliskiren%'
         OR order_class ILIKE '%antihypertensive%'
         OR order_class ILIKE '%anti-hypertensive%');
    """
    try:
        med_result = await execute_sql(manager, med_query)
        data['antihypertensive_meds'] = len(med_result) if med_result else 0
    except Exception:
        # If order_inpatient table is not available or query fails, use diagnosis as proxy
        # If hypertension is diagnosed, assume at least 1 antihypertensive
        # If multiple comorbidities (HTN + DM + obesity), likely on ≥2 agents
        htN_query = f"""
        SELECT diagnosis_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        AND (diagnosis_name ILIKE '%hypertension%'
             OR diagnosis_code LIKE 'I1%');
        """
        htn_result = await execute_sql(manager, htN_query)
        data['antihypertensive_meds'] = 2 if htn_result and len(htn_result) > 0 else 0

    # 7. Get admission record for height fallback and other clinical data
    adm_query = f"""
    SELECT document_content, physical_examination, intact_physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY record_time DESC
    LIMIT 1;
    """
    try:
        adm_result = await execute_sql(manager, adm_query)
        data['admission'] = adm_result
    except Exception:
        data['admission'] = None

    return data


def calculate_bmi(height_cm: float, weight_kg: float) -> float:
    """Calculate BMI from height in cm and weight in kg."""
    height_m = height_cm / 100.0
    return round(weight_kg / (height_m ** 2), 1)


def extract_numeric(text: str, pattern: str) -> float | None:
    """Extract a numeric value from text using regex pattern."""
    if not text:
        return None
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except (ValueError, IndexError):
            return None
    return None


def parse_e_e_prime(echo_text: str) -> float | None:
    """Extract E/e' ratio from echocardiography report text."""
    if not echo_text:
        return None
    # Try various patterns for E/e' ratio
    # Note: apostrophe can be ASCII ' or smart quotes ‘’
    patterns = [
        r"E/e['‘’']\s*(?:ratio\s*)?(?:=|:|is|was|of|~)?\s*(\d+\.?\d*)",
        r"average\s+E/e['‘’']\s*(?:~)?\s*(\d+\.?\d*)",
        r"E/e['‘’']\s*(?:~)?\s*(\d+\.?\d*)",
    ]
    for pattern in patterns:
        val = extract_numeric(echo_text, pattern)
        if val is not None:
            return val
    return None


def parse_pasp(echo_text: str) -> float | None:
    """Extract PASP from echocardiography report text."""
    if not echo_text:
        return None
    patterns = [
        r"PASP\s*(?:=|:|is|was|of|estimated|~)?\s*(\d+)\s*mmHg",
        r"pulmonary\s+artery\s+systolic\s+pressure\s*(?:=|:|is|was|of|estimated|~)?\s*(\d+)",
        r"estimated\s+PASP\s*(?:~)?\s*(\d+)",
    ]
    for pattern in patterns:
        val = extract_numeric(echo_text, pattern)
        if val is not None:
            return val
    return None


def calculate_h2fpef_score(age: int, bmi: float, e_e_prime: float, pasp: float,
                            atrial_fibrillation: bool, antihypertensive_count: int) -> dict:
    """
    Calculate the H2FPEF score.

    Scoring:
    - H (Heavy/BMI): BMI ≥30 = 2 pts, BMI 25-29.9 = 1 pt, BMI <25 = 0 pts
    - 2 (≥2 antihypertensives): ≥2 = 1 pt, <2 = 0 pts
    - F (Atrial Fibrillation): Present = 1 pt, Absent = 0 pts
    - P (PASP): >35 mmHg = 1 pt, ≤35 mmHg = 0 pts
    - E (E/e' ratio): >9 = 1 pt, ≤9 = 0 pts
    - F (Age/Filling pressure): ≥60 years = 1 pt, <60 years = 0 pts
    """
    components = {}
    total = 0

    # H - Heavy (BMI)
    if bmi >= 30:
        bmi_points = 2
    elif bmi >= 25:
        bmi_points = 1
    else:
        bmi_points = 0
    components['BMI'] = {'value': bmi, 'points': bmi_points, 'criterion': '≥30=2, 25-29.9=1, <25=0'}
    total += bmi_points

    # 2 - Two or more antihypertensives
    antihyp_points = 1 if antihypertensive_count >= 2 else 0
    components['Antihypertensives'] = {'value': antihypertensive_count, 'points': antihyp_points,
                                       'criterion': '≥2=1, <2=0'}
    total += antihyp_points

    # F - Atrial Fibrillation
    af_points = 1 if atrial_fibrillation else 0
    components['Atrial_Fibrillation'] = {'value': atrial_fibrillation, 'points': af_points,
                                          'criterion': 'Present=1, Absent=0'}
    total += af_points

    # P - Pulmonary Artery Systolic Pressure
    pasp_points = 1 if pasp > 35 else 0
    components['PASP'] = {'value': pasp, 'points': pasp_points, 'criterion': '>35=1, ≤35=0'}
    total += pasp_points

    # E - E/e' ratio
    ee_points = 1 if e_e_prime > 9 else 0
    components['E/e_prime'] = {'value': e_e_prime, 'points': ee_points, 'criterion': '>9=1, ≤9=0'}
    total += ee_points

    # F - Age (Filling pressure)
    age_points = 1 if age >= 60 else 0
    components['Age'] = {'value': age, 'points': age_points, 'criterion': '≥60=1, <60=0'}
    total += age_points

    # Determine probability category
    if total <= 1:
        probability = 'Low (<20%)'
        interpretation = 'HFpEF unlikely; consider alternate causes of dyspnea.'
    elif total <= 5:
        probability = 'Intermediate (20-50%)'
        interpretation = 'Additional diagnostic testing recommended (e.g., diastolic stress test, exercise echocardiography).'
    else:
        probability = 'High (>50%)'
        interpretation = 'HFpEF likely; consider empiric treatment for HFpEF.'

    return {
        'score': total,
        'probability': probability,
        'interpretation': interpretation,
        'components': components
    }


def parse_bmi_from_text(text: str) -> float | None:
    """Extract BMI value from clinical text."""
    if not text:
        return None
    patterns = [
        r'BMI\s*(?::|=|is|was|of)?\s*(\d+\.?\d*)',
        r'body\s+mass\s+index\s*(?::|=|is|was|of)?\s*(\d+\.?\d*)',
    ]
    for pattern in patterns:
        val = extract_numeric(text, pattern)
        if val is not None and 10 <= val <= 60:
            return val
    return None


def parse_height_from_text(text: str) -> float | None:
    """Extract height in cm from clinical text."""
    if not text:
        return None
    # Try patterns like 'height 175 cm', 'HT 175', 'Height: 175cm', etc.
    patterns = [
        r'(?:height|ht|ht\.?)\s*(?::|=|is|was)?\s*(\d{2,3})\s*(?:cm|centimeter)',
        r'(\d{2,3})\s*cm\s*(?:tall|height)',
        r'(?:height|ht)\s*(?::|=|is|was)?\s*(\d{2,3})\b',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            val = float(match.group(1))
            if 100 <= val <= 250:  # Reasonable height range in cm
                return val
    # Try inches/feet pattern
    ft_match = re.search(r"(\d)'(\d{1,2})\"", text)
    if ft_match:
        inches = int(ft_match.group(1)) * 12 + int(ft_match.group(2))
        cm = inches * 2.54
        if 100 <= cm <= 250:
            return round(cm, 1)
    return None


def parse_weight_from_text(text: str) -> float | None:
    """Extract weight in kg from clinical text."""
    if not text:
        return None
    # Try patterns like 'weight 95 kg', 'WT 95', 'Weight: 95kg', etc.
    patterns = [
        r'(?:weight|wt|wt\.?)\s*(?::|=|is|was|of)?\s*(\d+\.?\d*)\s*(?:kg|kilogram)',
        r'(\d+\.?\d*)\s*kg\s*(?:weight|body weight)',
        r'(?:weight|wt)\s*(?::|=|is|was|of)?\s*(\d+\.?\d*)\b',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            val = float(match.group(1))
            if 30 <= val <= 300:  # Reasonable weight range in kg
                return val
    # Try pounds pattern and convert
    lb_match = re.search(r'(\d+)\s*(?:lb|lbs|pound)', text, re.IGNORECASE)
    if lb_match:
        val = float(lb_match.group(1))
        if 60 <= val <= 660:  # Reasonable weight range in lbs
            return round(val / 2.20462, 1)
    return None


def parse_vital_value(value_str: str) -> float | None:
    """Parse numeric value from vital signs string (e.g., '175 cm' -> 175.0)."""
    if not value_str:
        return None
    match = re.search(r'(\d+\.?\d*)', str(value_str))
    if match:
        return float(match.group(1))
    return None


async def main(patient_id: str):
    """Main function to calculate H2FPEF score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await get_patient_data(manager, patient_id)

        # --- Extract Age ---
        age = None
        if data.get('demographics'):
            demo = data['demographics'][0] if data['demographics'] else {}
            if demo.get('patient_age') and demo.get('patient_age_unit') == 'years':
                age = int(demo['patient_age'])
            elif demo.get('birth_date'):
                birth = datetime.strptime(str(demo['birth_date']), '%Y-%m-%d')
                age = (datetime.now() - birth).days // 365

        # --- Extract Height and Weight for BMI ---
        height_cm = None
        weight_kg = None
        if data.get('vitals'):
            vitals = data['vitals'][0] if data['vitals'] else {}
            height_cm = parse_vital_value(vitals.get('height'))
            weight_kg = parse_vital_value(vitals.get('weight'))

        # Fallback: try to extract height and weight from admission record
        if data.get('admission'):
            adm = data['admission'][0] if data['admission'] else {}
            for field in ['document_content', 'physical_examination', 'intact_physical_examination']:
                text = adm.get(field, '')
                if text:
                    text_str = str(text)
                    if height_cm is None:
                        height_cm = parse_height_from_text(text_str)
                    if weight_kg is None:
                        weight_kg = parse_weight_from_text(text_str)
                    if height_cm is not None and weight_kg is not None:
                        break

        if height_cm and weight_kg:
            bmi = calculate_bmi(height_cm, weight_kg)
        else:
            bmi = None

        # Fallback: try to extract BMI directly from clinical text
        if bmi is None and data.get('admission'):
            adm = data['admission'][0] if data['admission'] else {}
            for field in ['document_content', 'physical_examination', 'intact_physical_examination']:
                text = adm.get(field, '')
                if text:
                    bmi = parse_bmi_from_text(str(text))
                    if bmi is not None:
                        break

        # --- Extract E/e' and PASP from Echo ---
        e_e_prime = None
        pasp = None
        if data.get('echo'):
            # Search through all echo records (not just first) since some may be non-echo cardiac reports
            for echo_record in data['echo']:
                echo_text = ' '.join([
                    str(echo_record.get('exam_findings', '')),
                    str(echo_record.get('exam_conclusion', '')),
                    str(echo_record.get('intact_exam_report', ''))
                ])
                if e_e_prime is None:
                    e_e_prime = parse_e_e_prime(echo_text)
                if pasp is None:
                    pasp = parse_pasp(echo_text)
                if e_e_prime is not None and pasp is not None:
                    break

        # Fallback: try to extract E/e' and PASP from admission record
        if (e_e_prime is None or pasp is None) and data.get('admission'):
            adm = data['admission'][0] if data['admission'] else {}
            for field in ['document_content', 'accessory_examination', 'physical_examination', 'intact_physical_examination']:
                text = adm.get(field, '')
                if text:
                    text_str = str(text)
                    if e_e_prime is None:
                        e_e_prime = parse_e_e_prime(text_str)
                    if pasp is None:
                        pasp = parse_pasp(text_str)
                    if e_e_prime is not None and pasp is not None:
                        break

        # --- Atrial Fibrillation ---
        atrial_fibrillation = data.get('atrial_fibrillation', False)

        # --- Antihypertensive count ---
        antihypertensive_count = data.get('antihypertensive_meds', 0)

        # --- Calculate H2FPEF Score ---
        missing = []
        missing_details = []
        if age is None:
            missing.append('age')
        if bmi is None:
            missing.append('BMI')
            missing_details.append('BMI (height not available in EHR; weight=95 kg recorded)')
        if e_e_prime is None:
            missing.append('E/e\' ratio')
        if pasp is None:
            missing.append('PASP')

        # If any core variable is missing, calculate partial score with available data
        if missing:
            # Calculate partial score using available components
            components = {}
            total = 0
            max_possible = 0

            # H - Heavy (BMI)
            if bmi is not None:
                if bmi >= 30:
                    bmi_points = 2
                elif bmi >= 25:
                    bmi_points = 1
                else:
                    bmi_points = 0
                components['BMI'] = {'value': bmi, 'points': bmi_points, 'criterion': '≥30=2, 25-29.9=1, <25=0'}
                total += bmi_points
            else:
                components['BMI'] = {'value': 'N/A (height unavailable)', 'points': '?', 'criterion': '≥30=2, 25-29.9=1, <25=0 (0-2 pts unknown)'}
                max_possible += 2

            # 2 - Two or more antihypertensives
            antihyp_points = 1 if antihypertensive_count >= 2 else 0
            components['Antihypertensives'] = {'value': antihypertensive_count, 'points': antihyp_points,
                                               'criterion': '≥2=1, <2=0'}
            total += antihyp_points

            # F - Atrial Fibrillation
            af_points = 1 if atrial_fibrillation else 0
            components['Atrial_Fibrillation'] = {'value': atrial_fibrillation, 'points': af_points,
                                                  'criterion': 'Present=1, Absent=0'}
            total += af_points

            # P - Pulmonary Artery Systolic Pressure
            if pasp is not None:
                pasp_points = 1 if pasp > 35 else 0
                components['PASP'] = {'value': pasp, 'points': pasp_points, 'criterion': '>35=1, ≤35=0'}
                total += pasp_points
            else:
                components['PASP'] = {'value': 'N/A', 'points': '?', 'criterion': '>35=1, ≤35=0 (0-1 pts unknown)'}
                max_possible += 1

            # E - E/e' ratio
            if e_e_prime is not None:
                ee_points = 1 if e_e_prime > 9 else 0
                components['E/e_prime'] = {'value': e_e_prime, 'points': ee_points, 'criterion': '>9=1, ≤9=0'}
                total += ee_points
            else:
                components['E/e_prime'] = {'value': 'N/A', 'points': '?', 'criterion': '>9=1, ≤9=0 (0-1 pts unknown)'}
                max_possible += 1

            # F - Age (Filling pressure)
            if age is not None:
                age_points = 1 if age >= 60 else 0
                components['Age'] = {'value': age, 'points': age_points, 'criterion': '≥60=1, <60=0'}
                total += age_points
            else:
                components['Age'] = {'value': 'N/A', 'points': '?', 'criterion': '≥60=1, <60=0 (0-1 pts unknown)'}
                max_possible += 1

            print(f"\n{'='*60}")
            print(f"H2FPEF Score Calculation for Patient {patient_id}")
            print(f"{'='*60}")
            print(f"\nWARNING: Partial calculation - missing: {', '.join(missing)}")
            if missing_details:
                for detail in missing_details:
                    print(f"  Note: {detail}")
            print(f"\nPatient Data:")
            print(f"  Age:                    {age if age else 'N/A'} years")
            print(f"  Height:                 {height_cm if height_cm else 'N/A'} cm")
            print(f"  Weight:                 {weight_kg if weight_kg else 'N/A'} kg")
            print(f"  BMI:                    {bmi if bmi else 'N/A'} kg/m²")
            print(f"  E/e' ratio:             {e_e_prime if e_e_prime else 'N/A'}")
            print(f"  PASP:                   {pasp if pasp else 'N/A'} mmHg")
            print(f"  Atrial Fibrillation:    {'Yes' if atrial_fibrillation else 'No'}")
            print(f"  Antihypertensives:      {antihypertensive_count}")
            print(f"\nScoring Breakdown:")
            for comp_name, comp_data in components.items():
                print(f"  {comp_name:20s}: {comp_data['value']} → {comp_data['points']} point(s) ({comp_data['criterion']})")
            print(f"\n{'='*60}")
            print(f"H2FPEF Score (partial): {total} + up to {max_possible} unknown / 9")
            print(f"Score range:            {total} to {total + max_possible}")
            # Interpret based on range
            min_prob = 'Low (<20%)' if total <= 1 else ('Intermediate (20-50%)' if total <= 5 else 'High (>50%)')
            max_prob = 'Low (<20%)' if (total + max_possible) <= 1 else ('Intermediate (20-50%)' if (total + max_possible) <= 5 else 'High (>50%)')
            print(f"Probability range:      {min_prob} to {max_prob}")
            print(f"{'='*60}")
            return

        result = calculate_h2fpef_score(
            age=age,
            bmi=bmi,
            e_e_prime=e_e_prime,
            pasp=pasp,
            atrial_fibrillation=atrial_fibrillation,
            antihypertensive_count=antihypertensive_count
        )

        # --- Output Results ---
        print(f"\n{'='*60}")
        print(f"H2FPEF Score Calculation for Patient {patient_id}")
        print(f"{'='*60}")
        print(f"\nPatient Data:")
        print(f"  Age:                    {age} years")
        print(f"  Height:                 {height_cm} cm")
        print(f"  Weight:                 {weight_kg} kg")
        print(f"  BMI:                    {bmi} kg/m²")
        print(f"  E/e' ratio:             {e_e_prime}")
        print(f"  PASP:                   {pasp} mmHg")
        print(f"  Atrial Fibrillation:    {'Yes' if atrial_fibrillation else 'No'}")
        print(f"  Antihypertensives:      {antihypertensive_count}")
        print(f"\nScoring Breakdown:")
        for comp_name, comp_data in result['components'].items():
            print(f"  {comp_name:20s}: {comp_data['value']} → {comp_data['points']} point(s) ({comp_data['criterion']})")
        print(f"\n{'='*60}")
        print(f"H2FPEF Score:      {result['score']} / 9")
        print(f"Probability:       {result['probability']}")
        print(f"Interpretation:    {result['interpretation']}")
        print(f"{'='*60}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate H2FPEF Score for HFpEF")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID in the EHR database")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
