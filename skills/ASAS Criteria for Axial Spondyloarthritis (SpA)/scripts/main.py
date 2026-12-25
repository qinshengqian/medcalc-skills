#!/usr/bin/env python3
"""
ASAS Criteria for Axial Spondyloarthritis (SpA) Calculator

Classifies axial spondyloarthritis according to Assessment of Spondyloarthritis
International Society (ASAS) criteria.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        sql = """
        SELECT jsonb_build_object(
            'patient', to_jsonb(p) - 'is_valid' - 'create_time' - 'update_time'
                - 'medical_institution_code' - 'campus_name' - 'operator_id' - 'operator_name',
            'labs', (
                SELECT jsonb_agg(to_jsonb(l) - 'is_valid' - 'create_time' - 'update_time'
                    - 'medical_institution_code' - 'campus_name' - 'operator_id' - 'operator_name'
                    ORDER BY l.report_time DESC)
                FROM laboratory_result l
                WHERE l.patient_id = p.patient_id
            ),
            'exams', (
                SELECT jsonb_agg(to_jsonb(e) - 'is_valid' - 'create_time' - 'update_time'
                    - 'medical_institution_code' - 'campus_name' - 'operator_id' - 'operator_name'
                    ORDER BY e.report_time DESC)
                FROM examination_report e
                WHERE e.patient_id = p.patient_id
            ),
            'diagnoses', (
                SELECT jsonb_agg(to_jsonb(d) - 'is_valid' - 'create_time' - 'update_time'
                    - 'medical_institution_code' - 'campus_name' - 'operator_id' - 'operator_name'
                    ORDER BY d.diagnosis_time DESC)
                FROM diagnostic_record d
                WHERE d.patient_id = p.patient_id
            ),
            'visits', (
                SELECT jsonb_agg(to_jsonb(v) - 'is_valid' - 'create_time' - 'update_time'
                    - 'medical_institution_code' - 'campus_name' - 'operator_id' - 'operator_name'
                    ORDER BY v.admission_time DESC)
                FROM visit_inpatient v
                WHERE v.patient_id = p.patient_id
            ),
            'admission_records', (
                SELECT jsonb_agg(to_jsonb(a) - 'is_valid' - 'create_time' - 'update_time'
                    - 'medical_institution_code' - 'campus_name' - 'operator_id' - 'operator_name'
                    - 'creator_name'
                    ORDER BY a.record_time DESC)
                FROM admission_record a
                WHERE a.patient_id = p.patient_id
            )
        )
        FROM patient_information p
        WHERE p.patient_id = :patient_id;
        """.replace(':patient_id', f"'{patient_id}'")

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )

        result_str = str(result)
        data = json.loads(result_str)

        if isinstance(data, list) and len(data) > 0:
            first_row = data[0]
            if isinstance(first_row, dict) and 'result' in first_row:
                inner_result = first_row['result']
                if isinstance(inner_result, list) and len(inner_result) > 0:
                    inner_first = inner_result[0]
                    if isinstance(inner_first, dict) and 'jsonb_build_object' in inner_first:
                        obj_str = inner_first['jsonb_build_object']
                        if isinstance(obj_str, str):
                            return json.loads(obj_str)
                        else:
                            return obj_str
                    return inner_first
                return inner_result
            if 'jsonb_build_object' in first_row:
                obj_str = first_row['jsonb_build_object']
                if isinstance(obj_str, str):
                    return json.loads(obj_str)
                return obj_str
            return first_row
        elif isinstance(data, dict):
            if 'jsonb_build_object' in data:
                obj_str = data['jsonb_build_object']
                if isinstance(obj_str, str):
                    return json.loads(obj_str)
                return obj_str
            return data

        print(f"Could not parse data from result")
        return {}

    finally:
        await manager.cleanup()


def get_all_clinical_texts(data: dict) -> list:
    """Collect all clinical text sources from patient data for feature extraction."""
    texts = []
    exams = data.get('exams', []) or []
    diagnoses = data.get('diagnoses', []) or []
    admissions = data.get('admission_records', []) or []

    for exam in exams:
        for field in ['medical_history', 'clinic_diag_name', 'exam_findings', 'exam_conclusion']:
            val = (exam.get(field) or '').lower()
            if val:
                texts.append({'text': val, 'source': 'exam', 'field': field, 'record': exam})

    for diag in diagnoses:
        diag_name = (diag.get('diagnosis_name') or '').lower()
        if diag_name:
            texts.append({'text': diag_name, 'source': 'diagnosis', 'field': 'diagnosis_name', 'record': diag})

    for adm in admissions:
        for field in ['present_illness', 'document_content', 'chief_complaints',
                      'past_medical_history', 'family_history', 'physical_examination',
                      'accessory_examination', 'admission_diagnosis', 'initial_diagnosis']:
            val = (adm.get(field) or '').lower()
            if val:
                texts.append({'text': val, 'source': 'admission', 'field': field, 'record': adm})

    return texts


def extract_spa_features(data: dict) -> tuple:
    """Extract SpA features from patient data."""
    features = []
    labs = data.get('labs', []) or []
    texts = get_all_clinical_texts(data)

    # 1. Inflammatory back pain
    ibp_keywords = ['inflammatory back pain', 'inflammatory spine', 'spondyloarthr', 'sacroiliit']
    ibp_negation_keywords = ['no inflammatory back pain', 'not inflammatory']
    for item in texts:
        text = item['text']
        is_negated = any(neg_kw in text for neg_kw in ibp_negation_keywords)
        if not is_negated:
            for kw in ibp_keywords:
                if kw in text:
                    if 'Inflammatory back pain' not in features:
                        features.append('Inflammatory back pain')
                    break
            if 'Inflammatory back pain' in features:
                break

    # 2. Arthritis (peripheral) - must be actual peripheral arthritis, not just spondyloarthritis
    arthritis_keywords = ['peripheral arthritis', 'peripheral arthropath', 'joint pain', 'joint swell',
                          'synovitis', 'knee arthritis', 'hip arthritis', 'ankle arthritis']
    arthritis_negation = ['no arthritis', 'no synovitis', 'no peripheral synovitis', 'no peripheral arthritis',
                          'no joint swell', 'no synovitis in peripheral']
    for item in texts:
        text = item['text']
        is_negated = any(neg in text for neg in arthritis_negation)
        if not is_negated:
            for kw in arthritis_keywords:
                if kw in text:
                    if 'Arthritis' not in features:
                        features.append('Arthritis')
                    break
        if 'Arthritis' in features:
            break

    # 3. Enthesitis (heel)
    enthesitis_keywords = ['enthesitis', 'achilles', 'plantar fasci']
    for item in texts:
        text = item['text']
        for kw in enthesitis_keywords:
            if kw in text:
                if 'Enthesitis (heel)' not in features:
                    features.append('Enthesitis (heel)')
                break
        if 'Enthesitis (heel)' in features:
            break

    # 4. Uveitis (anterior)
    uveitis_keywords = ['uveitis', 'iritis', 'eye inflam']
    uveitis_negation_patterns = ['no uveitis', 'no history of uveitis', 'no iritis', 'denies uveitis', 'without uveitis']
    for item in texts:
        text = item['text']
        is_negated = any(neg in text for neg in uveitis_negation_patterns)
        if not is_negated:
            for kw in uveitis_keywords:
                if kw in text:
                    if 'Uveitis (anterior)' not in features:
                        features.append('Uveitis (anterior)')
                    break
            if 'Uveitis (anterior)' in features:
                break

    # 5. Dactylitis
    dactylitis_keywords = ['dactylitis', 'sausage digit', 'sausage finger', 'sausage toe']
    dactylitis_negation = ['no dactylitis', 'without dactylitis', 'absence of dactylitis', 'no sausage']
    for item in texts:
        text = item['text']
        # Check negation - both exact patterns and broader 'no ... or dactylitis' pattern
        is_negated = any(neg in text for neg in dactylitis_negation)
        if not is_negated:
            # Check for broader negation: 'no' within 5 words before 'dactylitis'
            for kw in dactylitis_keywords:
                if kw in text:
                    # Find position of keyword and check if 'no' appears shortly before it
                    kw_pos = text.find(kw)
                    preceding_text = text[max(0, kw_pos-40):kw_pos]
                    if re.search(r'\bno\b.{0,30}(?:or\s+)?' + re.escape(kw), text[max(0, kw_pos-40):kw_pos+len(kw)]):
                        is_negated = True
                        break
        if not is_negated:
            for kw in dactylitis_keywords:
                if kw in text:
                    if 'Dactylitis' not in features:
                        features.append('Dactylitis')
                    break
        if 'Dactylitis' in features:
            break

    # 6. Psoriasis
    psoriasis_keywords = ['psoriasis', 'psoriatic']
    psoriasis_negation = ['no psoriasis', 'no psoriatic', 'without psoriasis', 'no psoriatic lesions',
                          'without psoriatic lesions', 'skin without psoriatic']
    for item in texts:
        text = item['text']
        is_negated = any(neg in text for neg in psoriasis_negation)
        if not is_negated:
            for kw in psoriasis_keywords:
                if kw in text:
                    if 'Psoriasis' not in features:
                        features.append('Psoriasis')
                    break
        if 'Psoriasis' in features:
            break

    # 7. Crohn's disease / Ulcerative colitis (IBD)
    ibd_keywords = ['crohn', 'ulcerative colitis', 'inflammatory bowel', 'ibd']
    for item in texts:
        text = item['text']
        for kw in ibd_keywords:
            if kw in text:
                if 'Inflammatory bowel disease' not in features:
                    features.append('Inflammatory bowel disease')
                break
        if 'Inflammatory bowel disease' in features:
            break

    # 8. Good response to NSAIDs
    nsaid_response_keywords = ['improvement with nsaid', 'responds to nsaid', 'good response to nsaid',
                               'responded to nsaid', 'improvement with ibuprofen',
                               'improved with nsaid', 'marked improvement',
                               'relief from nsaid', 'relief from ibuprofen',
                               'improvement within', 'better with nsaid', 'decent relief']
    nsaid_negation = ['no improvement', 'no response', 'failed nsaid']
    for item in texts:
        text = item['text']
        is_negated = any(neg in text for neg in nsaid_negation)
        if not is_negated:
            for kw in nsaid_response_keywords:
                if kw in text:
                    if 'Good response to NSAIDs' not in features:
                        features.append('Good response to NSAIDs')
                    break
            if 'Good response to NSAIDs' in features:
                break
    # Also check for NSAID usage with improvement context
    for item in texts:
        text = item['text']
        if 'Good response to NSAIDs' not in features:
            has_nsaid = any(kw in text for kw in ['nsaid', 'ibuprofen', 'naproxen', 'diclofenac', 'celecoxib', 'indomethacin'])
            has_improvement = any(kw in text for kw in ['improvement', 'improved', 'relief', 'respond', 'better'])
            if has_nsaid and has_improvement:
                features.append('Good response to NSAIDs')
                break

    # 9. Family history of SpA
    family_keywords = ['family history', 'father', 'mother', 'sibling', 'family hx', 'fh:']
    sp_family_keywords = ['ankylosing spondylitis', 'spondyloarthr', 'psoriasis', 'ibd',
                          'uveitis', 'sacroiliit', 'inflammatory bowel']
    for item in texts:
        text = item['text']
        has_family = any(kw in text for kw in family_keywords)
        has_sp_condition = any(kw in text for kw in sp_family_keywords)
        if has_family and has_sp_condition:
            if 'Family history of SpA' not in features:
                features.append('Family history of SpA')
            break

    # 10. Elevated CRP
    for lab in labs:
        test_name = (lab.get('test_item_name') or '').lower()
        abnormal = lab.get('abnormal_flag')
        if 'crp' in test_name or 'c-reactive' in test_name or 'c reactive' in test_name:
            if abnormal == 'H':
                if 'Elevated CRP' not in features:
                    features.append('Elevated CRP')
                break

    # 11. HLA-B27 positive
    hla_b27_positive = False
    for lab in labs:
        test_name = (lab.get('test_item_name') or '').lower()
        test_result = (lab.get('test_result') or '').lower()
        if 'hla-b27' in test_name or 'hla b27' in test_name:
            if 'positive' in test_result or test_result == 'pos':
                hla_b27_positive = True
                break

    return features, hla_b27_positive


def check_sacroiliitis_on_imaging(exams: list) -> dict:
    """Check for sacroiliitis on imaging (MRI or X-ray)."""
    imaging_result = {
        'sacroiliitis_on_mri': False,
        'sacroiliitis_on_xray': False,
        'sacroiliitis_details': []
    }

    for exam in exams:
        exam_method = (exam.get('exam_method') or '').lower()
        exam_site = (exam.get('exam_site') or '').lower()
        exam_conclusion = (exam.get('exam_conclusion') or '').lower()
        exam_findings = (exam.get('exam_findings') or '').lower()
        exam_item = (exam.get('exam_item_name') or '').lower()

        is_si_imaging = ('sacroiliac' in exam_site or 'si joint' in exam_site or
                        'sacroiliac' in exam_item or 'si joint' in exam_item)

        is_mri = ('mri' in exam_method or 'magnetic resonance' in exam_method or
                  'mri' in exam_item or 'stir' in exam_method)

        is_xray = ('x-ray' in exam_method or 'radiograph' in exam_method or
                   'x-ray' in exam_item or 'radiograph' in exam_item or
                   'plain' in exam_method)

        negation_patterns = ['no definite', 'no evidence', 'no radiographic',
                             'no sacroiliitis', 'not seen', 'absent', 'non-diagnostic']
        has_negation = any(neg in exam_conclusion for neg in negation_patterns)

        if is_si_imaging or (is_mri and 'sacroiliit' in exam_conclusion):
            if is_mri:
                if ('sacroiliit' in exam_conclusion or 'bone marrow edema' in exam_findings) and not has_negation:
                    imaging_result['sacroiliitis_on_mri'] = True
                    imaging_result['sacroiliitis_details'].append({
                        'modality': 'MRI',
                        'findings': exam.get('exam_findings'),
                        'conclusion': exam.get('exam_conclusion')
                    })

            if is_xray:
                if 'sacroiliit' in exam_conclusion and not has_negation:
                    imaging_result['sacroiliitis_on_xray'] = True
                    imaging_result['sacroiliitis_details'].append({
                        'modality': 'X-ray',
                        'findings': exam.get('exam_findings'),
                        'conclusion': exam.get('exam_conclusion')
                    })

    # Also check any imaging that mentions sacroiliitis
    for exam in exams:
        exam_conclusion = (exam.get('exam_conclusion') or '').lower()
        exam_findings = (exam.get('exam_findings') or '').lower()
        negation_patterns = ['no definite', 'no evidence', 'no radiographic',
                             'no sacroiliitis', 'not seen', 'absent', 'non-diagnostic']
        has_negation = any(neg in exam_conclusion for neg in negation_patterns)
        if ('sacroiliit' in exam_conclusion or 'bone marrow edema' in exam_findings) and not has_negation:
            exam_method = (exam.get('exam_method') or '').lower()
            exam_item = (exam.get('exam_item_name') or '').lower()
            is_mri = ('mri' in exam_method or 'magnetic resonance' in exam_method or
                      'mri' in exam_item or 'stir' in exam_method)
            if is_mri and not imaging_result['sacroiliitis_on_mri']:
                imaging_result['sacroiliitis_on_mri'] = True
                imaging_result['sacroiliitis_details'].append({
                    'modality': 'MRI',
                    'findings': exam.get('exam_findings'),
                    'conclusion': exam.get('exam_conclusion')
                })

    return imaging_result


def extract_back_pain_duration(data: dict) -> int:
    """Extract back pain duration in months from patient data."""
    texts = get_all_clinical_texts(data)

    for item in texts:
        text = item['text']
        # Look for "X months" pattern first
        duration_match = re.search(r'(\d+)\s*months?', text)
        if duration_match:
            return int(duration_match.group(1))
        # Look for "for ~X years" or "for X years" pattern
        duration_match = re.search(r'for\s+~?(\d+)\s*years?', text)
        if duration_match:
            return int(duration_match.group(1)) * 12
        # Look for "X-year history" pattern
        duration_match = re.search(r'(\d+)[- ]year[- ]history', text)
        if duration_match:
            return int(duration_match.group(1)) * 12

    return None


def extract_age_at_onset(data: dict) -> int:
    """Extract or estimate age at onset of back pain from patient data."""
    texts = get_all_clinical_texts(data)
    exams = data.get('exams', []) or []
    admissions = data.get('admission_records', []) or []

    # Search for age at onset patterns in all collected texts
    for item in texts:
        text = item['text']
        # Look for "onset at age X" or "onset at X" pattern
        onset_match = re.search(r'onset\s+(?:at\s+)?(?:age\s+)?~?(\d+)', text)
        if onset_match:
            age = int(onset_match.group(1))
            if 0 < age < 100:
                return age
        # Look for "since age X" pattern
        onset_match = re.search(r'since\s+age\s+~?(\d+)', text)
        if onset_match:
            return int(onset_match.group(1))
        # Look for "beginning at age X" pattern
        onset_match = re.search(r'beginning\s+(?:at\s+)?age\s+~?(\d+)', text)
        if onset_match:
            return int(onset_match.group(1))
        # Look for "started at age X" pattern
        onset_match = re.search(r'started\s+(?:at\s+)?age\s+~?(\d+)', text)
        if onset_match:
            return int(onset_match.group(1))
        # Look for "onset before age X" pattern
        onset_match = re.search(r'onset\s+before\s+age\s+~?(\d+)', text)
        if onset_match:
            return int(onset_match.group(1)) - 1

    # Fallback: Calculate age at onset from current age and back pain duration
    back_pain_duration_months = extract_back_pain_duration(data)
    if back_pain_duration_months is not None:
        years_of_history = back_pain_duration_months / 12.0
        current_age = None
        for exam in exams:
            if exam.get('patient_age'):
                current_age = exam['patient_age']
                break
        if current_age is None:
            for adm in admissions:
                if adm.get('patient_age'):
                    current_age = adm['patient_age']
                    break
        if current_age is not None and current_age > years_of_history:
            return int(current_age - years_of_history)

    return None


def calculate_asas_criteria(data: dict) -> dict:
    """
    Apply ASAS classification criteria for axial spondyloarthritis.

    Returns:
        dict with classification results
    """
    # Step 1: Entry Criterion
    age_at_onset = extract_age_at_onset(data)
    back_pain_duration_months = extract_back_pain_duration(data)

    entry_criterion = (
        back_pain_duration_months is not None and back_pain_duration_months >= 3 and
        age_at_onset is not None and age_at_onset < 45
    )

    # Step 2: Extract SpA features and HLA-B27 status
    spa_features, hla_b27_positive = extract_spa_features(data)

    # Step 3: Check for sacroiliitis on imaging
    exams = data.get('exams', []) or []
    imaging_result = check_sacroiliitis_on_imaging(exams)
    sacroiliitis_present = (
        imaging_result['sacroiliitis_on_mri'] or
        imaging_result['sacroiliitis_on_xray']
    )

    # Step 4: Imaging Arm
    imaging_arm = sacroiliitis_present and len(spa_features) >= 1

    # Step 5: Clinical Arm
    clinical_arm = hla_b27_positive and len(spa_features) >= 2

    # Step 6: Final Classification
    asas_criteria_met = entry_criterion and (imaging_arm or clinical_arm)

    result = {
        'entry_criterion_met': entry_criterion,
        'entry_criterion_details': {
            'back_pain_duration_months': back_pain_duration_months,
            'age_at_onset': age_at_onset,
            'back_pain_gte_3_months': back_pain_duration_months >= 3 if back_pain_duration_months else None,
            'age_at_onset_lt_45': age_at_onset < 45 if age_at_onset is not None else None
        },
        'imaging_arm_met': imaging_arm,
        'imaging_arm_details': {
            'sacroiliitis_present': sacroiliitis_present,
            'sacroiliitis_on_mri': imaging_result['sacroiliitis_on_mri'],
            'sacroiliitis_on_xray': imaging_result['sacroiliitis_on_xray'],
            'spa_features_count': len(spa_features),
            'spa_features': spa_features
        },
        'clinical_arm_met': clinical_arm,
        'clinical_arm_details': {
            'hla_b27_positive': hla_b27_positive,
            'spa_features_count': len(spa_features),
            'spa_features': spa_features
        },
        'asas_criteria_met': asas_criteria_met,
        'classification_path': [],
        'spa_features_identified': spa_features,
        'imaging_details': imaging_result['sacroiliitis_details']
    }

    # Determine classification path
    if asas_criteria_met:
        if imaging_arm and clinical_arm:
            result['classification_path'] = [
                'Entry criterion met',
                'Imaging arm satisfied (sacroiliitis + >=1 SpA feature)',
                'Clinical arm satisfied (HLA-B27 + >=2 SpA features)'
            ]
        elif imaging_arm:
            result['classification_path'] = [
                'Entry criterion met',
                'Imaging arm satisfied (sacroiliitis + >=1 SpA feature)'
            ]
        elif clinical_arm:
            result['classification_path'] = [
                'Entry criterion met',
                'Clinical arm satisfied (HLA-B27 + >=2 SpA features)'
            ]
    else:
        reasons = []
        if not entry_criterion:
            reasons.append('Entry criterion not met (back pain >=3 months AND age at onset <45)')
        if not imaging_arm and not clinical_arm:
            reasons.append('Neither imaging arm nor clinical arm satisfied')
        result['classification_path'] = reasons

    return result


async def main_async(patient_id: str):
    """Main async function to run ASAS criteria calculation."""
    print("=" * 60)
    print("ASAS Criteria for Axial Spondyloarthritis (SpA)")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Query patient data
    data = await query_patient_data(patient_id)

    if not data:
        print(f"ERROR: No data found for patient_id: {patient_id}")
        return

    # Calculate ASAS criteria
    result = calculate_asas_criteria(data)

    # Output results
    print("\n--- ENTRY CRITERION ---")
    print(f"Back pain >= 3 months: {result['entry_criterion_details']['back_pain_gte_3_months']}")
    print(f"Age at onset < 45 years: {result['entry_criterion_details']['age_at_onset_lt_45']}")
    print(f"Entry criterion met: {result['entry_criterion_met']}")

    print("\n--- SpA FEATURES IDENTIFIED ---")
    for feature in result['spa_features_identified']:
        print(f"  - {feature}")
    print(f"Total SpA features: {len(result['spa_features_identified'])}")

    print("\n--- IMAGING ARM ---")
    print(f"Sacroiliitis on MRI: {result['imaging_arm_details']['sacroiliitis_on_mri']}")
    print(f"Sacroiliitis on X-ray: {result['imaging_arm_details']['sacroiliitis_on_xray']}")
    print(f"Imaging arm met: {result['imaging_arm_met']}")

    print("\n--- CLINICAL ARM ---")
    print(f"HLA-B27 positive: {result['clinical_arm_details']['hla_b27_positive']}")
    print(f"Clinical arm met: {result['clinical_arm_met']}")

    print("\n--- FINAL CLASSIFICATION ---")
    print(f"ASAS Criteria Met: {result['asas_criteria_met']}")
    for path in result['classification_path']:
        print(f"  -> {path}")

    print("\n" + "=" * 60)

    # Also output as JSON for programmatic use
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(
        description='ASAS Criteria for Axial Spondyloarthritis (SpA) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier in the EHR database'
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
