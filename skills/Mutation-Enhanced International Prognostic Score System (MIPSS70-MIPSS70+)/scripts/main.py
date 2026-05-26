#!/usr/bin/env python3
"""
MIPSS70/MIPSS70+ v2.0 Calculator
Mutation-Enhanced International Prognostic Score System for Primary Myelofibrosis

Calculates both MIPSS70 (without karyotype) and MIPSS70+ v2.0 (with karyotype)
risk scores for transplant-age patients (≤70 years) with overt primary myelofibrosis.
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all necessary patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # 1. Get laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, abnormal_flag, comment
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND (
                test_item_name ILIKE '%hemoglobin%' OR test_item_name ILIKE '%Hb%'
                OR test_item_name ILIKE '%HGB%' OR test_item_name ILIKE '%white blood%'
                OR test_item_name ILIKE '%WBC%' OR test_item_name ILIKE '%platelet%'
                OR test_item_name ILIKE '%PLT%' OR test_item_name ILIKE '%blast%'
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
    data['lab'] = lab_data

    # 2. Get examination reports - pathology (fibrosis grade)
    path_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
            intact_exam_report, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND (
                exam_type ILIKE '%pathology%' OR exam_item_name ILIKE '%bone marrow%'
                OR exam_findings ILIKE '%fibrosis%' OR exam_findings ILIKE '%reticulin%'
                OR exam_conclusion ILIKE '%fibrosis%' OR exam_conclusion ILIKE '%myelofibrosis%'
            )"""
        }
    )
    path_rows = json.loads(path_result) if isinstance(path_result, str) else path_result
    data['fibrosis_grade'] = None
    if isinstance(path_rows, list) and len(path_rows) > 0 and 'result' in path_rows[0]:
        for row in path_rows[0]['result']:
            findings = (row.get('exam_findings', '') or '').lower()
            conclusion = (row.get('exam_conclusion', '') or '').lower()
            intact = (row.get('intact_exam_report', '') or '').lower()
            combined = f"{findings} {conclusion} {intact}"

            grade_match = re.search(r'(?:reticulin\s+)?fibrosis\s+grade\s+(\d)', combined)
            if grade_match:
                data['fibrosis_grade'] = int(grade_match.group(1))
                break
            # Also match 'MF-3', 'MF-2' notation (e.g., 'MF-3 fibrosis')
            mf_match = re.search(r'mf[-\s]?(\d)', combined)
            if mf_match:
                data['fibrosis_grade'] = int(mf_match.group(1))
                break

    # 3. Get examination reports - molecular pathology (mutations)
    mol_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
            intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND (
                exam_type ILIKE '%molecular%' OR exam_item_name ILIKE '%mutation%'
                OR exam_item_name ILIKE '%panel%' OR exam_item_name ILIKE '%ngs%'
                OR exam_findings ILIKE '%mutation%' OR exam_findings ILIKE '%JAK2%'
                OR exam_findings ILIKE '%ASXL1%' OR exam_findings ILIKE '%CALR%'
                OR exam_findings ILIKE '%SRSF2%' OR exam_findings ILIKE '%EZH2%'
                OR exam_findings ILIKE '%IDH%' OR exam_findings ILIKE '%U2AF1%'
                OR exam_conclusion ILIKE '%mutation%'
            )"""
        }
    )
    mol_rows = json.loads(mol_result) if isinstance(mol_result, str) else mol_result
    data['mutations'] = []
    data['calr_type1_like'] = False
    if isinstance(mol_rows, list) and len(mol_rows) > 0 and 'result' in mol_rows[0]:
        for row in mol_rows[0]['result']:
            findings = (row.get('exam_findings', '') or '').lower()
            conclusion = (row.get('exam_conclusion', '') or '').lower()
            intact = (row.get('intact_exam_report', '') or '').lower()
            combined = f"{findings} {conclusion} {intact}"

            # Check for HMR mutations (MIPSS70+ v2.0 includes U2AF1 Q157)
            hmr_genes = ['asxl1', 'ezh2', 'srsf2', 'idh1', 'idh2', 'u2af1']
            for gene in hmr_genes:
                if gene in combined:
                    # Determine if the mutation is detected or not detected
                    idx = combined.find(gene)
                    context_start = max(0, idx - 30)
                    context_end = min(len(combined), idx + len(gene) + 40)
                    context = combined[context_start:context_end]

                    negation_patterns = ['not detected', 'negative', 'absent', 'wild type', 'wildtype']
                    is_negated = any(neg in context for neg in negation_patterns)
                    affirmation_patterns = ['detected', 'positive', 'present', 'mutation', 'frameshift', 'mutated']
                    is_affirmed = any(aff in context for aff in affirmation_patterns)

                    if is_affirmed and not is_negated:
                        gene_upper = gene.upper()
                        if gene_upper not in data['mutations']:
                            data['mutations'].append(gene_upper)

            # Check for CALR type 1-like
            calr_positive = re.search(r'calr[^a-z]*type\s*1[-\s]?like[^a-z]*(?:detected|positive)', combined)
            calr_negative = re.search(r'calr[^a-z]*(?:not detected|negative|absent)', combined)
            if calr_positive:
                data['calr_type1_like'] = True
            elif calr_negative:
                data['calr_type1_like'] = False

    # 4. Get examination reports - cytogenetics
    cyto_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
            intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND (
                exam_type ILIKE '%genetic%' OR exam_item_name ILIKE '%karyotype%'
                OR exam_item_name ILIKE '%cytogenetic%' OR exam_findings ILIKE '%karyotype%'
                OR exam_findings ILIKE '%trisomy%' OR exam_findings ILIKE '%chromosome%'
                OR exam_conclusion ILIKE '%karyotype%'
            )"""
        }
    )
    cyto_rows = json.loads(cyto_result) if isinstance(cyto_result, str) else cyto_result
    data['karyotype_available'] = False
    data['adverse_karyotype'] = False
    if isinstance(cyto_rows, list) and len(cyto_rows) > 0 and 'result' in cyto_rows[0]:
        for row in cyto_rows[0]['result']:
            findings = (row.get('exam_findings', '') or '').lower()
            conclusion = (row.get('exam_conclusion', '') or '').lower()
            intact = (row.get('intact_exam_report', '') or '').lower()
            combined = f"{findings} {conclusion} {intact}"

            if combined.strip():
                data['karyotype_available'] = True

            adverse_keywords = [
                'complex karyotype', 'monosomal karyotype',
                '-7', '7q-', 'del(7q)', 'chromosome 7',
                'i(17q)', 'isochromosome 17',
                '-5', '5q-', 'del(5q)', 'chromosome 5',
                '12p-',
                'inv(3)',
                '11q23',
                'trisomy 8', '+8',
            ]
            for kw in adverse_keywords:
                if kw.lower() in combined:
                    data['adverse_karyotype'] = True
                    break

    # 5. Get admission record for constitutional symptoms
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT chief_complaints, present_illness, document_content
            FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"""
        }
    )
    admit_rows = json.loads(admit_result) if isinstance(admit_result, str) else admit_result
    data['constitutional_symptoms'] = False
    if isinstance(admit_rows, list) and len(admit_rows) > 0 and 'result' in admit_rows[0]:
        for row in admit_rows[0]['result']:
            symptom_text = ' '.join([
                str(row.get('chief_complaints', '') or ''),
                str(row.get('present_illness', '') or ''),
                str(row.get('document_content', '') or '')
            ]).lower()
            constitutional_keywords = ['night sweat', 'weight loss', 'drenching', 'constitutional symptom',
                                      'unexplained fever']
            for kw in constitutional_keywords:
                if kw in symptom_text:
                    data['constitutional_symptoms'] = True
                    break

    # Also check exam reports for constitutional symptoms if not found in admission
    if not data['constitutional_symptoms']:
        exam_symptom_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT exam_findings, exam_conclusion, medical_history, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND (
                    exam_findings ILIKE '%night sweat%' OR exam_findings ILIKE '%weight loss%'
                    OR exam_findings ILIKE '%constitutional%'
                    OR exam_conclusion ILIKE '%night sweat%' OR exam_conclusion ILIKE '%weight loss%'
                    OR medical_history ILIKE '%night sweat%' OR medical_history ILIKE '%weight loss%'
                    OR medical_history ILIKE '%constitutional%'
                )"""
            }
        )
        exam_sym_rows = json.loads(exam_symptom_result) if isinstance(exam_symptom_result, str) else exam_symptom_result
        if isinstance(exam_sym_rows, list) and len(exam_sym_rows) > 0 and 'result' in exam_sym_rows[0]:
            data['constitutional_symptoms'] = True

    # Also check laboratory_result comments for constitutional symptom clues
    if not data['constitutional_symptoms']:
        lab_comment_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT comment FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND (
                    comment ILIKE '%night sweat%' OR comment ILIKE '%weight loss%'
                    OR comment ILIKE '%constitutional%' OR comment ILIKE '%symptomatic%'
                )"""
            }
        )
        lab_comment_rows = json.loads(lab_comment_result) if isinstance(lab_comment_result, str) else lab_comment_result
        if isinstance(lab_comment_rows, list) and len(lab_comment_rows) > 0 and 'result' in lab_comment_rows[0]:
            for row in lab_comment_rows[0]['result']:
                comment = (row.get('comment', '') or '').lower()
                if any(kw in comment for kw in ['night sweat', 'weight loss', 'constitutional']):
                    data['constitutional_symptoms'] = True
                    break

    await manager.cleanup()
    return data


def calculate_mipss70(data: dict) -> dict:
    """
    Calculate MIPSS70 score (without karyotype).

    Point system:
    - Hemoglobin <10 g/dL: +2
    - Platelet count <100x10^9/L: +1
    - Leukocyte count >25x10^9/L: +1
    - Circulating blasts >=2%: +1
    - Fibrosis grade >=2: +1
    - Constitutional symptoms: +1
    - Absence of CALR type 1-like: +2
    - Presence of >=1 HMR mutation (ASXL1, EZH2, SRSF2, IDH1/2): +2
    - >=2 HMR mutations: +1

    Risk categories:
    - Low (0): 5-year OS ~96%
    - Intermediate (1-3): 5-year OS ~67%
    - High (>=4): 5-year OS ~34%
    """
    hmr_genes_mipss70 = ['ASXL1', 'EZH2', 'SRSF2', 'IDH1', 'IDH2']
    detected_hmr = [m for m in data.get('mutations', []) if m in hmr_genes_mipss70]

    score = 0
    details = {}

    # Hemoglobin <10 g/dL
    hgb = data.get('lab', {}).get('hemoglobin')
    if hgb is not None and hgb < 10:
        score += 2
        details['hemoglobin_lt_10'] = {'value': hgb, 'points': 2}
    else:
        details['hemoglobin_lt_10'] = {'value': hgb, 'points': 0}

    # Platelet count <100x10^9/L
    plt = data.get('lab', {}).get('platelets')
    if plt is not None and plt < 100:
        score += 1
        details['platelets_lt_100'] = {'value': plt, 'points': 1}
    else:
        details['platelets_lt_100'] = {'value': plt, 'points': 0}

    # Leukocyte count >25x10^9/L
    wbc = data.get('lab', {}).get('wbc')
    if wbc is not None and wbc > 25:
        score += 1
        details['wbc_gt_25'] = {'value': wbc, 'points': 1}
    else:
        details['wbc_gt_25'] = {'value': wbc, 'points': 0}

    # Circulating blasts >=2%
    blasts = data.get('lab', {}).get('blasts_percent')
    if blasts is not None and blasts >= 2:
        score += 1
        details['blasts_gte_2'] = {'value': blasts, 'points': 1}
    else:
        details['blasts_gte_2'] = {'value': blasts, 'points': 0}

    # Fibrosis grade >=2
    fib_grade = data.get('fibrosis_grade')
    if fib_grade is not None and fib_grade >= 2:
        score += 1
        details['fibrosis_grade_gte_2'] = {'value': fib_grade, 'points': 1}
    else:
        details['fibrosis_grade_gte_2'] = {'value': fib_grade, 'points': 0}

    # Constitutional symptoms
    const_symp = data.get('constitutional_symptoms', False)
    if const_symp:
        score += 1
        details['constitutional_symptoms'] = {'value': True, 'points': 1}
    else:
        details['constitutional_symptoms'] = {'value': False, 'points': 0}

    # Absence of CALR type 1-like
    calr = data.get('calr_type1_like', False)
    if not calr:
        score += 2
        details['absence_calr_type1_like'] = {'value': True, 'points': 2}
    else:
        details['absence_calr_type1_like'] = {'value': False, 'points': 0}

    # Presence of >=1 HMR mutation
    if len(detected_hmr) >= 1:
        score += 2
        details['hmr_mutation_present'] = {'value': detected_hmr, 'points': 2}
    else:
        details['hmr_mutation_present'] = {'value': detected_hmr, 'points': 0}

    # >=2 HMR mutations
    if len(detected_hmr) >= 2:
        score += 1
        details['two_or_more_hmr'] = {'value': detected_hmr, 'points': 1}
    else:
        details['two_or_more_hmr'] = {'value': detected_hmr, 'points': 0}

    # Risk category
    if score == 0:
        risk = 'Low'
        survival = '~96%'
    elif score <= 3:
        risk = 'Intermediate'
        survival = '~67%'
    else:
        risk = 'High'
        survival = '~34%'

    return {
        'score': score,
        'risk_category': risk,
        'five_year_os': survival,
        'details': details,
    }


def calculate_mipss70_plus_v2(data: dict) -> dict:
    """
    Calculate MIPSS70+ v2.0 score (with karyotype).

    Point system:
    - Hemoglobin <10 g/dL: +2
    - Platelet count <100x10^9/L: +1
    - Leukocyte count >25x10^9/L: +1
    - Circulating blasts >=2%: +1
    - Fibrosis grade >=2: +1
    - Constitutional symptoms: +1
    - Absence of CALR type 1-like: +2
    - Presence of >=1 HMR mutation (includes U2AF1 Q157): +2
    - >=2 HMR mutations: +1
    - Adverse karyotype: +2

    Risk categories:
    - Very Low (0): 5-year OS ~95%
    - Low (1-2): 5-year OS ~91%
    - Intermediate (3-4): 5-year OS ~66%
    - High (5-6): 5-year OS ~34%
    - Very High (>=7): 5-year OS <10%
    """
    hmr_genes_mipss70_plus = ['ASXL1', 'EZH2', 'SRSF2', 'IDH1', 'IDH2', 'U2AF1']
    detected_hmr = [m for m in data.get('mutations', []) if m in hmr_genes_mipss70_plus]

    score = 0
    details = {}

    # Hemoglobin <10 g/dL
    hgb = data.get('lab', {}).get('hemoglobin')
    if hgb is not None and hgb < 10:
        score += 2
        details['hemoglobin_lt_10'] = {'value': hgb, 'points': 2}
    else:
        details['hemoglobin_lt_10'] = {'value': hgb, 'points': 0}

    # Platelet count <100x10^9/L
    plt = data.get('lab', {}).get('platelets')
    if plt is not None and plt < 100:
        score += 1
        details['platelets_lt_100'] = {'value': plt, 'points': 1}
    else:
        details['platelets_lt_100'] = {'value': plt, 'points': 0}

    # Leukocyte count >25x10^9/L
    wbc = data.get('lab', {}).get('wbc')
    if wbc is not None and wbc > 25:
        score += 1
        details['wbc_gt_25'] = {'value': wbc, 'points': 1}
    else:
        details['wbc_gt_25'] = {'value': wbc, 'points': 0}

    # Circulating blasts >=2%
    blasts = data.get('lab', {}).get('blasts_percent')
    if blasts is not None and blasts >= 2:
        score += 1
        details['blasts_gte_2'] = {'value': blasts, 'points': 1}
    else:
        details['blasts_gte_2'] = {'value': blasts, 'points': 0}

    # Fibrosis grade >=2
    fib_grade = data.get('fibrosis_grade')
    if fib_grade is not None and fib_grade >= 2:
        score += 1
        details['fibrosis_grade_gte_2'] = {'value': fib_grade, 'points': 1}
    else:
        details['fibrosis_grade_gte_2'] = {'value': fib_grade, 'points': 0}

    # Constitutional symptoms
    const_symp = data.get('constitutional_symptoms', False)
    if const_symp:
        score += 1
        details['constitutional_symptoms'] = {'value': True, 'points': 1}
    else:
        details['constitutional_symptoms'] = {'value': False, 'points': 0}

    # Absence of CALR type 1-like
    calr = data.get('calr_type1_like', False)
    if not calr:
        score += 2
        details['absence_calr_type1_like'] = {'value': True, 'points': 2}
    else:
        details['absence_calr_type1_like'] = {'value': False, 'points': 0}

    # Presence of >=1 HMR mutation (includes U2AF1 Q157)
    if len(detected_hmr) >= 1:
        score += 2
        details['hmr_mutation_present'] = {'value': detected_hmr, 'points': 2}
    else:
        details['hmr_mutation_present'] = {'value': detected_hmr, 'points': 0}

    # >=2 HMR mutations
    if len(detected_hmr) >= 2:
        score += 1
        details['two_or_more_hmr'] = {'value': detected_hmr, 'points': 1}
    else:
        details['two_or_more_hmr'] = {'value': detected_hmr, 'points': 0}

    # Adverse karyotype
    adv_karyo = data.get('adverse_karyotype', False)
    if adv_karyo:
        score += 2
        details['adverse_karyotype'] = {'value': True, 'points': 2}
    else:
        details['adverse_karyotype'] = {'value': False, 'points': 0}

    # Risk category
    if score == 0:
        risk = 'Very Low'
        survival = '~95%'
    elif score <= 2:
        risk = 'Low'
        survival = '~91%'
    elif score <= 4:
        risk = 'Intermediate'
        survival = '~66%'
    elif score <= 6:
        risk = 'High'
        survival = '~34%'
    else:
        risk = 'Very High'
        survival = '<10%'

    return {
        'score': score,
        'risk_category': risk,
        'five_year_os': survival,
        'details': details,
    }


async def main_async(patient_id: str):
    """Main async function."""
    print(f"\n{'='*70}")
    print(f"MIPSS70/MIPSS70+ v2.0 Calculator for Primary Myelofibrosis")
    print(f"Patient ID: {patient_id}")
    print(f"{'='*70}\n")

    # Get patient data
    print("Retrieving patient data from EHR...")
    data = await get_patient_data(patient_id)

    # Display retrieved data
    print(f"\n--- Retrieved Patient Data ---")
    print(f"  Hemoglobin: {data.get('lab', {}).get('hemoglobin')} g/dL")
    print(f"  WBC: {data.get('lab', {}).get('wbc')} x10^9/L")
    print(f"  Platelets: {data.get('lab', {}).get('platelets')} x10^9/L")
    print(f"  Peripheral Blasts: {data.get('lab', {}).get('blasts_percent')}%")
    print(f"  Fibrosis Grade: {data.get('fibrosis_grade')}")
    print(f"  Constitutional Symptoms: {data.get('constitutional_symptoms')}")
    print(f"  CALR Type 1-like: {data.get('calr_type1_like')}")
    print(f"  HMR Mutations Detected: {data.get('mutations', [])}")
    print(f"  Karyotype Available: {data.get('karyotype_available')}")
    print(f"  Adverse Karyotype: {data.get('adverse_karyotype')}")

    # Calculate MIPSS70 (always calculated)
    print(f"\n--- MIPSS70 Score (without karyotype) ---")
    mipss70 = calculate_mipss70(data)
    for key, val in mipss70['details'].items():
        display_val = val.get('value', val.get('risk', ''))
        print(f"  {key}: value={display_val}, points={val['points']}")
    print(f"\n  MIPSS70 Total Score: {mipss70['score']}")
    print(f"  MIPSS70 Risk Category: {mipss70['risk_category']}")
    print(f"  Estimated 5-Year OS: {mipss70['five_year_os']}")

    # Calculate MIPSS70+ v2.0 if karyotype is available
    if data.get('karyotype_available', False):
        print(f"\n--- MIPSS70+ v2.0 Score (with karyotype) ---")
        mipss70_plus = calculate_mipss70_plus_v2(data)
        for key, val in mipss70_plus['details'].items():
            display_val = val.get('value', val.get('risk', ''))
            print(f"  {key}: value={display_val}, points={val['points']}")
        print(f"\n  MIPSS70+ v2.0 Total Score: {mipss70_plus['score']}")
        print(f"  MIPSS70+ v2.0 Risk Category: {mipss70_plus['risk_category']}")
        print(f"  Estimated 5-Year OS: {mipss70_plus['five_year_os']}")
    else:
        print(f"\n--- MIPSS70+ v2.0: Not calculated (karyotype not available) ---")
        mipss70_plus = None

    # Clinical interpretation
    print(f"\n--- Clinical Interpretation ---")
    if mipss70_plus:
        primary_result = mipss70_plus
        calc_name = "MIPSS70+ v2.0"
    else:
        primary_result = mipss70
        calc_name = "MIPSS70"

    risk = primary_result['risk_category']
    if risk in ['Very High', 'High']:
        print(f"  {calc_name}: {risk} risk - Consider urgent referral for allogeneic")
        print(f"  stem cell transplant evaluation.")
    elif risk == 'Intermediate':
        print(f"  {calc_name}: Intermediate risk - Discuss options including aggressive,")
        print(f"  experimental, or conservative management; monitor closely for progression.")
    else:
        print(f"  {calc_name}: {risk} risk - Consider conservative, symptom-directed treatment")
        print(f"  with regular follow-up.")

    print(f"\n{'='*70}")

    return {
        'patient_id': patient_id,
        'mipss70': mipss70,
        'mipss70_plus': mipss70_plus,
        'calculator_used': 'MIPSS70+ v2.0' if mipss70_plus else 'MIPSS70'
    }


def main():
    parser = argparse.ArgumentParser(
        description='MIPSS70/MIPSS70+ v2.0 Calculator for Primary Myelofibrosis'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier in the EHR database'
    )
    args = parser.parse_args()
    return asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
