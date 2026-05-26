#!/usr/bin/env python3
"""
International Prognostic Index (IPI) and Revised IPI (R-IPI) Calculator
for Diffuse Large B-cell Lymphoma (DLBCL)

Calculates IPI and R-IPI scores based on:
1. Age (>60 years)
2. Serum LDH (elevated above ULN)
3. ECOG Performance Status (>=2)
4. Ann Arbor Stage (III or IV)
5. Extranodal involvement (>1 site)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse MCP SQL executor result and return list of row dicts."""
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    # MCP SQL executor returns: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and 'result' in first:
            result = first['result']
            if isinstance(result, list):
                return result
            return []
    # Fallback: if it's already a list of row dicts
    if isinstance(parsed, list):
        return parsed
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all necessary patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # 1. Get patient age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vi.patient_age, vi.patient_age_unit
            FROM visit_inpatient vi
            WHERE vi.patient_id = '{patient_id}'
            ORDER BY vi.admission_time DESC LIMIT 1;
            """
        }
    )
    age_rows = parse_sql_result(age_result)
    if age_rows and len(age_rows) > 0:
        row = age_rows[0]
        if isinstance(row, dict):
            data['age'] = row.get('patient_age')
            data['age_unit'] = row.get('patient_age_unit', 'years')
        else:
            data['age'] = None
            data['age_unit'] = None
    else:
        data['age'] = None
        data['age_unit'] = None

    # 2. Get LDH from laboratory_result
    ldh_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%LDH%' OR test_item_name ILIKE '%lactate dehydrogenase%')
            ORDER BY report_time DESC LIMIT 1;
            """
        }
    )
    ldh_rows = parse_sql_result(ldh_result)
    if ldh_rows and len(ldh_rows) > 0:
        row = ldh_rows[0]
        if isinstance(row, dict):
            try:
                data['ldh_value'] = float(row.get('test_result', 0))
            except (ValueError, TypeError):
                data['ldh_value'] = None
            data['ldh_uln'] = row.get('normal_high')
            data['ldh_abnormal_flag'] = row.get('abnormal_flag')
        else:
            data['ldh_value'] = None
            data['ldh_uln'] = None
    else:
        data['ldh_value'] = None
        data['ldh_uln'] = None

    # 3. Get diagnostic records for stage and diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND (diagnosis_name ILIKE '%lymphoma%' OR diagnosis_name ILIKE '%diffuse%')
            ORDER BY diagnosis_time DESC LIMIT 20;
            """
        }
    )
    diag_rows = parse_sql_result(diag_result)
    data['diagnoses'] = diag_rows if diag_rows else []

    # 4. Get admission record for ECOG and detailed clinical info
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, present_illness, special_examination, physical_examination, accessory_examination, admission_diagnosis, initial_diagnosis, supplementary_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC LIMIT 1;
            """
        }
    )
    admit_rows = parse_sql_result(admit_result)
    data['admission_record'] = admit_rows[0] if admit_rows and len(admit_rows) > 0 else {}

    # 5. Get examination reports for extranodal sites
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, exam_item_name
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 10;
            """
        }
    )
    exam_rows = parse_sql_result(exam_result)
    data['exam_reports'] = exam_rows if exam_rows else []

    await manager.cleanup()
    return data


def extract_stage(diagnoses: list, admission_record: dict) -> str:
    """Extract Ann Arbor stage from diagnoses and clinical notes."""
    # Check diagnostic records
    for diag in diagnoses:
        name = diag.get('diagnosis_name', '') if isinstance(diag, dict) else ''
        # Look for stage patterns
        match = re.search(r'stage\s*(IV|III|II|I)', name, re.IGNORECASE)
        if match:
            return match.group(1).upper()

    # Check admission record
    for field in ['document_content', 'present_illness', 'initial_diagnosis', 'supplementary_diagnosis', 'admission_diagnosis', 'accessory_examination']:
        text = admission_record.get(field, '') or ''
        match = re.search(r'stage\s*(IV|III|II|I)', text, re.IGNORECASE)
        if match:
            return match.group(1).upper()

    return None


def extract_ecog(admission_record: dict) -> int:
    """Extract ECOG performance status from clinical notes."""
    for field in ['initial_diagnosis', 'supplementary_diagnosis', 'document_content', 'present_illness', 'special_examination', 'admission_diagnosis', 'physical_examination', 'accessory_examination']:
        text = admission_record.get(field, '') or ''
        # Look for ECOG PS patterns
        match = re.search(r'(ECOG\s*)?(performance\s*status)\s*(\d)', text, re.IGNORECASE)
        if match:
            return int(match.group(3))
        # Also match standalone ECOG with number
        match = re.search(r'ECOG\s*(\d)', text, re.IGNORECASE)
        if match:
            return int(match.group(1))
        # Look for Karnofsky PS and convert to ECOG
        kps_match = re.search(r'Karnofsky\s*(performance\s*status)?\s*(\d{2,3})', text, re.IGNORECASE)
        if kps_match:
            kps = int(kps_match.group(2))
            if kps >= 100: return 0
            elif kps >= 80: return 1
            elif kps >= 60: return 2
            elif kps >= 40: return 3
            elif kps >= 20: return 4
            else: return 5
        # Look for descriptive ECOG indicators
        text_lower = text.lower()
        if 'bedbound' in text_lower or 'completely disabled' in text_lower:
            return 4
        if 'limited to walking about one block' in text_lower or 'limited to walking about a block' in text_lower:
            return 2
        if 'confined to bed' in text_lower or 'confined to chair' in text_lower:
            return 4
        if 'unable to carry on any self-care' in text_lower:
            return 4
        if 'capable of only limited self-care' in text_lower:
            return 3
        if 'unable to work' in text_lower and 'ambulatory' in text_lower:
            return 2
    return None


def count_extranodal_sites(diagnoses: list, admission_record: dict, exam_reports: list) -> int:
    """Count the number of distinct extranodal involvement sites."""
    # Group synonyms: each group maps to a canonical organ name
    extranodal_groups = [
        (['kidney', 'renal'], 'kidney'),
        (['gastric', 'stomach', 'antrum'], 'stomach'),
        (['liver', 'hepatic'], 'liver'),
        (['bone marrow', 'bone'], 'bone_marrow'),
        (['CNS', 'brain', 'meningeal', 'meninges'], 'CNS'),
        (['testicular', 'testis'], 'testis'),
        (['thyroid'], 'thyroid'),
        (['lung', 'pulmonary'], 'lung'),
        (['pleural', 'pleura'], 'pleura'),
        (['pericardial', 'pericardium'], 'pericardium'),
        (['skin', 'cutaneous'], 'skin'),
        (['breast'], 'breast'),
        (['pancreas', 'pancreatic'], 'pancreas'),
        (['adrenal', 'adrenal gland'], 'adrenal'),
        (['intestine', 'intestinal', 'bowel'], 'intestine'),
        (['colon', 'colorectal'], 'colon'),
        (['spleen', 'splenic'], 'spleen'),
        (['muscle', 'muscular'], 'muscle'),
    ]

    # Context keywords that indicate lymphoma involvement (not incidental organ mentions)
    involvement_context_words = [
        'involvement', 'infiltration', 'infiltrate', 'involving', 'affected',
        'lesion', 'mass', 'tumor', 'metastas', 'lymphoma', 'deposit',
        'infiltrated', 'engulfed', 'replaced', 'destroyed', 'lymphomatous',
    ]

    extranodal_sites = set()

    def is_negated(text: str, keyword: str) -> bool:
        """Check if a keyword appears in a negative context (checks both preceding and following text)."""
        text_lower = text.lower()
        kw_lower = keyword.lower()
        idx = text_lower.find(kw_lower)
        while idx != -1:
            preceding = text_lower[max(0, idx - 150):idx]
            following = text_lower[idx + len(kw_lower):min(len(text_lower), idx + len(kw_lower) + 40)]
            negation_words_preceding = ['no ', 'without', 'absent', 'negative for', 'no evidence', 'not ', 'unremarkable', 'no significant', 'no bulky', 'free of', 'clear of', 'denies', 'negative ', 'ruled out', 'excluded', 'denies']
            negation_words_following = ['uninvolved', 'negative', 'ruled out', 'excluded', 'not involved', 'free', 'clear', 'absent', 'no evidence', 'negative for', 'unremarkable']
            # Also check for list-style negation: scan backward for 'no ' before a comma-separated list
            # e.g. 'No CAD, CHF, MI, ... chronic liver disease'
            in_negated_list = False
            if not any(neg in preceding for neg in negation_words_preceding):
                # Check if we're inside a comma/semicolon-separated list that starts with a negation
                segment = text_lower[max(0, idx - 200):idx]
                # Find the last sentence boundary before the keyword
                sentence_starts = [m.start() for m in re.finditer(r'[.!?;]\s*', segment)]
                if sentence_starts:
                    last_sentence = segment[sentence_starts[-1]:]
                else:
                    last_sentence = segment
                if re.search(r'\bno\b', last_sentence) or re.search(r'\bwithout\b', last_sentence) or re.search(r'\bdenies\b', last_sentence):
                    in_negated_list = True
            if (not any(neg in preceding for neg in negation_words_preceding) and not in_negated_list) and not any(neg in following for neg in negation_words_following):
                return False
            idx = text_lower.find(kw_lower, idx + len(kw_lower))
        return True

    uncertainty_phrases = [
        'possible', 'possibly', 'borderline', 'cannot rule out', 'cannot exclude',
        'may represent', 'could represent', 'uncertain', 'equivocal',
        'likely benign', 'probably benign', 'suggestive of', 'may be',
        'might be', 'not confirmed', 'unconfirmed', 'questionable',
    ]

    def has_involvement_context(text: str, keyword: str, window: int = 80) -> bool:
        """Check if an organ keyword appears near a lymphoma-involvement context word,
        excluding uncertain/possible mentions."""
        text_lower = text.lower()
        kw_lower = keyword.lower()
        idx = text_lower.find(kw_lower)
        while idx != -1:
            # Check surrounding window for involvement context words
            start = max(0, idx - window)
            end = min(len(text_lower), idx + len(kw_lower) + window)
            surrounding = text_lower[start:end]
            if any(ctx in surrounding for ctx in involvement_context_words):
                # Check if the involvement is uncertain/possible (not confirmed)
                # Look for uncertainty qualifiers near the keyword
                if any(unc in surrounding for unc in uncertainty_phrases):
                    idx = text_lower.find(kw_lower, idx + len(kw_lower))
                    continue
                return True
            idx = text_lower.find(kw_lower, idx + len(kw_lower))
        return False

    functional_exclusion_patterns = [
        r'renal\s+function', r'renal\s+clearance', r'creatinine\s+clearance',
        r'estimated\s+.*renal', r'renal\s+insufficiency', r'hepatic\s+function',
        r'liver\s+function', r'pulmonary\s+function', r'bone\s+density', r'bone\s+mineral',
    ]

    def is_functional_mention(text: str, keyword: str) -> bool:
        text_lower = text.lower()
        kw_lower = keyword.lower()
        idx = text_lower.find(kw_lower)
        while idx != -1:
            surrounding = text_lower[max(0, idx - 30):min(len(text_lower), idx + len(kw_lower) + 30)]
            for pattern in functional_exclusion_patterns:
                if re.search(pattern, surrounding):
                    return True
            idx = text_lower.find(kw_lower, idx + len(kw_lower))
        return False

    def check_text_for_sites(text: str, require_context: bool = True):
        """Check text against all extranodal keyword groups, excluding negative contexts.
        
        If require_context is True, organ keywords must appear near lymphoma-involvement
        context words (e.g., 'involvement', 'lymphoma') to avoid false positives from
        incidental organ mentions (e.g., 'preserved pulmonary function', 'renal function').
        """
        for keywords, canonical in extranodal_groups:
            for kw in keywords:
                if kw.lower() in text.lower():
                    if not is_negated(text, kw) and not is_functional_mention(text, kw):
                        if not (require_context and not has_involvement_context(text, kw)):
                            extranodal_sites.add(canonical)
                    break

    # Check diagnostic records (no context requirement - these are diagnosis-specific)
    for diag in diagnoses:
        name = diag.get('diagnosis_name', '') if isinstance(diag, dict) else ''
        check_text_for_sites(name, require_context=False)

    # Check admission record (require context to avoid incidental organ mentions)
    for field in ['document_content', 'present_illness', 'initial_diagnosis', 'supplementary_diagnosis', 'admission_diagnosis', 'accessory_examination']:
        text = admission_record.get(field, '') or ''
        if text:
            check_text_for_sites(text, require_context=True)

    # Check exam reports (require context - only count organs in lymphoma-related findings)
    for report in exam_reports:
        if not isinstance(report, dict):
            continue
        for field in ['exam_findings', 'exam_conclusion']:
            text = report.get(field, '') or ''
            if text:
                check_text_for_sites(text, require_context=True)

    return len(extranodal_sites)


def calculate_ipi(data: dict) -> dict:
    """Calculate IPI and R-IPI scores from patient data."""
    score = 0
    details = {}

    # 1. Age > 60
    age = data.get('age')
    age_unit = data.get('age_unit', 'years')
    if age is not None:
        age_int = int(age)
        age_point = 1 if age_int > 60 else 0
        score += age_point
        details['age'] = {
            'value': age_int,
            'unit': age_unit,
            'criterion': '>60 years',
            'point': age_point
        }
    else:
        details['age'] = {'value': None, 'criterion': '>60 years', 'point': 'N/A'}

    # 2. LDH elevated above ULN
    ldh_value = data.get('ldh_value')
    ldh_uln = data.get('ldh_uln')
    if ldh_value is not None and ldh_uln is not None:
        ldh_elevated = ldh_value > float(ldh_uln)
        ldh_point = 1 if ldh_elevated else 0
        score += ldh_point
        details['ldh'] = {
            'value': ldh_value,
            'uln': float(ldh_uln),
            'elevated': ldh_elevated,
            'criterion': 'LDH > ULN',
            'point': ldh_point
        }
    else:
        details['ldh'] = {'value': ldh_value, 'uln': ldh_uln, 'criterion': 'LDH > ULN', 'point': 'N/A'}

    # 3. ECOG Performance Status >= 2
    ecog = data.get('ecog_override')
    if ecog is None:
        ecog = extract_ecog(data.get('admission_record', {}))
    if ecog is not None:
        ecog_point = 1 if ecog >= 2 else 0
        score += ecog_point
        details['ecog'] = {
            'value': ecog,
            'criterion': 'ECOG PS >= 2',
            'point': ecog_point
        }
    else:
        details['ecog'] = {'value': None, 'criterion': 'ECOG PS >= 2', 'point': 'N/A'}

    # 4. Ann Arbor Stage III or IV
    stage = data.get('stage_override')
    if stage is None:
        stage = extract_stage(data.get('diagnoses', []), data.get('admission_record', {}))
    if stage is not None:
        stage_point = 1 if stage in ['III', 'IV'] else 0
        score += stage_point
        details['stage'] = {
            'value': stage,
            'criterion': 'Stage III or IV',
            'point': stage_point
        }
    else:
        details['stage'] = {'value': None, 'criterion': 'Stage III or IV', 'point': 'N/A'}

    # 5. Extranodal involvement > 1 site
    extranodal_count = count_extranodal_sites(
        data.get('diagnoses', []),
        data.get('admission_record', {}),
        data.get('exam_reports', [])
    )
    extranodal_point = 1 if extranodal_count > 1 else 0
    score += extranodal_point
    details['extranodal'] = {
        'count': extranodal_count,
        'criterion': '>1 extranodal site',
        'point': extranodal_point
    }

    # Determine IPI risk category
    if score <= 1:
        ipi_category = 'Low'
    elif score == 2:
        ipi_category = 'Low-Intermediate'
    elif score == 3:
        ipi_category = 'High-Intermediate'
    else:
        ipi_category = 'High'

    # Determine R-IPI risk category
    if score == 0:
        r_ipi_category = 'Very Good'
    elif score <= 2:
        r_ipi_category = 'Good'
    else:
        r_ipi_category = 'Poor'

    result = {
        'ipi_score': score,
        'ipi_risk_category': ipi_category,
        'r_ipi_score': score,
        'r_ipi_risk_category': r_ipi_category,
        'details': details
    }

    return result


def format_results(result: dict, patient_id: str) -> str:
    """Format calculation results for display."""
    lines = []
    lines.append(f"=" * 60)
    lines.append(f"IPI / R-IPI Calculation for Patient: {patient_id}")
    lines.append(f"=" * 60)
    lines.append("")
    lines.append("IPI Components:")
    lines.append("-" * 40)

    details = result['details']

    # Age
    age_info = details['age']
    age_val = age_info['value']
    age_pt = age_info['point']
    lines.append(f"  1. Age: {age_val} years (criterion: >60) → {age_pt} point{'s' if age_pt != 1 else ''}")

    # LDH
    ldh_info = details['ldh']
    ldh_val = ldh_info['value']
    ldh_uln = ldh_info['uln']
    ldh_pt = ldh_info['point']
    if ldh_val is not None and ldh_uln is not None:
        lines.append(f"  2. LDH: {ldh_val} U/L (ULN: {ldh_uln} U/L, elevated: {ldh_val > ldh_uln}) → {ldh_pt} point{'s' if ldh_pt != 1 else ''}")
    else:
        lines.append(f"  2. LDH: N/A → N/A")

    # ECOG
    ecog_info = details['ecog']
    ecog_val = ecog_info['value']
    ecog_pt = ecog_info['point']
    lines.append(f"  3. ECOG PS: {ecog_val} (criterion: ≥2) → {ecog_pt} point{'s' if ecog_pt != 1 else ''}")

    # Stage
    stage_info = details['stage']
    stage_val = stage_info['value']
    stage_pt = stage_info['point']
    lines.append(f"  4. Ann Arbor Stage: {stage_val} (criterion: III/IV) → {stage_pt} point{'s' if stage_pt != 1 else ''}")

    # Extranodal
    en_info = details['extranodal']
    en_count = en_info['count']
    en_pt = en_info['point']
    lines.append(f"  5. Extranodal sites: {en_count} (criterion: >1) → {en_pt} point{'s' if en_pt != 1 else ''}")

    lines.append("")
    lines.append(f"-" * 40)
    lines.append(f"IPI Score: {result['ipi_score']} / 5")
    lines.append(f"IPI Risk Category: {result['ipi_risk_category']}")
    lines.append("")
    lines.append(f"R-IPI Score: {result['r_ipi_score']} / 5")
    lines.append(f"R-IPI Risk Category: {result['r_ipi_risk_category']}")
    lines.append(f"=" * 60)

    # Add prognostic context
    lines.append("")
    lines.append("Prognostic Context (with R-CHOP therapy):")
    lines.append("-" * 40)

    ipi_prognosis = {
        'Low': '4-year OS ~80%, 5-year OS ~73%',
        'Low-Intermediate': '4-year OS ~57%, 5-year OS ~51%',
        'High-Intermediate': '4-year OS ~49%, 5-year OS ~43%',
        'High': '4-year OS ~32%, 5-year OS ~26%'
    }
    r_ipi_prognosis = {
        'Very Good': '4-year OS ~94%',
        'Good': '4-year OS ~79%',
        'Poor': '4-year OS ~47%'
    }

    lines.append(f"  IPI {result['ipi_risk_category']} risk: {ipi_prognosis.get(result['ipi_risk_category'], 'N/A')}")
    lines.append(f"  R-IPI {result['r_ipi_risk_category']} risk: {r_ipi_prognosis.get(result['r_ipi_risk_category'], 'N/A')}")

    return '\n'.join(lines)


async def main_async(patient_id: str, ecog: int = None, stage: str = None):
    """Main async function."""
    data = await get_patient_data(patient_id)
    data['ecog_override'] = ecog
    data['stage_override'] = stage
    result = calculate_ipi(data)
    output = format_results(result, patient_id)
    print(output)


def main():
    parser = argparse.ArgumentParser(description='Calculate IPI and R-IPI for DLBCL patients')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR database')
    parser.add_argument('--ecog', type=int, default=None, help='ECOG Performance Status (0-5), if known from prior assessment')
    parser.add_argument('--stage', type=str, default=None, help='Ann Arbor Stage (I-IV), if known from prior assessment')
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id, ecog=args.ecog, stage=args.stage))


if __name__ == '__main__':
    main()
