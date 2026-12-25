#!/usr/bin/env python3
"""
PSI/PORT Score: Pneumonia Severity Index for CAP

Calculates the Pneumonia Severity Index (PSI/PORT Score) to assess severity
and mortality risk in community-acquired pneumonia (CAP).
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            if isinstance(parsed, dict):
                return parsed.get("result", [])
            return parsed
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(result, list):
        return result
    if isinstance(result, dict):
        return result.get("result", [])
    return []


def parse_numeric(value) -> float:
    """Extract numeric value from a string like '34 /min' or '84 mmHg'."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r'([\d.]+)', str(value))
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def is_negated(text: str, term: str) -> bool:
    """Check if a term is negated in the given text.
    
    Handles cases like 'No history of chronic liver disease, heart failure, ...'
    where the negation applies to a list of conditions.
    """
    # Split text into sentences
    sentences = re.split(r'[.!?]', text)
    for sentence in sentences:
        if term not in sentence:
            continue
        # Check if the sentence contains a negation pattern before the term
        # Pattern: negation word followed by any characters, then the term
        negation_prefixes = [
            r'no\s+history\s+of\s',
            r'no\s+evidence\s+of\s',
            r'no\s+',
            r'not\s+',
            r'without\s+',
            r'denies\s+',
        ]
        for prefix in negation_prefixes:
            # Match: negation_prefix + (anything) + term
            pattern = prefix + r'.*?' + re.escape(term)
            if re.search(pattern, sentence, re.IGNORECASE | re.DOTALL):
                return True
    return False


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve all required patient data from the EHR."""
    data = {}

    # 1. Demographics - get gender from patient_information, age from visit_inpatient
    demo_query = f"""
    SELECT pi.gender, vi.patient_age
    FROM patient_information pi
    JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
    WHERE pi.patient_id = '{patient_id}'
    LIMIT 1;
    """
    demo_result = await execute_sql(manager, demo_query)
    if demo_result and len(demo_result) > 0:
        data['gender'] = demo_result[0].get('gender', '') or ''
        data['age'] = demo_result[0].get('patient_age')
        if data['age'] is not None:
            data['age'] = int(data['age'])
    else:
        data['gender'] = ''
        data['age'] = None

    # 2. Vital signs (most recent non-null values across multiple rows)
    vs_query = f"""
    SELECT breathe, pulse, heart_rate, temperature, systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 20;
    """
    vs_result = await execute_sql(manager, vs_query)
    data['respiratory_rate'] = None
    data['heart_rate'] = None
    data['temperature'] = None
    data['systolic_bp'] = None
    if vs_result:
        for vs in vs_result:
            if data['respiratory_rate'] is None and vs.get('breathe'):
                data['respiratory_rate'] = parse_numeric(vs.get('breathe'))
            if data['heart_rate'] is None and (vs.get('heart_rate') or vs.get('pulse')):
                data['heart_rate'] = parse_numeric(vs.get('heart_rate') or vs.get('pulse'))
            if data['temperature'] is None and vs.get('temperature'):
                data['temperature'] = parse_numeric(vs.get('temperature'))
            if data['systolic_bp'] is None and vs.get('systolic_pressure'):
                data['systolic_bp'] = parse_numeric(vs.get('systolic_pressure'))

    # 3. Laboratory results (earliest per test for initial presentation severity scoring)
    lab_query = f"""
    SELECT test_item_name, test_result
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time ASC;
    """
    lab_result = await execute_sql(manager, lab_query)
    lab_values = {}
    if lab_result:
        for row in lab_result:
            item_name = row.get('test_item_name', '').strip().lower()
            test_val = row.get('test_result')
            if item_name not in lab_values:
                lab_values[item_name] = parse_numeric(test_val)

    def find_lab(lab_dict, *keys):
        """Find a lab value by trying multiple key patterns."""
        for key in keys:
            if key in lab_dict:
                return lab_dict[key]
        # Fallback: substring match
        for k, v in lab_dict.items():
            for key in keys:
                if key in k:
                    return v
        return None

    data['ph'] = find_lab(lab_values, 'ph (arterial)', 'ph')
    data['pao2'] = find_lab(lab_values, 'pao2 (arterial)', 'pao2', 'po2, arterial', 'po2', 'partial pressure of oxygen (pao2)')
    data['spo2'] = find_lab(lab_values, 'spo2', 'oxygen saturation')
    data['glucose'] = find_lab(lab_values, 'glucose')
    data['sodium'] = find_lab(lab_values, 'sodium')
    data['bun'] = find_lab(lab_values, 'bun', 'blood urea nitrogen')
    data['hematocrit'] = find_lab(lab_values, 'hematocrit')

    # 4. Admission record - past medical history & present illness
    admit_query = f"""
    SELECT past_medical_history, present_illness
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC
    LIMIT 1;
    """
    admit_result = await execute_sql(manager, admit_query)
    if admit_result and len(admit_result) > 0:
        data['past_medical_history'] = admit_result[0].get('past_medical_history', '') or ''
        data['present_illness'] = admit_result[0].get('present_illness', '') or ''
    else:
        data['past_medical_history'] = ''
        data['present_illness'] = ''

    # 5. Diagnostic records
    diag_query = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}';
    """
    diag_result = await execute_sql(manager, diag_query)
    data['diagnoses'] = [row.get('diagnosis_name', '') for row in (diag_result or [])]

    # 6. Examination reports - check for pleural effusion
    exam_query = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC;
    """
    exam_result = await execute_sql(manager, exam_query)
    if exam_result and len(exam_result) > 0:
        data['exam_findings'] = ' '.join(
            (r.get('exam_findings', '') or '') for r in exam_result
        ).lower()
        data['exam_conclusion'] = ' '.join(
            (r.get('exam_conclusion', '') or '') for r in exam_result
        ).lower()
    else:
        data['exam_findings'] = ''
        data['exam_conclusion'] = ''

    return data


def detect_comorbidities(data: dict) -> dict:
    """Detect comorbidities from medical history and diagnoses, respecting negation."""
    pmh = data.get('past_medical_history', '').lower()
    present_illness = data.get('present_illness', '').lower()
    diagnoses = ' '.join(data.get('diagnoses', [])).lower()

    # For PMH text, check with negation handling
    # For diagnoses, check directly (acute conditions should be excluded from chronic)

    comorbidity_config = {
        'neoplastic_disease': {
            'terms': ['neoplastic disease', 'cancer', 'tumor', 'malignancy', 'carcinoma', 'lymphoma', 'leukemia', 'metastas'],
            'check_diag': True,
            'diag_terms': ['cancer', 'neoplasm', 'malignancy', 'lymphoma', 'leukemia'],
        },
        'liver_disease': {
            'terms': ['liver disease', 'cirrhosis', 'chronic liver disease', 'chronic hepatitis'],
            'check_diag': True,
            'diag_terms': ['liver disease', 'cirrhosis'],
        },
        'congestive_heart_failure': {
            'terms': ['heart failure', 'congestive heart', 'chf', 'cardiac failure'],
            'check_diag': True,
            'diag_terms': ['heart failure', 'congestive heart failure'],
        },
        'cerebrovascular_disease': {
            'terms': ['cerebrovascular disease', 'stroke', 'cerebrovascular', 'cva'],
            'check_diag': True,
            'diag_terms': ['cerebrovascular', 'stroke', 'cva'],
        },
        'renal_disease': {
            'terms': ['chronic kidney disease', 'ckd', 'renal disease', 'esrd', 'dialysis', 'chronic renal'],
            'check_diag': True,
            'diag_terms': ['chronic kidney disease', 'ckd', 'esrd'],  # NOT acute kidney injury
        },
        'immunocompromised': {
            'terms': ['immunocompromised', 'immunosuppressed', 'hiv', 'aids', 'immunosuppressive'],
            'check_diag': True,
            'diag_terms': ['immunocompromised', 'hiv', 'aids'],
        },
    }

    comorbidities = {}
    for condition, config in comorbidity_config.items():
        detected = False

        # Check PMH with negation handling
        for term in config['terms']:
            if term in pmh:
                if is_negated(pmh, term):
                    continue
                detected = True
                break

        # If not found in PMH, check present illness
        if not detected:
            for term in config['terms']:
                if term in present_illness:
                    if is_negated(present_illness, term):
                        continue
                    detected = True
                    break

        # If not found in notes, check diagnoses
        if not detected and config['check_diag']:
            for term in config['diag_terms']:
                if term in diagnoses:
                    detected = True
                    break

        comorbidities[condition] = detected

    return comorbidities


def detect_altered_mental_status(data: dict) -> bool:
    """Detect altered mental status from clinical notes."""
    pmh = data.get('past_medical_history', '').lower()
    present_illness = data.get('present_illness', '').lower()
    diagnoses = ' '.join(data.get('diagnoses', [])).lower()
    combined = pmh + ' ' + present_illness + ' ' + diagnoses

    ams_keywords = [
        'confusion', 'confused', 'altered mental', 'encephalopathy', 'delirium',
        'obtunded', 'lethargic', 'somnolent', 'unresponsive', 'disoriented',
        'decreased consciousness', 'new confusion'
    ]
    return any(term in combined for term in ams_keywords)


def detect_pleural_effusion(data: dict) -> bool:
    """Detect pleural effusion from imaging reports."""
    findings = data.get('exam_findings', '').lower()
    conclusion = data.get('exam_conclusion', '').lower()
    combined = findings + ' ' + conclusion

    effusion_terms = ['pleural effusion', 'effusion', 'pleural fluid']
    negation_phrases = [
        'no pleural effusion', 'no effusion', 'without effusion',
        'no large effusion', 'no large pleural effusions',
        'no evidence of effusion', 'absent effusion'
    ]

    # Check for negation first
    for neg in negation_phrases:
        if neg in combined:
            return False

    # Then check for presence
    for term in effusion_terms:
        if term in combined:
            return True

    return False


def classify_by_score(score: int) -> str:
    """Classify risk based on total score."""
    if score <= 70:
        return "II"
    elif score <= 90:
        return "III"
    elif score <= 130:
        return "IV"
    else:
        return "V"


def get_mortality_rate(risk_class: str) -> str:
    """Get 30-day mortality rate for risk class."""
    mortality = {
        "I": "0.1%",
        "II": "0.6%",
        "III": "2.8%",
        "IV": "8.2%",
        "V": "29.2%",
    }
    return mortality.get(risk_class, "Unknown")


def calculate_psi_score(data: dict) -> dict:
    """Calculate the PSI/PORT score."""
    score_breakdown = []
    total_score = 0

    # === STEP 1: DEMOGRAPHICS ===
    age = data.get('age')
    gender = data.get('gender', '').lower()

    if age is not None:
        if gender == 'male':
            age_points = age
            score_breakdown.append(f"Age ({age}, male): +{age_points}")
        else:
            age_points = max(0, age - 10)
            score_breakdown.append(f"Age ({age}, female): +{age_points}")
        total_score += age_points
    else:
        score_breakdown.append("Age: unknown (0)")

    # Nursing home resident
    pmh = data.get('past_medical_history', '').lower()
    pi = data.get('present_illness', '').lower()
    if 'nursing home' in pmh + ' ' + pi or 'long-term care' in pmh + ' ' + pi or 'skilled nursing' in pmh + ' ' + pi:
        total_score += 10
        score_breakdown.append("Nursing home resident: +10")
    else:
        score_breakdown.append("Nursing home resident: No (0)")

    # === STEP 2: COMORBIDITIES ===
    comorbidities = detect_comorbidities(data)

    comorbidity_scores = {
        'neoplastic_disease': 30,
        'liver_disease': 20,
        'congestive_heart_failure': 10,
        'cerebrovascular_disease': 10,
        'renal_disease': 10,
        'immunocompromised': 10,
    }

    for condition, points in comorbidity_scores.items():
        if comorbidities.get(condition, False):
            total_score += points
            score_breakdown.append(f"{condition.replace('_', ' ').title()}: +{points}")
        else:
            score_breakdown.append(f"{condition.replace('_', ' ').title()}: No (0)")

    # === STEP 3: PHYSICAL EXAMINATION ===
    altered_ms = detect_altered_mental_status(data)
    if altered_ms:
        total_score += 20
        score_breakdown.append("Altered mental status: +20")
    else:
        score_breakdown.append("Altered mental status: No (0)")

    rr = data.get('respiratory_rate')
    if rr is not None and rr >= 30:
        total_score += 20
        score_breakdown.append(f"Respiratory rate ({rr:.0f}, >=30): +20")
    else:
        score_breakdown.append(f"Respiratory rate ({rr}): No (0)")

    sbp = data.get('systolic_bp')
    if sbp is not None and sbp < 90:
        total_score += 20
        score_breakdown.append(f"Systolic BP ({sbp:.0f}, <90): +20")
    else:
        score_breakdown.append(f"Systolic BP ({sbp}): No (0)")

    temp = data.get('temperature')
    if temp is not None and (temp < 35 or temp >= 40):
        total_score += 15
        score_breakdown.append(f"Temperature ({temp}, <35 or >=40): +15")
    else:
        score_breakdown.append(f"Temperature ({temp}): No (0)")

    hr = data.get('heart_rate')
    if hr is not None and hr >= 125:
        total_score += 10
        score_breakdown.append(f"Heart rate ({hr:.0f}, >=125): +10")
    else:
        score_breakdown.append(f"Heart rate ({hr}): No (0)")

    # === STEP 4: LABORATORY AND RADIOGRAPHIC FINDINGS ===
    ph = data.get('ph')
    if ph is not None and ph < 7.35:
        total_score += 30
        score_breakdown.append(f"Arterial pH ({ph}, <7.35): +30")
    else:
        score_breakdown.append(f"Arterial pH ({ph}): No (0)")

    bun = data.get('bun')
    if bun is not None and bun >= 30:
        total_score += 20
        score_breakdown.append(f"BUN ({bun:.0f}, >=30): +20")
    else:
        score_breakdown.append(f"BUN ({bun}): No (0)")

    sodium = data.get('sodium')
    if sodium is not None and sodium < 130:
        total_score += 20
        score_breakdown.append(f"Sodium ({sodium:.0f}, <130): +20")
    else:
        score_breakdown.append(f"Sodium ({sodium}): No (0)")

    glucose = data.get('glucose')
    if glucose is not None and glucose >= 250:
        total_score += 10
        score_breakdown.append(f"Glucose ({glucose:.0f}, >=250): +10")
    else:
        score_breakdown.append(f"Glucose ({glucose}): No (0)")

    hematocrit = data.get('hematocrit')
    if hematocrit is not None and hematocrit < 30:
        total_score += 10
        score_breakdown.append(f"Hematocrit ({hematocrit}%, <30%): +10")
    else:
        score_breakdown.append(f"Hematocrit ({hematocrit}): No (0)")

    pao2 = data.get('pao2')
    spo2 = data.get('spo2')
    pao2_low = pao2 is not None and pao2 < 60
    spo2_low = spo2 is not None and spo2 < 90
    if pao2_low:
        total_score += 10
        score_breakdown.append(f"PaO2 ({pao2}, <60): +10")
    elif spo2_low:
        total_score += 10
        score_breakdown.append(f"SpO2 ({spo2}%, <90%): +10")
    else:
        spo2_str = f'{spo2}%' if spo2 is not None else None
        score_breakdown.append(f"PaO2 ({pao2}) / SpO2 ({spo2_str}): No (0)")

    pleural_effusion = detect_pleural_effusion(data)
    if pleural_effusion:
        total_score += 10
        score_breakdown.append("Pleural effusion: +10")
    else:
        score_breakdown.append("Pleural effusion: No (0)")

    # === STEP 5: RISK CLASSIFICATION ===
    age_val = data.get('age')
    has_comorbidities = any(comorbidities.values())

    if age_val is not None and age_val < 50 and not has_comorbidities and not altered_ms:
        # Additional checks for Class I: normal vitals and labs
        normal_vitals = True
        if rr is not None and rr >= 30: normal_vitals = False
        if sbp is not None and sbp < 90: normal_vitals = False
        if temp is not None and (temp < 35 or temp >= 40): normal_vitals = False
        if hr is not None and hr >= 125: normal_vitals = False
        normal_labs = True
        if ph is not None and ph < 7.35: normal_labs = False
        if bun is not None and bun >= 30: normal_labs = False
        if sodium is not None and sodium < 130: normal_labs = False
        if glucose is not None and glucose >= 250: normal_labs = False
        if hematocrit is not None and hematocrit < 30: normal_labs = False
        if pao2 is not None and pao2 < 60: normal_labs = False
        if spo2 is not None and spo2 < 90: normal_labs = False

        if normal_vitals and normal_labs:
            risk_class = "I"
        else:
            risk_class = classify_by_score(total_score)
    else:
        risk_class = classify_by_score(total_score)

    mortality_rate = get_mortality_rate(risk_class)

    return {
        "total_score": total_score,
        "risk_class": risk_class,
        "mortality_rate": mortality_rate,
        "score_breakdown": score_breakdown,
        "comorbidities": comorbidities,
        "altered_mental_status": altered_ms,
        "pleural_effusion": pleural_effusion,
    }


async def main():
    parser = argparse.ArgumentParser(description="PSI/PORT Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(manager, patient_id)
        result = calculate_psi_score(data)

        print("=" * 60)
        print("PSI/PORT Score: Pneumonia Severity Index for CAP")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Age: {data.get('age')}, Gender: {data.get('gender')}")
        print()
        print("--- Score Breakdown ---")
        for item in result["score_breakdown"]:
            print(f"  {item}")
        print()
        print(f"Total PSI Score: {result['total_score']}")
        print(f"Risk Class: {result['risk_class']}")
        print(f"Estimated 30-Day Mortality: {result['mortality_rate']}")
        print()
        print("--- Interpretation ---")
        rc = result['risk_class']
        if rc in ("I", "II"):
            print("Low risk - consider outpatient management")
        elif rc == "III":
            print("Moderate risk - brief inpatient observation or outpatient with close follow-up")
        elif rc == "IV":
            print("High risk - requires inpatient hospitalization")
        elif rc == "V":
            print("Very high risk - consider ICU-level care; high mortality risk")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
