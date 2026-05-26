#!/usr/bin/env python3
"""
DIPSS/DIPSS Plus (Dynamic International Prognostic Scoring System) for Myelofibrosis

Calculates both DIPSS and DIPSS Plus risk stratification scores for myelofibrosis patients
based on data retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all necessary patient data from the EHR database."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # 1. Get patient age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1"
        }
    )
    age_rows = json.loads(age_result) if isinstance(age_result, str) else age_result
    if age_rows and len(age_rows) > 0 and 'result' in age_rows:
        results = age_rows['result']
        if results and len(results) > 0:
            data['age'] = results[0].get('patient_age')
            data['age_unit'] = results[0].get('patient_age_unit')
    elif isinstance(age_rows, list) and len(age_rows) > 0:
        if 'result' in age_rows[0]:
            results = age_rows[0]['result']
            if results and len(results) > 0:
                data['age'] = results[0].get('patient_age')
                data['age_unit'] = results[0].get('patient_age_unit')

    # 2. Get laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND (
                test_item_name ILIKE '%hemoglobin%' OR test_item_name ILIKE '%Hb%' OR test_item_name ILIKE '%HGB%'
                OR test_item_name ILIKE '%white blood%' OR test_item_name ILIKE '%WBC%'
                OR test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%PLT%'
                OR test_item_name ILIKE '%blast%' OR test_item_name ILIKE '%creatinine%'
            ) ORDER BY report_time DESC"""
        }
    )
    lab_rows = json.loads(lab_result) if isinstance(lab_result, str) else lab_result
    lab_data = {}
    if isinstance(lab_rows, list) and len(lab_rows) > 0 and 'result' in lab_rows[0]:
        for row in lab_rows[0]['result']:
            test_name = row.get('test_item_name', '').lower()
            test_val = row.get('test_result')
            if 'hemoglobin' in test_name or test_name in ['hb', 'hgb']:
                try:
                    lab_data['hemoglobin'] = float(test_val)
                except (ValueError, TypeError):
                    pass
            elif 'white blood' in test_name or 'wbc' in test_name:
                try:
                    lab_data['wbc'] = float(test_val)
                except (ValueError, TypeError):
                    pass
            elif 'platelet' in test_name or 'plt' in test_name:
                try:
                    lab_data['platelets'] = float(test_val)
                except (ValueError, TypeError):
                    pass
            elif 'blast' in test_name:
                try:
                    lab_data['blasts_percent'] = float(test_val)
                except (ValueError, TypeError):
                    pass
            elif 'creatinine' in test_name:
                try:
                    lab_data['creatinine'] = float(test_val)
                except (ValueError, TypeError):
                    pass
    data['lab'] = lab_data

    # 3. Get examination reports for cytogenetics, molecular, symptoms
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion FROM examination_report
            WHERE patient_id = '{patient_id}' AND (
                exam_findings ILIKE '%karyotype%' OR exam_findings ILIKE '%chromosome%'
                OR exam_findings ILIKE '%isochromosome%' OR exam_findings ILIKE '%monosomal%'
                OR exam_findings ILIKE '%ASXL1%' OR exam_findings ILIKE '%SRSF2%'
                OR exam_findings ILIKE '%U2AF1%' OR exam_findings ILIKE '%JAK2%'
                OR exam_findings ILIKE '%mutation%' OR exam_findings ILIKE '%cytogenetic%'
                OR exam_findings ILIKE '%trisomy%' OR exam_findings ILIKE '%+8%'
                OR exam_conclusion ILIKE '%karyotype%' OR exam_conclusion ILIKE '%chromosome%'
                OR exam_conclusion ILIKE '%isochromosome%' OR exam_conclusion ILIKE '%monosomal%'
                OR exam_conclusion ILIKE '%ASXL1%' OR exam_conclusion ILIKE '%SRSF2%'
                OR exam_conclusion ILIKE '%U2AF1%' OR exam_conclusion ILIKE '%JAK2%'
                OR exam_conclusion ILIKE '%mutation%' OR exam_conclusion ILIKE '%cytogenetic%'
                OR exam_conclusion ILIKE '%trisomy%' OR exam_conclusion ILIKE '%+8%'
                OR exam_item_name ILIKE '%karyotype%' OR exam_item_name ILIKE '%genetic%'
                OR exam_item_name ILIKE '%molecular%' OR exam_item_name ILIKE '%cytogenetic%'
                OR exam_type ILIKE '%cytogenetic%' OR exam_type ILIKE '%molecular%'
                OR exam_type ILIKE '%genetic%'
            )"""
        }
    )
    exam_rows = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    data['cytogenetics_unfavorable'] = False
    data['molecular_mutations'] = []
    if isinstance(exam_rows, list) and len(exam_rows) > 0 and 'result' in exam_rows[0]:
        for row in exam_rows[0]['result']:
            findings = (row.get('exam_findings', '') or '').lower()
            conclusion = (row.get('exam_conclusion', '') or '').lower()
            exam_type = (row.get('exam_type', '') or '').lower()

            # Check for unfavorable karyotype
            unfavorable_keywords = ['monosomal karyotype', 'chromosome 7', '-7', '7q-', 'i(17q)',
                                   'isochromosome 17', 'inv(3)', '-5', '5q-', 'trisomy 8',
                                   '+8', 'complex karyotype', 't(6', 't(9',
                                   'chromosome 5', 'del(5q)', 'del(7q)']
            for kw in unfavorable_keywords:
                if kw.lower() in findings or kw.lower() in conclusion:
                    data['cytogenetics_unfavorable'] = True
                    break

            # Check for adverse molecular mutations
            # Need to distinguish 'detected' from 'not detected'
            adverse_mutations = ['ASXL1', 'SRSF2', 'EZH2', 'IDH1', 'IDH2']
            for mut in adverse_mutations:
                mut_lower = mut.lower()
                # Check if mutation is mentioned in findings or conclusion
                if mut_lower in findings or mut_lower in conclusion:
                    # Determine if the mutation is detected or not detected
                    text_to_check = findings if mut_lower in findings else conclusion
                    # Find the context around the mutation mention
                    idx = text_to_check.find(mut_lower)
                    # Look at surrounding text for negation
                    context_start = max(0, idx - 30)
                    context_end = min(len(text_to_check), idx + len(mut_lower) + 20)
                    context = text_to_check[context_start:context_end]
                    # Check for negation patterns
                    negation_patterns = ['not detected', 'negative', 'absent', 'wild type', 'wildtype']
                    is_negated = any(neg in context for neg in negation_patterns)
                    # Also check for positive/affirmed patterns
                    affirmation_patterns = ['detected', 'positive', 'present', 'variant', 'mutation']
                    is_affirmed = any(aff in context for aff in affirmation_patterns)

                    if is_affirmed and not is_negated:
                        if mut not in data['molecular_mutations']:
                            data['molecular_mutations'].append(mut)

    # 4. Get admission record for constitutional symptoms and transfusion status
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT chief_complaints, present_illness, admission_diagnosis, document_content
            FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"""
        }
    )
    admit_rows = json.loads(admit_result) if isinstance(admit_result, str) else admit_result
    data['constitutional_symptoms'] = False
    data['transfusion_dependent'] = False
    if isinstance(admit_rows, list) and len(admit_rows) > 0 and 'result' in admit_rows[0]:
        for row in admit_rows[0]['result']:
            # Check for constitutional symptoms
            symptom_text = ' '.join([
                str(row.get('chief_complaints', '') or ''),
                str(row.get('present_illness', '') or ''),
                str(row.get('document_content', '') or '')
            ]).lower()
            constitutional_keywords = ['night sweat', 'weight loss', 'drenching', 'constitutional symptom']
            for kw in constitutional_keywords:
                if kw in symptom_text:
                    data['constitutional_symptoms'] = True
                    break

            # Check for transfusion dependence
            transfusion_keywords = ['transfusion-dependent', 'transfusion dependent', 'requiring transfusion',
                                   'prbc', 'packed red blood cell', 'red cell transfusion']
            for kw in transfusion_keywords:
                if kw in symptom_text:
                    data['transfusion_dependent'] = True
                    break

    # 5. Get diagnostic record for transfusion dependence
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND (
                diagnosis_name ILIKE '%transfusion%' OR diagnosis_name ILIKE '%myelofibrosis%'
            )"""
        }
    )
    diag_rows = json.loads(diag_result) if isinstance(diag_result, str) else diag_result
    if isinstance(diag_rows, list) and len(diag_rows) > 0 and 'result' in diag_rows[0]:
        for row in diag_rows[0]['result']:
            diag_name = (row.get('diagnosis_name', '') or '').lower()
            if 'transfusion' in diag_name:
                data['transfusion_dependent'] = True

    await manager.cleanup()
    return data


def calculate_dipss(data: dict) -> dict:
    """Calculate DIPSS score and risk category."""
    score = 0
    details = {}

    # Age > 65
    age = data.get('age')
    if age and age > 65:
        score += 1
        details['age_gt_65'] = {'value': age, 'points': 1}
    else:
        details['age_gt_65'] = {'value': age, 'points': 0}

    # Hemoglobin < 10 g/dL (2 points)
    hgb = data.get('lab', {}).get('hemoglobin')
    if hgb is not None and hgb < 10:
        score += 2
        details['hemoglobin_lt_10'] = {'value': hgb, 'points': 2}
    else:
        details['hemoglobin_lt_10'] = {'value': hgb, 'points': 0}

    # WBC > 25 x10^9/L
    wbc = data.get('lab', {}).get('wbc')
    if wbc is not None and wbc > 25:
        score += 1
        details['wbc_gt_25'] = {'value': wbc, 'points': 1}
    else:
        details['wbc_gt_25'] = {'value': wbc, 'points': 0}

    # Peripheral blasts >= 1%
    blasts = data.get('lab', {}).get('blasts_percent')
    if blasts is not None and blasts >= 1:
        score += 1
        details['blasts_gte_1'] = {'value': blasts, 'points': 1}
    else:
        details['blasts_gte_1'] = {'value': blasts, 'points': 0}

    # Constitutional symptoms
    const_symp = data.get('constitutional_symptoms', False)
    if const_symp:
        score += 1
        details['constitutional_symptoms'] = {'value': True, 'points': 1}
    else:
        details['constitutional_symptoms'] = {'value': False, 'points': 0}

    # Determine risk category
    if score == 0:
        risk = 'Low'
    elif score == 1:
        risk = 'Intermediate-1'
    elif score == 2:
        risk = 'Intermediate-2'
    else:
        risk = 'High'

    return {'score': score, 'risk_category': risk, 'details': details}


def calculate_dipss_plus(data: dict, dipss_result: dict) -> dict:
    """Calculate DIPSS Plus score and risk category."""
    score = 0
    details = {}

    # DIPSS risk category contribution
    dipss_risk = dipss_result['risk_category']
    dipss_points = {'Low': 0, 'Intermediate-1': 1, 'Intermediate-2': 2, 'High': 3}
    dipss_contribution = dipss_points.get(dipss_risk, 0)
    score += dipss_contribution
    details['dipss_risk_contribution'] = {'risk': dipss_risk, 'points': dipss_contribution}

    # Red cell transfusion need
    transfusion = data.get('transfusion_dependent', False)
    if transfusion:
        score += 1
        details['transfusion_need'] = {'value': True, 'points': 1}
    else:
        details['transfusion_need'] = {'value': False, 'points': 0}

    # Platelets < 100 x10^9/L
    plt = data.get('lab', {}).get('platelets')
    if plt is not None and plt < 100:
        score += 1
        details['platelets_lt_100'] = {'value': plt, 'points': 1}
    else:
        details['platelets_lt_100'] = {'value': plt, 'points': 0}

    # Unfavorable karyotype
    unfavorable = data.get('cytogenetics_unfavorable', False)
    if unfavorable:
        score += 1
        details['unfavorable_karyotype'] = {'value': True, 'points': 1}
    else:
        details['unfavorable_karyotype'] = {'value': False, 'points': 0}

    # Determine DIPSS Plus risk category
    if score == 0:
        risk = 'Low'
    elif score == 1:
        risk = 'Intermediate-1'
    elif score in [2, 3]:
        risk = 'Intermediate-2'
    else:
        risk = 'High'

    # Median survival estimates by DIPSS Plus category
    survival_estimates = {
        'Low': '~15.4 years',
        'Intermediate-1': '~6.5 years',
        'Intermediate-2': '~2.9 years',
        'High': '~1.3 years'
    }
    median_survival = survival_estimates.get(risk, 'N/A')

    return {
        'score': score,
        'risk_category': risk,
        'median_survival': median_survival,
        'details': details
    }


async def main_async(patient_id: str):
    """Main async function."""
    print(f"\n{'='*70}")
    print(f"DIPSS/DIPSS Plus Calculator for Myelofibrosis")
    print(f"Patient ID: {patient_id}")
    print(f"{'='*70}\n")

    # Get patient data
    print("Retrieving patient data from EHR...")
    data = await get_patient_data(patient_id)

    # Display retrieved data
    print(f"\n--- Retrieved Patient Data ---")
    print(f"Age: {data.get('age')} {data.get('age_unit', '')}")
    print(f"Hemoglobin: {data.get('lab', {}).get('hemoglobin')} g/dL")
    print(f"WBC: {data.get('lab', {}).get('wbc')} x10^9/L")
    print(f"Platelets: {data.get('lab', {}).get('platelets')} x10^9/L")
    print(f"Peripheral blasts: {data.get('lab', {}).get('blasts_percent')}%")
    print(f"Constitutional symptoms: {data.get('constitutional_symptoms')}")
    print(f"Transfusion dependent: {data.get('transfusion_dependent')}")
    print(f"Unfavorable karyotype: {data.get('cytogenetics_unfavorable')}")
    print(f"Adverse molecular mutations: {data.get('molecular_mutations')}")

    # Calculate DIPSS
    print(f"\n--- DIPSS Calculation ---")
    dipss = calculate_dipss(data)
    print(f"\nDIPSS Individual Components:")
    for key, val in dipss['details'].items():
        print(f"  {key}: value={val['value']}, points={val['points']}")
    print(f"\nDIPSS Total Score: {dipss['score']}")
    print(f"DIPSS Risk Category: {dipss['risk_category']}")

    # Calculate DIPSS Plus
    print(f"\n--- DIPSS Plus Calculation ---")
    dipss_plus = calculate_dipss_plus(data, dipss)
    print(f"\nDIPSS Plus Individual Components:")
    for key, val in dipss_plus['details'].items():
        print(f"  {key}: value={val.get('value', val.get('risk'))}, points={val['points']}")
    print(f"\nDIPSS Plus Total Score: {dipss_plus['score']}")
    print(f"DIPSS Plus Risk Category: {dipss_plus['risk_category']}")
    print(f"Estimated Median Survival: {dipss_plus['median_survival']}")

    # Additional molecular context
    if data.get('molecular_mutations'):
        print(f"\n--- Additional Adverse Molecular Markers ---")
        print(f"Detected adverse mutations: {', '.join(data['molecular_mutations'])}")
        print(f"Note: ASXL1, SRSF2, and EZH2 mutations have been associated with worse")
        print(f"outcomes independent of DIPSS Plus. These may further inform prognosis.")

    # Transplant consideration
    print(f"\n--- Clinical Recommendations ---")
    if dipss_plus['risk_category'] in ['High', 'Intermediate-2']:
        print(f"Given {dipss_plus['risk_category']} risk category, allogeneic stem cell")
        print(f"transplant evaluation is strongly recommended if the patient is eligible.")
        print(f"JAK inhibitor therapy (e.g., ruxolitinib, fedratinib) should be considered")
        print(f"for symptom control and spleen reduction, potentially as a bridge to transplant.")
    elif dipss_plus['risk_category'] == 'Intermediate-1':
        print(f"Intermediate-1 risk: Close monitoring with serial labs. Consider JAK inhibitor")
        print(f"for symptom control. Transplant evaluation may be warranted if adverse molecular")
        print(f"markers are present or if disease progresses.")
    else:
        print(f"Low risk: Observation with regular monitoring is appropriate. JAK inhibitor")
        print(f"may be considered for symptomatic splenomegaly or constitutional symptoms.")

    print(f"\n{'='*70}")

    # Return structured result
    result = {
        'patient_id': patient_id,
        'dipss': dipss,
        'dipss_plus': dipss_plus,
        'molecular_mutations': data.get('molecular_mutations', []),
        'transfusion_dependent': data.get('transfusion_dependent', False),
        'cytogenetics_unfavorable': data.get('cytogenetics_unfavorable', False)
    }
    return result


def main():
    parser = argparse.ArgumentParser(description='DIPSS/DIPSS Plus Calculator for Myelofibrosis')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
    return result


if __name__ == '__main__':
    main()
