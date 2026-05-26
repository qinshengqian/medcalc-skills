#!/usr/bin/env python3
"""
Prediction of Alcohol Withdrawal Severity Scale (PAWSS) Calculator

A 10-item validated clinical tool to predict the risk of severe (complicated)
alcohol withdrawal syndrome (AWS) in hospitalized patients.

Score range: 0-10
  - PAWSS >= 4: high risk for complicated AWS; prophylaxis and/or treatment
    may be indicated.
  - PAWSS < 4 (but threshold met): at risk for AWS; symptom-triggered therapy
    recommended.
  - Threshold not met: low risk; routine prophylaxis not indicated.

References:
  Maldonado JR, et al. Alcohol. 2014;48(4):375-390. PMID: 24657098
  Maldonado JR, et al. Alcohol Alcohol. 2015;50(5):509-518. PMID: 25999438
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


def _parse_mcp_result(raw):
    """Parse MCP tool result, handling nested JSON and 'result' wrappers."""
    data = raw
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []
    if isinstance(data, list) and len(data) > 0:
        if isinstance(data[0], dict) and 'result' in data[0]:
            inner = data[0]['result']
            if isinstance(inner, str):
                try:
                    data = json.loads(inner)
                except json.JSONDecodeError:
                    data = []
            else:
                data = inner
    return data if isinstance(data, list) else []


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for data relevant to PAWSS calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    admission_sql = f"""
    SELECT personal_history, document_content, present_illness, past_medical_history
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    """
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_sql}
    )

    exam_sql = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, summary_note, medical_history
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    """
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_sql}
    )

    lab_sql = f"""
    SELECT test_item_name, test_result, unit, normal_high, reference_range, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%ethanol%' OR test_item_name ILIKE '%alcohol%'
           OR test_item_name ILIKE '%BAL%' OR test_item_name ILIKE '%blood alcohol%')
    """
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_sql}
    )

    vitals_sql = f"""
    SELECT heart_rate, systolic_pressure, diastolic_pressure, temperature
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 5
    """
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_sql}
    )

    diagnostic_sql = f"""
    SELECT diagnosis_name, diagnosis_code
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    """
    diagnostic_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diagnostic_sql}
    )

    await manager.cleanup()

    return {
        "admission_records": _parse_mcp_result(admission_result),
        "exam_reports": _parse_mcp_result(exam_result),
        "lab_results": _parse_mcp_result(lab_result),
        "vitals": _parse_mcp_result(vitals_result),
        "diagnostic_records": _parse_mcp_result(diagnostic_result),
    }


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _get_combined_text(admission_records: list, exam_reports: list = None) -> str:
    """Combine all relevant text fields from admission records and exam reports."""
    texts = []
    for rec in admission_records:
        for field in ['personal_history', 'document_content',
                      'present_illness', 'past_medical_history']:
            val = rec.get(field)
            if val:
                texts.append(val.lower())
    if exam_reports:
        for rec in exam_reports:
            for field in ['exam_findings', 'exam_conclusion', 'intact_exam_report',
                          'summary_note', 'medical_history']:
                val = rec.get(field)
                if val:
                    texts.append(val.lower())
    return ' '.join(texts)


def _check_denial_within_sentences(text: str, denial_patterns: list) -> bool:
    """Check if any denial pattern matches within a single sentence.

    Prevents false-positive denial matches across sentence boundaries
    (e.g., 'denies other substance use' in one sentence should not match
    'seizures' in a different sentence)."""
    sentences = re.split(r'[.;!?\n]', text)
    for sentence in sentences:
        for pattern in denial_patterns:
            if re.search(pattern, sentence):
                return True
    return False


def _get_diagnosis_text(diagnostic_records: list) -> str:
    """Combine all diagnosis names."""
    texts = []
    for rec in diagnostic_records:
        name = rec.get('diagnosis_name', '')
        if name:
            texts.append(name.lower())
    return ' '.join(texts)


# ---------------------------------------------------------------------------
# Threshold Criteria (not scored)
# ---------------------------------------------------------------------------

def threshold_recent_alcohol_use(admission_records: list, exam_reports: list = None) -> bool:
    """Has the patient consumed any amount of alcohol within the last 30 days?"""
    text = _get_combined_text(admission_records, exam_reports)
    alcohol_kw = [r'alcohol', r'drink', r'ethanol', r'intoxica',
                  r'whiskey', r'vodka', r'beer', r'wine', r'liquor',
                  r'spirits', r'bourbon', r'tequila', r'rum']
    recency_kw = [r'daily', r'recent', r'last drink', r'last intake',
                  r'hours? ago', r'days? ago', r'weeks? ago',
                  r'last \d+ (?:hour|day|week)', r'before admission',
                  r'prior to admission', r'on arrival', r'current',
                  r'active', r'ongoing', r'regular', r'chronic',
                  r'heavy', r'within the last', r'past month',
                  r'night prior', r'night before',
                  r'\d+ of (?:the )?(?:past |last )?\d+ days']
    has_alcohol = any(re.search(kw, text) for kw in alcohol_kw)
    has_recency = any(re.search(kw, text) for kw in recency_kw)
    return has_alcohol and has_recency


