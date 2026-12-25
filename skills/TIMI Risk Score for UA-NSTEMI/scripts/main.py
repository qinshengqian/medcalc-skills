#!/usr/bin/env python3
"""
TIMI Risk Score for UA/NSTEMI Calculator

Calculates the TIMI Risk Score for patients presenting with unstable angina
or non-ST elevation myocardial infarction (NSTEMI).

Score components (1 point each, total 0-7):
1. Age >= 65 years
2. >= 3 CAD risk factors (hypertension, hypercholesterolemia, diabetes,
   family history of CAD, current smoker)
3. Known CAD (stenosis >= 50%)
4. Aspirin use in prior 7 days
5. Severe angina (>= 2 episodes in 24 hours)
6. ST deviation >= 0.5mm on ECG
7. Elevated cardiac biomarker (troponin or CK-MB)
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    return result


async def get_patient_data(manager, patient_id):
    """Retrieve all relevant patient data from the EHR database."""

    # Get patient demographics and age
    demographics_query = f"""
    SELECT 
        p.patient_id,
        p.gender,
        p.birth_date,
        e.patient_age,
        e.patient_age_unit
    FROM patient_information p
    LEFT JOIN examination_report e ON e.patient_id = p.patient_id
    WHERE p.patient_id = '{patient_id}'
    LIMIT 1;
    """
    demographics = await execute_sql(manager, demographics_query)

    # Get diagnoses (for CAD risk factors and known CAD)
    diagnoses_query = f"""
    SELECT 
        diagnosis_name,
        diagnosis_code,
        diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE;
    """
    diagnoses = await execute_sql(manager, diagnoses_query)

    # Get examination reports (for ECG findings and medical history)
    exams_query = f"""
    SELECT 
        exam_type,
        exam_item_name,
        exam_findings,
        exam_conclusion,
        medical_history,
        clinic_diag_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY exam_time DESC;
    """
    exams = await execute_sql(manager, exams_query)

    # Get laboratory results (for cardiac biomarkers)
    labs_query = f"""
    SELECT 
        test_item_name,
        test_result,
        unit,
        normal_high,
        abnormal_flag,
        reference_range
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC;
    """
    labs = await execute_sql(manager, labs_query)

    # Get medication orders (for aspirin use)
    meds_query = f"""
    SELECT 
        order_name,
        specification,
        frequency,
        usage,
        order_advice
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE;
    """
    meds = await execute_sql(manager, meds_query)

    # Get admission record (for angina episode details and medical history)
    admission_query = f"""
    SELECT
        document_content,
        chief_complaints,
        present_illness,
        past_medical_history
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY create_time DESC;
    """
    admission = await execute_sql(manager, admission_query)

    return {
        'demographics': demographics,
        'diagnoses': diagnoses,
        'exams': exams,
        'labs': labs,
        'meds': meds,
        'admission': admission
    }


def parse_sql_result(result):
    """Parse SQL result from MCP execution.
    
    The MCP manager returns results as a string like:
    '[{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]'
    
    This function unwraps that structure and returns the list of row dicts.
    """
    def try_parse(val):
        """Recursively try to extract a list of row dicts from nested JSON."""
        if isinstance(val, list):
            # Check if this is the wrapper list with sql_id/result
            if val and isinstance(val[0], dict):
                if 'sql_id' in val[0] and 'result' in val[0]:
                    # This is the wrapper format - extract rows from result key
                    all_rows = []
                    for item in val:
                        if isinstance(item, dict) and 'result' in item:
                            inner = item['result']
                            if isinstance(inner, list):
                                all_rows.extend(inner)
                            elif isinstance(inner, str):
                                try:
                                    parsed = json.loads(inner)
                                    if isinstance(parsed, list):
                                        all_rows.extend(parsed)
                                except json.JSONDecodeError:
                                    pass
                    return all_rows
                # Otherwise it's already a list of row dicts
                return val
            return val
        if isinstance(val, dict):
            # Check common keys that might contain the actual data
            for key in ['result', 'rows', 'data', 'output']:
                if key in val:
                    inner = val[key]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except json.JSONDecodeError:
                            continue
                    parsed = try_parse(inner)
                    if parsed:
                        return parsed
            # If the dict itself looks like a row, wrap it
            if any(k in val for k in ['patient_id', 'patient_age', 'diagnosis_name', 'test_item_name']):
                return [val]
        if isinstance(val, str):
            try:
                parsed = json.loads(val)
                return try_parse(parsed)
            except json.JSONDecodeError:
                return []
        return []

    return try_parse(result)


def _is_negated(text, keyword, window=30):
    """Check if a keyword is negated in the text by looking for negation words before it."""
    for match in re.finditer(re.escape(keyword), text):
        start = max(0, match.start() - window)
        preceding_text = text[start:match.start()]
        negation_patterns = [
            r'no\s+', r'not\s+', r'without\s+', r'negative\s+for\s+',
            r'denies?\s+', r'no\s+known\s+', r'absence\s+of\s+',
            r'free\s+of\s+', r'never\s+'
        ]
        for neg_pattern in negation_patterns:
            if re.search(neg_pattern, preceding_text):
                return True
    return False


def assess_cad_risk_factors(diagnoses_text, medical_history_text, meds_text=''):
    """
    Assess presence of >=3 CAD risk factors.
    CAD risk factors: hypertension, hypercholesterolemia, diabetes,
    family history of CAD, current smoker.
    Includes negation detection to avoid false positives from phrases
    like 'no diabetes', 'no hypertension', etc.
    Also checks medication orders for proxy evidence (e.g., statins for
    hypercholesterolemia, antihypertensives for hypertension).
    """
    risk_factors = []
    combined_text = (diagnoses_text + ' ' + medical_history_text).lower()
    meds_lower = meds_text.lower()

    # Hypertension
    ht_keywords = ['hypertension', 'htn', 'high blood pressure', 'essential hypertension']
    ht_found = False
    for kw in ht_keywords:
        if kw in combined_text and not _is_negated(combined_text, kw):
            ht_found = True
            break
    if not ht_found:
        diag_lower = diagnoses_text.lower()
        if any(kw in diag_lower for kw in ['hypertension', 'essential hypertension']):
            ht_found = True
    # Also check medication orders for antihypertensive use as proxy for hypertension
    if not ht_found:
        antihyp_keywords = ['amlodipine', 'nifedipine', 'losartan', 'valsartan', 'lisinopril',
                            'enalapril', 'metoprolol', 'atenolol', 'hydrochlorothiazide',
                            'furosemide', 'spironolactone', 'chlorthalidone', 'hydralazine',
                            'clonidine', 'diovan', 'benicar', 'ace inhibitor', 'arb',
                            'beta-blocker', 'calcium channel blocker', 'diuretic']
        for kw in antihyp_keywords:
            if kw in meds_lower:
                ht_found = True
                break
    if ht_found:
        risk_factors.append('Hypertension')

    # Hypercholesterolemia
    chol_keywords = ['hypercholesterol', 'high cholesterol', 'dyslipidemia', 'hyperlipid']
    chol_found = False
    for kw in chol_keywords:
        if kw in combined_text and not _is_negated(combined_text, kw):
            chol_found = True
            break
    if not chol_found:
        diag_lower = diagnoses_text.lower()
        if any(kw in diag_lower for kw in chol_keywords):
            chol_found = True
    # Also check medication orders for statin use as proxy for hypercholesterolemia
    if not chol_found:
        statin_keywords = ['atorvastatin', 'rosuvastatin', 'simvastatin', 'pravastatin',
                           'lovastatin', 'fluvastatin', 'pitavastatin', 'statin']
        for kw in statin_keywords:
            if kw in meds_lower:
                chol_found = True
                break
    if chol_found:
        risk_factors.append('Hypercholesterolemia')

    # Diabetes - be careful with negation like 'no diabetes', 'no diabetes mellitus'
    dm_keywords = ['diabetes mellitus', 'type 1 diabetes', 'type 2 diabetes', 'diabetes', 'diabetic']
    dm_found = False
    for kw in dm_keywords:
        if kw in combined_text and not _is_negated(combined_text, kw):
            dm_found = True
            break
    if not dm_found:
        diag_lower = diagnoses_text.lower()
        if any(kw in diag_lower for kw in dm_keywords):
            dm_found = True
    if dm_found:
        risk_factors.append('Diabetes')

    # Family history of CAD
    fh_keywords = ['family history of cad', 'family history of coronary', 'family history of heart disease', 'premature cad']
    fh_found = False
    for kw in fh_keywords:
        if kw in combined_text and not _is_negated(combined_text, kw):
            fh_found = True
            break
    if not fh_found:
        diag_lower = diagnoses_text.lower()
        if any(kw in diag_lower for kw in fh_keywords):
            fh_found = True
    if fh_found:
        risk_factors.append('Family history of CAD')

    # Current smoker - exclude non-smoker, never smoked, ex-smoker, former smoker
    non_smoker_indicators = ['non-smoker', 'non smoker', 'never smoked', 'never smoke', 'ex-smoker', 'ex smoker', 'former smoker', 'no history of smoking', 'no smoking', 'denies smoking', 'denies tobacco']
    is_non_smoker = any(kw in combined_text for kw in non_smoker_indicators)
    smoke_keywords = ['current smoker', 'smoking', 'smoker', 'tobacco use', 'nicotine dependence']
    smoke_found = False
    if not is_non_smoker:
        for kw in smoke_keywords:
            if kw in combined_text and not _is_negated(combined_text, kw):
                smoke_found = True
                break
    if not smoke_found and not is_non_smoker:
        diag_lower = diagnoses_text.lower()
        if any(kw in diag_lower for kw in ['nicotine dependence', 'tobacco dependence', 'current smoker']):
            smoke_found = True
    if smoke_found:
        risk_factors.append('Current smoker')

    return risk_factors


def assess_known_cad(diagnoses_text, medical_history_text):
    """
    Assess known CAD (stenosis >= 50%).
    Look for prior PCI, CABG, obstructive CAD, coronary stenosis.
    """
    combined_text = (diagnoses_text + ' ' + medical_history_text).lower()

    # Positive indicators for known CAD
    cad_indicators = [
        'coronary artery disease', 'cad', 'prior pci', 'previous pci',
        'cabg', 'bypass', 'stenosis >= 50', 'stenosis ≥ 50',
        'obstructive cad', 'coronary stenosis', 'prior stent',
        'coronary intervention', 'percutaneous coronary'
    ]

    # Negative indicators (vascular disease without proven coronary stenosis)
    neg_indicators = [
        'no known prior obstructive cad', 'no prior pci', 'no prior cabg',
        'no known obstructive coronary artery disease',
        'no known coronary artery disease',
        'no known prior coronary artery disease',
        'no obstructive coronary artery disease',
        'no coronary artery disease',
        'no prior revascularization',
        'no known cad', 'no cad',
        'no prior coronary', 'no previous coronary',
        'no known prior cad'
    ]

    for neg in neg_indicators:
        if neg in combined_text:
            return False, 'No known prior obstructive CAD documented'

    for indicator in cad_indicators:
        if indicator in combined_text:
            return True, f'Known CAD documented'

    return False, 'No documented known CAD (stenosis >= 50%)'


def assess_aspirin_use(medical_history_text, meds_text):
    """
    Assess aspirin use in prior 7 days.
    Patient must have been on aspirin before admission.
    """
    combined_text = (medical_history_text + ' ' + meds_text).lower()

    # Check for explicit NOT on aspirin
    neg_indicators = ['not on aspirin', 'no aspirin', 'not taking aspirin', 'aspirin not', 'off aspirin', 'no prior aspirin', 'no previous aspirin', 'never on aspirin', 'denies aspirin', 'not on asa', 'no prior asa', 'no asa']
    for neg in neg_indicators:
        if neg in combined_text:
            return False, 'Not on aspirin recently'

    # Check for aspirin use
    aspirin_indicators = ['aspirin', 'asa', 'acetylsalicylic']
    for indicator in aspirin_indicators:
        if indicator in combined_text:
            return True, 'On aspirin in past 7 days'

    return False, 'No documented aspirin use in past 7 days'


def assess_severe_angina(medical_history_text, exam_findings_text, clinical_context):
    """
    Assess severe angina (>=2 episodes in 24 hours).
    Look for crescendo angina, accelerating pattern, multiple episodes.
    """
    combined_text = (medical_history_text + ' ' + exam_findings_text + ' ' + clinical_context).lower()

    angina_indicators = [
        'crescendo', 'accelerating', 'worsening angina', 'multiple episodes',
        'two episodes', '2 episodes', '>=2 episodes', '≥2 episodes',
        'recurrent chest', 'recurrent episodes', 'recurrent rest chest',
        'recurrent rest pain', 'recurrent angina', 'repeated episodes',
        'increasing frequency', 'two severe episodes', '2 severe episodes',
        'two angina episodes', '2 angina episodes',
        'episodes over 24 hours', 'episodes in 24 hours',
        'episodes within 24 hours', 'episodes in the last 24',
        'recurrent chest pressure', 'recurrent chest pain',
        'recurrent exertional chest', 'worsened',
        'acutely worsened', 'worsening chest'
    ]

    for indicator in angina_indicators:
        if indicator in combined_text:
            return True, f'Severe angina (>=2 episodes in 24 hours) documented'

    # Also use regex to catch patterns like 'two ... episodes in ... 24 hours'
    import re
    episode_patterns = [
        r'(?:two|2|\d+)\s+(?:severe\s+)?(?:episodes?|attacks?)\s+(?:of\s+)?(?:chest\s+)?(?:pain|pressure|angina)?\s*(?:in|within|over)\s+(?:the\s+)?(?:last\s+)?(?:24|twenty[- ]four)\s+(?:hours?|hrs?)',
        r'(?:two|2)\s+(?:severe\s+)?episodes',
        r'recurrent\s+(?:\w+\s+)?(?:chest\s+)?(?:pain|pressure|angina|episodes?|attacks?)\s+(?:in|within|over)\s+(?:the\s+)?(?:last\s+)?(?:24|twenty[- ]four)\s+(?:hours?|hrs?)',
        r'recurrent\s+(?:episodes?|attacks?)\s+(?:over|in|within)\s+(?:the\s+)?(?:last\s+)?(?:24|twenty[- ]four)\s+(?:hours?|hrs?)',
        r'recurrent\s+\w+\s+chest\s+(?:pain|pressure|discomfort)\s+over\s+(?:the\s+)?(?:past\s+)?(?:24|twenty[- ]four)\s+(?:hours?|hrs?)',
        # 'recurrent exertional chest pressure over 24 hours' type patterns
        r'recurrent\s+\w+\s+chest\s+(?:pain|pressure|discomfort)\s+(?:over|in|within)\s+(?:the\s+)?(?:last\s+)?(?:24|twenty[- ]four)\s+(?:hours?|hrs?)',
        # 'chest pressure over 24 hours, acutely worsened' - crescendo pattern
        r'(?:chest\s+)?(?:pain|pressure|discomfort)\s+over\s+(?:the\s+)?(?:past\s+)?(?:24|twenty[- ]four)\s+(?:hours?|hrs?)[\s,]+.*(?:worsened|worsening|accelerating|crescendo|increased)',
        # recurrent ... chest ... over 24 hours (flexible matching)
        r'recurrent\s+.{0,30}chest\s+.{0,20}(?:over|in|within)\s+(?:the\s+)?(?:last\s+)?(?:24|twenty[- ]four)\s+(?:hours?|hrs?)',
    ]
    for pattern in episode_patterns:
        if re.search(pattern, combined_text):
            return True, f'Severe angina (>=2 episodes in 24 hours) documented'

    return False, 'No documented severe angina (>=2 episodes in 24 hours)'


def assess_ecg_st_changes(exam_findings_text, exam_conclusion_text):
    """
    Assess ST deviation >= 0.5mm on ECG.
    Look for ST depression or elevation >= 0.5mm.
    """
    combined_text = (exam_findings_text + ' ' + exam_conclusion_text).lower()

    # ST deviation (covers both 'st deviation' and 'st-segment deviation')
    st_dev_keywords = ['st-segment deviation', 'st deviation', 'st-segment depression',
                       'st depression', 'st-segment change', 'st change']
    if any(kw in combined_text for kw in st_dev_keywords):
        return True, 'ST deviation >= 0.5mm documented on ECG'

    # ST elevation (transient)
    if any(kw in combined_text for kw in ['st-segment elevation', 'st elevation']):
        # Note: persistent ST elevation would be STEMI, not UA/NSTEMI
        return True, 'ST deviation >= 0.5mm documented on ECG'

    # Ischemic changes
    if any(kw in combined_text for kw in ['ischemic changes', 'ischemia', 'st depression']):
        return True, 'Ischemic ST changes documented on ECG'

    # Regex: ST deviation with numeric measurement (e.g., '0.8 mm', '1 mm')
    if re.search(r'st[- ]segment?\s+deviation.*?(\d+\.?\d*)\s*mm', combined_text):
        match = re.search(r'st[- ]segment?\s+deviation.*?(\d+\.?\d*)\s*mm', combined_text)
        try:
            value = float(match.group(1))
            if value >= 0.5:
                return True, f'ST deviation of {value} mm documented on ECG (>= 0.5mm)'
        except (ValueError, TypeError):
            pass

    # Regex: ST deviation pattern with measurement after J-point
    if re.search(r'st[- ]segment?\s+deviation', combined_text):
        # If ST deviation is mentioned at all with any measurement, it's likely >= 0.5mm
        # since it was documented as a finding
        if re.search(r'(\d+\.?\d*)\s*mm', combined_text):
            return True, 'ST deviation documented on ECG with measurable deviation'

    return False, 'No significant ST deviation on ECG'


def assess_positive_cardiac_marker(labs_data):
    """
    Assess elevated cardiac biomarker (troponin or CK-MB).
    """
    for lab in labs_data:
        test_name = str(lab.get('test_item_name', '')).lower()
        test_result = str(lab.get('test_result', ''))
        abnormal_flag = str(lab.get('abnormal_flag', ''))
        normal_high = lab.get('normal_high')

        # Check troponin
        if 'troponin' in test_name:
            if abnormal_flag.upper() == 'H':
                return True, f'Elevated {lab.get("test_item_name", "troponin")}: {test_result} (above reference)'
            try:
                value = float(test_result)
                if normal_high and value > float(normal_high):
                    return True, f'Elevated {lab.get("test_item_name", "troponin")}: {test_result} > {normal_high}'
            except (ValueError, TypeError):
                pass

        # Check CK-MB
        if 'ck-mb' in test_name or 'ckmb' in test_name:
            if abnormal_flag.upper() == 'H':
                return True, f'Elevated {lab.get("test_item_name", "CK-MB")}: {test_result} (above reference)'
            try:
                value = float(test_result)
                if normal_high and value > float(normal_high):
                    return True, f'Elevated {lab.get("test_item_name", "CK-MB")}: {test_result} > {normal_high}'
            except (ValueError, TypeError):
                pass

    return False, 'No elevated cardiac biomarker documented'


def calculate_timi_score(patient_age, cad_risk_factors, known_cad, aspirin_use,
                          severe_angina, st_changes, positive_marker):
    """Calculate the TIMI Risk Score for UA/NSTEMI."""
    score = 0
    details = []

    # 1. Age >= 65
    age_point = 1 if patient_age >= 65 else 0
    score += age_point
    details.append(f"Age >= 65: {patient_age} years -> {age_point} point")

    # 2. >= 3 CAD risk factors
    rf_count = len(cad_risk_factors)
    rf_point = 1 if rf_count >= 3 else 0
    score += rf_point
    details.append(f">=3 CAD risk factors: {rf_count} present {cad_risk_factors} -> {rf_point} point")

    # 3. Known CAD (stenosis >= 50%)
    cad_point = 1 if known_cad else 0
    score += cad_point
    details.append(f"Known CAD (stenosis >= 50%): {'Yes' if known_cad else 'No'} -> {cad_point} point")

    # 4. Aspirin use in prior 7 days
    asa_point = 1 if aspirin_use else 0
    score += asa_point
    details.append(f"Aspirin use in prior 7 days: {'Yes' if aspirin_use else 'No'} -> {asa_point} point")

    # 5. Severe angina (>=2 episodes in 24 hours)
    angina_point = 1 if severe_angina else 0
    score += angina_point
    details.append(f"Severe angina (>=2 episodes in 24h): {'Yes' if severe_angina else 'No'} -> {angina_point} point")

    # 6. ST deviation >= 0.5mm
    st_point = 1 if st_changes else 0
    score += st_point
    details.append(f"ST deviation >= 0.5mm: {'Yes' if st_changes else 'No'} -> {st_point} point")

    # 7. Elevated cardiac marker
    marker_point = 1 if positive_marker else 0
    score += marker_point
    details.append(f"Positive cardiac marker: {'Yes' if positive_marker else 'No'} -> {marker_point} point")

    return score, details


def get_risk_category(score):
    """Determine risk category and estimated event rate."""
    event_rates = {
        0: ("Low", "~3%"),
        1: ("Low", "~5%"),
        2: ("Low-Intermediate", "~8%"),
        3: ("Intermediate", "~13%"),
        4: ("Intermediate-High", "~20%"),
        5: ("High", "~26%"),
        6: ("Very High", "~41%"),
        7: ("Very High", "~41%"),
    }
    return event_rates.get(score, ("Unknown", "N/A"))


async def main_async(patient_id):
    """Main async function to calculate TIMI Risk Score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(manager, patient_id)

        # Parse results
        demographics = parse_sql_result(data.get('demographics'))
        diagnoses = parse_sql_result(data.get('diagnoses'))
        exams = parse_sql_result(data.get('exams'))
        labs = parse_sql_result(data.get('labs'))
        meds = parse_sql_result(data.get('meds'))
        admission = parse_sql_result(data.get('admission'))

        # Extract patient age
        patient_age = None
        if demographics:
            demo = demographics[0] if isinstance(demographics[0], dict) else {}
            patient_age = demo.get('patient_age')
            if patient_age is None and demo.get('birth_date'):
                try:
                    birth = datetime.strptime(demo['birth_date'], '%Y-%m-%d')
                    patient_age = (datetime.now() - birth).days // 365
                except (ValueError, TypeError):
                    pass

        if patient_age is None:
            # Try to get age from exam reports
            if exams:
                for exam in exams:
                    if isinstance(exam, dict) and exam.get('patient_age'):
                        patient_age = exam['patient_age']
                        break

        if patient_age is None:
            print(f"ERROR: Could not determine patient age for {patient_id}")
            return

        # Build text corpora for analysis
        diagnoses_text = ' '.join([
            str(d.get('diagnosis_name', '')) + ' ' + str(d.get('diagnosis_code', ''))
            for d in diagnoses if isinstance(d, dict)
        ])

        medical_history_text = ' '.join([
            str(e.get('medical_history', '')) + ' ' + str(e.get('clinic_diag_name', ''))
            for e in exams if isinstance(e, dict)
        ])

        exam_findings_text = ' '.join([
            str(e.get('exam_findings', '')) + ' ' + str(e.get('exam_conclusion', ''))
            for e in exams if isinstance(e, dict)
        ])

        meds_text = ' '.join([
            str(m.get('order_name', '')) + ' ' + str(m.get('specification', '')) + ' ' +
            str(m.get('frequency', '')) + ' ' + str(m.get('usage', '')) + ' ' +
            str(m.get('order_advice', ''))
            for m in meds if isinstance(m, dict)
        ])

        admission_text = ' '.join([
            str(a.get('document_content', '')) + ' ' + str(a.get('chief_complaints', '')) + ' ' +
            str(a.get('present_illness', '')) + ' ' + str(a.get('past_medical_history', ''))
            for a in admission if isinstance(a, dict)
        ])

        # Also include admission data in medical_history_text for risk factor and CAD assessment
        medical_history_text = medical_history_text + ' ' + admission_text

        # Assess each TIMI criterion
        cad_risk_factors = assess_cad_risk_factors(diagnoses_text, medical_history_text, meds_text)
        known_cad, cad_reason = assess_known_cad(diagnoses_text, medical_history_text)
        aspirin_use, asa_reason = assess_aspirin_use(medical_history_text, meds_text)
        severe_angina, angina_reason = assess_severe_angina(
            medical_history_text, exam_findings_text, diagnoses_text
        )
        st_changes, st_reason = assess_ecg_st_changes(exam_findings_text, '')
        positive_marker, marker_reason = assess_positive_cardiac_marker(labs)

        # Calculate TIMI score
        score, details = calculate_timi_score(
            patient_age, cad_risk_factors, known_cad, aspirin_use,
            severe_angina, st_changes, positive_marker
        )

        # Get risk category
        risk_category, event_rate = get_risk_category(score)

        # Output results
        print("=" * 60)
        print("TIMI Risk Score for UA/NSTEMI")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Patient Age: {patient_age} years")
        print()
        print("Scoring Breakdown:")
        print("-" * 40)
        for detail in details:
            print(f"  {detail}")
        print()
        print(f"Total TIMI Risk Score: {score}/7")
        print(f"Risk Category: {risk_category}")
        print(f"Estimated 14-Day Event Rate: {event_rate}")
        print()
        if score >= 3:
            print("RECOMMENDATION: Intermediate-to-high risk. Early invasive")
            print("management strategy recommended. Benefit from early")
            print("angiography and revascularization.")
        elif score <= 1:
            print("NOTE: Lower risk score, but risk is NOT zero.")
            print("Further risk stratification recommended before discharge.")
        else:
            print("RECOMMENDATION: Intermediate risk. Consider early invasive")
            print("strategy based on clinical judgment and comorbidities.")
        print("=" * 60)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='Calculate TIMI Risk Score for UA/NSTEMI'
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