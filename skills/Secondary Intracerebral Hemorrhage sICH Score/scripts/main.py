#!/usr/bin/env python3
"""
Secondary Intracerebral Hemorrhage (sICH) Score Calculator

Quantifies likelihood of underlying vascular etiology in patients with ICH.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse SQL result from MCP response format."""
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and 'result' in parsed[0]:
            result = parsed[0]['result']
            if isinstance(result, list):
                return result
            else:
                return []
    return parsed if isinstance(parsed, list) else []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics
        patient_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, patient_name, gender, birth_date
                FROM patient_information
                WHERE patient_id = '{patient_id}'
                """
            }
        )
        patient_rows = parse_sql_result(patient_result)
        patient_info = patient_rows[0] if patient_rows else {}

        # Get examination reports (CT/CTA findings)
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT report_id, exam_type, exam_method, exam_item_name,
                       exam_findings, exam_conclusion, summary_note,
                       intact_exam_report, medical_history, patient_age,
                       patient_age_unit, gender
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC
                """
            }
        )
        exam_rows = parse_sql_result(exam_result)

        # Get laboratory results (INR, aPTT, platelets)
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, normal_low, normal_high,
                       abnormal_flag, reference_range
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC
                """
            }
        )
        lab_rows = parse_sql_result(lab_result)

        # Get diagnoses
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_class_name, main_flag
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                ORDER BY diagnosis_seq
                """
            }
        )
        diag_rows = parse_sql_result(diag_result)

        return {
            "patient": patient_info,
            "exams": exam_rows,
            "labs": lab_rows,
            "diagnoses": diag_rows
        }

    finally:
        await manager.cleanup()


def assess_ncct_probability(text: str) -> str:
    """
    Assess NCCT probability of underlying vascular cause based on imaging features.
    """
    high_prob_features = [
        r'irregular', r'multinodular', r'satellite', r'nodular',
        r'subarachnoid', r'sah\b', r'aneurysm', r'aneurysmal',
        r'avm', r'arteriovenous', r'vascular\s+source', r'vascular\s+cause',
        r'vascular\s+etiology', r'underlying\s+vascular',
        r'lobar.*(?!deep)',
    ]

    low_prob_locations = [
        r'basal\s+ganglia', r'thalam', r'brainstem', r'cerebellar',
        r'cerebellum', r'pontine', r'deep\s+hemorrhage', r'deep\s+hematoma',
        r'putaminal', r'putamen', r'caudate',
    ]

    high_count = 0
    for pattern in high_prob_features:
        if re.search(pattern, text, re.IGNORECASE):
            high_count += 1

    low_count = 0
    for pattern in low_prob_locations:
        if re.search(pattern, text, re.IGNORECASE):
            low_count += 1

    lobar_locations = [r'temporal', r'frontal', r'parietal', r'occipital', r'lobar']
    is_lobar = any(re.search(p, text, re.IGNORECASE) for p in lobar_locations)

    if high_count >= 2:
        return "High"
    elif high_count == 1 and is_lobar:
        return "High"
    elif low_count > 0 and high_count == 0:
        return "Low"
    elif high_count == 1:
        return "Indeterminate"
    elif is_lobar:
        return "Indeterminate"
    else:
        return "Indeterminate"


def extract_hematoma_location(text: str) -> str:
    """Extract hematoma location from imaging text."""
    location_patterns = {
        'temporal': r'temporal',
        'frontal': r'frontal',
        'parietal': r'parietal',
        'occipital': r'occipital',
        'basal ganglia': r'basal\s+ganglia',
        'thalamus': r'thalam',
        'brainstem': r'brainstem',
        'cerebellum': r'cerebell',
        'lobar': r'lobar',
    }

    locations = []
    for name, pattern in location_patterns.items():
        if re.search(pattern, text, re.IGNORECASE):
            locations.append(name)

    return ', '.join(locations) if locations else "Location not specified"