def threshold_positive_bal(lab_results: list) -> dict:
    """Did the patient have a positive blood alcohol level upon admission?"""
    for record in lab_results:
        test_name = (record.get('test_item_name') or '').lower()
        if any(kw in test_name for kw in ['ethanol', 'alcohol', 'bal', 'blood alcohol']):
            test_result_str = record.get('test_result', '')
            try:
                test_value = float(test_result_str)
            except (ValueError, TypeError):
                continue

            unit = record.get('unit', '')
            normal_high = record.get('normal_high')
            abnormal_flag = (record.get('abnormal_flag') or '').upper()

            is_positive = False
            if abnormal_flag == 'H':
                is_positive = True
            elif normal_high is not None:
                try:
                    if test_value > float(normal_high):
                        is_positive = True
                except (ValueError, TypeError):
                    pass
            else:
                if test_value > 0:
                    is_positive = True

            if is_positive:
                return {'positive': True, 'value': test_result_str, 'unit': unit}

    return {'positive': False, 'value': None, 'unit': None}


# ---------------------------------------------------------------------------
# 10 PAWSS Scored Items (Standard Validated Items per Maldonado et al.)
# ---------------------------------------------------------------------------

def item1_alcohol_within_30_days(admission_records: list, exam_reports: list = None) -> bool:
    """Q1: Has the patient consumed any alcohol within the last 30 days?
    Same logic as threshold criterion but also scored."""
    return threshold_recent_alcohol_use(admission_records, exam_reports)


def item2_prior_rehab_or_treatment(admission_records: list, exam_reports: list = None) -> bool:
    """Q2: Has the patient ever been in an alcohol rehab program or received AUD treatment?"""
    text = _get_combined_text(admission_records, exam_reports)
    positive_patterns = [r'alcohol rehab', r'alcohol rehabilitation',
                r'alcohol detox(?!\s+(?:for|protocol|with))',
                r'alcohol treatment (?:program|center|facility)',
                r'alcohol program', r'recovery program',
                r'inpatient.*alcohol (?:treatment|rehab|detox)',
                r'\baa\b', r'alcoholics anonymous',
                r'alcohol dependence.*treat',
                r'alcohol counseling', r'alcohol therapy(?!.*opioid)',
                r'aud treatment', r'substance abuse (?:treatment|program|rehab)',
                r'addiction treatment']
    has_positive = any(re.search(p, text) for p in positive_patterns)

    # Check for denial/no mutual-help
    denial_patterns = [
        r'no (?:prior |previous |history of )?(?:rehab|treatment|detox|recovery|mutual.help)',
        r'denies? (?:prior |previous |history of )?(?:rehab|treatment|detox|recovery)',
        r'no mutual.help'
    ]
    has_denial = any(re.search(p, text) for p in denial_patterns)

    if has_denial and not has_positive:
        return False
    return has_positive


def item3_prior_withdrawal_syndrome(admission_records: list, diagnostic_records: list,
                                    exam_reports: list = None) -> bool:
    """Q3: Has the patient ever experienced alcohol withdrawal syndrome?
    This refers to PAST history, not the current episode."""
    text = _get_combined_text(admission_records, exam_reports)
    diag_text = _get_diagnosis_text(diagnostic_records)
    combined = text + ' ' + diag_text

    # Check for positive withdrawal history
    # Patterns must match phrases like 'prior alcohol withdrawal episodes',
    # 'previous alcohol withdrawal', 'history of alcohol withdrawal', etc.
    positive_patterns = [
        r'withdrawal (?:requiring|that|which|needed|treated|symptoms|episodes)',
        r'prior\s+(?:alcohol\s+)?withdrawal', r'previous\s+(?:alcohol\s+)?withdrawal',
        r'history of (?:alcohol )?withdrawal',
        r'alcohol withdrawal (?:syndrome|symptoms|episodes)',
        r'withdrawal episodes',
        r'ciwa', r'aws\b',
        r'withdrawal requiring treatment',
        r'alcohol dependence with withdrawal',
        r'alcohol withdrawal'
    ]
    has_positive = any(re.search(p, combined) for p in positive_patterns)

    # "At risk for" is a CURRENT risk assessment, NOT a history of prior withdrawal
    risk_only_patterns = [r'at risk for (?:severe )?alcohol withdrawal']
    is_risk_only = any(re.search(p, combined) for p in risk_only_patterns)

    # Check for denial of withdrawal
    denial_patterns = [
        r'no (?:history of )?(?:alcohol )?withdrawal(?!\s+(?:seizure|delirium|dt|episodes))',
        r'denies? (?:history of )?(?:alcohol )?withdrawal(?!\s+(?:seizure|delirium|dt|episodes))',
        r'without withdrawal'
    ]
    has_denial = any(re.search(p, combined) for p in denial_patterns)

    if has_denial:
        return False
    # Positive history takes precedence over risk-only language;
    # a patient can have prior withdrawal AND be currently at risk
    if has_positive:
        return True
    # If only "at risk for" is documented (no prior history), do not score
    if is_risk_only:
        return False
    return False


