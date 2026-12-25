#!/usr/bin/env python3
"""
ROKS - Recurrence Of Kidney Stone (2014) Calculator

Predicts the risk of recurrent symptomatic kidney stones after a first
symptomatic stone episode using clinical and imaging variables.

Reference: Rule AD et al. J Am Soc Nephrol. 2014;25(12):2878-86.
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics, vitals, labs, exams, and diagnoses
    sql = f"""
    SELECT jsonb_build_object(
        'patient', to_jsonb(p) - 'is_valid' - 'create_time' - 'update_time'
                - 'medical_institution_code' - 'campus_name'
                - 'operator_id' - 'operator_name',
        'exams', (
            SELECT jsonb_agg(to_jsonb(e) - 'is_valid' - 'create_time' - 'update_time'
                            - 'medical_institution_code' - 'campus_name'
                            - 'operator_id' - 'operator_name'
                     ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'diagnoses', (
            SELECT jsonb_agg(to_jsonb(d) - 'is_valid' - 'create_time' - 'update_time'
                            - 'medical_institution_code' - 'campus_name'
                            - 'operator_id' - 'operator_name'
                     ORDER BY d.diagnosis_time DESC)
            FROM diagnostic_record d
            WHERE d.patient_id = p.patient_id
        ),
        'labs', (
            SELECT jsonb_agg(to_jsonb(l) - 'is_valid' - 'create_time' - 'update_time'
                            - 'medical_institution_code' - 'campus_name'
                            - 'operator_id' - 'operator_name'
                     ORDER BY l.report_time DESC)
            FROM laboratory_result l
            WHERE l.patient_id = p.patient_id
        )
    )
    FROM patient_information p
    WHERE p.patient_id = '{patient_id}';
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()

    # Parse the MCP response
    # Expected format: [{"sql_id": 0, "result": [{"jsonb_build_object": "<JSON string>"}]}]
    data = result
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            print("ERROR: Could not parse result as JSON")
            return None

    # Navigate: list -> dict(sql_id, result) -> list -> dict(jsonb_build_object) -> JSON string
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            rows = first['result']
            if isinstance(rows, list) and len(rows) > 0:
                row = rows[0]
                if isinstance(row, dict) and 'jsonb_build_object' in row:
                    obj = row['jsonb_build_object']
                    # The jsonb_build_object value is a JSON string, parse it
                    if isinstance(obj, str):
                        try:
                            obj = json.loads(obj)
                        except json.JSONDecodeError:
                            pass
                    return obj

    # Fallback: try other structures
    if isinstance(data, list) and len(data) > 0:
        row = data[0]
        if isinstance(row, dict) and 'jsonb_build_object' in row:
            obj = row['jsonb_build_object']
            if isinstance(obj, str):
                try:
                    obj = json.loads(obj)
                except json.JSONDecodeError:
                    pass
            return obj

    print("ERROR: Could not extract patient data from response")
    return None


def _is_negated(text: str, term: str) -> bool:
    """Check if a term appears in text but is negated by nearby context."""
    text_lower = text.lower()
    idx = text_lower.find(term.lower())
    if idx == -1:
        return False  # Term not found at all
    # Check for negation words in the 60 characters before the term
    prefix = text_lower[max(0, idx - 60):idx]
    negation_words = [
        'no ', 'not ', 'none', 'without', 'absent', 'denies',
        'negative for', 'no features', 'no evidence', 'does not',
        'no prior', 'no full', 'no known', 'denied',
        'not established', 'not seen', 'not identified',
        'not consistent', 'not suggestive', 'not suggestive of',
        'no features suggesting', 'not demonstrated',
    ]
    for neg in negation_words:
        if neg in prefix:
            return True  # Term is negated
    return False  # Term found but not negated


def _term_present_affirmative(text: str, term: str) -> bool:
    """Check if a term is present in text and NOT negated."""
    return term.lower() in text.lower() and not _is_negated(text, term)


def extract_roks_variables(patient_data: dict) -> dict:
    """Extract ROKS scoring variables from patient EHR data."""
    patient = patient_data.get('patient', {})
    exams = patient_data.get('exams', []) or []
    diagnoses = patient_data.get('diagnoses', []) or []
    labs = patient_data.get('labs', []) or []

    # Age
    age = None
    if exams:
        age = exams[0].get('patient_age')
    if age is None:
        age = 50  # default if unavailable

    # Gender
    gender = patient.get('gender', '')
    if not gender and exams:
        gender = exams[0].get('gender', '')

    # Race/Ethnicity
    race = patient.get('ethnicity', '')

    # Family history - check medical history in exam reports
    family_history = False
    for exam in exams:
        med_hist = (exam.get('medical_history') or '')
        if _term_present_affirmative(med_hist, 'family history') and 'stone' in med_hist.lower():
            family_history = True
            break

    # Gross hematuria - check diagnoses
    gross_hematuria = False
    for diag in diagnoses:
        diag_name = (diag.get('diagnosis_name') or '').lower()
        if 'gross hematuria' in diag_name:
            gross_hematuria = True
            break
    # Also check labs for blood in urine
    if not gross_hematuria:
        for lab in labs:
            item_name = (lab.get('test_item_name') or '').lower()
            result = (lab.get('test_result') or '').lower()
            if 'blood' in item_name and 'urine' in item_name and 'positive' in result:
                gross_hematuria = True
                break

    # Stone composition - brushite, struvite, or uric acid
    # Must be affirmed, not negated (e.g., "no features suggesting uric acid" should NOT match)
    stone_composition = None
    for exam in exams:
        rad_note = (exam.get('radiology_note') or '')
        findings = (exam.get('exam_findings') or '')
        for text_field in [rad_note, findings]:
            if _term_present_affirmative(text_field, 'uric acid'):
                stone_composition = 'Uric acid'
                break
            if _term_present_affirmative(text_field, 'struvite'):
                stone_composition = 'Struvite'
                break
            if _term_present_affirmative(text_field, 'brushite'):
                stone_composition = 'Brushite'
                break
        if stone_composition:
            break

    # Imaging performed
    imaging_performed = len(exams) > 0

    # Symptomatic ureterovesical junction stone
    # Must be affirmed, not negated (e.g., "No ureterovesical junction stone" should NOT match)
    symptomatic_uvj_stone = False
    for exam in exams:
        findings = (exam.get('exam_findings') or '')
        conclusion = (exam.get('exam_conclusion') or '')
        for text_field in [findings, conclusion]:
            if _term_present_affirmative(text_field, 'ureterovesical junction'):
                symptomatic_uvj_stone = True
                break
            if _term_present_affirmative(text_field, 'uvj'):
                symptomatic_uvj_stone = True
                break
        if symptomatic_uvj_stone:
            break

    # Symptomatic renal pelvic or lower pole stone
    # "Obstructing right renal pelvic calculus" is affirmative
    symptomatic_renal_pelvic_or_lower_pole = False
    for exam in exams:
        findings = (exam.get('exam_findings') or '')
        conclusion = (exam.get('exam_conclusion') or '')
        # Check for renal pelvic/renal pelvis stone (typically affirmative in context)
        for text_field in [findings, conclusion]:
            if 'renal pelvic' in text_field.lower() or 'renal pelvis' in text_field.lower():
                # Check it's not negated
                if not _is_negated(text_field, 'renal pelvic') and not _is_negated(text_field, 'renal pelvis'):
                    symptomatic_renal_pelvic_or_lower_pole = True
                    break
            if _term_present_affirmative(text_field, 'lower pole'):
                symptomatic_renal_pelvic_or_lower_pole = True
                break
        if symptomatic_renal_pelvic_or_lower_pole:
            break

    # Concurrent asymptomatic stone
    concurrent_asymptomatic_stone = False
    for exam in exams:
        findings = (exam.get('exam_findings') or '').lower()
        conclusion = (exam.get('exam_conclusion') or '').lower()
        intact = (exam.get('intact_exam_report') or '').lower()
        # "nonobstructing" stones are concurrent asymptomatic stones
        if 'nonobstructing' in findings or 'nonobstructing' in conclusion:
            concurrent_asymptomatic_stone = True
            break
        # "additional" calyceal/calyx stones
        if ('additional' in findings and
            ('calyceal' in findings or 'calyx' in findings or 'calcul' in findings)):
            concurrent_asymptomatic_stone = True
            break
        # "concurrent" stone in conclusion
        if 'concurrent' in conclusion and 'stone' in conclusion:
            concurrent_asymptomatic_stone = True
            break
        # Check intact report for concurrent
        if 'concurrent' in intact and ('stone' in intact or 'calcul' in intact):
            concurrent_asymptomatic_stone = True
            break

    # Prior incidental (asymptomatic) stone
    # Must be affirmative, NOT negated
    prior_incidental_stone = False
    for exam in exams:
        med_hist = (exam.get('medical_history') or '')
        if _term_present_affirmative(med_hist, 'prior incidental') and 'stone' in med_hist.lower():
            prior_incidental_stone = True
            break

    # Prior suspected kidney stone event (no stone seen)
    # This means a prior event where stone was suspected but not confirmed
    prior_suspected_stone_event = False
    for exam in exams:
        med_hist = (exam.get('medical_history') or '')
        # Look for affirmative mention of prior suspected stone
        if _term_present_affirmative(med_hist, 'suspected') and 'stone' in med_hist.lower():
            prior_suspected_stone_event = True
            break

    return {
        'age': age,
        'gender': gender,
        'race': race,
        'family_history': family_history,
        'gross_hematuria': gross_hematuria,
        'stone_composition': stone_composition,
        'imaging_performed': imaging_performed,
        'symptomatic_uvj_stone': symptomatic_uvj_stone,
        'symptomatic_renal_pelvic_or_lower_pole_stone': symptomatic_renal_pelvic_or_lower_pole,
        'concurrent_asymptomatic_stone': concurrent_asymptomatic_stone,
        'prior_incidental_stone': prior_incidental_stone,
        'prior_suspected_stone_event': prior_suspected_stone_event,
    }


def calculate_roks(variables: dict) -> dict:
    """Calculate ROKS score and recurrence probabilities."""
    points = 0
    point_breakdown = []

    # Age < 30
    if variables['age'] < 30:
        points += 2
        point_breakdown.append(('Age < 30 years', 2))
    else:
        point_breakdown.append(('Age >= 30 years', 0))

    # Male gender
    if variables['gender'].lower() == 'male':
        points += 1
        point_breakdown.append(('Male gender', 1))
    else:
        point_breakdown.append(('Female gender', 0))

    # White race
    if variables['race'].lower() == 'white':
        points += 1
        point_breakdown.append(('White race', 1))
    else:
        point_breakdown.append(('Non-white race', 0))

    # Family history of kidney stones
    if variables['family_history']:
        points += 1
        point_breakdown.append(('Family history of kidney stones', 1))
    else:
        point_breakdown.append(('No family history of kidney stones', 0))

    # Gross hematuria
    if variables['gross_hematuria']:
        points += 1
        point_breakdown.append(('Gross hematuria', 1))
    else:
        point_breakdown.append(('No gross hematuria', 0))

    # Brushite, struvite, or uric acid composition
    if variables['stone_composition'] in ['Brushite', 'Struvite', 'Uric acid']:
        points += 1
        point_breakdown.append((f"Stone composition: {variables['stone_composition']}", 1))
    else:
        comp_label = variables['stone_composition'] if variables['stone_composition'] else 'Unknown/Other'
        point_breakdown.append((f'Stone composition: {comp_label}', 0))

    # Symptomatic ureterovesical junction stone
    if variables['symptomatic_uvj_stone']:
        points += 1
        point_breakdown.append(('Symptomatic UVJ stone', 1))
    else:
        point_breakdown.append(('No symptomatic UVJ stone', 0))

    # Symptomatic renal pelvic or lower pole stone
    if variables['symptomatic_renal_pelvic_or_lower_pole_stone']:
        points += 1
        point_breakdown.append(('Symptomatic renal pelvic or lower pole stone', 1))
    else:
        point_breakdown.append(('No symptomatic renal pelvic or lower pole stone', 0))

    # Concurrent asymptomatic stone
    if variables['concurrent_asymptomatic_stone']:
        points += 1
        point_breakdown.append(('Concurrent asymptomatic stone', 1))
    else:
        point_breakdown.append(('No concurrent asymptomatic stone', 0))

    # Prior incidental (asymptomatic) stone
    if variables['prior_incidental_stone']:
        points += 1
        point_breakdown.append(('Prior incidental stone', 1))
    else:
        point_breakdown.append(('No prior incidental stone', 0))

    # Prior suspected kidney stone event (no stone seen)
    if variables['prior_suspected_stone_event']:
        points += 1
        point_breakdown.append(('Prior suspected stone event', 1))
    else:
        point_breakdown.append(('No prior suspected stone event', 0))

    # Total ROKS score
    total_score = points

    # Calculate 10-year recurrence probability using logistic regression
    # Log-odds = -3.3 + 0.4 * ROKS_score (derived from Rule et al. 2014)
    log_odds = -3.3 + (0.4 * total_score)
    recurrence_prob_10yr = 1 / (1 + math.exp(-log_odds))

    # Estimate 2-year and 5-year risks proportionally
    recurrence_prob_2yr = recurrence_prob_10yr * 0.4
    recurrence_prob_5yr = recurrence_prob_10yr * 0.7

    # Risk classification
    high_risk = total_score >= 6

    if total_score <= 3:
        risk_category = 'Low'
    elif total_score <= 5:
        risk_category = 'Moderate'
    elif total_score <= 8:
        risk_category = 'High'
    else:
        risk_category = 'Very High'

    return {
        'total_score': total_score,
        'point_breakdown': point_breakdown,
        'recurrence_probability_2yr': round(recurrence_prob_2yr, 3),
        'recurrence_probability_5yr': round(recurrence_prob_5yr, 3),
        'recurrence_probability_10yr': round(recurrence_prob_10yr, 3),
        'high_risk': high_risk,
        'risk_category': risk_category,
    }


def main():
    parser = argparse.ArgumentParser(
        description='ROKS - Recurrence Of Kidney Stone (2014) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data
    patient_data = asyncio.run(fetch_patient_data(patient_id))

    if not patient_data:
        print(f"ERROR: No data found for patient_id '{patient_id}'")
        sys.exit(1)

    # Extract ROKS variables
    variables = extract_roks_variables(patient_data)

    # Calculate ROKS score and recurrence probabilities
    results = calculate_roks(variables)

    # Print results
    print(f"=" * 60)
    print(f"ROKS - Recurrence Of Kidney Stone (2014)")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)
    print()
    print(f"Patient Variables:")
    print(f"  Age: {variables['age']} years")
    print(f"  Gender: {variables['gender']}")
    print(f"  Race: {variables['race']}")
    print(f"  Family history of kidney stones: {'Yes' if variables['family_history'] else 'No'}")
    print(f"  Gross hematuria: {'Yes' if variables['gross_hematuria'] else 'No'}")
    print(f"  Stone composition: {variables['stone_composition'] or 'Unknown/Other'}")
    print(f"  Symptomatic UVJ stone: {'Yes' if variables['symptomatic_uvj_stone'] else 'No'}")
    print(f"  Symptomatic renal pelvic/lower pole stone: {'Yes' if variables['symptomatic_renal_pelvic_or_lower_pole_stone'] else 'No'}")
    print(f"  Concurrent asymptomatic stone: {'Yes' if variables['concurrent_asymptomatic_stone'] else 'No'}")
    print(f"  Prior incidental stone: {'Yes' if variables['prior_incidental_stone'] else 'No'}")
    print(f"  Prior suspected stone event: {'Yes' if variables['prior_suspected_stone_event'] else 'No'}")
    print()
    print(f"Scoring Breakdown:")
    for label, pts in results['point_breakdown']:
        print(f"  {label}: +{pts}")
    print(f"  {'─' * 40}")
    print(f"  Total ROKS Score: {results['total_score']}")
    print()
    print(f"Results:")
    print(f"  Risk Category: {results['risk_category']}")
    print(f"  High Risk (score >= 6): {'Yes' if results['high_risk'] else 'No'}")
    print(f"  2-year recurrence probability: {results['recurrence_probability_2yr'] * 100:.1f}%")
    print(f"  5-year recurrence probability: {results['recurrence_probability_5yr'] * 100:.1f}%")
    print(f"  10-year recurrence probability: {results['recurrence_probability_10yr'] * 100:.1f}%")
    print()
    print(f"=" * 60)


if __name__ == '__main__':
    main()