def detect_ich_presence(exams: list) -> dict:
    """
    Detect whether ICH is present from examination reports using negation-aware logic.
    """
    negation_patterns = [
        # Specific multi-condition negation patterns (most specific first)
        r'no\s+acute\s+intracranial\s+hemorrhage\s+or\s+subarachnoid\s+hemorrhage',
        r'no\s+acute\s+intracranial\s+hemorrhage\s+or\s+intraventricular\s+hemorrhage',
        r'no\s+acute\s+intracranial\s+or\s+intraventricular\s+hemorrhage',
        r'no\s+(acute\s+)?intracranial\s+hemorrhage(\s+(or|and)\s+(acute\s+)?(intraventricular|subarachnoid)\s+hemorrhage)?',
        r'no\s+(acute\s+)?intraventricular\s+hemorrhage',
        r'no\s+(acute\s+)?subarachnoid\s+hemorrhage',
        r'no\s+intracerebral\s+hemorrhage',
        r'no\s+acute\s+hemorrhage',
        # General "no X or/and Y hemorrhage" - handles shared negation scope
        # e.g., "no significant mass effect or intraventricular hemorrhage"
        r'no\b[^.]{0,60}?\bor\s+(\w+\s+)*hemorrhage',
        r'no\b[^.]{0,60}?\band\s+(\w+\s+)*hemorrhage',
        # General negation with intervening words
        r'no\s+evidence\s+of\s+(\w+\s+)*hemorrhage',
        r'without\b[^.]{0,30}?\bhemorrhage',
        r'absence\s+of\s+(\w+\s+)*hemorrhage',
        r'negative\s+for\s+(\w+\s+)*hemorrhage',
        # Simple negation patterns
        r'no\s+hemorrhage(\s+(or|and)\s+\w+\s+hemorrhage)?',
        r'no\s+bleed',
        r'no\s+blood',
    ]

    affirmative_patterns = [
        r'intracerebral\s+hemorrhage',
        r'intracranial\s+hemorrhage',
        r'intraventricular\s+hemorrhage',
        r'parenchymal\s+hemorrhage',
        r'intraparenchymal\s+hemorrhage',
        r'hematoma',
        r'hemorrhage\s+(identified|noted|present|seen|found)',
        r'(acute|large|spontaneous)\s+hemorrhage',
    ]

    for exam in exams:
        findings = str(exam.get('exam_findings', '') or '')
        conclusion = str(exam.get('exam_conclusion', '') or '')
        summary = str(exam.get('summary_note', '') or '')
        intact = str(exam.get('intact_exam_report', '') or '')

        combined_text = f"{findings} {conclusion} {summary} {intact}".lower()

        if not combined_text.strip():
            continue

        has_negation = False
        for pattern in negation_patterns:
            if re.search(pattern, combined_text):
                has_negation = True
                break

        cleaned_text = combined_text
        for pattern in negation_patterns:
            cleaned_text = re.sub(pattern, ' ', cleaned_text, flags=re.IGNORECASE)

        has_affirmative = False
        for pattern in affirmative_patterns:
            if re.search(pattern, cleaned_text):
                has_affirmative = True
                break

        if has_negation and not has_affirmative:
            return {
                "ich_present": False,
                "evidence": "Imaging reports explicitly state no intracranial hemorrhage.",
                "ncct_probability": "N/A",
                "hematoma_location": None
            }

        if has_affirmative:
            ncct_prob = assess_ncct_probability(cleaned_text)
            location = extract_hematoma_location(cleaned_text)
            return {
                "ich_present": True,
                "evidence": "ICH identified in imaging report.",
                "ncct_probability": ncct_prob,
                "hematoma_location": location
            }

        if has_negation:
            return {
                "ich_present": False,
                "evidence": "Imaging reports explicitly state no intracranial hemorrhage.",
                "ncct_probability": "N/A",
                "hematoma_location": None
            }

    return {
        "ich_present": False,
        "evidence": "No CT/imaging reports found to confirm ICH.",
        "ncct_probability": "N/A",
        "hematoma_location": None
    }


