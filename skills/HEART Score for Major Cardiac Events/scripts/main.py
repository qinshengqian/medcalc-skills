#!/usr/bin/env python3
"""
HEART Score for Major Cardiac Events Calculator

Calculates the HEART Score to assess short-term risk of MACE
in patients presenting with chest pain.

Components:
  H - History (0-2)
  E - ECG (0-2)
  A - Age (0-2)
  R - Risk Factors (0-2)
  T - Troponin (0-2)
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Extract rows from the nested result structure
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            result_val = inner["result"]
            if isinstance(result_val, str):
                return []
            if isinstance(result_val, list):
                return result_val
            return []
    if isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"]
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if "sql_id" not in parsed[0]:
            return parsed
    return []


def score_history(chief_complaints: str, present_illness: str) -> int:
    """
    Score the History component (H) of the HEART Score.

    0 = Slightly suspicious (atypical, non-specific)
    1 = Moderately suspicious (mixed features)
    2 = Highly suspicious (classic angina: pressure/tightness, radiation, diaphoresis)
    """
    text = f"{chief_complaints or ''} {present_illness or ''}".lower()

    # Classic anginal features - each feature counts toward highly suspicious history
    classic_features = 0
    # Feature 1: Classic pain quality or location
    if any(kw in text for kw in ['pressure', 'tightness', 'crushing', 'squeezing', 'heaviness', 'substernal', 'retrosternal']):
        classic_features += 1
    # Feature 2: Radiation pattern
    if any(kw in text for kw in ['radiat', 'left arm', 'right arm', 'jaw', 'neck', 'shoulder']):
        classic_features += 1
    # Feature 3: Associated autonomic/respiratory symptoms (strong ACS indicator with chest pain)
    if any(kw in text for kw in ['diaphoresis', 'sweat', 'cold sweat', 'nausea', 'vomit', 'dyspnea', 'shortness of breath']):
        classic_features += 1
    # Feature 4: Pain at rest or persistent/ongoing pain (highly concerning for ACS)
    if any(kw in text for kw in ['onset at rest', 'pain at rest', 'at rest', 'persistent', 'ongoing', 'persistent at arrival']):
        classic_features += 1

    # Check for chest pain mention
    has_chest_pain = any(kw in text for kw in ['chest pain', 'chest discomfort', 'chest pressure', 'chest tightness'])

    # Also check for explicit statements
    if 'classic' in text and 'angina' in text:
        return 2

    # Highly suspicious: >=2 classic features (e.g., chest pain + diaphoresis, or diaphoresis + rest pain)
    if classic_features >= 2:
        return 2
    # Chest pain with a strong autonomic symptom alone (diaphoresis) is highly suspicious
    elif classic_features == 1 and has_chest_pain:
        strong_autonomic = any(kw in text for kw in ['diaphoresis', 'sweat', 'cold sweat'])
        if strong_autonomic:
            return 2
        return 1
    elif classic_features == 1:
        return 1
    else:
        # Check for any chest pain mention without other features
        if has_chest_pain:
            return 1
        return 0


def score_ecg(exam_findings: str, exam_conclusion: str) -> int:
    """
    Score the ECG component (E) of the HEART Score.

    0 = Normal ECG
    1 = Non-specific ST changes, T-wave inversion, BBB, LVH
    2 = Significant ST deviation >= 1mm (ST elevation or depression)
    """
    text = f"{exam_findings or ''} {exam_conclusion or ''}".lower()

    # Check for BBB first - ST changes in the setting of BBB are typically
    # non-specific repolarization abnormalities, NOT true ischemic ST deviation.
    # Only score 2 if there are concordant ST changes (Sgarbossa criteria) or
    # the report explicitly identifies ischemic/new ST deviation.
    # Use is_affirmed to avoid matching negated mentions (e.g., 'not attributable to BBB')
    has_bbb = any(is_affirmed(kw, text) for kw in ['bbb', 'bundle branch block', 'left bundle branch', 'right bundle branch', 'lbbb', 'rbbb'])

    # Check for concordant or explicitly ischemic ST changes in BBB context
    # Must check for negation - 'no concordant ST' should NOT count as concordant
    has_concordant_st = False
    for kw in ['concordant st', 'sgarbossa']:
        if is_affirmed(kw, text):
            has_concordant_st = True
            break
    has_ischemic_st = False
    for kw in ['ischemic st', 'new st elevation', 'new st depression', 'acute st', 'definitive st deviation', 'definite ischemic']:
        if is_affirmed(kw, text):
            has_ischemic_st = True
            break

    # Check if the report explicitly says no definitive/new ischemic changes
    no_ischemic_st = any(kw in text for kw in ['no definitive', 'no definitive new ischemic', 'non-diagnostic for acute', 'no acute ischemic', 'no significant st', 'no new ischemic'])

    # Also check for explicit mention of ST elevation/depression
    # Common EHR formats: 'st elevation', 'st-elevation', 'st-segment elevation', 'st segment elevation'
    has_st_elevation = ('st elevation' in text or 'st-elevation' in text or 'st-segment elevation' in text
                        or 'st segment elevation' in text or 'ste' in text.split())
    has_st_depression = ('st depression' in text or 'st-depression' in text or 'st-segment depression' in text
                         or 'st segment depression' in text or 'std' in text.split())

    if has_bbb:
        # In BBB context, ST changes are repolarization abnormalities unless
        # concordant or explicitly ischemic
        if (has_st_elevation or has_st_depression):
            if has_concordant_st or (has_ischemic_st and not no_ischemic_st):
                return 2  # Concordant or ischemic ST changes in BBB -> significant
            else:
                return 1  # Discordant/non-specific ST changes in BBB -> non-specific
        # BBB without ST changes mentioned -> still non-specific (1 point)
        return 1

    # For non-BBB cases, check for significant ST deviation
    # Check for mm values in ST description
    mm_values = re.findall(r'(\d+\.?\d*)\s*mm', text)

    if has_st_elevation or has_st_depression:
        # Check if the magnitude is >= 1mm
        if mm_values:
            for val_str in mm_values:
                try:
                    val = float(val_str)
                    if val >= 1.0:
                        return 2
                except ValueError:
                    continue
        # If ST deviation mentioned but no specific mm, check for context clues
        if 'significant' in text or 'acute' in text:
            return 2
        # Default: if ST deviation is mentioned, likely significant
        return 2

    # Check for non-specific changes
    nonspecific = ['t-wave', 'twave', 't wave', 'inversion', 'flat t', 'bbb', 'bundle branch', 'lvh', 'left ventricular hypertrophy', 'non-specific', 'nonspecific', 'pacemaker']
    if any(kw in text for kw in nonspecific):
        return 1

    # Check for normal ECG
    if 'normal' in text and ('ecg' in text or 'ekg' in text or 'sinus' in text):
        if not has_st_elevation and not has_st_depression:
            return 0

    return 0


def score_age(age: int) -> int:
    """
    Score the Age component (A) of the HEART Score.

    0 = < 45 years
    1 = 45-64 years
    2 = >= 65 years
    """
    if age < 45:
        return 0
    elif age < 65:
        return 1
    else:
        return 2


def is_affirmed(keyword, search_text):
    """Check if keyword appears in text without negation."""
    for match in re.finditer(re.escape(keyword), search_text):
        start = match.start()
        prefix = search_text[max(0, start - 25):start]
        negation_patterns = [
            r'\bno\b', r'\bnot\b', r'\bdenies\b', r'\bdenied\b', r'\bdeny\b',
            r'\bnegative\b', r'\bwithout\b', r'\babsence\b', r'\babsent\b',
            r'\brule.?out\b', r'\bruled.?out\b', r'\bnever\b', r'\bnone\b'
        ]
        is_negated = any(re.search(pat, prefix) for pat in negation_patterns)
        if not is_negated:
            return True
    return False


def score_risk_factors(past_medical_history: str, personal_history: str, family_history: str, diagnostic_names: list, diagnostic_classes: list = None) -> int:
    """
    Score the Risk Factors component (R) of the HEART Score.

    Risk factors: hypertension, diabetes, hyperlipidemia, smoking, obesity,
                  family history of CAD, prior atherosclerotic disease

    0 = No risk factors
    1 = 1-2 risk factors
    2 = >= 3 risk factors OR history of atherosclerotic disease
    """
    # Build text from past medical history, personal history, family history
    # Only include diagnostic names that are NOT the current admission diagnosis
    comorbidity_names = []
    if diagnostic_names and diagnostic_classes:
        for name, cls in zip(diagnostic_names, diagnostic_classes):
            if cls and 'admission' in cls.lower():
                continue
            comorbidity_names.append(name)
    else:
        comorbidity_names = diagnostic_names or []

    text = f"{past_medical_history or ''} {personal_history or ''} {family_history or ''} {' '.join(comorbidity_names)}".lower()

    # Check for history of PRIOR atherosclerotic disease first (auto 2 points)
    pmh_text = f"{past_medical_history or ''}".lower()
    atherosclerotic_terms = ['prior mi', 'previous mi', 'myocardial infarction', 'pci', 'cabg',
                             'coronary artery bypass', 'stent', 'percutaneous coronary',
                             'cerebrovascular accident', 'cva', 'stroke', 'peripheral arterial disease',
                             'pad', 'atherosclerosis', 'coronary artery disease']
    for term in atherosclerotic_terms:
        if is_affirmed(term, pmh_text):
            return 2

    risk_factor_count = 0

    # Hypertension
    if any(is_affirmed(kw, text) for kw in ['hypertension', 'htn', 'high blood pressure']):
        risk_factor_count += 1

    # Diabetes
    if any(is_affirmed(kw, text) for kw in ['diabetes', 'diabetic', 'dm2', 'dm1', 'type 2 diabetes', 'type 1 diabetes', 'hba1c']):
        risk_factor_count += 1

    # Hyperlipidemia
    if any(is_affirmed(kw, text) for kw in ['hyperlipidemia', 'hypercholesterol', 'high cholesterol', 'dyslipidemia']):
        risk_factor_count += 1

    # Smoking (current or recent)
    if any(is_affirmed(kw, text) for kw in ['smok', 'tobacco', 'nicotine', 'cigarette', 'pack-year', 'pack year']):
        risk_factor_count += 1

    # Obesity
    if any(is_affirmed(kw, text) for kw in ['obes', 'bmi > 30', 'overweight', 'morbidly']):
        risk_factor_count += 1

    # Family history of CAD
    if any(is_affirmed(kw, text) for kw in ['family history', 'fh of', 'fh:', 'premature cad', 'family cad']):
        if any(kw in text for kw in ['heart', 'cad', 'coronary', 'mi ', 'cardiac']):
            risk_factor_count += 1

    if risk_factor_count >= 3:
        return 2
    elif risk_factor_count >= 1:
        return 1
    else:
        return 0


def score_troponin(test_result: str, normal_high: float) -> int:
    """
    Score the Troponin component (T) of the HEART Score.

    0 = Normal (<= ULN)
    1 = 1-3x ULN
    2 = > 3x ULN
    """
    try:
        result_val = float(test_result)
    except (ValueError, TypeError):
        return 0

    uln = normal_high if normal_high and normal_high > 0 else 14.0  # default ULN

    if result_val <= uln:
        return 0
    elif result_val <= 3 * uln:
        return 1
    else:
        return 2


def interpret_score(score: int) -> tuple:
    """
    Interpret the HEART Score.

    Returns (risk_category, mace_probability_description)
    """
    if score <= 3:
        return "Low", "~1.7% MACE risk within 6 weeks. Consider discharge with outpatient follow-up."
    elif score <= 6:
        return "Intermediate", "~12% MACE risk within 6 weeks. Admit for observation, serial troponins, and possible stress testing."
    else:
        return "High", "~65% MACE risk within 6 weeks. Urgent intervention and cardiology consultation recommended."


async def calculate_heart_score(patient_id: str):
    """Main function to calculate HEART Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ---- Step 1: Get patient demographics and age ----
        patient_rows = await execute_sql(manager, f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """)

        if not patient_rows:
            print(f"No patient found with ID: {patient_id}")
            return

        patient = patient_rows[0] if isinstance(patient_rows, list) and patient_rows else patient_rows
        if isinstance(patient, dict):
            gender = patient.get('gender', '')
            birth_date = patient.get('birth_date')
        else:
            print(f"Unexpected patient data format: {patient}")
            return

        # Calculate age
        age = None
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            age = (datetime.now().date() - birth_date).days // 365

        # ---- Step 2: Get admission record ----
        admission_rows = await execute_sql(manager, f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   personal_history, family_history
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC LIMIT 1
        """)

        admission = admission_rows[0] if admission_rows else {}
        if isinstance(admission, dict):
            chief_complaints = admission.get('chief_complaints', '')
            present_illness = admission.get('present_illness', '')
            past_medical_history = admission.get('past_medical_history', '')
            personal_history = admission.get('personal_history', '')
            family_history = admission.get('family_history', '')
        else:
            chief_complaints = present_illness = past_medical_history = personal_history = family_history = ''

        # ---- Step 3: Get ECG results ----
        ecg_rows = await execute_sql(manager, f"""
            SELECT exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (exam_item_name ILIKE '%ecg%' OR exam_item_name ILIKE '%electrocardiogram%'
                   OR exam_type ILIKE '%ecg%' OR exam_type ILIKE '%electrocardiogram%')
            ORDER BY report_time DESC LIMIT 1
        """)

        ecg = ecg_rows[0] if ecg_rows else {}
        if isinstance(ecg, dict):
            ecg_findings = ecg.get('exam_findings', '')
            ecg_conclusion = ecg.get('exam_conclusion', '')
        else:
            ecg_findings = ecg_conclusion = ''

        # ---- Step 4: Get initial troponin ----
        troponin_rows = await execute_sql(manager, f"""
            SELECT test_item_name, test_result, unit, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (test_item_name ILIKE '%troponin%' OR test_item_name ILIKE '%hstrop%'
                   OR test_item_name ILIKE '%high%sensitivity%trop%')
              AND (test_item_name ILIKE '%initial%' OR test_item_name ILIKE '%first%')
            ORDER BY report_time ASC LIMIT 1
        """)

        # If no initial-specific result, get the earliest troponin
        if not troponin_rows:
            troponin_rows = await execute_sql(manager, f"""
                SELECT test_item_name, test_result, unit, normal_high, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (test_item_name ILIKE '%troponin%' OR test_item_name ILIKE '%hstrop%'
                       OR test_item_name ILIKE '%high%sensitivity%trop%')
                ORDER BY report_time ASC LIMIT 1
            """)

        troponin = troponin_rows[0] if troponin_rows else {}
        if isinstance(troponin, dict):
            troponin_result = troponin.get('test_result', '')
            troponin_unit = troponin.get('unit', '')
            troponin_uln_raw = troponin.get('normal_high', None)
            try:
                troponin_uln = float(troponin_uln_raw) if troponin_uln_raw is not None else None
            except (ValueError, TypeError):
                troponin_uln = None
        else:
            troponin_result = ''
            troponin_unit = ''
            troponin_uln = None

        # ---- Step 5: Get diagnostic records for risk factor assessment ----
        diag_rows = await execute_sql(manager, f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """)
        diagnostic_names = [d.get('diagnosis_name', '') for d in diag_rows if isinstance(d, dict)]
        diagnostic_classes = [d.get('diagnosis_class_name', '') for d in diag_rows if isinstance(d, dict)]

        # ---- Step 6: Calculate HEART Score components ----

        # If age not available from birth_date, try to extract from admission data
        if age is None:
            age_rows = await execute_sql(manager, f"""
                SELECT patient_age, patient_age_unit
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND patient_age IS NOT NULL
                LIMIT 1
            """)
            if age_rows and isinstance(age_rows[0], dict):
                age_val = age_rows[0].get('patient_age')
                age_unit = age_rows[0].get('patient_age_unit', '')
                if age_val and ('year' in str(age_unit).lower() or age_unit == ''):
                    age = int(age_val)

        # H - History
        h_score = score_history(chief_complaints, present_illness)

        # E - ECG
        e_score = score_ecg(ecg_findings, ecg_conclusion)

        # A - Age
        if age is not None:
            a_score = score_age(age)
        else:
            a_score = 1  # Default to intermediate if unknown

        # R - Risk Factors
        r_score = score_risk_factors(past_medical_history, personal_history, family_history, diagnostic_names, diagnostic_classes)

        # T - Troponin
        if troponin_uln and troponin_uln > 0:
            t_score = score_troponin(troponin_result, troponin_uln)
        elif troponin_result:
            t_score = score_troponin(troponin_result, 14.0)  # default ULN for hs-troponin
        else:
            t_score = 0

        # Total
        total_score = h_score + e_score + a_score + r_score + t_score
        risk_category, mace_description = interpret_score(total_score)

        # ---- Step 7: Output results ----
        print("=" * 60)
        print("HEART Score for Major Cardiac Events")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        if age is not None:
            print(f"Age: {age} years")
        print(f"\nComponent Scores:")
        print(f"  H - History:      {h_score}/2  ({'Highly suspicious' if h_score == 2 else 'Moderately suspicious' if h_score == 1 else 'Slightly suspicious'})")
        print(f"  E - ECG:          {e_score}/2  ({'Significant ST deviation' if e_score == 2 else 'Non-specific changes (incl. BBB)' if e_score == 1 else 'Normal'})")
        print(f"  A - Age:          {a_score}/2  ({'>= 65' if a_score == 2 else '45-64' if a_score == 1 else '< 45'})")
        print(f"  R - Risk Factors: {r_score}/2  ({'>= 3 factors or prior ASCVD' if r_score == 2 else '1-2 factors' if r_score == 1 else 'No risk factors'})")
        print(f"  T - Troponin:     {t_score}/2  ({'> 3x ULN' if t_score == 2 else '1-3x ULN' if t_score == 1 else '<= ULN (Normal)'})")
        print(f"\n{'=' * 60}")
        print(f"TOTAL HEART SCORE: {total_score}/10")
        print(f"Risk Category:     {risk_category}")
        print(f"Clinical Implication: {mace_description}")
        print(f"{'=' * 60}")

        # Also output structured JSON
        result = {
            "patient_id": patient_id,
            "age": age,
            "components": {
                "H_history": h_score,
                "E_ecg": e_score,
                "A_age": a_score,
                "R_risk_factors": r_score,
                "T_troponin": t_score
            },
            "total_score": total_score,
            "risk_category": risk_category,
            "mace_description": mace_description
        }
        print(f"\nStructured Output:\n{json.dumps(result, indent=2)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HEART Score Calculator for Major Cardiac Events")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    asyncio.run(calculate_heart_score(args.patient_id))
