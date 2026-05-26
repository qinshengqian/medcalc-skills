import os
import re
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def get_patient_data(manager, patient_id):
    """Query the EHR database for patient clinical data needed for FRACTURE Index."""

    # Query patient demographics, vitals, exams, diagnoses, and admission records
    query = f"""
    SELECT jsonb_build_object(
        'patient', jsonb_build_object(
            'patient_id', p.patient_id,
            'gender', p.gender,
            'birth_date', p.birth_date
        ),
        'vitals', (
            SELECT jsonb_agg(jsonb_build_object(
                'weight', v.weight,
                'height', v.height,
                'measure_time', v.measure_time
            ) ORDER BY v.measure_time DESC)
            FROM vital_signs v
            WHERE v.patient_id = p.patient_id
        ),
        'exams', (
            SELECT jsonb_agg(jsonb_build_object(
                'exam_type', e.exam_type,
                'exam_findings', e.exam_findings,
                'exam_conclusion', e.exam_conclusion,
                'medical_history', e.medical_history,
                'intact_exam_report', e.intact_exam_report,
                'patient_age', e.patient_age
            ) ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'diagnoses', (
            SELECT jsonb_agg(jsonb_build_object(
                'diagnosis_name', d.diagnosis_name,
                'diagnosis_code', d.diagnosis_code,
                'main_flag', d.main_flag
            ) ORDER BY d.diagnosis_seq)
            FROM diagnostic_record d
            WHERE d.patient_id = p.patient_id
        ),
        'admissions', (
            SELECT jsonb_agg(jsonb_build_object(
                'past_medical_history', a.past_medical_history,
                'personal_history', a.personal_history,
                'family_history', a.family_history,
                'document_content', a.document_content,
                'physical_examination', a.physical_examination
            ) ORDER BY a.admission_time DESC)
            FROM admission_record a
            WHERE a.patient_id = p.patient_id
        )
    )
    FROM patient_information p
    WHERE p.patient_id = '{patient_id}';
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse the result - handle various nested formats
    result_str = result.result if hasattr(result, 'result') else str(result)
    parsed = json.loads(result_str)

    # Navigate the nested structure: [{sql_id, result: [{jsonb_build_object: "..."}]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and 'result' in first_item:
            inner = first_item['result']
            if isinstance(inner, list) and len(inner) > 0:
                inner_first = inner[0]
                if isinstance(inner_first, dict) and 'jsonb_build_object' in inner_first:
                    obj_val = inner_first['jsonb_build_object']
                    if isinstance(obj_val, str):
                        return json.loads(obj_val)
                    return obj_val
                return inner_first
            return inner
        if isinstance(first_item, dict) and 'jsonb_build_object' in first_item:
            obj_val = first_item['jsonb_build_object']
            if isinstance(obj_val, str):
                return json.loads(obj_val)
            return obj_val
        return first_item
    return parsed


def extract_clinical_params(data):
    """Extract FRACTURE Index parameters from patient data."""
    params = {
        'age': None,
        'weight_kg': None,
        'fracture_after_50': 'Unknown',
        'mother_hip_fracture': 'Unknown',
        'current_smoker': 'Unknown',
        'uses_arms_to_stand': 'Unknown',
        'total_hip_tscore': None
    }

    # Collect all text sources for clinical information extraction
    all_text = []

    # Extract from examination reports
    exams = data.get('exams') or []
    for exam in exams:
        if exam.get('patient_age'):
            params['age'] = exam['patient_age']
        if exam.get('medical_history'):
            all_text.append(exam['medical_history'].lower())
        if exam.get('exam_findings'):
            all_text.append(exam['exam_findings'].lower())
        if exam.get('intact_exam_report'):
            all_text.append(exam['intact_exam_report'].lower())

        # Extract T-score from DXA findings
        exam_type = (exam.get('exam_type') or '').lower()
        if 'dxa' in exam_type or 'densitometry' in exam_type:
            findings = exam.get('exam_findings', '') or ''
            if 'total hip t-score' in findings.lower():
                match = re.search(r'total hip t-score[:\s]*(-?\d+\.?\d*)', findings.lower())
                if match:
                    params['total_hip_tscore'] = float(match.group(1))

    # Extract from admission records
    admissions = data.get('admissions') or []
    for adm in admissions:
        for field in ['past_medical_history', 'personal_history', 'family_history',
                       'document_content', 'physical_examination']:
            val = adm.get(field)
            if val:
                all_text.append(val.lower())

    # Extract weight from vitals
    vitals = data.get('vitals') or []
    for vital in vitals:
        weight_str = vital.get('weight')
        if weight_str:
            try:
                params['weight_kg'] = float(weight_str)
            except (ValueError, TypeError):
                pass
            break

    combined_text = ' '.join(all_text)

    # Determine fracture after age 50
    # Check for explicit negation first - broader negation patterns
    negation_patterns = [
        r'no\s+(prior\s+)?(history\s+of\s+)?(fragility\s+|low-?impact\s+)?fracture',
        r'no\s+prior\s+low-?impact\s+fractures?',
        r'(no|without|denies|negative\s+for)\s+.{0,20}fracture',
    ]
    is_negated = False
    for pattern in negation_patterns:
        if re.search(pattern, combined_text):
            is_negated = True
            break

    if is_negated:
        params['fracture_after_50'] = 'No'
    elif 'fracture' in combined_text:
        # Check for affirmative fracture history patterns
        # Exclude mentions tied to family/maternal history
        fracture_patterns = [
            r'personal\s+(history\s+of\s+)?fracture',
            r'sustained\s+a\s+fracture',
            r'previous\s+fracture',
            r'low-?impact\s+fracture',
            r'fragility\s+fracture',
        ]
        for pattern in fracture_patterns:
            if re.search(pattern, combined_text):
                params['fracture_after_50'] = 'Yes'
                break
        # Also check for 'prior fracture' not followed by family/maternal context
        prior_frac_match = re.search(r'prior\s+([\w-]+\s+)?fracture', combined_text)
        if prior_frac_match and params['fracture_after_50'] == 'Unknown':
            start = max(0, prior_frac_match.start() - 30)
            context = combined_text[start:prior_frac_match.start()]
            if not re.search(r'\b(no|without|denies|negative)\b', context):
                # Make sure it's not about family/maternal history
                if not re.search(r'(maternal|mother|family)\s', context):
                    params['fracture_after_50'] = 'Yes'
        # If still unknown, do NOT default to Yes since fracture mentions
        # often refer to family history, imaging findings, or diagnoses
        # that are not the patient's prior personal fracture history

    # Determine smoking status
    if re.search(r'non-?smoker|never smoker|does not smoke|no (history of )?smoking', combined_text):
        params['current_smoker'] = 'No'
    elif re.search(r'\b(current |active )?smoker|\bsmoking\b', combined_text):
        # Check it's not in a negation context
        neg_smoke = re.search(r'(no|not|never|denies)\s+.{0,15}(smoker|smoking)', combined_text)
        if neg_smoke:
            params['current_smoker'] = 'No'
        else:
            params['current_smoker'] = 'Yes'

    # Determine mother's hip fracture history
    # Check for explicit negation of maternal hip fracture
    if re.search(r'no\s+maternal\s+(history\s+of\s+)?hip\s+fracture', combined_text):
        params['mother_hip_fracture'] = 'No'
    elif re.search(r'no\s+(family|maternal)\s+history\s+of\s+hip\s+fracture', combined_text):
        params['mother_hip_fracture'] = 'No'
    elif ('mother' in combined_text or 'maternal' in combined_text) and 'hip fracture' in combined_text:
        # Check if negated
        neg_mother = re.search(r'(no|without|denies)\s+.{0,30}(mother|maternal).{0,20}hip\s+fracture', combined_text)
        if neg_mother:
            params['mother_hip_fracture'] = 'No'
        else:
            params['mother_hip_fracture'] = 'Yes'
    elif 'family history' in combined_text:
        # Check for general negation of relevant family history
        neg_fh = re.search(r'no\s+(known\s+)?family\s+history', combined_text)
        if neg_fh:
            params['mother_hip_fracture'] = 'Unknown'

    # Determine functional status - use of arms to stand
    if re.search(r'us(e|es|ing)\s+arms?\s+to\s+(stand|rise|get\s+up)', combined_text):
        params['uses_arms_to_stand'] = 'Yes'
    elif re.search(r'able\s+to\s+rise|without\s+using\s+arms|independen', combined_text):
        params['uses_arms_to_stand'] = 'No'

    return params


def calculate_fracture_index(params):
    """Calculate the FRACTURE Index score based on clinical parameters."""
    score = 0
    breakdown = []

    # Age scoring
    age = params.get('age')
    if age is not None:
        if age >= 85:
            age_pts = 5
        elif age >= 80:
            age_pts = 4
        elif age >= 75:
            age_pts = 3
        elif age >= 70:
            age_pts = 2
        elif age >= 65:
            age_pts = 1
        else:
            age_pts = 0
        score += age_pts
        breakdown.append(f"Age ({age} years): +{age_pts}")
    else:
        breakdown.append("Age: Not available")

    # Weight scoring
    weight = params.get('weight_kg')
    if weight is not None:
        if weight <= 56.7:
            weight_pts = 1
        else:
            weight_pts = 0
        score += weight_pts
        breakdown.append(f"Weight ({weight} kg): +{weight_pts}")
    else:
        breakdown.append("Weight: Not available")

    # Fracture after age 50
    fracture = params.get('fracture_after_50', 'Unknown')
    if fracture == 'Yes':
        fracture_pts = 1
    else:
        fracture_pts = 0  # No or Unknown treated as 0
    score += fracture_pts
    breakdown.append(f"Fracture after age 50 ({fracture}): +{fracture_pts}")

    # Mother's hip fracture
    mother_hx = params.get('mother_hip_fracture', 'Unknown')
    if mother_hx == 'Yes':
        mother_pts = 1
    else:
        mother_pts = 0  # No or Unknown treated as 0
    score += mother_pts
    breakdown.append(f"Mother's hip fracture ({mother_hx}): +{mother_pts}")

    # Current smoker
    smoker = params.get('current_smoker', 'Unknown')
    if smoker == 'Yes':
        smoker_pts = 1
    else:
        smoker_pts = 0
    score += smoker_pts
    breakdown.append(f"Current smoker ({smoker}): +{smoker_pts}")

    # Use arms to stand from chair
    arms = params.get('uses_arms_to_stand', 'Unknown')
    if arms == 'Yes':
        arms_pts = 2
    else:
        arms_pts = 0  # No or Unknown treated as 0
    score += arms_pts
    breakdown.append(f"Uses arms to stand ({arms}): +{arms_pts}")

    # BMD T-score (optional)
    tscore = params.get('total_hip_tscore')
    bmd_included = tscore is not None
    if tscore is not None:
        if tscore >= -1:
            bmd_pts = 0
        elif tscore > -2:
            bmd_pts = 2
        elif tscore > -2.5:
            bmd_pts = 3
        else:
            bmd_pts = 5
        score += bmd_pts
        breakdown.append(f"Total hip T-score ({tscore}): +{bmd_pts}")
    else:
        breakdown.append("Total hip T-score: Not available (clinical-only score)")

    return score, breakdown, bmd_included


def interpret_score(score, bmd_included):
    """Interpret the FRACTURE Index score."""
    if bmd_included:
        threshold = 6
        category = "High risk" if score >= threshold else "Lower risk"
        recommendation = f"Score >= {threshold} warrants further evaluation and potential management."
    else:
        threshold = 4
        category = "High risk" if score >= threshold else "Lower risk"
        recommendation = f"Score >= {threshold} warrants further evaluation and potential management."

    return category, threshold, recommendation


async def main():
    parser = argparse.ArgumentParser(description='Calculate FRACTURE Index for a patient')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(manager, patient_id)

        if not data:
            print(f"No data found for patient {patient_id}")
            return

        # Extract clinical parameters
        params = extract_clinical_params(data)
        print(f"\n=== FRACTURE Index Calculation ===")
        print(f"Patient ID: {patient_id}")
        print(f"\nExtracted Parameters:")
        for key, value in params.items():
            print(f"  {key}: {value}")

        # Calculate FRACTURE Index
        score, breakdown, bmd_included = calculate_fracture_index(params)

        print(f"\nScore Breakdown:")
        for item in breakdown:
            print(f"  {item}")

        print(f"\nTotal FRACTURE Index Score: {score}")

        # Interpretation
        category, threshold, recommendation = interpret_score(score, bmd_included)
        bmd_status = "with BMD" if bmd_included else "without BMD"
        print(f"\nRisk Category ({bmd_status}): {category}")
        print(f"Threshold: {threshold}")
        print(f"Recommendation: {recommendation}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
