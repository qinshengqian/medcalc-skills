#!/usr/bin/env python3
"""
2018 Leibovich Model for Renal Cell Carcinoma (RCC)
Predicts progression-free and cancer-specific survival in patients with
non-metastatic clear cell renal cell carcinoma (ccRCC) after nephrectomy.

If metastatic (M1) disease is detected, falls back to IMDC (Heng) criteria
for prognostic stratification of metastatic RCC.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for pathology and staging data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for nephrectomy pathology - broadened search
    pathology_query = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, summary_note, report_name, exam_type, exam_item_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%Pathol%'
           OR exam_item_name ILIKE '%nephrectomy%'
           OR exam_item_name ILIKE '%kidney%'
           OR exam_item_name ILIKE '%renal%'
           OR report_name ILIKE '%Nephrectomy%'
           OR report_name ILIKE '%kidney%'
           OR report_name ILIKE '%renal%'
           OR report_name ILIKE '%pathol%')
    ORDER BY report_time DESC
    LIMIT 5;
    """

    result_pathology = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": pathology_query}
    )

    # Query diagnostic records for staging information
    diagnosis_query = f"""
    SELECT diagnosis_name, diagnosis_code
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (diagnosis_name ILIKE '%renal cell%'
           OR diagnosis_name ILIKE '%kidney%'
           OR diagnosis_name ILIKE '%nephrectomy%'
           OR diagnosis_name ILIKE '%pT%')
    ORDER BY diagnosis_seq
    LIMIT 10;
    """

    result_diagnosis = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diagnosis_query}
    )

    # Query admission record for pathology details (often contains detailed pathology info)
    admission_query = f"""
    SELECT document_content, admission_diagnosis, chief_complaints, present_illness, accessory_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY create_time DESC
    LIMIT 1;
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_query}
    )

    await manager.cleanup()

    # Parse results - MCP execute returns JSON string: [{"sql_id": 0, "result": [...rows...]}]
    def parse_mcp_result(raw_result):
        """Parse MCP execute result into list of row dicts."""
        if not raw_result:
            return []
        try:
            if isinstance(raw_result, str):
                parsed = json.loads(raw_result)
            elif isinstance(raw_result, dict):
                parsed = raw_result
            else:
                return []
            # Format: [{"sql_id": 0, "result": [...]}]
            if isinstance(parsed, list) and len(parsed) > 0:
                first_item = parsed[0]
                if isinstance(first_item, dict) and "result" in first_item:
                    return first_item["result"]
                # Maybe it's already a list of rows
                return parsed
            return []
        except (json.JSONDecodeError, TypeError, KeyError, IndexError):
            return []

    pathology_rows = parse_mcp_result(result_pathology)
    pathology_data = {"exam_findings": "", "exam_conclusion": "", "intact_exam_report": "", "summary_note": "", "report_name": ""}
    if pathology_rows and isinstance(pathology_rows, list):
        for row in pathology_rows:
            if isinstance(row, dict):
                for key in pathology_data:
                    val = row.get(key) or ""
                    if val:
                        pathology_data[key] = (pathology_data[key] + " " + val).strip()

    diagnosis_rows = parse_mcp_result(result_diagnosis)
    diagnosis_data = []
    if diagnosis_rows and isinstance(diagnosis_rows, list):
        for row in diagnosis_rows:
            if isinstance(row, dict):
                diagnosis_data.append({
                    "diagnosis_name": row.get("diagnosis_name") or "",
                    "diagnosis_code": row.get("diagnosis_code") or ""
                })

    admission_rows = parse_mcp_result(result_admission)
    admission_data = {}
    if admission_rows and isinstance(admission_rows, list) and len(admission_rows) > 0:
        row = admission_rows[0] if isinstance(admission_rows[0], dict) else {}
        admission_data = {
            "document_content": row.get("document_content") or "",
            "admission_diagnosis": row.get("admission_diagnosis") or "",
            "chief_complaints": row.get("chief_complaints") or "",
            "present_illness": row.get("present_illness") or "",
            "accessory_examination": row.get("accessory_examination") or ""
        }

    return {"pathology": pathology_data, "diagnoses": diagnosis_data, "admission": admission_data}


def extract_tumor_size(text: str) -> float:
    """Extract tumor size in cm from pathology text."""
    if not text:
        return None
    # Look for patterns like "8.2 cm", "8.2cm", "8.2-cm"
    # IMPORTANT: Use lookahead to avoid matching M-stage notation (e.g., "cM0", "cM1")
    # by requiring 'cm' to NOT be followed by a digit
    patterns = [
        r'(?:tumor|mass|lesion|maximum\s*dimension|size)[:\s]*(\d+\.?\d*)\s*cm(?!\d)',
        r'(\d+\.?\d*)\s*cm\s*(?:tumor|mass|lesion|clear\s*cell)',
        r'(\d+\.?\d*)\s*-?cm(?!\d)[\s,;.](?!\s*pN|\s*pT|\s*cM|\s*M0|\s*M1)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            val = float(match.group(1))
            if val > 0:  # Tumor size must be positive
                return val
    # Fallback: match N.cm pattern but exclude M-stage context
    for m in re.finditer(r'(\d+\.?\d*)\s*cm(?!\d)', text, re.IGNORECASE):
        val = float(m.group(1))
        if val > 0:
            # Check that this is not part of a staging string like "cM0"
            start = m.start()
            prefix = text[max(0, start-3):start].strip()
            if not re.search(r'[pc]?[NMT]\s*$', prefix, re.IGNORECASE):
                return val
    return None


def extract_isup_grade(text: str) -> int:
    """Extract ISUP/WHO grade from pathology text."""
    if not text:
        return None
    # Look for ISUP grade or WHO grade patterns
    match = re.search(r'(?:ISUP|WHO)\s*(?:grade|grading)?\s*(\d)', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Look for grade 1-4 pattern
    match = re.search(r'grade\s*(\d)[^0-9]', text, re.IGNORECASE)
    if match:
        grade = int(match.group(1))
        if 1 <= grade <= 4:
            return grade
    # Look for Fuhrman grade
    match = re.search(r'Fuhrman\s*(?:grade|grading)?\s*(I{1,4}|\d)', text, re.IGNORECASE)
    if match:
        grade_str = match.group(1)
        if grade_str.isdigit():
            return int(grade_str)
        roman_map = {'I': 1, 'II': 2, 'III': 3, 'IV': 4}
        return roman_map.get(grade_str.upper(), None)
    return None


def extract_necrosis(text: str) -> bool:
    """Extract presence of coagulative tumor necrosis from pathology text."""
    if not text:
        return None
    # Look for necrosis patterns
    if re.search(r'necrosis\s+present', text, re.IGNORECASE):
        return True
    if re.search(r'coagulative\s+necrosis', text, re.IGNORECASE):
        return True
    if re.search(r'tumor\s+necrosis', text, re.IGNORECASE):
        return True
    if re.search(r'necrosis', text, re.IGNORECASE) and not re.search(r'necrosis\s+absent|no\s+necrosis|without\s+necrosis', text, re.IGNORECASE):
        return True
    if re.search(r'necrosis\s+absent|no\s+necrosis|without\s+necrosis', text, re.IGNORECASE):
        return False
    return None


def extract_pt_stage(text: str) -> str:
    """Extract pathologic T stage from text."""
    if not text:
        return None
    # Look for pT stage patterns
    match = re.search(r'pT(1|2|3a|3b|3c|4)', text, re.IGNORECASE)
    if match:
        return 'pT' + match.group(1)
    # Try without 'p' prefix
    match = re.search(r'(?:stage\s*|T\s*)(1|2|3a|3b|3c|4)', text, re.IGNORECASE)
    if match:
        return 'pT' + match.group(1)
    return None


def extract_pn_stage(text: str) -> str:
    """Extract pathologic N stage from text."""
    if not text:
        return None
    # Look for pN stage patterns
    match = re.search(r'pN(0|1|2)', text, re.IGNORECASE)
    if match:
        return 'pN' + match.group(1)
    # Try without 'p' prefix
    match = re.search(r'(?:N\s*)(0|1|2)', text, re.IGNORECASE)
    if match:
        return 'pN' + match.group(1)
    return None


def detect_metastatic_disease(data: dict) -> bool:
    """Detect M1 (metastatic) disease from diagnostic records and exam reports."""
    # Check diagnostic records for M1 or metastasis indicators
    for diag in data.get('diagnoses', []):
        name = (diag.get('diagnosis_name') or '').lower()
        code = (diag.get('diagnosis_code') or '').upper()
        if 'metasta' in name or 'm1' in name:
            return True
        if code.startswith('C7'):  # Secondary malignant neoplasms (C78-C80)
            return True

    # Check pathology and exam text for M1 indicators
    pathology = data.get('pathology', {})
    for key in ['exam_findings', 'exam_conclusion', 'intact_exam_report', 'summary_note']:
        text = (pathology.get(key) or '').lower()
        if re.search(r'\bm1\b', text):
            return True
        if 'metasta' in text and ('lung' in text or 'pulmonary' in text or 'liver' in text or 'bone' in text or 'brain' in text):
            return True

    # Check admission text
    admission = data.get('admission', {})
    for key in ['document_content', 'admission_diagnosis', 'present_illness', 'accessory_examination']:
        text = (admission.get(key) or '').lower()
        if re.search(r'\bm1\b', text):
            return True
        if 'metasta' in text:
            return True

    return False


def extract_m_stage(data: dict) -> str:
    """Extract M stage from diagnostic records and text."""
    # Check diagnostic records
    for diag in data.get('diagnoses', []):
        name = diag.get('diagnosis_name') or ''
        m_match = re.search(r'p?M([01])', name)
        if m_match:
            return 'M' + m_match.group(1)

    # Check all text sources
    pathology = data.get('pathology', {})
    for key in ['exam_findings', 'exam_conclusion', 'intact_exam_report', 'summary_note']:
        text = pathology.get(key) or ''
        m_match = re.search(r'p?M([01])', text)
        if m_match:
            return 'M' + m_match.group(1)

    return None


async def query_lab_data(patient_id: str) -> dict:
    """Query lab values needed for IMDC criteria."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    lab_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    LIMIT 30;
    """

    result_labs = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    await manager.cleanup()

    # Parse result
    def parse_mcp_result(raw_result):
        if not raw_result:
            return []
        try:
            if isinstance(raw_result, str):
                parsed = json.loads(raw_result)
            elif isinstance(raw_result, dict):
                parsed = raw_result
            else:
                return []
            if isinstance(parsed, list) and len(parsed) > 0:
                first_item = parsed[0]
                if isinstance(first_item, dict) and "result" in first_item:
                    return first_item["result"]
                return parsed
            return []
        except (json.JSONDecodeError, TypeError, KeyError, IndexError):
            return []

    lab_rows = parse_mcp_result(result_labs)
    labs = {}
    if lab_rows and isinstance(lab_rows, list):
        for row in lab_rows:
            if isinstance(row, dict):
                item_name = (row.get('test_item_name') or '').strip().lower()
                labs[item_name] = {
                    'value': row.get('test_result'),
                    'unit': row.get('unit'),
                    'normal_low': row.get('normal_low'),
                    'normal_high': row.get('normal_high')
                }
    return labs


def calculate_imdc_score(labs: dict, ecog_ps: int = 0,
                         time_from_dx_to_tx_less_than_1yr: bool = True) -> dict:
    """
    Calculate IMDC (Heng) criteria for metastatic RCC.

    Adverse prognostic factors (6 total):
    1. Time from diagnosis to systemic therapy < 1 year
    2. Karnofsky PS < 80% (≈ ECOG ≥ 2)
    3. Hemoglobin below LLN
    4. Corrected calcium above ULN
    5. Neutrophils above ULN
    6. Platelets above ULN
    """
    risk_factors = 0
    factor_details = {}

    # 1. Time from diagnosis to treatment < 1 year
    if time_from_dx_to_tx_less_than_1yr:
        risk_factors += 1
        factor_details['time_dx_to_tx_lt_1yr'] = {'present': True, 'points': 1}
    else:
        factor_details['time_dx_to_tx_lt_1yr'] = {'present': False, 'points': 0}

    # 2. ECOG PS >= 2 (KPS < 80%)
    if ecog_ps >= 2:
        risk_factors += 1
        factor_details['ecog_ps'] = {'value': ecog_ps, 'adverse': True, 'points': 1}
    else:
        factor_details['ecog_ps'] = {'value': ecog_ps, 'adverse': False, 'points': 0}

    # 3. Hemoglobin below LLN
    hgb_data = labs.get('hemoglobin', {})
    if hgb_data and hgb_data.get('value'):
        try:
            hgb_val = float(hgb_data['value'])
            hgb_lln = float(hgb_data['normal_low']) if hgb_data.get('normal_low') else 13.5
            hgb_adverse = hgb_val < hgb_lln
            if hgb_adverse:
                risk_factors += 1
            factor_details['hemoglobin'] = {
                'value': hgb_val, 'lln': hgb_lln, 'adverse': hgb_adverse, 'points': 1 if hgb_adverse else 0
            }
        except (ValueError, TypeError):
            factor_details['hemoglobin'] = {'error': 'Could not parse value'}

    # 4. Corrected calcium above ULN
    ca_data = labs.get('calcium, corrected', {})
    if ca_data and ca_data.get('value'):
        try:
            ca_val = float(ca_data['value'])
            ca_uln = float(ca_data['normal_high']) if ca_data.get('normal_high') else 10.2
            ca_adverse = ca_val > ca_uln
            if ca_adverse:
                risk_factors += 1
            factor_details['calcium_corrected'] = {
                'value': ca_val, 'uln': ca_uln, 'adverse': ca_adverse, 'points': 1 if ca_adverse else 0
            }
        except (ValueError, TypeError):
            factor_details['calcium_corrected'] = {'error': 'Could not parse value'}

    # 5. Neutrophils above ULN
    neu_data = labs.get('neutrophils, absolute', {})
    if neu_data and neu_data.get('value'):
        try:
            neu_val = float(neu_data['value'])
            neu_uln = float(neu_data['normal_high']) if neu_data.get('normal_high') else 7.5
            neu_adverse = neu_val > neu_uln
            if neu_adverse:
                risk_factors += 1
            factor_details['neutrophils'] = {
                'value': neu_val, 'uln': neu_uln, 'adverse': neu_adverse, 'points': 1 if neu_adverse else 0
            }
        except (ValueError, TypeError):
            factor_details['neutrophils'] = {'error': 'Could not parse value'}

    # 6. Platelets above ULN
    plt_data = labs.get('platelet count', {})
    if plt_data and plt_data.get('value'):
        try:
            plt_val = float(plt_data['value'])
            plt_uln = float(plt_data['normal_high']) if plt_data.get('normal_high') else 400
            plt_adverse = plt_val > plt_uln
            if plt_adverse:
                risk_factors += 1
            factor_details['platelets'] = {
                'value': plt_val, 'uln': plt_uln, 'adverse': plt_adverse, 'points': 1 if plt_adverse else 0
            }
        except (ValueError, TypeError):
            factor_details['platelets'] = {'error': 'Could not parse value'}

    # Risk group assignment
    if risk_factors == 0:
        risk_group = 'Favorable'
    elif risk_factors <= 2:
        risk_group = 'Intermediate'
    else:
        risk_group = 'Poor'

    return {
        'model': 'IMDC (Heng)',
        'imdc_risk_factors': risk_factors,
        'risk_group': risk_group,
        'factor_details': factor_details,
        'assumptions': {
            'ecog_ps': ecog_ps,
            'time_from_dx_to_tx_lt_1yr': time_from_dx_to_tx_less_than_1yr
        }
    }


def calculate_leibovich_score(tumor_size_cm: float, isup_grade: int,
                               necrosis_present: bool, pt_stage: str,
                               pn_stage: str) -> dict:
    """Calculate the 2018 Leibovich score for ccRCC."""

    # Tumor size points
    if tumor_size_cm <= 4.0:
        size_points = 0
    elif tumor_size_cm <= 7.0:
        size_points = 2
    else:  # >7.0 cm
        size_points = 3

    # ISUP Grade points
    grade_points_map = {1: 0, 2: 1, 3: 2, 4: 3}
    grade_points = grade_points_map.get(isup_grade, 0)

    # Necrosis points
    necrosis_points = 3 if necrosis_present else 0

    # pT stage points
    pt_points_map = {'pT1': 0, 'pT2': 1, 'pT3a': 2, 'pT3b': 3, 'pT3c': 3, 'pT4': 3}
    t_points = pt_points_map.get(pt_stage, 0)

    # pN stage points
    n_points = 3 if pn_stage == 'pN1' or pn_stage == 'pN2' else 0

    # Total score
    total_score = size_points + grade_points + necrosis_points + t_points + n_points

    # Risk group
    if total_score <= 4:
        risk_group = 'Low'
    elif total_score <= 7:
        risk_group = 'Intermediate'
    else:
        risk_group = 'High'

    return {
        'leibovich_score': total_score,
        'risk_group': risk_group,
        'components': {
            'tumor_size_cm': tumor_size_cm,
            'tumor_size_points': size_points,
            'isup_grade': isup_grade,
            'isup_grade_points': grade_points,
            'necrosis_present': necrosis_present,
            'necrosis_points': necrosis_points,
            'pt_stage': pt_stage,
            'pt_stage_points': t_points,
            'pn_stage': pn_stage,
            'pn_stage_points': n_points
        }
    }


async def main(patient_id: str, isup_grade_override: int = None,
                ecog_ps: int = 0, time_dx_to_tx_lt_1yr: bool = True):
    """Main function to calculate Leibovich score or IMDC for a patient."""
    # Step 1: Query patient data from EHR
    data = await query_patient_data(patient_id)

    # Step 2: Check for metastatic disease FIRST
    is_metastatic = detect_metastatic_disease(data)
    m_stage = extract_m_stage(data)

    if is_metastatic or m_stage == 'M1':
        # Leibovich model NOT applicable — fall back to IMDC (Heng) criteria
        print("=" * 60)
        print("2018 Leibovich Model for Renal Cell Carcinoma (RCC)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("⚠ METASTATIC DISEASE DETECTED (M1)")
        print("The 2018 Leibovich Model is NOT applicable for metastatic RCC.")
        print("Falling back to IMDC (Heng) criteria for prognostic stratification.")
        print()

        # Query lab data for IMDC calculation
        labs = await query_lab_data(patient_id)
        imdc_result = calculate_imdc_score(labs, ecog_ps=ecog_ps,
                                           time_from_dx_to_tx_less_than_1yr=time_dx_to_tx_lt_1yr)
        imdc_result['patient_id'] = patient_id
        imdc_result['metastatic_status'] = 'M1'
        imdc_result['leibovich_not_applicable'] = True
        imdc_result['reason'] = 'Metastatic disease detected; Leibovich model is validated only for non-metastatic (M0) ccRCC'

        # Print human-readable output
        print(f"IMDC Risk Factors: {imdc_result['imdc_risk_factors']}")
        print(f"IMDC Risk Group: {imdc_result['risk_group']}")
        print()
        print("Factor Details:")
        for factor, detail in imdc_result['factor_details'].items():
            if isinstance(detail, dict) and 'adverse' in detail:
                status = "ADVERSE ✓" if detail.get('adverse') else 'not adverse'
                val = detail.get('value', '?')
                print(f"  {factor}: {val} — {status}")
        print()
        print("Assumptions:")
        for k, v in imdc_result.get('assumptions', {}).items():
            print(f"  {k}: {v}")
        print("=" * 60)

        print(json.dumps(imdc_result, indent=2))
        return

    # Step 3: Non-metastatic — proceed with Leibovich calculation
    # Combine all text sources for extraction
    pathology = data.get('pathology', {})
    combined_text = ' '.join([
        str(pathology.get('exam_findings', '') or ''),
        str(pathology.get('exam_conclusion', '') or ''),
        str(pathology.get('intact_exam_report', '') or ''),
        str(pathology.get('summary_note', '') or '')
    ])

    # Also check diagnostic records for staging info
    diag_text = ' '.join([str(d.get('diagnosis_name', '') or '') for d in data.get('diagnoses', [])])
    combined_text = combined_text + ' ' + diag_text

    # Also check admission record for pathology details
    admission = data.get('admission', {})
    admission_text = ' '.join([
        str(admission.get('document_content', '') or ''),
        str(admission.get('admission_diagnosis', '') or ''),
        str(admission.get('present_illness', '') or ''),
        str(admission.get('accessory_examination', '') or '')
    ])
    combined_text = combined_text + ' ' + admission_text

    # Step 4: Extract variables
    tumor_size = extract_tumor_size(combined_text)
    isup_grade = extract_isup_grade(combined_text)
    necrosis = extract_necrosis(combined_text)
    pt_stage = extract_pt_stage(combined_text)
    pn_stage = extract_pn_stage(combined_text)

    # Apply ISUP grade override if provided and extraction failed
    if isup_grade is None and isup_grade_override is not None:
        isup_grade = isup_grade_override

    # Step 5: Calculate Leibovich score
    if all(v is not None for v in [tumor_size, isup_grade, necrosis, pt_stage, pn_stage]):
        result = calculate_leibovich_score(tumor_size, isup_grade, necrosis, pt_stage, pn_stage)
        result['patient_id'] = patient_id
        result['data_source'] = 'EHR'
        result['metastatic_status'] = 'M0'
        result['extracted_from'] = 'pathology_report_and_diagnostic_records'
        if isup_grade_override is not None:
            result['isup_grade_source'] = 'override (Fuhrman grade mapping)'
    else:
        result = {
            'patient_id': patient_id,
            'error': 'Could not extract all required variables from patient records',
            'metastatic_status': 'M0',
            'missing': [
                k for k, v in {
                    'tumor_size': tumor_size,
                    'isup_grade': isup_grade,
                    'necrosis': necrosis,
                    'pt_stage': pt_stage,
                    'pn_stage': pn_stage
                }.items() if v is None
            ],
            'extracted_values': {
                'tumor_size_cm': tumor_size,
                'isup_grade': isup_grade,
                'necrosis_present': necrosis,
                'pt_stage': pt_stage,
                'pn_stage': pn_stage
            }
        }

    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='2018 Leibovich Model for Renal Cell Carcinoma (RCC)'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier'
    )
    parser.add_argument(
        '--isup_grade',
        type=int,
        required=False,
        default=None,
        choices=[1, 2, 3, 4],
        help='ISUP/WHO grade (1-4). Used as fallback if not found in EHR. Fuhrman grade III = ISUP grade 3.'
    )
    parser.add_argument(
        '--ecog_ps',
        type=int,
        required=False,
        default=1,
        choices=[0, 1, 2, 3, 4],
        help='ECOG Performance Status (0-4). Default: 1. Used for IMDC if metastatic disease detected.'
    )
    parser.add_argument(
        '--time_dx_to_tx_lt_1yr',
        type=str,
        required=False,
        default='true',
        choices=['true', 'false'],
        help='Time from diagnosis to systemic treatment < 1 year. Default: true. Used for IMDC if metastatic.'
    )
    args = parser.parse_args()
    time_lt_1yr = args.time_dx_to_tx_lt_1yr.lower() == 'true'
    asyncio.run(main(args.patient_id, args.isup_grade, args.ecog_ps, time_lt_1yr))
