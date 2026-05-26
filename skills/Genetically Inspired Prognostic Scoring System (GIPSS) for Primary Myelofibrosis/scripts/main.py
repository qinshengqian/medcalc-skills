#!/usr/bin/env python3
"""
Genetically Inspired Prognostic Scoring System (GIPSS) for Primary Myelofibrosis

Calculates GIPSS score based on cytogenetic classification and mutation status
retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


def parse_mcp_sql_result(result) -> list:
    """Parse the MCP SQL result format and return the list of row dicts."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # MCP SQL returns: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    return parsed if isinstance(parsed, list) else []


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch cytogenetics and molecular genetics data from EHR for GIPSS calculation."""

    # Query examination_report for cytogenetics and molecular genetics reports
    query = f"""
    SELECT 
        exam_type,
        exam_findings,
        exam_conclusion,
        intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (exam_type ILIKE '%cytogenetic%'
           OR exam_type ILIKE '%molecular%'
           OR exam_item_name ILIKE '%karyotype%'
           OR exam_item_name ILIKE '%mutation%'
           OR exam_item_name ILIKE '%myeloid%'
           OR exam_item_name ILIKE '%panel%')
    ORDER BY report_time DESC NULLS LAST
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    exam_data = parse_mcp_sql_result(result)

    # Also check diagnostic_record for cytogenetic info
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_source
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (diagnosis_name ILIKE '%cytogenetic%'
           OR diagnosis_name ILIKE '%karyotype%'
           OR diagnosis_name ILIKE '%chromosome%'
           OR diagnosis_name ILIKE '%monosomal%')
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    diag_data = parse_mcp_sql_result(diag_result)

    return {"examination_reports": exam_data, "diagnostic_records": diag_data}


def classify_karyotype(exam_findings: str, exam_conclusion: str, diag_names: list) -> str:
    """Classify karyotype as favorable, unfavorable, or very high risk based on findings."""
    combined_text = f"{exam_findings} {exam_conclusion} {' '.join(diag_names)}".lower()

    # Very high risk indicators
    vhr_keywords = ['very high risk', 'very high-risk', 'vhr', 'monosomal karyotype',
                    'complex karyotype', '-7', 'loss of chromosome 7', 'chromosome 7 loss',
                    'i(17q)', 'isochromosome 17q', 'inv(3)', 'inversion 3']
    for kw in vhr_keywords:
        if kw in combined_text:
            return 'very high risk'

    # Unfavorable indicators
    unfavorable_keywords = ['unfavorable', 'abnormal', '+8', 'trisomy 8',
                           '+9', 'del(20q)', 'del(12p)', '-13',
                           'der(6)', 'del(13q)']
    for kw in unfavorable_keywords:
        if kw in combined_text:
            return 'unfavorable'

    # Favorable indicators (normal karyotype or specific favorable findings)
    favorable_keywords = ['favorable', 'normal karyotype', 'normal cytogenetics']
    for kw in favorable_keywords:
        if kw in combined_text:
            return 'favorable'

    # Default to unfavorable if abnormal but not VHR
    if 'abnormal' in combined_text:
        return 'unfavorable'

    return 'favorable'


def detect_mutations(exam_findings: str, exam_conclusion: str, intact_report: str) -> dict:
    """Detect mutation status from molecular genetics reports."""
    combined_text = f"{exam_findings} {exam_conclusion} {intact_report}".lower()

    mutations = {
        'jak2': False,
        'calr_type1': False,
        'asxl1': False,
        'srsf2': False,
        'u2af1q157': False,
    }

    # Split text into clauses by sentence boundaries AND semicolons
    # This prevents cross-clause false matches (e.g., "positive; CALR negative")
    clauses = re.split(r'[.!?;]', combined_text)
    clauses = [c.strip() for c in clauses if c.strip()]

    def is_mutation_detected(mutation_name: str, text: str, clause_list: list) -> bool:
        """Check if a mutation is detected (present) in the report text.
        Uses clause-level analysis to avoid cross-clause false positives."""
        # Check each clause independently
        for clause in clause_list:
            if mutation_name not in clause:
                continue

            # In this clause, check for negation first
            is_negated = False
            negation_patterns = [
                rf'{mutation_name}.{{0,50}}not[^a-z]*detected',
                rf'{mutation_name}.{{0,50}}negative',
                rf'{mutation_name}.{{0,50}}absent',
                rf'not[^a-z]*detected[^a-z]{{0,30}}{mutation_name}',
            ]
            for neg_pattern in negation_patterns:
                if re.search(neg_pattern, clause, re.IGNORECASE):
                    is_negated = True
                    break

            if is_negated:
                # This clause has negation for this mutation -> skip to next clause
                continue

            # Check for positive detection in this clause
            # Within a clause, allow more permissive matching since clause boundaries prevent cross-clause false positives
            detected_patterns = [
                rf'{mutation_name}.{{0,50}}(detected|positive|present|mutation|variant)',
                rf'{mutation_name}[^a-z]*q157',  # U2AF1 Q157 specific
                rf'(detected|positive|present|mutation|variant).{{0,50}}{mutation_name}',
            ]
            for pattern in detected_patterns:
                if re.search(pattern, clause, re.IGNORECASE):
                    return True

        return False

    # JAK2 V617F
    mutations['jak2'] = is_mutation_detected('jak2', combined_text, clauses)

    # Type 1/like CALR mutation
    calr_detected = is_mutation_detected('calr', combined_text, clauses)
    if calr_detected:
        # Only count as type 1 if explicitly stated
        if re.search(r'calr[^a-z]*type[^a-z]*1|type[^a-z]*1[^a-z]*calr', combined_text):
            mutations['calr_type1'] = True
        # If CALR is detected but type not specified, conservatively do not count as type 1

    # ASXL1 mutation
    mutations['asxl1'] = is_mutation_detected('asxl1', combined_text, clauses)

    # SRSF2 mutation
    mutations['srsf2'] = is_mutation_detected('srsf2', combined_text, clauses)

    # U2AF1 Q157 mutation
    mutations['u2af1q157'] = is_mutation_detected('u2af1', combined_text, clauses)

    return mutations


