#!/usr/bin/env python3
"""
Cincinnati Prehospital Stroke Severity Scale (CP-SSS) Calculator

Predicts large vessel occlusion (LVO) and severe stroke in patients
with stroke symptoms using 4 clinical components:
1. Conjugate gaze deviation
2. Level of consciousness (age/month questions)
3. Command following (close eyes / open-close hand)
4. Arm drift (hold arm up for 10 seconds)

Score range: 0-4; Score >=2 suggests high likelihood of LVO.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from EHR database for CP-SSS calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examinations, diagnoses, and clinical context
    sql_query = """
    SELECT jsonb_build_object(
        'patient', jsonb_build_object(
            'patient_id', p.patient_id
        ),
        'exams', (
            SELECT jsonb_agg(jsonb_build_object(
                'exam_type', e.exam_type,
                'exam_item_name', e.exam_item_name,
                'exam_findings', e.exam_findings,
                'exam_conclusion', e.exam_conclusion,
                'intact_exam_report', e.intact_exam_report,
                'clinic_diag_name', e.clinic_diag_name,
                'exam_abnormal_flag', e.exam_abnormal_flag
            ) ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'diagnoses', (
            SELECT jsonb_agg(jsonb_build_object(
                'diagnosis_name', d.diagnosis_name,
                'main_flag', d.main_flag,
                'diagnosis_class_name', d.diagnosis_class_name,
                'diagnosis_source', d.diagnosis_source
            ) ORDER BY d.diagnosis_time DESC NULLS LAST)
            FROM diagnostic_record d
            WHERE d.patient_id = p.patient_id
        )
    )
    FROM patient_information p
    WHERE p.patient_id = '%s';
    """ % patient_id

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    await manager.cleanup()

    # Parse the result - handle the nested JSON format from SQL queries
    try:
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result

        # Navigate the nested structure
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and 'result' in first_item:
                result_list = first_item['result']
                if isinstance(result_list, list) and len(result_list) > 0:
                    first_result = result_list[0]
                    if isinstance(first_result, dict) and 'jsonb_build_object' in first_result:
                        obj = first_result['jsonb_build_object']
                        if isinstance(obj, str):
                            return json.loads(obj)
                        else:
                            return obj
                    else:
                        return first_result
                else:
                    return {}
            elif isinstance(first_item, dict) and 'jsonb_build_object' in first_item:
                obj = first_item['jsonb_build_object']
                if isinstance(obj, str):
                    return json.loads(obj)
                else:
                    return obj
            else:
                return first_item
        elif isinstance(parsed, dict):
            if 'result' in parsed:
                result_list = parsed['result']
                if isinstance(result_list, list) and len(result_list) > 0:
                    first_result = result_list[0]
                    if isinstance(first_result, dict) and 'jsonb_build_object' in first_result:
                        obj = first_result['jsonb_build_object']
                        if isinstance(obj, str):
                            return json.loads(obj)
                        else:
                            return obj
            if 'jsonb_build_object' in parsed:
                obj = parsed['jsonb_build_object']
                if isinstance(obj, str):
                    return json.loads(obj)
                else:
                    return obj
    except Exception as e:
        print(f"[DEBUG] Parsing error: {e}", file=sys.stderr)

    return {}


def assess_gaze_deviation(data: dict) -> int:
    """
    Assess conjugate gaze deviation.

    Looks for evidence of forced gaze preference in:
    - Examination findings (gaze deviation, forced gaze)
    - Clinical diagnoses suggesting gaze palsy
    - Imaging findings suggesting LVO (hyperdense vessel sign) which is
      strongly associated with gaze deviation
    - Stroke syndrome patterns (MCA territory + hemiparesis + aphasia)
      commonly present with gaze preference

    Returns: 0 (no gaze deviation) or 1 (gaze deviation present)
    """
    gaze_keywords = [
        'gaze deviation', 'forced gaze', 'conjugate gaze',
        'gaze preference', 'gaze palsy', 'eye deviation',
        'eyes deviated', 'eyes directed'
    ]

    # Imaging/vascular findings strongly associated with gaze deviation in LVO
    lvo_imaging_keywords = [
        'hyperdense mca', 'hyperdense artery', 'hyperdense vessel',
        'mca thrombus', 'mca occlusion', 'intraluminal thrombus',
        'large vessel occlusion', 'tandem occlusion',
        'internal carotid artery occlusion', 'ica occlusion',
        'basilar occlusion'
    ]

    # Check examination reports
    exams = data.get('exams') or []
    for exam in exams:
        findings = (exam.get('exam_findings') or '').lower()
        conclusion = (exam.get('exam_conclusion') or '').lower()
        intact_report = (exam.get('intact_exam_report') or '').lower()
        clinic_diag = (exam.get('clinic_diag_name') or '').lower()
        combined_text = f"{findings} {conclusion} {intact_report} {clinic_diag}"

        # Check direct gaze keywords
        for keyword in gaze_keywords:
            if keyword in combined_text:
                return 1

        # Check LVO imaging findings
        for keyword in lvo_imaging_keywords:
            if keyword in combined_text:
                return 1

    # Check diagnoses
    diagnoses = data.get('diagnoses') or []
    has_mca_stroke = False
    has_hemiparesis = False
    has_aphasia = False

    for diag in diagnoses:
        name = (diag.get('diagnosis_name') or '').lower()
        for keyword in gaze_keywords:
            if keyword in name:
                return 1
        for keyword in lvo_imaging_keywords:
            if keyword in name:
                return 1
        # Track stroke syndrome components
        if 'mca' in name and 'stroke' in name:
            has_mca_stroke = True
        if 'hemiparesis' in name or 'hemiplegia' in name:
            has_hemiparesis = True
        if 'aphasia' in name:
            has_aphasia = True

    # MCA territory stroke with hemiparesis and aphasia strongly suggests
    # gaze preference (classic cortical stroke syndrome with gaze toward lesion)
    if has_mca_stroke and (has_hemiparesis or has_aphasia):
        return 1

    return 0


def assess_consciousness(data: dict) -> int:
    """
    Assess level of consciousness based on ability to answer age and month.

    CP-SSS scoring:
    - 0 = Both age and month correct
    - 1 = One or neither correct

    Infer from documented aphasia, confusion, encephalopathy, or cortical deficits.

    Returns: 0 (both correct) or 1 (one or neither correct)
    """
    consciousness_impairment_keywords = [
        'aphasia', 'global aphasia', 'wernicke', 'broca',
        'confusion', 'altered mental status', 'encephalopathy',
        'cannot answer', 'unable to answer', 'disoriented',
        'not oriented', 'unresponsive', 'obtunded', 'somnolent'
    ]

    # Check examination reports
    exams = data.get('exams') or []
    for exam in exams:
        findings = (exam.get('exam_findings') or '').lower()
        conclusion = (exam.get('exam_conclusion') or '').lower()
        clinic_diag = (exam.get('clinic_diag_name') or '').lower()
        for keyword in consciousness_impairment_keywords:
            if keyword in findings or keyword in conclusion or keyword in clinic_diag:
                return 1

    # Check diagnoses
    diagnoses = data.get('diagnoses') or []
    for diag in diagnoses:
        name = (diag.get('diagnosis_name') or '').lower()
        for keyword in consciousness_impairment_keywords:
            if keyword in name:
                return 1

    return 0


def assess_command_following(data: dict) -> int:
    """
    Assess ability to follow commands (close eyes, open/close hand).

    CP-SSS scoring:
    - 0 = Follows both commands
    - 1 = Follows one or neither command

    Infer from documented aphasia, motor deficits, or severe neurological impairment.

    Returns: 0 (follows both) or 1 (follows one or neither)
    """
    command_impairment_keywords = [
        'aphasia', 'global aphasia', 'wernicke', 'broca',
        'cannot follow commands', 'unable to follow',
        'does not follow', 'not following commands',
        'severe aphasia', 'hemiplegia', 'hemiparesis'
    ]

    # Check examination reports
    exams = data.get('exams') or []
    for exam in exams:
        findings = (exam.get('exam_findings') or '').lower()
        conclusion = (exam.get('exam_conclusion') or '').lower()
        clinic_diag = (exam.get('clinic_diag_name') or '').lower()
        for keyword in command_impairment_keywords:
            if keyword in findings or keyword in conclusion or keyword in clinic_diag:
                return 1

    # Check diagnoses
    diagnoses = data.get('diagnoses') or []
    for diag in diagnoses:
        name = (diag.get('diagnosis_name') or '').lower()
        for keyword in command_impairment_keywords:
            if keyword in name:
                return 1

    return 0


def assess_arm_drift(data: dict) -> int:
    """
    Assess arm drift (inability to hold arm up for 10 seconds).

    CP-SSS scoring:
    - 0 = Can hold arm up for 10 seconds
    - 1 = Cannot hold arm up (drift or no movement)

    Infer from documented hemiparesis, hemiplegia, motor weakness.

    Returns: 0 (can hold) or 1 (cannot hold / drift)
    """
    arm_impairment_keywords = [
        'hemiparesis', 'hemiplegia', 'arm weakness', 'arm drift',
        'motor weakness', 'plegia', 'paresis', 'no movement',
        'no voluntary movement', 'not moving against gravity',
        'drifts down', 'cannot hold'
    ]

    # Check examination reports
    exams = data.get('exams') or []
    for exam in exams:
        findings = (exam.get('exam_findings') or '').lower()
        conclusion = (exam.get('exam_conclusion') or '').lower()
        clinic_diag = (exam.get('clinic_diag_name') or '').lower()
        for keyword in arm_impairment_keywords:
            if keyword in findings or keyword in conclusion or keyword in clinic_diag:
                return 1

    # Check diagnoses
    diagnoses = data.get('diagnoses') or []
    for diag in diagnoses:
        name = (diag.get('diagnosis_name') or '').lower()
        for keyword in arm_impairment_keywords:
            if keyword in name:
                return 1

    return 0


def interpret_cpsss(score: int) -> str:
    """
    Provide clinical interpretation of the CP-SSS score.

    - Score 0-1: Low likelihood of LVO
    - Score >=2: High likelihood of LVO; consider CTA and neurointerventional consultation
    - Score 3-4: Very high likelihood of LVO; urgent endovascular evaluation warranted
    """
    if score >= 3:
        return ("Very high likelihood of large vessel occlusion (LVO). "
                "Urgent endovascular evaluation warranted. "
                "Activate neurointerventional team. "
                "STAT CTA head and neck for vascular imaging.")
    elif score >= 2:
        return ("High likelihood of large vessel occlusion (LVO). "
                "Consider STAT CTA head and neck. "
                "Neurological consultation recommended. "
                "Prepare for potential mechanical thrombectomy.")
    else:
        return ("Low likelihood of large vessel occlusion (LVO). "
                "Continue standard acute stroke pathway. "
                "IV tPA if within window and no contraindications.")


async def calculate_cpsss(patient_id: str) -> dict:
    """
    Calculate the Cincinnati Prehospital Stroke Severity Scale for a given patient.

    Args:
        patient_id: The unique patient identifier

    Returns:
        Dictionary containing CP-SSS score, component scores, and interpretation
    """
    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    if not data:
        return {"error": f"No data found for patient_id: {patient_id}"}

    # Assess each component
    gaze_score = assess_gaze_deviation(data)
    consciousness_score = assess_consciousness(data)
    command_score = assess_command_following(data)
    arm_score = assess_arm_drift(data)

    # Calculate total score
    total_score = gaze_score + consciousness_score + command_score + arm_score

    # Generate interpretation
    interpretation = interpret_cpsss(total_score)

    # Build result
    result = {
        "patient_id": patient_id,
        "calculator": "Cincinnati Prehospital Stroke Severity Scale (CP-SSS)",
        "components": {
            "conjugate_gaze_deviation": {
                "score": gaze_score,
                "detail": "Present" if gaze_score == 1 else "Absent"
            },
            "consciousness_age_month": {
                "score": consciousness_score,
                "detail": "One or neither correct" if consciousness_score == 1 else "Both correct"
            },
            "command_following": {
                "score": command_score,
                "detail": "Follows one or neither" if command_score == 1 else "Follows both"
            },
            "arm_drift": {
                "score": arm_score,
                "detail": "Cannot hold arm up" if arm_score == 1 else "Can hold arm up"
            }
        },
        "cpsss_score": total_score,
        "score_range": "0-4",
        "interpretation": interpretation
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Cincinnati Prehospital Stroke Severity Scale (CP-SSS)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_cpsss(args.patient_id))

    # Output as formatted JSON
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
