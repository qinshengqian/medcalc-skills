#!/usr/bin/env python3
"""
Barnes Akathisia Rating Scale (BARS) Calculator

Calculates BARS score for a patient based on EHR clinical data.
BARS is a four-item clinician-rated scale for drug-induced akathisia:
  1. Objective Akathisia (0-3)
  2. Subjective Awareness of Restlessness (0-3)
  3. Subjective Distress Related to Restlessness (0-3)
  4. Global Clinical Assessment of Akathisia (0-3)
Total score ranges from 0 to 12.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from EHR for BARS assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT jsonb_build_object(
      'patient', (to_jsonb(p.*) - 'is_valid' - 'create_time' - 'update_time' - 'medical_institution_code' - 'campus_name' - 'operator_id' - 'operator_name'),
      'vitals', (
        SELECT jsonb_agg(jsonb_build_object(
          'measure_time', v.measure_time,
          'temperature', v.temperature,
          'pulse', v.pulse,
          'heart_rate', v.heart_rate,
          'breathe', v.breathe,
          'systolic_pressure', v.systolic_pressure,
          'diastolic_pressure', v.diastolic_pressure
        ) ORDER BY v.measure_time DESC)
        FROM vital_signs v
        WHERE v.patient_id = p.patient_id
      ),
      'exams', (
        SELECT jsonb_agg(jsonb_build_object(
          'exam_type', e.exam_type,
          'exam_item_name', e.exam_item_name,
          'exam_findings', e.exam_findings,
          'exam_conclusion', e.exam_conclusion,
          'medical_history', e.medical_history,
          'clinic_diag_name', e.clinic_diag_name,
          'exam_abnormal_flag', e.exam_abnormal_flag,
          'summary_note', e.summary_note,
          'report_time', e.report_time
        ) ORDER BY e.report_time DESC)
        FROM examination_report e
        WHERE e.patient_id = p.patient_id
      ),
      'diagnoses', (
        SELECT jsonb_agg(jsonb_build_object(
          'diagnosis_code', d.diagnosis_code,
          'diagnosis_name', d.diagnosis_name,
          'diagnosis_class_name', d.diagnosis_class_name,
          'main_flag', d.main_flag,
          'diagnosis_source', d.diagnosis_source,
          'diagnosis_time', d.diagnosis_time
        ) ORDER BY d.diagnosis_time DESC)
        FROM diagnostic_record d
        WHERE d.patient_id = p.patient_id
      ),
      'admissions', (
        SELECT jsonb_agg(jsonb_build_object(
          'chief_complaints', a.chief_complaints,
          'present_illness', a.present_illness,
          'physical_examination', a.physical_examination,
          'admission_diagnosis', a.admission_diagnosis,
          'modified_diagnosis', a.modified_diagnosis,
          'past_medical_history', a.past_medical_history,
          'admission_time', a.admission_time
        ) ORDER BY a.admission_time DESC)
        FROM admission_record a
        WHERE a.patient_id = p.patient_id
      ),
      'medications', (
        SELECT jsonb_agg(jsonb_build_object(
          'order_name', o.order_name,
          'order_class', o.order_class,
          'once_dose', o.once_dose,
          'dose_unit', o.dose_unit,
          'frequency', o.frequency,
          'usage', o.usage,
          'order_state_name', o.order_state_name,
          'order_begin_time', o.order_begin_time
        ) ORDER BY o.order_begin_time DESC)
        FROM order_inpatient o
        WHERE o.patient_id = p.patient_id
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

    await manager.cleanup()

    parsed = None
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            print(f"ERROR: Failed to parse result as JSON", file=sys.stderr)
            return {}
    else:
        parsed = result

    try:
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and 'result' in first_item:
                result_list = first_item['result']
                if isinstance(result_list, list) and len(result_list) > 0:
                    result_item = result_list[0]
                    if isinstance(result_item, dict) and 'jsonb_build_object' in result_item:
                        obj_str = result_item['jsonb_build_object']
                        if isinstance(obj_str, str):
                            return json.loads(obj_str)
                        return obj_str
                    return result_item
                return {}
            elif isinstance(first_item, dict) and 'jsonb_build_object' in first_item:
                obj_str = first_item['jsonb_build_object']
                if isinstance(obj_str, str):
                    return json.loads(obj_str)
                return obj_str
            return first_item
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
        print(f"ERROR: Failed to parse nested result structure: {e}", file=sys.stderr)
        return {}

    return {}


def _get_all_clinical_text(data: dict) -> str:
    """Aggregate all clinical text from exams, admissions, and diagnoses for keyword search."""
    texts = []

    # Examination reports
    exams = data.get('exams', []) or []
    for exam in exams:
        for field in ['exam_findings', 'medical_history', 'exam_conclusion',
                       'clinic_diag_name', 'summary_note']:
            val = (exam.get(field, '') or '').lower()
            if val:
                texts.append(val)

    # Admission records
    admissions = data.get('admissions', []) or []
    for adm in admissions:
        for field in ['chief_complaints', 'present_illness', 'physical_examination',
                       'admission_diagnosis', 'modified_diagnosis', 'past_medical_history']:
            val = (adm.get(field, '') or '').lower()
            if val:
                texts.append(val)

    # Diagnostic records
    diagnoses = data.get('diagnoses', []) or []
    for dx in diagnoses:
        val = (dx.get('diagnosis_name', '') or '').lower()
        if val:
            texts.append(val)

    return ' '.join(texts)


def _get_akathisia_diagnosis_severity(data: dict) -> int:
    """
    Extract severity from akathisia diagnosis in diagnostic records and admission records.
    Returns 0 if no akathisia diagnosis, 1-3 based on severity qualifier.
    """
    max_severity = 0

    # Check diagnostic records
    diagnoses = data.get('diagnoses', []) or []
    for dx in diagnoses:
        dx_name = (dx.get('diagnosis_name', '') or '').lower()
        dx_code = dx.get('diagnosis_code', '') or ''
        if 'akathisia' in dx_name or dx_code == 'G25.71':
            if 'severe' in dx_name:
                max_severity = max(max_severity, 3)
            elif 'moderate' in dx_name:
                max_severity = max(max_severity, 2)
            elif 'mild' in dx_name:
                max_severity = max(max_severity, 1)
            else:
                max_severity = max(max_severity, 2)

    # Also check admission_diagnosis
    admissions = data.get('admissions', []) or []
    for adm in admissions:
        adm_dx = (adm.get('admission_diagnosis', '') or '').lower()
        if 'akathisia' in adm_dx:
            if 'severe' in adm_dx:
                max_severity = max(max_severity, 3)
            elif 'moderate' in adm_dx:
                max_severity = max(max_severity, 2)
            elif 'mild' in adm_dx:
                max_severity = max(max_severity, 1)
            else:
                max_severity = max(max_severity, 2)

    return max_severity


def _extract_movement_relevant_text(data: dict) -> str:
    """Extract only text segments that are relevant to movement/akathisia assessment.
    This avoids false-positive severity scoring from unrelated clinical text
    (e.g., 'severe mental illness' should not inflate akathisia severity)."""
    movement_keywords = ['restless', 'restlessness', 'fidget', 'pacing', 'akathisia',
                         'movement', 'unable to sit', 'difficulty remaining seated',
                         'cannot sit', "can't sit", 'motor', 'urge to move',
                         'inner restlessness', 'leg']
    texts = []

    # Examination reports
    exams = data.get('exams', []) or []
    for exam in exams:
        for field in ['exam_findings', 'medical_history', 'exam_conclusion',
                       'clinic_diag_name', 'summary_note']:
            val = (exam.get(field, '') or '').lower()
            if val and any(kw in val for kw in movement_keywords):
                texts.append(val)

    # Admission records
    admissions = data.get('admissions', []) or []
    for adm in admissions:
        for field in ['chief_complaints', 'present_illness', 'physical_examination',
                       'admission_diagnosis', 'modified_diagnosis']:
            val = (adm.get(field, '') or '').lower()
            if val and any(kw in val for kw in movement_keywords):
                texts.append(val)

    # Diagnostic records
    diagnoses = data.get('diagnoses', []) or []
    for dx in diagnoses:
        val = (dx.get('diagnosis_name', '') or '').lower()
        if val and any(kw in val for kw in movement_keywords):
            texts.append(val)

    return ' '.join(texts)


def assess_objective_akathisia(data: dict) -> int:
    """
    Assess Objective Akathisia (Item 1, 0-3).
    Based on clinical documentation of observed restless movements.

    Scoring:
    0 = No restless movements
    1 = Mild characteristic restless movements
    2 = Moderate restlessness; difficulty remaining seated
    3 = Severe; unable to stay seated, constant pacing
    """
    combined_text = _get_all_clinical_text(data)
    # Use movement-relevant text only for severity grading to avoid
    # false positives (e.g., 'severe mental illness' inflating score)
    movement_text = _extract_movement_relevant_text(data)

    has_abnormal_movements = False
    movement_severity = 0

    if any(kw in combined_text for kw in ['abnormal movement', 'restlessness', 'fidgeting',
                                           'pacing', 'unable to sit', 'restless', 'akathisia',
                                           'difficulty remaining seated', 'cannot sit',
                                           "can't sit", 'motor activity', 'motor restlessness']):
        has_abnormal_movements = True
        # Determine severity from movement-relevant clinical descriptions only
        if any(kw in movement_text for kw in ['severe restlessness', 'severe akathisia',
                                                'unable to sit', 'constant pacing',
                                                'unable to stay seated', 'severe restless']):
            movement_severity = max(movement_severity, 3)
        elif any(kw in movement_text for kw in ['moderate', 'difficulty remaining seated',
                                                 'barely stay seated', 'frequent fidgeting']):
            movement_severity = max(movement_severity, 2)
        elif any(kw in movement_text for kw in ['mild', 'occasional']):
            movement_severity = max(movement_severity, 1)
        else:
            # Has movements described but severity not specified; default to mild-moderate
            movement_severity = max(movement_severity, 2)

    # Check diagnosis severity
    dx_severity = _get_akathisia_diagnosis_severity(data)

    if not has_abnormal_movements and dx_severity == 0:
        return 0

    # Prefer documented movement severity, then fall back to diagnosis severity
    if movement_severity > 0:
        return movement_severity
    if dx_severity > 0:
        return dx_severity
    return 0


def assess_subjective_awareness(data: dict) -> int:
    """
    Assess Subjective Awareness of Restlessness (Item 2, 0-3).
    Based on patient's reported inner restlessness.

    Scoring:
    0 = No awareness of restlessness
    1 = Non-specific inner restlessness
    2 = Awareness of difficulty keeping legs still or urge to move legs
    3 = Compelling urge to move legs or whole body; must move to relieve
    """
    combined_text = _get_all_clinical_text(data)
    awareness_score = 0

    # Check for compelling urge (score 3)
    if any(kw in combined_text for kw in ['compelling urge', 'must move', 'unable to keep still',
                                          'crawling out of skin', 'intense inner urge',
                                          'intense urge', 'have to move']):
        awareness_score = max(awareness_score, 3)
    # Check for specific leg/body urge (score 2)
    elif any(kw in combined_text for kw in ['urge to move', 'difficulty keeping legs',
                                             'inner restlessness', 'inner urge',
                                             'significant inner restlessness']):
        awareness_score = max(awareness_score, 2)
    # Check for non-specific restlessness (score 1)
    elif any(kw in combined_text for kw in ['restlessness', 'restless']):
        awareness_score = max(awareness_score, 1)

    # If akathisia is formally diagnosed, subjective awareness should be
    # congruent with the diagnosed severity (akathisia by definition involves
    # subjective awareness of restlessness)
    dx_severity = _get_akathisia_diagnosis_severity(data)
    if dx_severity > 0:
        awareness_score = max(awareness_score, dx_severity)

    return awareness_score


def assess_subjective_distress(data: dict) -> int:
    """
    Assess Subjective Distress Related to Restlessness (Item 3, 0-3).
    Based on documented distress level.

    Scoring:
    0 = No distress
    1 = Mild distress
    2 = Moderate distress
    3 = Severe distress
    """
    combined_text = _get_all_clinical_text(data)
    distress_score = 0

    if 'severe distress' in combined_text:
        distress_score = max(distress_score, 3)
    elif 'moderate distress' in combined_text:
        distress_score = max(distress_score, 2)
    elif 'mild distress' in combined_text or 'minimal distress' in combined_text:
        distress_score = max(distress_score, 1)
    # If restlessness mentioned with distress qualifier
    elif 'distress' in combined_text and 'restless' in combined_text:
        distress_score = max(distress_score, 2)

    # Akathisia diagnosis implies subjective distress congruent with severity
    # (by definition, akathisia is inherently distressing to patients)
    dx_severity = _get_akathisia_diagnosis_severity(data)
    if dx_severity > 0:
        distress_score = max(distress_score, dx_severity)

    return distress_score


def assess_global_akathisia(objective: int, awareness: int, distress: int, data: dict) -> int:
    """
    Assess Global Clinical Assessment of Akathisia (Item 4, 0-3).
    Integrates all findings into an overall severity rating.

    Scoring:
    0 = Absent
    1 = Questionable
    2 = Mild to moderate akathisia
    3 = Severe akathisia
    """
    dx_severity = _get_akathisia_diagnosis_severity(data)
    has_akathisia_dx = dx_severity > 0

    # If no akathisia and all items are 0
    if not has_akathisia_dx and objective == 0 and awareness == 0 and distress == 0:
        return 0

    # Calculate a composite score from the three items
    composite = objective + awareness + distress

    if composite >= 7:
        return 3  # Severe
    elif composite >= 4:
        return 2  # Mild to moderate
    elif composite >= 1:
        return 1 if not has_akathisia_dx else 2
    else:
        return 0


def interpret_bars(total_score: int, global_score: int) -> str:
    """Provide clinical interpretation of BARS score."""
    if total_score == 0:
        severity = "No akathisia"
    elif total_score <= 2:
        severity = "Questionable/borderline akathisia"
    elif total_score <= 5:
        severity = "Mild akathisia"
    elif total_score <= 8:
        severity = "Moderate akathisia"
    else:
        severity = "Severe akathisia"

    global_interp = {
        0: "Absent",
        1: "Questionable",
        2: "Mild to moderate",
        3: "Severe"
    }

    return severity, global_interp.get(global_score, "Unknown")


def _extract_akathisia_medications(data: dict) -> list:
    """Extract medications known to cause akathisia from medication orders and clinical notes."""
    akathisia_meds = []
    known_culprits = [
        'risperidone', 'haloperidol', 'olanzapine', 'aripiprazole',
        'quetiapine', 'ziprasidone', 'chlorpromazine', 'fluphenazine',
        'metoclopramide', 'prochlorperazine', 'droperidol', 'promethazine',
        'fluoxetine', 'sertraline', 'citalopram', 'escitalopram',
        'methadone', 'venlafaxine'
    ]

    # Check medication orders first
    medications = data.get('medications', []) or []
    for med in medications:
        order_name = (med.get('order_name', '') or '').lower()
        order_state = (med.get('order_state_name', '') or '').lower()
        # Only include active medications
        if order_state in ['completed', 'cancelled', 'discontinued']:
            continue
        for culprit in known_culprits:
            if culprit in order_name and culprit not in akathisia_meds:
                akathisia_meds.append(culprit)

    # Also check clinical notes for any mentions
    exams = data.get('exams', []) or []
    for exam in exams:
        history = (exam.get('medical_history', '') or '').lower()
        for med in known_culprits:
            if med in history and med not in akathisia_meds:
                akathisia_meds.append(med)

    # Check admission records
    admissions = data.get('admissions', []) or []
    for adm in admissions:
        for field in ['present_illness', 'past_medical_history']:
            text = (adm.get(field, '') or '').lower()
            for med in known_culprits:
                if med in text and med not in akathisia_meds:
                    akathisia_meds.append(med)

    return akathisia_meds


async def calculate_bars(patient_id: str) -> dict:
    """Main function to calculate BARS for a given patient."""
    data = await fetch_patient_data(patient_id)

    if not data:
        return {"error": f"No data found for patient_id: {patient_id}"}

    # Assess each BARS item
    objective = assess_objective_akathisia(data)
    awareness = assess_subjective_awareness(data)
    distress = assess_subjective_distress(data)
    global_score = assess_global_akathisia(objective, awareness, distress, data)

    # Calculate total
    total = objective + awareness + distress + global_score

    # Interpret results
    severity, global_interp = interpret_bars(total, global_score)

    # Build result
    result = {
        "patient_id": patient_id,
        "patient_name": data.get('patient', {}).get('patient_name', 'Unknown'),
        "bars_items": {
            "objective_akathisia": objective,
            "subjective_awareness": awareness,
            "subjective_distress": distress,
            "global_clinical_assessment": global_score
        },
        "bars_total_score": total,
        "severity_classification": severity,
        "global_assessment_interpretation": global_interp,
        "clinical_context": {
            "akathisia_diagnosed": any(
                'akathisia' in (dx.get('diagnosis_name', '') or '').lower()
                for dx in (data.get('diagnoses', []) or [])
            ),
            "contributing_medications": _extract_akathisia_medications(data)
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Barnes Akathisia Rating Scale (BARS) Calculator"
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier'
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_bars(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()