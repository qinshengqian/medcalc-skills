#!/usr/bin/env python3
"""
Centor Score (Modified/McIsaac) for Strep Pharyngitis Calculator

Calculates the Modified Centor Score to estimate the probability of 
Group A Streptococcus pharyngitis based on clinical criteria and age.
"""

import os
import argparse
import asyncio
from datetime import datetime
from mymcp.manager import MCPManager


def parse_temperature(temp_str):
    """Parse temperature string to float, handling various formats."""
    if not temp_str:
        return None
    try:
        return float(str(temp_str).strip())
    except (ValueError, TypeError):
        return None


def extract_age_from_exam(exam_findings, clinic_diag_name, medical_history):
    """Try to extract age from examination report text."""
    import re
    text = f"{exam_findings or ''} {medical_history or ''}"
    # Look for age patterns
    age_match = re.search(r'(\d{1,3})\s*[-]?\s*year[-]?old', text, re.IGNORECASE)
    if age_match:
        return int(age_match.group(1))
    return None


def check_cough_absence(medical_history, exam_findings):
    """Check if cough is absent based on clinical text."""
    text = f"{medical_history or ''} {exam_findings or ''}".lower()
    # Check for explicit denial of cough
    if 'denies cough' in text or 'no cough' in text or 'absence of cough' in text:
        return True
    # Check for presence of cough
    if 'cough' in text and 'denies' not in text and 'no ' not in text:
        return False
    # Default: not documented clearly
    return None


def check_tonsillar_exudate(exam_findings):
    """Check for tonsillar exudate or swelling."""
    text = (exam_findings or '').lower()
    if 'exudate' in text or 'exudates' in text or 'tonsillar swelling' in text:
        return True
    if 'tonsil' in text and ('enlarg' in text or 'swell' in text or '2+' in text or '3+' in text):
        return True
    return False


def check_cervical_lymphadenopathy(exam_findings):
    """Check for tender anterior cervical lymphadenopathy."""
    text = (exam_findings or '').lower()
    if ('cervical' in text or 'lymph' in text) and ('tender' in text or 'adenopathy' in text):
        return True
    if 'anterior cervical' in text and ('node' in text or 'lymph' in text):
        return True
    return False


def check_fever(temperature_value):
    """Check if temperature indicates fever >38°C."""
    if temperature_value is None:
        return None
    return temperature_value > 38.0


def calculate_age_from_birthdate(birth_date):
    """Calculate age from birth date."""
    if not birth_date:
        return None
    try:
        if isinstance(birth_date, str):
            birth_date = datetime.strptime(birth_date, '%Y-%m-%d').date()
        today = datetime.now().date()
        age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
        return age
    except (ValueError, TypeError):
        return None


def get_age_points(age):
    """Get age-related points for Modified Centor Score."""
    if age is None:
        return 0  # Default if age unknown
    if age < 15:
        return 1
    elif age <= 44:
        return 0
    else:  # age >= 45
        return -1


def get_risk_category(score):
    """Determine risk category and recommendation based on score."""
    if score <= 1:
        return {
            "risk_category": "Low Risk",
            "strep_probability": "1-2.5%",
            "recommendation": "No testing or antibiotic needed; consider supportive care."
        }
    elif score == 2:
        return {
            "risk_category": "Low-Intermediate Risk",
            "strep_probability": "4-6%",
            "recommendation": "Optional rapid antigen test; if negative, no culture needed."
        }
    elif score == 3:
        return {
            "risk_category": "Intermediate Risk",
            "strep_probability": "11-17%",
            "recommendation": "Obtain rapid antigen test; if negative, perform throat culture; if positive, treat."
        }
    else:  # score 4-5
        return {
            "risk_category": "High Risk",
            "strep_probability": "25-30%",
            "recommendation": "Obtain rapid antigen test; if negative, perform throat culture; consider empiric treatment."
        }


def parse_mcp_result(result):
    """Parse the result returned by MCPManager.execute().
    
    Expected format: '[{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]'
    """
    import json
    if result is None:
        return []
    
    # Parse string to JSON if needed
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    
    # If it's a list, check for sql_id/result structure
    if isinstance(parsed, list):
        if len(parsed) > 0 and isinstance(parsed[0], dict):
            item = parsed[0]
            # Check for the sql_id/result wrapper structure
            if 'result' in item:
                inner = item['result']
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except json.JSONDecodeError:
                        return []
                return [inner] if inner else []
            # No 'result' key, treat items directly as rows
            return parsed
        return parsed
    
    # If it's a dict, check for result key
    if isinstance(parsed, dict):
        if 'result' in parsed:
            inner = parsed['result']
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []
        return [parsed]
    
    return []