def calculate_gipss(karyotype: str, mutations: dict) -> dict:
    """Calculate GIPSS score and risk group."""
    points = 0
    score_breakdown = {}

    # Karyotype classification
    if karyotype == 'unfavorable':
        points += 1
        score_breakdown['karyotype'] = {'value': karyotype, 'points': 1}
    elif karyotype == 'very high risk':
        points += 2
        score_breakdown['karyotype'] = {'value': karyotype, 'points': 2}
    else:
        score_breakdown['karyotype'] = {'value': karyotype, 'points': 0}

    # Driver mutation: Type 1/like CALR
    if not mutations['calr_type1']:
        points += 1
        score_breakdown['calr_type1_absent'] = {'value': True, 'points': 1}
    else:
        score_breakdown['calr_type1_absent'] = {'value': False, 'points': 0}

    # High Molecular Risk (HMR) Mutations
    hmr_mutations = {
        'asxl1': 'ASXL1 mutation',
        'srsf2': 'SRSF2 mutation',
        'u2af1q157': 'U2AF1Q157 mutation',
    }
    for key, label in hmr_mutations.items():
        if mutations[key]:
            points += 1
            score_breakdown[key] = {'value': True, 'points': 1}
        else:
            score_breakdown[key] = {'value': False, 'points': 0}

    # Risk stratification
    if points == 0:
        risk_group = 'Low risk'
        five_year_os = '94%'
        median_os = '26.4 years'
    elif points == 1:
        risk_group = 'Low/Intermediate risk'
        five_year_os = None
        median_os = None
    elif points == 2:
        risk_group = 'Intermediate/High risk'
        five_year_os = None
        median_os = None
    else:
        risk_group = 'High risk'
        five_year_os = '17%'
        median_os = '1.3 years'

    return {
        'gipss_score': points,
        'risk_group': risk_group,
        'five_year_overall_survival': five_year_os,
        'median_overall_survival': median_os,
        'score_breakdown': score_breakdown,
        'mutations_detected': mutations,
        'karyotype_classification': karyotype,
    }


async def main_async(patient_id: str):
    """Main async function to calculate GIPSS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(patient_id, manager)

        # Extract diagnostic record info for karyotype classification
        diag_names = []
        if data.get('diagnostic_records'):
            for row in data['diagnostic_records']:
                if isinstance(row, dict) and row.get('diagnosis_name'):
                    diag_names.append(row['diagnosis_name'])
                elif isinstance(row, (list, tuple)) and len(row) > 0:
                    diag_names.append(str(row[0]))

        # Process examination reports
        exam_findings_all = ''
        exam_conclusion_all = ''
        intact_report_all = ''

        if data.get('examination_reports'):
            for row in data['examination_reports']:
                if isinstance(row, dict):
                    exam_findings_all += ' ' + (row.get('exam_findings') or '')
                    exam_conclusion_all += ' ' + (row.get('exam_conclusion') or '')
                    intact_report_all += ' ' + (row.get('intact_exam_report') or '')

        # Classify karyotype
        karyotype = classify_karyotype(exam_findings_all, exam_conclusion_all, diag_names)

        # Detect mutations
        mutations = detect_mutations(exam_findings_all, exam_conclusion_all, intact_report_all)

        # Calculate GIPSS
        result = calculate_gipss(karyotype, mutations)

        # Output results
        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='Calculate GIPSS score for Primary Myelofibrosis'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