def calculate_age(birth_date_str: str = None, reported_age: int = None, age_unit: str = None) -> int:
    """Calculate or extract patient age."""
    if reported_age is not None:
        if age_unit and 'year' in age_unit.lower():
            return int(reported_age)
    if birth_date_str:
        try:
            birth = datetime.strptime(birth_date_str, "%Y-%m-%d").date()
            today = date.today()
            return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
        except (ValueError, TypeError):
            pass
    return reported_age if reported_age is not None else None


def get_age_points(age: int) -> int:
    """Calculate age component of sICH Score."""
    if age is None:
        return None
    if age >= 18 and age <= 45:
        return 2
    elif age >= 46 and age <= 70:
        return 1
    elif age >= 71:
        return 0
    else:
        return 0


def get_sex_points(gender: str) -> int:
    """Calculate sex component of sICH Score."""
    if gender and gender.lower() in ['female', 'f']:
        return 1
    return 0


def check_impaired_coagulation(labs: list, med_history: str = "") -> dict:
    """
    Check for impaired coagulation based on lab values and medication history.

    Impaired coagulation defined as:
    - INR >3, or
    - aPTT >80 sec, or
    - Platelet count <50,000, or
    - Daily antiplatelet therapy
    """
    inr_value = None
    aptt_value = None
    platelet_value = None
    on_antiplatelets = False
    on_anticoagulants = False

    for lab in labs:
        if not isinstance(lab, dict):
            continue
        item_name = str(lab.get('test_item_name', '') or '').lower()
        test_result = str(lab.get('test_result', '') or '')

        try:
            numeric_result = float(test_result)
        except (ValueError, TypeError):
            numeric_result = None

        if 'inr' in item_name and numeric_result is not None:
            inr_value = numeric_result
        elif 'aptt' in item_name or 'ptt' in item_name or 'partial thromboplastin' in item_name:
            if numeric_result is not None:
                aptt_value = numeric_result
        elif 'platelet' in item_name and numeric_result is not None:
            unit = str(lab.get('unit', '') or '').lower().strip()
            if '10^3' in unit or '10³' in unit or 'x10' in unit or '10*3' in unit:
                platelet_value = numeric_result * 1000
            elif '10^6' in unit or '10⁶' in unit or 'million' in unit:
                platelet_value = numeric_result * 1000000
            else:
                platelet_value = numeric_result

    # Check medication history for antiplatelet/anticoagulant use
    history_lower = med_history.lower()

    # Remove negated phrases from history before keyword matching
    # Order matters: longer/more specific patterns first
    med_negation_patterns = [
        r'not\s+on\s+anticoagulants\s+or\s+antiplatelet(\s+agents)?',
        r'not\s+on\s+antiplatelets\s+or\s+anticoagulants?',
        r'not\s+on\s+antiplatelet(\s+agents)?',
        r'not\s+on\s+anticoagulants',
        r'not\s+on\s+antiplatelets',
        r'no\s+anticoagulant',
        r'no\s+antiplatelet',
        r'not\s+taking\s+(any\s+)?anticoagulant',
        r'not\s+taking\s+(any\s+)?antiplatelet',
        r'not\s+on\s+(any\s+)?anticoagulation',
        r'no\s+anticoagulation',
    ]
    cleaned_history = history_lower
    for pattern in med_negation_patterns:
        cleaned_history = re.sub(pattern, ' ', cleaned_history, flags=re.IGNORECASE)

    antiplatelet_keywords = ['aspirin', 'clopidogrel', 'plavix', 'ticagrelor', 'prasugrel',
                            'dipyridamole', 'antiplatelet', 'asa']
    anticoagulant_keywords = ['warfarin', 'coumadin', 'heparin', 'enoxaparin', 'lovenox',
                             'apixaban', 'eliquis', 'rivaroxaban', 'xarelto', 'dabigatran',
                             'pradaxa', 'edoxaban', 'savaraysa', 'anticoagulant', 'doac',
                             'noac', 'anticoagulation']

    for kw in antiplatelet_keywords:
        if kw in cleaned_history:
            on_antiplatelets = True
            break

    for kw in anticoagulant_keywords:
        if kw in cleaned_history:
            on_anticoagulants = True
            break

    impaired = False
    reasons = []

    if inr_value is not None and inr_value > 3:
        impaired = True
        reasons.append(f"INR={inr_value} (>3)")
    if aptt_value is not None and aptt_value > 80:
        impaired = True
        reasons.append(f"aPTT={aptt_value} (>80 sec)")
    if platelet_value is not None and platelet_value < 50000:
        impaired = True
        reasons.append(f"Platelets={platelet_value} (<50,000)")
    if on_antiplatelets:
        impaired = True
        reasons.append("Daily antiplatelet therapy")

    return {
        "impaired": impaired,
        "reasons": reasons,
        "inr": inr_value,
        "aptt": aptt_value,
        "platelets": platelet_value,
        "on_antiplatelets": on_antiplatelets,
        "on_anticoagulants": on_anticoagulants
    }


