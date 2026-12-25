#!/usr/bin/env python3
"""
4-Level Pulmonary Embolism Clinical Probability Score (4PEPS) Calculator

Calculates the 4PEPS score for a given patient based on EHR data.
10 binary criteria, each worth 1 point:
1. Age >= 65 years
2. Heart rate >= 100 bpm
3. Prior VTE
4. Active cancer
5. Surgery or immobilization within past 30 days
6. Hemoptysis
7. Unilateral leg swelling with tenderness
8. Pleuritic chest pain
9. Exogenous estrogen or progesterone use
10. Recent trauma within 30 days
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL result from MCP executor, handling nested format."""
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    else:
        parsed = raw_result
    # Handle format: [{"sql_id": 0, "result": [{...}]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and 'result' in first:
            return first['result']
        return parsed
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from EHR database."""
    data = {}

    # Query visit_inpatient for age and gender
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_age, patient_age_unit, gender
                        FROM visit_inpatient
                        WHERE patient_id = '{patient_id}'
                        LIMIT 1"""
        }
    )
    age_rows = parse_sql_result(age_result)
    if age_rows and len(age_rows) > 0:
        row = age_rows[0]
        data['age'] = row.get('patient_age')
        data['age_unit'] = row.get('patient_age_unit', 'years')
        data['gender'] = row.get('gender', '')

    # Query vital_signs for heart rate
    hr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT heart_rate, pulse, systolic_pressure, diastolic_pressure,
                        breathe, temperature
                        FROM vital_signs
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                        ORDER BY measure_time DESC NULLS LAST
                        LIMIT 1"""
        }
    )
    hr_rows = parse_sql_result(hr_result)
    if hr_rows and len(hr_rows) > 0:
        row = hr_rows[0]
        data['heart_rate'] = row.get('heart_rate')
        data['temperature'] = row.get('temperature')

    # Query admission_record for clinical history and physical exam
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT chief_complaints, present_illness, past_medical_history,
                        personal_history, physical_examination, admission_diagnosis
                        FROM admission_record
                        WHERE patient_id = '{patient_id}'
                        LIMIT 1"""
        }
    )
    adm_rows = parse_sql_result(adm_result)
    if adm_rows and len(adm_rows) > 0:
        row = adm_rows[0]
        data['chief_complaints'] = row.get('chief_complaints', '') or ''
        data['present_illness'] = row.get('present_illness', '') or ''
        data['past_medical_history'] = row.get('past_medical_history', '') or ''
        data['personal_history'] = row.get('personal_history', '') or ''
        data['physical_examination'] = row.get('physical_examination', '') or ''
        data['admission_diagnosis'] = row.get('admission_diagnosis', '') or ''

    # Query diagnostic_record for VTE and cancer history
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_class_name
                        FROM diagnostic_record
                        WHERE patient_id = '{patient_id}' AND is_valid = true"""
        }
    )
    diag_rows = parse_sql_result(diag_result)
    data['diagnoses'] = diag_rows if diag_rows else []

    return data


def calculate_4peps(data: dict) -> dict:
    """Calculate the 4PEPS score based on patient data."""
    criteria = {}
    score = 0

    # 1. Age >= 65 years
    age = data.get('age')
    if age is not None:
        try:
            age_val = int(age)
            age_criteria = age_val >= 65
        except (ValueError, TypeError):
            age_criteria = False
    else:
        age_criteria = False
    criteria['age_ge_65'] = age_criteria
    if age_criteria:
        score += 1

    # 2. Heart rate >= 100 bpm
    hr = data.get('heart_rate')
    if hr is not None:
        try:
            hr_val = int(hr)
            hr_criteria = hr_val >= 100
        except (ValueError, TypeError):
            hr_criteria = False
    else:
        hr_criteria = False
    criteria['heart_rate_ge_100'] = hr_criteria
    if hr_criteria:
        score += 1

    # Combine text fields for keyword searching
    all_text = ' '.join([
        data.get('chief_complaints', ''),
        data.get('present_illness', ''),
        data.get('past_medical_history', ''),
        data.get('personal_history', ''),
        data.get('physical_examination', ''),
        data.get('admission_diagnosis', '')
    ]).lower()

    diagnoses_text = ' '.join([
        d.get('diagnosis_name', '') for d in data.get('diagnoses', [])
    ]).lower()

    combined_text = all_text + ' ' + diagnoses_text

    # 3. Prior VTE (history of DVT or PE)
    vte_keywords = ['prior vte', 'previous dvt', 'history of dvt', 'history of pe',
                     'history of pulmonary embolism', 'history of deep vein',
                     'prior dvt', 'prior pe', 'prior pulmonary embolism',
                     'recurrent dvt', 'recurrent pe', 'recurrent vte']
    prior_vte = any(kw in combined_text for kw in vte_keywords)
    # Check for explicit denial
    if 'no prior vte' in combined_text or 'no previous vte' in combined_text:
        prior_vte = False
    criteria['prior_vte'] = prior_vte
    if prior_vte:
        score += 1

    # 4. Active cancer
    cancer_keywords = ['active cancer', 'malignancy', 'chemotherapy', 'chemo',
                       'metastatic', 'metastasis', 'palliative', 'oncology',
                       'carcinoma', 'lymphoma', 'leukemia']
    active_cancer = any(kw in combined_text for kw in cancer_keywords)
    if 'no active cancer' in combined_text or 'no cancer' in combined_text:
        active_cancer = False
    criteria['active_cancer'] = active_cancer
    if active_cancer:
        score += 1

    # 5. Surgery or immobilization within past 30 days
    surgery_keywords = ['recent surgery', 'postoperative', 'post-operative',
                        'immobilization', 'immobilised', 'immobilized',
                        'bedrest', 'bed rest', 'surgery within']
    surgery_immob = any(kw in combined_text for kw in surgery_keywords)
    if 'no recent surgery' in combined_text or 'no surgery' in combined_text:
        surgery_immob = False
    criteria['surgery_immobilization_30d'] = surgery_immob
    if surgery_immob:
        score += 1

    # 6. Hemoptysis
    hemoptysis_keywords = ['hemoptysis', 'haemoptysis', 'coughing up blood',
                           'blood in sputum', 'bloody sputum']
    hemoptysis = any(kw in combined_text for kw in hemoptysis_keywords)
    if 'denies hemoptysis' in combined_text or 'no hemoptysis' in combined_text:
        hemoptysis = False
    criteria['hemoptysis'] = hemoptysis
    if hemoptysis:
        score += 1

    # 7. Unilateral leg swelling with tenderness
    leg_swelling_keywords = ['leg swelling', 'calf swelling', 'leg tenderness',
                             'calf tenderness', 'unilateral swelling',
                             'pitting edema', 'leg edema', 'calf edema',
                             'lower extremity swelling', 'lower limb swelling',
                             'circumference difference']
    leg_tenderness_keywords = ['calf tenderness', 'leg tenderness', 'tenderness',
                               'pain in left lower', 'pain in right lower',
                               'left calf', 'right calf']
    has_leg_swelling = any(kw in combined_text for kw in leg_swelling_keywords)
    has_leg_tenderness = any(kw in combined_text for kw in leg_tenderness_keywords)
    unilateral_leg_swelling_tenderness = has_leg_swelling and has_leg_tenderness
    criteria['unilateral_leg_swelling_with_tenderness'] = unilateral_leg_swelling_tenderness
    if unilateral_leg_swelling_tenderness:
        score += 1

    # 8. Pleuritic chest pain
    pleuritic_keywords = ['pleuritic', 'pleuritic chest pain', 'pleurisy',
                          'pain when breathing', 'worsens when breathing',
                          'worsens with inspiration', 'inspiratory chest pain']
    pleuritic_chest_pain = any(kw in combined_text for kw in pleuritic_keywords)
    criteria['pleuritic_chest_pain'] = pleuritic_chest_pain
    if pleuritic_chest_pain:
        score += 1

    # 9. Exogenous estrogen or progesterone use
    estrogen_keywords = ['estrogen', 'oestrogen', 'progesterone', 'progestin',
                         'hormone therapy', 'hormone replacement', 'hrt',
                         'transdermal estrogen', 'oral contraceptive',
                         'birth control pill', 'ocp']
    estrogen_use = any(kw in combined_text for kw in estrogen_keywords)
    criteria['exogenous_estrogen_progesterone'] = estrogen_use
    if estrogen_use:
        score += 1

    # 10. Recent trauma within 30 days
    trauma_keywords = ['recent trauma', 'trauma within', 'injury within',
                       'fracture within', 'recent injury', 'acute injury']
    recent_trauma = any(kw in combined_text for kw in trauma_keywords)
    if 'no recent trauma' in combined_text or 'no trauma' in combined_text:
        recent_trauma = False
    criteria['recent_trauma_30d'] = recent_trauma
    if recent_trauma:
        score += 1

    # Determine probability level
    if score == 0:
        level = 'Very Low'
        prevalence = '~1%'
        recommendation = 'PE can be safely excluded without D-dimer testing'
    elif score <= 2:
        level = 'Low'
        prevalence = '~5-10%'
        recommendation = 'D-dimer testing appropriate; if negative, PE unlikely'
    elif score <= 4:
        level = 'Moderate'
        prevalence = '~15-25%'
        recommendation = 'CTPA recommended; D-dimer alone may be insufficient'
    else:
        level = 'High'
        prevalence = '~40-50%'
        recommendation = 'CTPA strongly recommended; consider anticoagulation pending imaging'

    return {
        'score': score,
        'criteria': criteria,
        'probability_level': level,
        'pe_prevalence': prevalence,
        'recommendation': recommendation
    }


async def main_async(patient_id: str):
    """Main async function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Calculate 4PEPS score
        result = calculate_4peps(data)

        # Print results
        print("=" * 60)
        print("4-Level Pulmonary Embolism Clinical Probability Score (4PEPS)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Age: {data.get('age')} {data.get('age_unit', 'years')}")
        print(f"Gender: {data.get('gender', 'N/A')}")
        print(f"Heart Rate: {data.get('heart_rate', 'N/A')} bpm")
        print()
        print("Criteria Assessment:")
        print("-" * 40)
        for criterion, value in result['criteria'].items():
            status = "✓ YES (+1)" if value else "✗ NO (0)"
            print(f"  {criterion}: {status}")
        print()
        print(f"Total 4PEPS Score: {result['score']}")
        print(f"Probability Level: {result['probability_level']}")
        print(f"Estimated PE Prevalence: {result['pe_prevalence']}")
        print(f"Recommendation: {result['recommendation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='4-Level Pulmonary Embolism Clinical Probability Score (4PEPS) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR system'
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()