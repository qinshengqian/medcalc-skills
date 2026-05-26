#!/usr/bin/env python3
"""
Revised Opioid Risk Tool (ORT-OUD) Calculator

Measures risk of developing opioid use disorder in patients with chronic pain.
9 binary items, each +1 if present; total 0-9.
Score >= 3 = High risk; Score 0-2 = Low/Moderate risk.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


def parse_mcp_rows(result) -> list:
    """Parse MCP SQL query result into a list of row dicts.
    Handles format: [{"sql_id": 0, "result": [...rows...]}]
    or [{...row...}, ...]
    """
    try:
        if isinstance(result, str):
            data = json.loads(result)
        elif hasattr(result, 'content'):
            text = result.content[0].text if result.content else ""
            data = json.loads(text)
        elif isinstance(result, dict):
            data = result
        else:
            data = json.loads(str(result))
    except Exception:
        return []

    # Handle nested MCP format
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            inner = first['result']
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except Exception:
                    return []
            elif isinstance(inner, list):
                return inner
            else:
                return []
        return data
    return []


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all EHR data relevant to ORT-OUD scoring."""
    data = {
        'age': None,
        'diagnosis_names': [],
        'diagnosis_codes': [],
        'medical_history_texts': [],
        'personal_history': '',
        'family_history': '',
        'past_medical_history': '',
        'present_illness': '',
    }

    # Query 1: Patient age from visit_inpatient
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT patient_age, patient_age_unit
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}'
                ORDER BY admission_time DESC LIMIT 1;"""}
        )
        rows = parse_mcp_rows(result)
        if rows and isinstance(rows[0], dict):
            age = rows[0].get('patient_age')
            age_unit = (rows[0].get('patient_age_unit') or '').lower()
            if age and 'year' in age_unit:
                data['age'] = int(age)
    except Exception as e:
        print(f"Warning: Could not fetch age: {e}", file=sys.stderr)

    # Query 2: Diagnoses from diagnostic_record
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT diagnosis_name, diagnosis_code
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}';"""}
        )
        rows = parse_mcp_rows(result)
        for row in rows:
            if isinstance(row, dict):
                dn = (row.get('diagnosis_name') or '').strip()
                dc = (row.get('diagnosis_code') or '').strip()
                if dn:
                    data['diagnosis_names'].append(dn)
                if dc:
                    data['diagnosis_codes'].append(dc)
    except Exception as e:
        print(f"Warning: Could not fetch diagnoses: {e}", file=sys.stderr)

    # Query 3: Medical history from examination_report
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT medical_history, clinic_diag_name
                FROM examination_report
                WHERE patient_id = '{patient_id}';"""}
        )
        rows = parse_mcp_rows(result)
        for row in rows:
            if isinstance(row, dict):
                mh = (row.get('medical_history') or '').strip()
                cd = (row.get('clinic_diag_name') or '').strip()
                if mh:
                    data['medical_history_texts'].append(mh)
                if cd:
                    data['medical_history_texts'].append(cd)
    except Exception as e:
        print(f"Warning: Could not fetch exam reports: {e}", file=sys.stderr)

    # Query 4: Admission record (personal, family, past medical history)
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT personal_history, family_history, past_medical_history, present_illness
                FROM admission_record
                WHERE patient_id = '{patient_id}';"""}
        )
        rows = parse_mcp_rows(result)
        if rows and isinstance(rows[0], dict):
            data['personal_history'] = (rows[0].get('personal_history') or '').strip()
            data['family_history'] = (rows[0].get('family_history') or '').strip()
            data['past_medical_history'] = (rows[0].get('past_medical_history') or '').strip()
            data['present_illness'] = (rows[0].get('present_illness') or '').strip()
    except Exception as e:
        print(f"Warning: Could not fetch admission record: {e}", file=sys.stderr)

    return data


def is_negated(text: str, keyword: str, context_window: int = 50) -> bool:
    """Check if a keyword is negated in the surrounding text context."""
    negation_words = ['denies', 'denied', 'no ', 'not ', 'negative for', 'without',
                      'never', 'none', 'no history of', 'absence of']
    if keyword.lower() not in text.lower():
        return False
    idx = text.lower().index(keyword.lower())
    context_start = max(0, idx - context_window)
    context = text.lower()[context_start:idx]
    return any(neg in context for neg in negation_words)