def item4_alcohol_blackouts(admission_records: list, exam_reports: list = None) -> bool:
    """Q4: Has the patient ever experienced blackouts related to alcohol?"""
    text = _get_combined_text(admission_records, exam_reports)
    patterns = [r'blackout', r'black out', r'black-out',
                r'amnesia.*alcohol', r'alcohol.*amnesia',
                r"can'?t remember.*drink", r'lost time.*drink',
                r'memory loss.*alcohol', r'alcohol.*memory loss']
    return any(re.search(p, text) for p in patterns)


def item5_withdrawal_seizures(admission_records: list, diagnostic_records: list,
                              exam_reports: list = None) -> bool:
    """Q5: Has the patient ever experienced alcohol withdrawal seizures?"""
    text = _get_combined_text(admission_records, exam_reports)
    diag_text = _get_diagnosis_text(diagnostic_records)
    combined = text + ' ' + diag_text

    # Check for denials FIRST — must match within a single sentence
    # to avoid cross-sentence false positives (e.g. 'denies other substance use'
    # in one sentence + 'seizures' in another)
    denial_patterns = [
        r'no (?:history of )?(?:withdrawal )?seizures?',
        r'denies? (?:history of )?(?:withdrawal )?seizures?',
        r'\bno\b (?:history of )?.*?seizures?',
        r'denies? (?:history of )?.*?seizures?',
        r'without seizures?',
        r'no seizure activity',
        r'\bno\b.*\bseizure\b'
    ]
    if _check_denial_within_sentences(combined, denial_patterns):
        return False

    # Check for positive withdrawal-seizure linkage
    positive_patterns = [
        r'withdrawal.*seizures?', r'seizures?.*withdrawal',
        r'alcohol.*seizures?', r'seizures?.*alcohol'
    ]
    return any(re.search(p, combined) for p in positive_patterns)


def item6_delirium_tremens(admission_records: list, diagnostic_records: list,
                           exam_reports: list = None) -> bool:
    """Q6: Has the patient ever experienced delirium tremens (DTs)?"""
    text = _get_combined_text(admission_records, exam_reports)
    diag_text = _get_diagnosis_text(diagnostic_records)
    combined = text + ' ' + diag_text

    # Check for denials FIRST — must match within a single sentence
    denial_patterns = [
        r'no (?:history of )?.*?(?:delirium tremens|dts)\b',
        r'denies? (?:history of )?.*?(?:delirium tremens|dts)\b'
    ]
    if _check_denial_within_sentences(combined, denial_patterns):
        return False

    # Check for positive DT history
    dt_patterns = [r'delirium tremens', r'\bdts\b']
    return any(re.search(p, combined) for p in dt_patterns)


def item7_combined_with_downers(admission_records: list, exam_reports: list = None) -> bool:
    """Q7: Has the patient combined alcohol with 'downers' (benzodiazepines,
    barbiturates, etc.)?"""
    text = _get_combined_text(admission_records, exam_reports)
    # Downers: benzodiazepines, barbiturates, sedative-hypnotics
    downer_patterns = [
        r'benzodiazepine', r'\bbzd?\b',
        r'alprazolam', r'lorazepam', r'diazepam', r'clonazepam',
        r'temazepam', r'chlordiazepoxide', r'oxazepam', r'midazolam',
        r'barbiturate', r'phenobarbital', r'butalbital',
        r'sedative.hypnotic', r'downer',
        r'xanax', r'ativan', r'valium', r'klonopin', r'librium',
        r'sleeping pill', r'sleep aid'
    ]
    has_downers = any(re.search(p, text) for p in downer_patterns)
    return has_downers


