import os
import sys
import argparse
import asyncio
import json
import re
from datetime import datetime
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP SQL result into a list of row dicts."""
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            return first['result']
    return data


WORD_TO_NUM = {
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
    'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
    'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14,
    'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18,
    'nineteen': 19, 'twenty': 20
}


def infer_kps(clinical_context):
    """Infer KPS from clinical context when not explicitly documented."""
    context = clinical_context.lower()

    if any(kw in context for kw in ['moribund', 'comatose', 'unresponsive', 'vegetative']):
        return 20
    if any(kw in context for kw in ['bedbound', 'bedridden', 'totally dependent']):
        return 30
    if any(kw in context for kw in ['confined to bed', 'mostly in bed', 'considerable assistance',
                                     'limited self-care']):
        return 40
    if any(kw in context for kw in ['requires assistance', 'needs help', 'considerable help',
                                     'unable to work', 'limited activity']):
        return 50
    if any(kw in context for kw in ['able to ambulate', 'some assistance',
                                     'cares for self', 'normal activity with effort']):
        return 70
    if any(kw in context for kw in ['normal activity', 'minor symptoms', 'independent']):
        return 80
    if any(kw in context for kw in ['fully active', 'no symptoms', 'asymptomatic']):
        return 100
    return 60


def calculate_nsclc_gpa(age, kps, extracranial_mets, num_brain_mets):
    """Calculate NSCLC-specific GPA (Sperduto et al., JCO 2012).

    Scoring:
    - Age: <60 = 1.0, >=60 = 0.0
    - KPS: 90-100 = 2.0, 70-80 = 1.0, 50-60 = 0.5, <50 = 0.0
    - Extracranial mets: absent = 1.0, present = 0.0
    - Number of brain mets: 1 = 1.0, 2-3 = 0.5, >=4 = 0.0
    """
    age_points = 1.0 if age < 60 else 0.0

    if kps >= 90:
        kps_points = 2.0
    elif kps >= 70:
        kps_points = 1.0
    elif kps >= 50:
        kps_points = 0.5
    else:
        kps_points = 0.0

    ecm_points = 1.0 if not extracranial_mets else 0.0

    if num_brain_mets == 1:
        mets_points = 1.0
    elif num_brain_mets <= 3:
        mets_points = 0.5
    else:
        mets_points = 0.0

    total_gpa = age_points + kps_points + ecm_points + mets_points

    if total_gpa >= 3.5:
        median_survival = "~14.8 months"
    elif total_gpa >= 3.0:
        median_survival = "~9.7 months"
    elif total_gpa >= 2.5:
        median_survival = "~7.7 months"
    elif total_gpa >= 2.0:
        median_survival = "~6.5 months"
    elif total_gpa >= 1.5:
        median_survival = "~4.9 months"
    elif total_gpa >= 1.0:
        median_survival = "~3.4 months"
    elif total_gpa >= 0.5:
        median_survival = "~2.8 months"
    else:
        median_survival = "~1.1 months"

    return total_gpa, median_survival, {
        'age_points': age_points,
        'kps_points': kps_points,
        'ecm_points': ecm_points,
        'mets_points': mets_points
    }


def calculate_rcc_gpa(age, kps, extracranial_mets, num_brain_mets):
    """Calculate Renal Cell Carcinoma-specific GPA (Sperduto et al., JCO 2012).

    Scoring:
    - Age: <60 = 1.0, >=60 = 0.5
    - KPS: 90-100 = 1.0, 70-80 = 0.5, <70 = 0.0
    - Number of brain mets: 1 = 1.0, 2-3 = 0.5, >=4 = 0.0
    - Extracranial mets: absent = 1.0, present = 0.5
    """
    age_points = 1.0 if age < 60 else 0.5

    if kps >= 90:
        kps_points = 1.0
    elif kps >= 70:
        kps_points = 0.5
    else:
        kps_points = 0.0

    if num_brain_mets == 1:
        mets_points = 1.0
    elif num_brain_mets <= 3:
        mets_points = 0.5
    else:
        mets_points = 0.0

    ecm_points = 1.0 if not extracranial_mets else 0.5

    total_gpa = age_points + kps_points + ecm_points + mets_points

    if total_gpa >= 3.5:
        median_survival = "~14.0 months"
    elif total_gpa >= 3.0:
        median_survival = "~11.3 months"
    elif total_gpa >= 2.5:
        median_survival = "~8.8 months"
    elif total_gpa >= 2.0:
        median_survival = "~6.6 months"
    elif total_gpa >= 1.5:
        median_survival = "~4.9 months"
    elif total_gpa >= 1.0:
        median_survival = "~3.4 months"
    else:
        median_survival = "~2.2 months"

    return total_gpa, median_survival, {
        'age_points': age_points,
        'kps_points': kps_points,
        'ecm_points': ecm_points,
        'mets_points': mets_points
    }


def calculate_breast_gpa(age, kps, extracranial_mets, num_brain_mets, is_her2_positive=False, has_visceral_mets=False):
    """Calculate Breast Cancer-specific GPA (Sperduto et al., JCO 2012).

    Scoring:
    - KPS: 90-100 = 1.0, 70-80 = 0.5, <70 = 0.0
    - Number of brain mets: 1 = 1.0, 2-3 = 0.5, >=4 = 0.0
    - Age: <55 = 1.0, >=55 = 0.5
    - Extracranial disease control: controlled (no visceral mets) = 1.0, uncontrolled (visceral mets) = 0.5
    """
    kps_points = 1.0 if kps >= 90 else (0.5 if kps >= 70 else 0.0)

    if num_brain_mets == 1:
        mets_points = 1.0
    elif num_brain_mets <= 3:
        mets_points = 0.5
    else:
        mets_points = 0.0

    age_points = 1.0 if age < 55 else 0.5

    # Extracranial disease control: bone-only/non-visceral mets count as controlled (1.0)
    # Visceral metastases count as uncontrolled (0.5)
    if not extracranial_mets:
        ecm_points = 1.0  # No extracranial mets = controlled
    elif has_visceral_mets:
        ecm_points = 0.5  # Visceral mets = uncontrolled
    else:
        ecm_points = 1.0  # Non-visceral (bone-only) mets = controlled

    total_gpa = kps_points + mets_points + age_points + ecm_points

    if total_gpa >= 3.5:
        median_survival = "~25 months"
    elif total_gpa >= 3.0:
        median_survival = "~18 months"
    elif total_gpa >= 2.5:
        median_survival = "~13 months"
    elif total_gpa >= 2.0:
        median_survival = "~8 months"
    elif total_gpa >= 1.5:
        median_survival = "~5 months"
    else:
        median_survival = "~3 months"

    return total_gpa, median_survival, {
        'kps_points': kps_points,
        'mets_points': mets_points,
        'age_points': age_points,
        'ecm_points': ecm_points
    }


def parse_brain_lesion_count(combined_text):
    """Parse brain lesion count from combined exam text, handling both
    digit-form and word-form numbers."""
    combined = combined_text.lower()

    # Priority 1: Try "total" followed by word number (e.g., "total seven",
    # "total intracranial metastases now seven")
    total_word_match = re.search(
        r'total\s+(?:intracranial\s+)?(?:metastas\w*\s+)?(?:enhancing\s+)?(?:lesions?\s+)?(?:now\s+)?('
        + '|'.join(WORD_TO_NUM.keys()) + r')',
        combined
    )
    if total_word_match:
        return WORD_TO_NUM[total_word_match.group(1)]

    # Priority 2: Try "total" followed by digit within 30 chars (restrictive)
    total_digit_match = re.search(r'total\s{1,3}(\d+)', combined)
    if total_digit_match:
        return int(total_digit_match.group(1))

    # Priority 3: Try word number near lesion/metastasis keywords (e.g., "six new")
    word_lesion_pattern = re.search(
        r'(' + '|'.join(WORD_TO_NUM.keys()) + r')\s+(?:new\s+)?(?:brain\s+)?(?:lesion|metastas|nodule|focus|enhancing)',
        combined
    )
    if word_lesion_pattern:
        return WORD_TO_NUM[word_lesion_pattern.group(1)]

    # Priority 4: Digit number near lesion/metastasis keywords
    lesion_patterns = re.findall(
        r'(\d+)\s*(?:new\s+)?(?:enhancing\s+)?(?:lesion|metastas|nodule|focus)',
        combined
    )
    if lesion_patterns:
        return int(lesion_patterns[0])

    # Priority 5: Check for other word-based counts
    if 'single' in combined or ('one' in combined and 'lesion' in combined):
        return 1
    if any(kw in combined for kw in ['multiple', 'numerous', 'several']):
        return 4  # >=4

    return None


async def main(patient_id: str, kps_override: int = None):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Step 1: Query patient demographics and diagnostic records
    sql_query = f"""
    SELECT
        p.patient_id,
        p.gender,
        p.birth_date,
        d.diagnosis_name,
        d.diagnosis_code
    FROM patient_information p
    LEFT JOIN diagnostic_record d ON p.patient_id = d.patient_id
    WHERE p.patient_id = '{patient_id}'
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    rows = parse_mcp_result(result)
    if not rows:
        print(f"No patient found with ID: {patient_id}")
        await manager.cleanup()
        return

    # Detect tumor type from diagnostic records
    diagnosis_names = []
    tumor_type = "unknown"
    is_her2_positive = False
    has_extracranial_mets_diag = False
    has_visceral_mets_diag = False

    for row in rows:
        if row.get('diagnosis_name'):
            diag = row['diagnosis_name'].lower()
            diagnosis_names.append(row['diagnosis_name'])

            # Skip secondary/metastatic neoplasm diagnoses for primary tumor type
            is_secondary = any(kw in diag for kw in ['secondary malignant', 'metastatic malignant',
                                                     'metastatic neoplasm', 'secondary neoplasm'])

            if is_secondary:
                # Don't override primary tumor type with metastatic diagnoses
                if tumor_type == "unknown" and any(kw in diag for kw in ['lung', 'pulmonary']):
                    pass  # Don't assume lung metastasis = NSCLC primary
                elif any(kw in diag for kw in ['renal cell', 'kidney']) and tumor_type == "unknown":
                    tumor_type = "renal"
                elif any(kw in diag for kw in ['breast']) and tumor_type == "unknown":
                    tumor_type = "breast"
                elif any(kw in diag for kw in ['melanoma']) and tumor_type == "unknown":
                    tumor_type = "melanoma"
            elif any(kw in diag for kw in ['non-small cell lung', 'non–small cell lung',
                                          'non–small cell lung', 'nsclc',
                                          'adenocarcinoma of lung', 'lung adenocarcinoma',
                                          'squamous cell lung', 'lung squamous']):
                tumor_type = "nsclc"
            elif any(kw in diag for kw in ['small cell lung', 'sclc']) and tumor_type != "nsclc":
                tumor_type = "sclc"
            elif any(kw in diag for kw in ['breast cancer', 'breast carcinoma', 'breast neoplasm']):
                tumor_type = "breast"
            elif 'melanoma' in diag:
                tumor_type = "melanoma"
            elif any(kw in diag for kw in ['renal cell', 'kidney cancer']):
                tumor_type = "renal"
            elif any(kw in diag for kw in ['gastrointestinal', 'colon cancer', 'rectal cancer',
                                            'esophageal', 'gastric cancer', 'pancreatic cancer']):
                tumor_type = "gi"
            elif any(kw in diag for kw in ['malignant neoplasm of lung', 'lung cancer', 'lung neoplasm']):
                tumor_type = "nsclc"

            if re.search(r'her2[\s\-]*(?:positive|\+)', diag) and not re.search(r'her2[\s\-]*negative', diag):
                is_her2_positive = True

            # Detect extracranial metastases from diagnostic records
            if any(kw in diag for kw in ['metastat', 'metastases', 'metastasis']):
                if 'brain' not in diag and 'intracranial' not in diag and 'cerebral' not in diag:
                    has_extracranial_mets_diag = True
                    # Detect visceral metastases from diagnostic records
                    if any(kw in diag for kw in ['liver', 'hepatic', 'lung', 'pulmonary',
                                                  'adrenal', 'visceral']):
                        has_visceral_mets_diag = True

    # Step 2: Query examination reports for brain imaging details
    exam_sql = f"""
    SELECT
        exam_site,
        exam_findings,
        exam_conclusion,
        summary_note,
        medical_history,
        patient_age,
        intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_sql}
    )

    exam_rows = parse_mcp_result(exam_result)

    # Parse examination data
    patient_age = None
    brain_lesion_count = None
    has_extracranial_mets = False
    has_visceral_mets = False
    clinical_context = ""

    for row in exam_rows:
        if row.get('patient_age') and patient_age is None:
            patient_age = row['patient_age']

        for field in ['exam_findings', 'exam_conclusion', 'summary_note', 'medical_history', 'intact_exam_report']:
            if row.get(field):
                clinical_context += " " + row[field]

        exam_site = (row.get('exam_site') or '').lower()
        if 'brain' in exam_site or 'head' in exam_site or 'cranial' in exam_site:
            findings = (row.get('exam_findings') or '').lower()
            conclusion = (row.get('exam_conclusion') or '').lower()
            summary = (row.get('summary_note') or '').lower()
            intact = (row.get('intact_exam_report') or '').lower()
            combined = findings + ' ' + conclusion + ' ' + summary + ' ' + intact

            if brain_lesion_count is None:
                brain_lesion_count = parse_brain_lesion_count(combined)

        med_hist = (row.get('medical_history') or '').lower()
        findings = (row.get('exam_findings') or '').lower()
        conclusion = (row.get('exam_conclusion') or '').lower()
        summary = (row.get('summary_note') or '').lower()
        all_text = med_hist + ' ' + findings + ' ' + conclusion + ' ' + summary

        # Detect extracranial metastases
        if any(kw in all_text for kw in ['extracranial metastas', 'extracranial metastat',
                                          'extracranial disease',
                                          'systemic metastas', 'visceral metastas',
                                          'bone metastas', 'bone metastat',
                                          'vertebral metastas', 'vertebral metastat',
                                          'spinal metastas', 'spinal metastat',
                                          'liver metastas', 'liver metastat',
                                          'lung metastas', 'lung metastat',
                                          'hepatic metastas', 'hepatic metastat']):
            has_extracranial_mets = True
        if any(kw in all_text for kw in ['no extracranial', 'no systemic metastas',
                                          'no visceral metastas', 'no other metastas']):
            has_extracranial_mets = False

        # Detect visceral metastases (lung, liver, adrenal, etc. - NOT bone)
        if any(kw in all_text for kw in ['liver metastat', 'hepatic metastat', 'lung metastat',
                                          'pulmonary metastat', 'adrenal metastat',
                                          'visceral metastas']):
            has_visceral_mets = True

    # Merge diagnostic records and examination findings for extracranial/visceral mets
    has_extracranial_mets = has_extracranial_mets or has_extracranial_mets_diag
    has_visceral_mets = has_visceral_mets or has_visceral_mets_diag

    # Step 3: Infer KPS from clinical context (or use override)
    if kps_override is not None:
        kps = kps_override
    else:
        kps = infer_kps(clinical_context)

    # Step 4: Ensure we have all required values
    if patient_age is None:
        birth_date = rows[0].get('birth_date') if rows else None
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, '%Y-%m-%d').date()
            patient_age = (datetime.now().date() - birth_date).days // 365
        else:
            patient_age = 65

    patient_age_int = int(patient_age) if not isinstance(patient_age, int) else patient_age

    if brain_lesion_count is None:
        brain_lesion_count = 4

    # Step 5: Calculate GPA based on tumor type
    if tumor_type == "nsclc":
        total_gpa, median_survival, points = calculate_nsclc_gpa(
            patient_age_int, kps, has_extracranial_mets, brain_lesion_count
        )
        tumor_label = "Non-Small Cell Lung Cancer"
    elif tumor_type == "breast":
        total_gpa, median_survival, points = calculate_breast_gpa(
            patient_age_int, kps, has_extracranial_mets, brain_lesion_count, is_her2_positive, has_visceral_mets
        )
        tumor_label = f"{'HER2-positive ' if is_her2_positive else ''}Breast Cancer"
    elif tumor_type == "renal":
        total_gpa, median_survival, points = calculate_rcc_gpa(
            patient_age_int, kps, has_extracranial_mets, brain_lesion_count
        )
        tumor_label = "Renal Cell Carcinoma"
    elif tumor_type == "sclc":
        total_gpa, median_survival, points = calculate_nsclc_gpa(
            patient_age_int, kps, has_extracranial_mets, brain_lesion_count
        )
        tumor_label = "Small Cell Lung Cancer"
    else:
        total_gpa, median_survival, points = calculate_nsclc_gpa(
            patient_age_int, kps, has_extracranial_mets, brain_lesion_count
        )
        tumor_label = "Unknown (NSCLC scoring applied)"

    # Output results
    print("=" * 60)
    print("Brain Metastases Prognostic Index (DS-GPA)")
    print("=" * 60)
    print(f"Patient ID:                {patient_id}")
    print(f"Tumor Type:                {tumor_label}")
    print(f"Age:                       {patient_age_int} (points: {points.get('age_points', 'N/A')})")
    print(f"KPS:                       {kps} (points: {points.get('kps_points', 'N/A')})")
    print(f"Number of Brain Lesions:   {brain_lesion_count} (points: {points.get('mets_points', 'N/A')})")
    if tumor_type == "breast":
        ecm_status = 'Controlled (no visceral mets)' if not has_visceral_mets else 'Uncontrolled (visceral mets present)'
    else:
        ecm_status = 'Present' if has_extracranial_mets else 'Absent'
    print(f"Extracranial Disease:      {ecm_status} (points: {points.get('ecm_points', 'N/A')})")
    print("-" * 60)
    print(f"Total GPA Score:           {total_gpa:.1f}")
    print(f"Estimated Median Survival: {median_survival}")
    print("=" * 60)

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Brain Metastases Prognostic Index (DS-GPA)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    parser.add_argument("--kps", type=int, default=None, help="Override KPS value if clinically determined (e.g., 70)")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id, args.kps))