async def main():
    parser = argparse.ArgumentParser(description='Centor Score (Modified/McIsaac) Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient information for birth date and gender
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"}
    )

    patient_rows = parse_mcp_result(patient_result)
    patient_data = patient_rows[0] if patient_rows else None

    # Query vital signs for temperature
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT patient_id, temperature, measure_time FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 5"}
    )

    vitals_rows = parse_mcp_result(vitals_result)
    temperature_value = parse_temperature(vitals_rows[0].get('temperature')) if vitals_rows else None

    # Query examination report for clinical findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT patient_id, exam_findings, exam_conclusion, clinic_diag_name, medical_history, patient_age FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY report_time DESC LIMIT 5"}
    )

    exam_rows = parse_mcp_result(exam_result)
    exam_findings = None
    medical_history = None
    exam_age = None
    if exam_rows:
        exam_findings = exam_rows[0].get('exam_findings', '')
        medical_history = exam_rows[0].get('medical_history', '')
        exam_age = exam_rows[0].get('patient_age')

    # Determine age
    age = None
    if patient_data and patient_data.get('birth_date'):
        age = calculate_age_from_birthdate(patient_data['birth_date'])
    if age is None and exam_age:
        age = exam_age
    if age is None:
        age = extract_age_from_exam(exam_findings, '', medical_history)

    # Evaluate each Centor criterion
    has_exudate = check_tonsillar_exudate(exam_findings)
    has_lymphadenopathy = check_cervical_lymphadenopathy(exam_findings)
    has_fever = check_fever(temperature_value)
    cough_absent = check_cough_absence(medical_history, exam_findings)

    # Calculate score
    score = 0
    score_details = []

    # Tonsillar exudate
    if has_exudate:
        score += 1
        score_details.append("Tonsillar exudate/swelling: +1 (present)")
    else:
        score_details.append("Tonsillar exudate/swelling: +0 (absent/not documented)")

    # Tender anterior cervical lymphadenopathy
    if has_lymphadenopathy:
        score += 1
        score_details.append("Tender anterior cervical lymphadenopathy: +1 (present)")
    else:
        score_details.append("Tender anterior cervical lymphadenopathy: +0 (absent/not documented)")

    # Fever >38°C
    if has_fever is True:
        score += 1
        score_details.append(f"Fever >38°C: +1 (present, temp={temperature_value}°C)")
    elif has_fever is False:
        score_details.append(f"Fever >38°C: +0 (absent, temp={temperature_value}°C)")
    else:
        score_details.append("Fever >38°C: unable to determine (no temperature data)")

    # Absence of cough
    if cough_absent is True:
        score += 1
        score_details.append("Absence of cough: +1 (cough absent)")
    elif cough_absent is False:
        score_details.append("Absence of cough: +0 (cough present)")
    else:
        score_details.append("Absence of cough: unable to determine from documentation")

    # Age adjustment
    age_pts = get_age_points(age)
    score += age_pts
    if age is not None:
        if age_pts == 1:
            score_details.append(f"Age ({age} years, <15): +1")
        elif age_pts == 0:
            score_details.append(f"Age ({age} years, 15-44): +0")
        else:
            score_details.append(f"Age ({age} years, ≥45): -1")
    else:
        score_details.append("Age: unable to determine (defaulting to +0)")

    # Get risk category
    risk_info = get_risk_category(score)

    # Output results
    print("=" * 60)
    print("Centor Score (Modified/McIsaac) for Strep Pharyngitis")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)
    print()
    print("Criteria Breakdown:")
    for detail in score_details:
        print(f"  - {detail}")
    print()
    print(f"Total Score: {score}")
    print(f"Risk Category: {risk_info['risk_category']}")
    print(f"Estimated Strep Probability: {risk_info['strep_probability']}")
    print(f"Recommendation: {risk_info['recommendation']}")
    print()
    print("=" * 60)

    await manager.cleanup()


if __name__ == '__main__':
    asyncio.run(main())