def item8_combined_with_other_substances(admission_records: list, exam_reports: list = None) -> bool:
    """Q8: Has the patient combined alcohol with any other substance?
    PAWSS asks whether the patient has a history of combining alcohol with
    other substances. Concurrent use of alcohol and other substances
    (documented in the same record) qualifies."""
    text = _get_combined_text(admission_records, exam_reports)

    # Check if alcohol use is documented
    alcohol_patterns = [r'alcohol', r'drink', r'ethanol']
    has_alcohol = any(re.search(p, text) for p in alcohol_patterns)

    # Check for other substances (excluding alcohol itself and downers which are Q7)
    other_substance_patterns = [
        r'opioid', r'opiate', r'heroin', r'fentanyl', r'oxycodone',
        r'hydrocodone', r'morphine', r'methadone', r'buprenorphine',
        r'cocaine', r'crack', r'methamphetamine', r'\bmeth\b',
        r'amphetamine', r'cannabis', r'marijuana', r'thc',
        r'pcp', r'phencyclidine', r'lsd', r'hallucinogen',
        r'illicit', r'recreational drug', r'street drug',
        r'substance use', r'polysubstance', r'poly.substance',
        r'non.prescribed substance',
        r'illicit or non.prescribed'
    ]
    has_other = any(re.search(p, text) for p in other_substance_patterns)

    return has_alcohol and has_other


def item9_positive_bal(lab_results: list) -> bool:
    """Q9: Did the patient have a positive blood alcohol level on admission?"""
    bal_info = threshold_positive_bal(lab_results)
    return bal_info['positive']


def item10_autonomic_hyperactivity(vitals: list, admission_records: list,
                                    exam_reports: list = None) -> bool:
    """Q10: Does the patient show evidence of autonomic hyperactivity?
    Signs: HR >100 bpm, SBP >150 mmHg, DBP >90 mmHg, tremor, diaphoresis,
    agitation, elevated temperature."""
    hr_elevated = False
    bp_elevated = False

    for v in vitals:
        try:
            hr = float(v.get('heart_rate', 0) or 0)
            if hr > 100:
                hr_elevated = True
        except (ValueError, TypeError):
            pass
        try:
            sbp = float(v.get('systolic_pressure', 0) or 0)
            dbp = float(v.get('diastolic_pressure', 0) or 0)
            if sbp > 150 or dbp > 90:
                bp_elevated = True
        except (ValueError, TypeError):
            pass

    # Check clinical text for signs of autonomic hyperactivity
    text = _get_combined_text(admission_records, exam_reports)
    clinical_kw = [r'diaphores', r'sweat', r'tremor', r'shak',
                   r'agitati', r'restless', r'tachycard', r'hypertens']
    has_clinical_sign = any(re.search(kw, text) for kw in clinical_kw)

    return hr_elevated or bp_elevated or has_clinical_sign


# ---------------------------------------------------------------------------
# Main PAWSS calculation
# ---------------------------------------------------------------------------