def check_hypertension(diagnoses: list, med_history: str = "", vitals: dict = None) -> dict:
    """Check for hypertension from diagnoses and history with negation awareness."""
    has_htn = False
    htn_indicators = ['hypertension', 'hypertensive', 'htn', 'high blood pressure']

    negation_patterns = [
        r'no\s+((known|documented|prior|previous|history\s+of|chronic)\s+)*(hypertension|htn|high\s+blood\s+pressure)',
        r'without\s+(chronic\s+)?hypertension',
        r'absence\s+of\s+(chronic\s+)?hypertension',
        r'negative\s+for\s+(chronic\s+)?hypertension',
        r'no\s+((known|documented|prior|previous|history\s+of)\s+)?htn',
    ]

    for diag in diagnoses:
        if not isinstance(diag, dict):
            continue
        diag_name = str(diag.get('diagnosis_name', '') or '').lower()
        for indicator in htn_indicators:
            if indicator in diag_name:
                has_htn = True
                break
        if has_htn:
            break

    if not has_htn:
        history_lower = med_history.lower()
        cleaned_history = history_lower
        for pattern in negation_patterns:
            cleaned_history = re.sub(pattern, ' ', cleaned_history, flags=re.IGNORECASE)

        for indicator in htn_indicators:
            if indicator in cleaned_history:
                has_htn = True
                break

    return {"has_hypertension": has_htn}


