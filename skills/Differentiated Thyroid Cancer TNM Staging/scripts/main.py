#!/usr/bin/env python3
"""
Differentiated Thyroid Cancer TNM Staging Calculator
AJCC 8th Edition

Determines TNM categories and stage group for differentiated thyroid carcinoma
(papillary and follicular types) based on patient age, tumor size,
extrathyroidal extension, nodal involvement, and distant metastasis.
"""

import os
import sys
import json
import argparse
import asyncio
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of row dicts."""
    if result is None:
        return []

    # If it's already a list, return as-is
    if isinstance(result, list):
        return result

    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # Handle nested structure: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else []
        return parsed

    # Handle dict with "result" key
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                return json.loads(inner)
            except json.JSONDecodeError:
                return []
        return inner if isinstance(inner, list) else []

    return []


async def run_sql(manager: MCPManager, query: str) -> list:
    """Execute a SQL query via MCP and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    return parse_mcp_result(result)


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for all relevant thyroid cancer staging data."""

    # Get patient demographics (age)
    patient_rows = await run_sql(manager,
        f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
    )
    patient_data = patient_rows[0] if patient_rows else {}

    # Get patient age from visit_inpatient as fallback
    visit_rows = await run_sql(manager,
        f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1"
    )
    if visit_rows and len(visit_rows) > 0:
        patient_data["visit_age"] = visit_rows[0].get("patient_age")
        patient_data["visit_age_unit"] = visit_rows[0].get("patient_age_unit")

    # Get thyroid-related diagnostic records
    diag_data = await run_sql(manager,
        f"SELECT diagnosis_name, diagnosis_class_name, diagnosis_source, diagnosis_time FROM diagnostic_record "
        f"WHERE patient_id = '{patient_id}' AND (diagnosis_name ILIKE '%thyroid%' OR diagnosis_name ILIKE '%papillary%' OR diagnosis_name ILIKE '%follicular%') "
        f"ORDER BY diagnosis_time DESC"
    )

    # Get thyroid ultrasound and imaging reports
    exam_data = await run_sql(manager,
        f"SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion, exam_time, patient_age "
        f"FROM examination_report WHERE patient_id = '{patient_id}' "
        f"AND (exam_findings ILIKE '%thyroid%' OR exam_conclusion ILIKE '%thyroid%' OR exam_item_name ILIKE '%thyroid%' OR exam_item_name ILIKE '%ultrasound%' OR exam_conclusion ILIKE '%papillary%') "
        f"ORDER BY exam_time DESC"
    )

    # Get whole-body imaging for distant metastasis assessment
    imaging_data = await run_sql(manager,
        f"SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_time FROM examination_report "
        f"WHERE patient_id = '{patient_id}' AND (exam_item_name ILIKE '%PET%' OR exam_item_name ILIKE '%chest%' OR exam_item_name ILIKE '%body%') "
        f"ORDER BY exam_time DESC"
    )

    # Get thyroid function tests
    lab_data = await run_sql(manager,
        f"SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag FROM laboratory_result "
        f"WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%TSH%' OR test_item_name ILIKE '%T3%' OR test_item_name ILIKE '%T4%' "
        f"OR test_item_name ILIKE '%thyroglobulin%' OR test_item_name ILIKE '%calcitonin%') ORDER BY report_time DESC"
    )

    return {
        "patient": patient_data,
        "diagnoses": diag_data,
        "examinations": exam_data,
        "imaging": imaging_data,
        "labs": lab_data
    }


def extract_tumor_size_cm(exam_data: list) -> float:
    """Extract tumor size from examination reports."""
    for exam in exam_data:
        findings = exam.get("exam_findings", "") or ""
        conclusion = exam.get("exam_conclusion", "") or ""

        for text in [findings, conclusion]:
            # Normalize various dash characters to a simple hyphen
            normalized = text.replace('\u2013', '-').replace('\u2014', '-').replace('\u2012', '-').replace('\u2015', '-')

            # Match patterns like "1.6-1.8 cm" or "1.8 cm" or "2.0 cm"
            # Try range pattern first (e.g., "1.6-1.8 cm")
            range_match = re.search(r'(\d+\.?\d*)\s*[-]\s*(\d+\.?\d*)\s*cm', normalized, re.IGNORECASE)
            if range_match:
                # Use the upper bound of the range for staging
                return float(range_match.group(2))

            # Try single value pattern (look for thyroid-related sizes)
            size_match = re.search(r'(\d+\.?\d*)\s*cm', normalized, re.IGNORECASE)
            if size_match and ('thyroid' in text.lower() or 'nodule' in text.lower() or 'lobe' in text.lower()):
                return float(size_match.group(1))

    return None


def extract_age(patient_data: dict, exam_data: list = None) -> int:
    """Extract or estimate patient age."""
    birth_date = patient_data.get("birth_date")
    if birth_date:
        if isinstance(birth_date, str):
            try:
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            except ValueError:
                birth_date = None
        if birth_date:
            today = datetime.now().date()
            age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            return age

    # Try to get from visit_inpatient record
    visit_age = patient_data.get("visit_age")
    if visit_age is not None:
        try:
            return int(visit_age)
        except (ValueError, TypeError):
            pass

    # Try to get from examination report patient_age
    if exam_data:
        for exam in exam_data:
            if exam.get("patient_age"):
                try:
                    return int(exam["patient_age"])
                except (ValueError, TypeError):
                    pass

    return None


def assess_extrathyroidal_extension(exam_data: list, diag_data: list) -> str:
    """
    Assess extrathyroidal extension from imaging and pathology.
    Returns: 'none', 'minimal' (strap muscles), or 'gross' (T4a/T4b structures)
    """
    for exam in exam_data:
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()

        for text in [findings, conclusion]:
            # Check for gross ETE structures
            gross_ete_keywords = ['trachea', 'esophagus', 'recurrent laryngeal nerve',
                                  'subclavian', 'prevertebral', 'encasing carotid',
                                  'mediastinal vessel']
            for keyword in gross_ete_keywords:
                if keyword in text and ('invasion' in text or 'involvement' in text or 'encasement' in text):
                    # Determine T4a vs T4b
                    if keyword in ['prevertebral', 'encasing carotid', 'mediastinal vessel']:
                        return 'gross_t4b'
                    return 'gross_t4a'

            # Check for minimal ETE (strap muscles)
            strap_keywords = ['strap muscle', 'sternohyoid', 'sternothyroid', 'thyrohyoid', 'omohyoid']
            for keyword in strap_keywords:
                if keyword in text and ('invasion' in text or 'involvement' in text or 'extension' in text):
                    return 'minimal'

    # Check diagnostic records
    for diag in diag_data:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if 'extrathyroidal' in diag_name:
            if 'gross' in diag_name:
                return 'gross_t4a'
            if 'minimal' in diag_name or 'strap' in diag_name:
                return 'minimal'

    return 'none'


def assess_nodal_status(exam_data: list, diag_data: list) -> str:
    """
    Assess nodal status for thyroid cancer.
    Level VI = N1a; Levels I-V or retropharyngeal = N1b
    Returns: 'N0a', 'N0b', 'N1a', 'N1b'
    """
    has_nodal_mets = False
    is_central_compartment = False  # Level VI / superior mediastinal
    is_lateral_compartment = False  # Levels I-V / retropharyngeal

    for exam in exam_data:
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()

        for text in [findings, conclusion]:
            if 'no suspicious' in text and 'lymph' in text:
                return 'N0b'
            if 'no' in text and 'adenopathy' in text:
                return 'N0b'
            if 'no' in text and 'nodal' in text and 'metastasis' in text:
                return 'N0b'

            # Check for nodal metastasis
            suspicious_keywords = ['suspicious lymph node', 'metastatic lymph node',
                                  'lymph node metastasis', 'nodal metastasis',
                                  'adenopathy', 'positive node', 'positive lymph node']
            for keyword in suspicious_keywords:
                if keyword in text:
                    has_nodal_mets = True
                    break

            # Determine compartment
            central_keywords = ['level vi', 'pretracheal', 'paratracheal', 'prelaryngeal',
                               'delphian', 'superior mediastinal', 'central compartment']
            lateral_keywords = ['level i', 'level ii', 'level iii', 'level iv', 'level v',
                               'retropharyngeal', 'lateral compartment', 'cervical']

            for keyword in central_keywords:
                if keyword in text:
                    is_central_compartment = True
                    has_nodal_mets = True

            for keyword in lateral_keywords:
                if keyword in text:
                    is_lateral_compartment = True
                    has_nodal_mets = True

    # Check diagnostic records
    for diag in diag_data:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if 'n0' in diag_name:
            if 'n0a' in diag_name:
                return 'N0a'
            if 'n0b' in diag_name:
                return 'N0b'
        if 'n1a' in diag_name:
            return 'N1a'
        if 'n1b' in diag_name:
            return 'N1b'

    if has_nodal_mets:
        if is_lateral_compartment:
            return 'N1b'
        if is_central_compartment:
            return 'N1a'

    return 'N0b'


def assess_distant_metastasis(imaging_data: list, diag_data: list) -> str:
    """Assess for distant metastasis."""
    for img in imaging_data:
        findings = (img.get("exam_findings", "") or "").lower()
        conclusion = (img.get("exam_conclusion", "") or "").lower()

        for text in [findings, conclusion]:
            # Check for absence of distant metastasis (various negation patterns)
            if 'no evidence of distant' in text:
                return 'M0'
            if 'no distant' in text:
                return 'M0'
            if 'without distant' in text:
                return 'M0'
            if 'no' in text and 'distant' in text and ('metast' in text or 'lesion' in text):
                return 'M0'
            if 'without' in text and 'distant' in text and ('metast' in text or 'lesion' in text):
                return 'M0'

            # Check for presence of distant metastasis (must not be negated)
            negation_words = ['no', 'without', 'absent', 'negative for', 'not', 'denies', 'rule out', 'ruled out']
            has_negation = any(neg in text for neg in negation_words)
            if 'distant metast' in text and not has_negation:
                return 'M1'
            if 'pulmonary metast' in text and not has_negation:
                return 'M1'
            if 'bone metast' in text and not has_negation:
                return 'M1'

    for diag in diag_data:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        # Match M1/M0 as standalone tokens to avoid false matches (e.g., 'n1a' containing 'm1')
        import re as _re
        if _re.search(r'\bm1\b', diag_name):
            return 'M1'
        if _re.search(r'\bm0\b', diag_name):
            return 'M0'

    return 'M0'


def determine_t_category(tumor_size_cm: float, ete: str) -> str:
    """Determine T category based on tumor size and extrathyroidal extension."""
    # ETE overrides size-based categories
    if ete == 'gross_t4b':
        return 'T4b'
    if ete == 'gross_t4a':
        return 'T4a'
    if ete == 'minimal':
        return 'T3b'

    # Size-based classification
    if tumor_size_cm is None:
        return 'TX'

    if tumor_size_cm <= 1.0:
        return 'T1a'
    elif tumor_size_cm <= 2.0:
        return 'T1b'
    elif tumor_size_cm <= 4.0:
        return 'T2'
    else:
        return 'T3a'


def determine_stage_group(age: int, t_category: str, n_category: str, m_category: str) -> str:
    """Determine stage group based on age, T, N, and M categories."""

    if m_category == 'M1':
        if age is not None and age < 55:
            return 'II'
        else:
            return 'IVB'

    if age is not None and age < 55:
        # Age < 55: any T, any N, M0 = Stage I
        return 'I'

    # Age >= 55
    t_num = t_category.replace('T', '')
    n_num = n_category.replace('N', '')

    # Simplify T and N for stage lookup
    if t_num in ['1a', '1b']:
        t_simplified = 'T1'
    elif t_num == '2':
        t_simplified = 'T2'
    elif t_num in ['3a', '3b']:
        t_simplified = 'T3'
    elif t_num == '4a':
        t_simplified = 'T4a'
    elif t_num == '4b':
        t_simplified = 'T4b'
    else:
        t_simplified = t_category

    if n_num in ['0a', '0b']:
        n_simplified = 'N0'
    elif n_num in ['1a', '1b']:
        n_simplified = 'N1'
    else:
        n_simplified = n_category

    # Stage table for age >= 55
    if t_simplified in ['T1', 'T2'] and n_simplified == 'N0':
        return 'I'
    elif t_simplified in ['T1', 'T2'] and n_simplified == 'N1':
        return 'II'
    elif t_simplified == 'T3' and n_simplified == 'N0':
        return 'II'
    elif t_simplified == 'T3' and n_simplified == 'N1':
        return 'III'
    elif t_simplified == 'T4a' and n_simplified == 'N0':
        return 'III'
    elif t_simplified == 'T4a' and n_simplified == 'N1':
        return 'IVA'
    elif t_simplified == 'T4b':
        return 'IVA'

    return 'Unknown'


async def main():
    parser = argparse.ArgumentParser(description='Differentiated Thyroid Cancer TNM Staging (AJCC 8th Ed)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(patient_id, manager)

        # Extract age
        age = extract_age(data.get("patient", {}), data.get("examinations", []))

        # Extract tumor size
        tumor_size = extract_tumor_size_cm(data.get("examinations", []))

        # Fallback: try to extract tumor size from diagnostic records
        if tumor_size is None:
            for diag in data.get("diagnoses", []):
                diag_name = diag.get("diagnosis_name", "") or ""
                normalized = diag_name.replace('\u2013', '-').replace('\u2014', '-')
                range_match = re.search(r'(\d+\.?\d*)\s*[-]\s*(\d+\.?\d*)\s*cm', normalized, re.IGNORECASE)
                if range_match:
                    tumor_size = float(range_match.group(2))
                    break
                size_match = re.search(r'(\d+\.?\d*)\s*cm', normalized, re.IGNORECASE)
                if size_match:
                    tumor_size = float(size_match.group(1))
                    break

        # Assess extrathyroidal extension
        ete = assess_extrathyroidal_extension(
            data.get("examinations", []),
            data.get("diagnoses", [])
        )

        # Assess nodal status
        n_category = assess_nodal_status(
            data.get("examinations", []),
            data.get("diagnoses", [])
        )

        # Assess distant metastasis
        m_category = assess_distant_metastasis(
            data.get("imaging", []),
            data.get("diagnoses", [])
        )

        # Determine T category
        t_category = determine_t_category(tumor_size, ete)

        # Determine stage group
        stage_group = determine_stage_group(age, t_category, n_category, m_category)

        # Build result
        result = {
            "patient_id": patient_id,
            "patient_name": data.get("patient", {}).get("patient_name", "Unknown"),
            "age_at_diagnosis": age,
            "age_category": "< 55 years" if age is not None and age < 55 else "≥ 55 years",
            "tumor_size_cm": tumor_size,
            "extrathyroidal_extension": ete,
            "t_category": t_category,
            "n_category": n_category,
            "m_category": m_category,
            "stage_group": stage_group,
            "staging_system": "AJCC 8th Edition",
            "cancer_type": "Differentiated Thyroid Carcinoma"
        }

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