def calculate_ort_oud(patient_data: dict) -> dict:
    """
    Calculate the Revised ORT-OUD score.

    Risk factors (each +1 if present, no sex-based weighting):
    1. Age 16-45
    2. History of depression
    3. History of ADD, OCD, bipolar disorder, or schizophrenia
    4. Personal history of alcohol abuse
    5. Personal history of illegal drug abuse
    6. Personal history of prescription drug abuse
    7. Family history of alcohol abuse
    8. Family history of illegal drug abuse
    9. Family history of prescription drug abuse

    Score interpretation:
    - 0-2: Low/Moderate risk
    - >=3: High risk
    """

    risk_factors = {
        'Age 16-45': False,
        'History of depression': False,
        'History of ADD, OCD, bipolar disorder, or schizophrenia': False,
        'Personal history of alcohol abuse': False,
        'Personal history of illegal drug abuse': False,
        'Personal history of prescription drug abuse': False,
        'Family history of alcohol abuse': False,
        'Family history of illegal drug abuse': False,
        'Family history of prescription drug abuse': False,
    }

    # Combine all text sources for keyword matching
    all_text_parts = (
        patient_data.get('diagnosis_names', []) +
        patient_data.get('medical_history_texts', []) +
        [patient_data.get('personal_history', ''),
         patient_data.get('family_history', ''),
         patient_data.get('past_medical_history', ''),
         patient_data.get('present_illness', '')]
    )
    all_text = ' '.join(all_text_parts).lower()
    diag_codes = [c.upper() for c in patient_data.get('diagnosis_codes', [])]

    # 1. Age 16-45
    age = patient_data.get('age')
    if age is not None and 16 <= age <= 45:
        risk_factors['Age 16-45'] = True

    # 2. History of depression
    # Careful: 'respiratory depression' is NOT mood depression
    depression_keywords = ['depressive', 'mdd', 'major depressive disorder']
    has_depression = any(kw in all_text for kw in depression_keywords)

    # Check past_medical_history specifically for mood depression
    # (this field won't contain 'respiratory depression')
    pmh = patient_data.get('past_medical_history', '').lower()
    if 'depression' in pmh and not is_negated(pmh, 'depression'):
        has_depression = True

    # Check all_text for 'depression' excluding 'respiratory depression'
    if 'depression' in all_text and 'respiratory depression' not in all_text:
        has_depression = True

    depression_codes = ['F32', 'F33', 'F34']
    if has_depression or any(dc.startswith(tuple(depression_codes)) for dc in diag_codes):
        risk_factors['History of depression'] = True

    # 3. History of ADD, OCD, bipolar disorder, or schizophrenia
    psych_keywords = ['adhd', 'attention deficit', 'obsessive compulsive',
                      'bipolar', 'schizophreni']
    # Use word boundary for 'add' to avoid false matches
    psych_codes = ['F20', 'F25', 'F31', 'F42', 'F90']
    has_psych = any(kw in all_text for kw in psych_keywords)
    # Check for 'add' as a standalone word (attention deficit disorder)
    if ' add ' in f' {all_text} ' or all_text.startswith('add '):
        has_psych = True
    if has_psych or any(dc.startswith(tuple(psych_codes)) for dc in diag_codes):
        risk_factors['History of ADD, OCD, bipolar disorder, or schizophrenia'] = True

    # 4. Personal history of alcohol abuse
    alcohol_keywords = ['alcohol abuse', 'alcohol use disorder', 'alcohol dependence',
                        'alcohol misuse', 'alcoholism', 'aud']
    alcohol_codes = ['F10', 'E52', 'K70', 'T51']
    has_alcohol = False
    for kw in alcohol_keywords:
        if kw in all_text and not is_negated(all_text, kw):
            has_alcohol = True
            break
    if has_alcohol or any(dc.startswith(tuple(alcohol_codes)) for dc in diag_codes):
        risk_factors['Personal history of alcohol abuse'] = True

    # 5. Personal history of illegal drug abuse
    illegal_keywords = ['illegal drug', 'illicit drug', 'substance abuse',
                        'substance use disorder', 'drug abuse', 'heroin',
                        'cocaine', 'methamphetamine']
    illegal_codes = ['F12', 'F14', 'F15', 'F16', 'F18', 'F19']
    has_illegal = False
    for kw in illegal_keywords:
        if kw in all_text and not is_negated(all_text, kw):
            has_illegal = True
            break
    # F11 (opioid-related) also counts for illegal drug abuse when OUD is present
    if has_illegal or any(dc.startswith(tuple(illegal_codes)) for dc in diag_codes):
        risk_factors['Personal history of illegal drug abuse'] = True

    # 6. Personal history of prescription drug abuse
    rx_keywords = ['prescription drug abuse', 'prescription drug misuse',
                   'prescription opioid abuse', 'opioid misuse',
                   'opioid use disorder', 'opioid abuse',
                   'sedative abuse', 'benzodiazepine abuse']
    rx_codes = ['F11']  # Opioid use disorder codes
    has_rx = False
    for kw in rx_keywords:
        if kw in all_text and not is_negated(all_text, kw):
            has_rx = True
            break
    # Also check for longstanding prescription opioid exposure + OUD
    if 'prescription opioid' in all_text and 'opioid use disorder' in all_text:
        has_rx = True
    if 'long-term opioid' in all_text and 'opioid use disorder' in all_text:
        has_rx = True
    if has_rx or any(dc.startswith(tuple(rx_codes)) for dc in diag_codes):
        risk_factors['Personal history of prescription drug abuse'] = True

    # 7. Family history of alcohol abuse
    fh = patient_data.get('family_history', '').lower()
    family_alcohol_keywords = ['alcohol misuse', 'alcohol abuse', 'alcohol use disorder',
                               'alcohol dependence', 'alcoholism']
    if any(kw in fh for kw in family_alcohol_keywords):
        risk_factors['Family history of alcohol abuse'] = True

    # 8. Family history of illegal drug abuse
    family_illegal_keywords = ['illicit drug', 'illegal drug', 'drug abuse',
                               'substance abuse', 'substance use disorder']
    if any(kw in fh for kw in family_illegal_keywords):
        risk_factors['Family history of illegal drug abuse'] = True

    # 9. Family history of prescription drug abuse
    family_rx_keywords = ['prescription drug', 'prescription opioid', 'opioid abuse',
                          'opioid misuse', 'opioid use disorder']
    if any(kw in fh for kw in family_rx_keywords):
        risk_factors['Family history of prescription drug abuse'] = True

    # Calculate total score
    total_score = sum(1 for v in risk_factors.values() if v)

    # Determine risk category
    if total_score >= 3:
        risk_category = 'High'
    else:
        risk_category = 'Low/Moderate'

    return {
        'score': total_score,
        'risk_category': risk_category,
        'risk_factors': risk_factors,
        'positive_factors': [k for k, v in risk_factors.items() if v]
    }


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        patient_data = await fetch_patient_data(patient_id, manager)

        if not patient_data.get('age') and not patient_data.get('diagnosis_names'):
            print(f"No data found for patient_id: {patient_id}")
            return

        result = calculate_ort_oud(patient_data)

        print(f"\n{'='*60}")
        print(f"Revised Opioid Risk Tool (ORT-OUD)")
        print(f"Patient ID: {patient_id}")
        print(f"{'='*60}")
        print(f"\nRisk Factor Assessment:")
        for factor, present in result['risk_factors'].items():
            status = "YES (+1)" if present else "No (0)"
            print(f"  - {factor}: {status}")
        print(f"\n{'='*60}")
        print(f"Total ORT-OUD Score: {result['score']} / 9")
        print(f"Risk Category: {result['risk_category']} risk")
        print(f"\nPositive Risk Factors: {', '.join(result['positive_factors']) if result['positive_factors'] else 'None'}")
        if result['risk_category'] == 'High':
            print(f"\nRecommendations for High-Risk Patients (score >= 3):")
            print(f"  - Consider non-opioid or multimodal analgesia when feasible")
            print(f"  - If opioids unavoidable, use lowest effective dose, shortest course")
            print(f"  - Naloxone co-prescription")
            print(f"  - Mandatory in-person refills and pill counts")
            print(f"  - More frequent follow-up")
            print(f"  - Consider referral to pain management / addiction medicine")
        else:
            print(f"\nStandard Precautions (Low/Moderate Risk):")
            print(f"  - Educate on safe use, storage, disposal, and therapy risks")
            print(f"  - Check PDMP")
            print(f"  - Obtain informed consent and written opioid treatment agreement")
            print(f"  - Schedule routine follow-up and periodic drug screens")
        print(f"{'='*60}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Revised Opioid Risk Tool (ORT-OUD) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))