def calculate_sich_score(patient_data: dict) -> dict:
    """
    Calculate the Secondary ICH Score.
    """
    exams = patient_data.get('exams', [])
    labs = patient_data.get('labs', [])
    diagnoses = patient_data.get('diagnoses', [])
    patient = patient_data.get('patient', {})

    # Step 1: Check ICH presence
    ich_status = detect_ich_presence(exams)

    if not ich_status['ich_present']:
        return {
            "applicable": False,
            "reason": "No intracerebral hemorrhage identified on imaging. " + ich_status['evidence'],
            "sich_score": None,
            "probability_of_vascular_cause": "Not applicable",
            "components": None,
            "recommendation": "sICH Score is only applicable to patients with confirmed intracerebral hemorrhage (ICH)."
        }

    # Step 2: Calculate individual components

    # Age
    reported_age = None
    age_unit = None
    for exam in exams:
        if exam.get('patient_age'):
            reported_age = exam['patient_age']
            age_unit = exam.get('patient_age_unit', 'years')
            break

    birth_date = str(patient.get('birth_date', '') or '') if patient.get('birth_date') else None
    age = calculate_age(birth_date, reported_age, age_unit)
    age_points = get_age_points(age) if age is not None else None

    # Sex
    gender = str(patient.get('gender', '') or '')
    if not gender:
        for exam in exams:
            if exam.get('gender'):
                gender = exam['gender']
                break
    sex_points = get_sex_points(gender)

    # Hypertension and coagulation
    med_history = ""
    for exam in exams:
        mh = str(exam.get('medical_history', '') or '')
        if mh:
            med_history += " " + mh

    coag_status = check_impaired_coagulation(labs, med_history)
    htn_status = check_hypertension(diagnoses, med_history)

    # Absence of BOTH HTN AND impaired coagulation
    has_either = htn_status['has_hypertension'] or coag_status['impaired']
    absence_points = 0 if has_either else 1

    # NCCT probability points
    ncct_probability = ich_status.get('ncct_probability', 'Indeterminate')
    if ncct_probability == 'Low':
        ncct_points = 0
    elif ncct_probability == 'Indeterminate':
        ncct_points = 1
    elif ncct_probability == 'High':
        ncct_points = 2
    else:
        ncct_points = None

    # Total score
    score_components = []
    total_score = 0

    if ncct_points is not None:
        total_score += ncct_points
        score_components.append(f"NCCT probability ({ncct_probability}): {ncct_points}")
    else:
        score_components.append("NCCT probability: Unable to determine from available data")

    if age_points is not None:
        total_score += age_points
        score_components.append(f"Age ({age} years): {age_points}")
    else:
        score_components.append("Age: Unable to determine")

    total_score += sex_points
    score_components.append(f"Sex ({gender}): {sex_points}")

    total_score += absence_points
    if absence_points == 1:
        score_components.append("Absence of both HTN and impaired coagulation: 1")
    else:
        htn_str = "HTN present" if htn_status['has_hypertension'] else "No HTN"
        coag_str = "Impaired coagulation" if coag_status['impaired'] else "No impaired coagulation"
        score_components.append(f"Has HTN or impaired coagulation ({htn_str}; {coag_str}): 0")

    # Interpretation
    if total_score >= 3:
        prob = "High"
    elif total_score == 2:
        prob = "Intermediate"
    elif total_score == 1:
        prob = "Low"
    else:
        prob = "Very low (~0%)"

    return {
        "applicable": True,
        "sich_score": total_score,
        "probability_of_vascular_cause": prob,
        "components": score_components,
        "details": {
            "ncct_probability": ncct_probability,
            "ncct_points": ncct_points,
            "age": age,
            "age_points": age_points,
            "sex": gender,
            "sex_points": sex_points,
            "has_hypertension": htn_status['has_hypertension'],
            "impaired_coagulation": coag_status['impaired'],
            "coagulation_details": coag_status.get('reasons', []),
            "absence_points": absence_points
        },
        "recommendation": (
            "Consider CTA to evaluate for underlying vascular etiology. "
            "If sICH Score >= 3 and CTA negative, catheter angiogram may be considered."
        )
    }


async def main_async(patient_id: str):
    """Main async entry point."""
    print("=" * 60)
    print("Secondary Intracerebral Hemorrhage (sICH) Score Calculator")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Fetch patient data
    patient_data = await fetch_patient_data(patient_id)

    # Calculate sICH Score
    result = calculate_sich_score(patient_data)

    # Display results
    if not result['applicable']:
        print("RESULT: sICH Score NOT APPLICABLE")
        print(f"Reason: {result['reason']}")
        print(f"Recommendation: {result['recommendation']}")
    else:
        print(f"RESULT: sICH Score = {result['sich_score']}")
        print(f"Probability of Vascular Cause: {result['probability_of_vascular_cause']}")
        print()
        print("Score Components:")
        for comp in result['components']:
            print(f"  - {comp}")
        print()
        print(f"Recommendation: {result['recommendation']}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Secondary Intracerebral Hemorrhage (sICH) Score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