def calculate_pawss(admission_records, exam_reports, lab_results, vitals, diagnostic_records):
    """Calculate the full PAWSS score (0-10) and return structured result."""

    # Step 1: Threshold criteria
    recent_use = threshold_recent_alcohol_use(admission_records, exam_reports)
    bal_info = threshold_positive_bal(lab_results)
    positive_bal = bal_info['positive']
    threshold_met = recent_use or positive_bal

    if not threshold_met:
        return {
            'threshold_met': False,
            'recent_alcohol_use': recent_use,
            'positive_bal': positive_bal,
            'bal_value': None,
            'bal_unit': None,
            'score': 0,
            'items': {},
            'risk_level': 'Low Risk',
            'recommendation': (
                'Threshold criteria not met (no recent alcohol use and negative BAL). '
                'Patient is at low risk for severe alcohol withdrawal; '
                'routine prophylaxis not indicated.'
            )
        }

    # Step 2: Score all 10 PAWSS items (only if threshold met)
    items = {}
    items['Item1_alcohol_within_30_days'] = item1_alcohol_within_30_days(admission_records, exam_reports)
    items['Item2_prior_rehab_or_treatment'] = item2_prior_rehab_or_treatment(admission_records, exam_reports)
    items['Item3_prior_withdrawal_syndrome'] = item3_prior_withdrawal_syndrome(admission_records, diagnostic_records, exam_reports)
    items['Item4_alcohol_blackouts'] = item4_alcohol_blackouts(admission_records, exam_reports)
    items['Item5_withdrawal_seizures'] = item5_withdrawal_seizures(admission_records, diagnostic_records, exam_reports)
    items['Item6_delirium_tremens'] = item6_delirium_tremens(admission_records, diagnostic_records, exam_reports)
    items['Item7_combined_with_downers'] = item7_combined_with_downers(admission_records, exam_reports)
    items['Item8_combined_with_other_substances'] = item8_combined_with_other_substances(admission_records, exam_reports)
    items['Item9_positive_bal'] = item9_positive_bal(lab_results)
    items['Item10_autonomic_hyperactivity'] = item10_autonomic_hyperactivity(vitals, admission_records, exam_reports)

    score = sum(1 for v in items.values() if v is True)

    # Step 3: Risk classification
    if score >= 4:
        risk_level = 'High Risk'
        recommendation = (
            'PAWSS score >= 4 suggests HIGH risk for complicated alcohol withdrawal syndrome (AWS). '
            'Prophylaxis and/or treatment strongly indicated. '
            'Place on symptom-triggered therapy; consider CIWA-Ar protocol for monitoring. '
            'If delirium risk is also elevated, balance benzodiazepine withdrawal prophylaxis '
            'against delirium-exacerbating effects; consider non-benzodiazepine alternatives when possible.'
        )
    else:
        risk_level = 'At Risk'
        recommendation = (
            'PAWSS score < 4 but threshold criteria met: AT RISK for alcohol withdrawal. '
            'Place on symptom-triggered therapy; consider CIWA-Ar protocol for monitoring. '
            'Reassess frequently as clinical status evolves.'
        )

    return {
        'threshold_met': True,
        'recent_alcohol_use': recent_use,
        'positive_bal': positive_bal,
        'bal_value': bal_info.get('value'),
        'bal_unit': bal_info.get('unit'),
        'score': score,
        'items': items,
        'risk_level': risk_level,
        'recommendation': recommendation
    }


async def main(patient_id: str):
    """Main function to calculate PAWSS for a given patient."""
    data = await query_patient_data(patient_id)

    admission_records = data.get('admission_records', [])
    exam_reports = data.get('exam_reports', [])
    lab_results = data.get('lab_results', [])
    vitals = data.get('vitals', [])
    diagnostic_records = data.get('diagnostic_records', [])

    result = calculate_pawss(admission_records, exam_reports, lab_results, vitals, diagnostic_records)

    sep = '=' * 60
    print(sep)
    print('Prediction of Alcohol Withdrawal Severity Scale (PAWSS)')
    print(sep)
    print(f'Patient ID: {patient_id}')
    print()
    print('Threshold Criteria:')
    print(f'  Alcohol use within last 30 days: {"Yes" if result["recent_alcohol_use"] else "No"}')
    bal_str = f' ({result["bal_value"]} {result["bal_unit"]})' if result['positive_bal'] and result['bal_value'] else ''
    print(f'  Positive BAL on admission:        {"Yes" if result["positive_bal"] else "No"}{bal_str}')
    print()
    print(f'Threshold Criteria Met: {"Yes" if result["threshold_met"] else "No"}')
    print()

    if result['threshold_met']:
        print('PAWSS Scoring Items:')
        item_labels = {
            'Item1_alcohol_within_30_days':      'Q1  Alcohol within last 30 days',
            'Item2_prior_rehab_or_treatment':    'Q2  Prior alcohol rehab/AUD treatment',
            'Item3_prior_withdrawal_syndrome':   'Q3  Prior alcohol withdrawal syndrome',
            'Item4_alcohol_blackouts':           'Q4  Alcohol-related blackouts',
            'Item5_withdrawal_seizures':         'Q5  Alcohol withdrawal seizures',
            'Item6_delirium_tremens':            'Q6  History of delirium tremens',
            'Item7_combined_with_downers':       'Q7  Combined alcohol with downers',
            'Item8_combined_with_other_substances':'Q8  Combined alcohol with other substances',
            'Item9_positive_bal':                'Q9  Positive BAL on admission',
            'Item10_autonomic_hyperactivity':    'Q10 Autonomic hyperactivity',
        }
        for key, label in item_labels.items():
            val = result['items'][key]
            pts = '+1' if val else '0'
            print(f'  {label}: {pts}')
        print()

    print(f'PAWSS Score: {result["score"]} / 10')
    print(f'Risk Level: {result["risk_level"]}')
    print()
    print(f'Recommendation: {result["recommendation"]}')
    print(sep)

    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='Prediction of Alcohol Withdrawal Severity Scale (PAWSS) Calculator'
    )
    parser.add_argument(
        '--patient_id', type=str, required=True,
        help='The unique patient identifier'
    )
    args = parser.parse_args()
    result = asyncio.run(main(args.patient_id))
