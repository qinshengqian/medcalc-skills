#!/usr/bin/env python3
"""
FAST-ED (Field Assessment Stroke Triage for Emergency Destination) Calculator

Retrieves patient neurological examination data from the EHR database,
parses clinical findings, and calculates the FAST-ED score to assess
the probability of large vessel occlusion stroke (LVOS).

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


def extract_rows_from_mcp_result(raw_result):
    """
    Robustly extract data rows from MCP run_read_only_sql result.
    Handles multiple possible return formats.
    """
    data = raw_result

    # If it's a string, try to parse as JSON
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    # If it's a dict with a 'result' key, unwrap
    if isinstance(data, dict):
        if 'result' in data:
            inner = data['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner

    # Now data should be a list of {sql_id, result} objects
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict):
            # Check if it has the {sql_id, result} structure
            if 'result' in first:
                rows = first['result']
                if isinstance(rows, str):
                    try:
                        rows = json.loads(rows)
                    except json.JSONDecodeError:
                        return []
                return rows if isinstance(rows, list) else []
            # Or maybe it's already a data row
            if 'physical_examination' in first or 'diagnosis_name' in first or 'exam_findings' in first:
                return data

    return []


async def get_patient_exam_data(patient_id: str) -> dict:
    """Retrieve physical examination and relevant clinical data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission_record for physical examination findings
    sql = f"""
    SELECT
        patient_id,
        visit_id,
        physical_examination,
        intact_physical_examination,
        special_examination,
        document_content,
        chief_complaints,
        present_illness,
        accessory_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC
    LIMIT 1
    """

    raw_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    rows = extract_rows_from_mcp_result(raw_result)
    exam_data = {}
    if rows and len(rows) > 0:
        exam_data = rows[0] if isinstance(rows[0], dict) else {}

    # Also query diagnostic_record for neurological diagnoses
    sql_diag = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_seq ASC
    """

    raw_diag = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_diag}
    )

    diag_rows = extract_rows_from_mcp_result(raw_diag)
    if diag_rows:
        diag_names = []
        for r in diag_rows:
            if isinstance(r, dict) and r.get('diagnosis_name'):
                diag_names.append(r['diagnosis_name'])
        if diag_names:
            exam_data['diagnosis_names'] = '; '.join(diag_names)

    # Also query examination_report for clinical history and findings
    sql_exam = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, summary_note
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    LIMIT 3
    """

    raw_exam = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_exam}
    )

    exam_rows = extract_rows_from_mcp_result(raw_exam)
    if exam_rows:
        exam_texts = []
        for r in exam_rows:
            if isinstance(r, dict):
                for field in ['exam_findings', 'exam_conclusion', 'intact_exam_report', 'summary_note']:
                    val = r.get(field, '') or ''
                    if val:
                        exam_texts.append(val)
        if exam_texts:
            exam_data['exam_report_text'] = ' '.join(exam_texts)

    await manager.cleanup()

    return exam_data


def parse_facial_palsy(text: str) -> int:
    """
    Parse facial palsy from physical exam text.
    FAST-ED scoring:
      0 = Normal or minor paralysis
      1 = Partial or complete paralysis
    """
    text_lower = text.lower()
    if any(term in text_lower for term in ['facial droop', 'facial palsy', 'facial paralysis',
                                             'face droop', 'facial weakness', 'nasolabial flatten',
                                             'mouth droop', 'droop of the face',
                                             'right facial', 'left facial',
                                             'facial droop', 'hemiparesis', 'hemiplegia']):
        # Check for specific facial terms
        for term in ['facial droop', 'facial palsy', 'facial paralysis', 'facial weakness']:
            if term in text_lower:
                # Check if preceded by negation within 15 chars
                idx = text_lower.index(term)
                preceding = text_lower[max(0, idx-15):idx]
                if any(neg in preceding for neg in ['no ', 'without ', 'absent ']):
                    return 0
                return 1
        # For "right facial" / "left facial" with context of weakness/droop
        for term in ['right facial droop', 'left facial droop', 'right facial palsy', 'left facial palsy']:
            if term in text_lower:
                return 1
        # If hemiparesis/hemiplegia is mentioned with facial context
        for term in ['right facial', 'left facial']:
            if term in text_lower:
                idx = text_lower.index(term)
                context = text_lower[max(0, idx-20):idx+40]
                if any(w in context for w in ['weakness', 'droop', 'palsy', 'paralysis', 'hemiparesis', 'hemiplegia']):
                    return 1
    return 0


def parse_arm_weakness(text: str) -> int:
    """
    Parse arm weakness from physical exam text.
    FAST-ED scoring:
      0 = No drift
      1 = Drift or some effort against gravity
      2 = No effort against gravity or no movement
    """
    text_lower = text.lower()

    # Check for power grade patterns indicating no antigravity (0/5, 0 out of 5)
    if re.search(r'0\s*/\s*5', text_lower) or re.search(r'0\s+out\s+of\s+5', text_lower):
        return 2

    # Check for "antigravity" preceded by low/no power descriptor
    antigravity_match = re.search(r'(\S+\s+)?antigravity', text_lower)
    if antigravity_match:
        preceding = antigravity_match.group(1) or ''
        if any(p in preceding for p in ['0/5', '0 /5', 'no', 'without', 'unable', 'absent']):
            return 2

    # Check for most severe first: no antigravity, no movement, paralysis
    if any(term in text_lower for term in ['no antigravity', 'without antigravity',
                                             'no movement', 'no effort against gravity',
                                             'flaccid', 'plegic', 'hemiplegia', 'paralysis of arm',
                                             'paralyzed arm', 'no voluntary movement',
                                             'unable to move']):
        return 2

    # Check for drift / some effort / hemiparesis / weakness
    weakness_terms = ['drift', 'some effort against gravity', 'hemiparesis',
                      'paresis', 'weakness', 'motor deficit',
                      'decreased strength', 'reduced strength', 'arm weakness',
                      'hemiparesis']
    if any(term in text_lower for term in weakness_terms):
        # Check for severity modifiers suggesting no antigravity
        if any(mod in text_lower for mod in ['dense', 'severe', 'profound', 'marked',
                                               'heavy', 'significant weakness',
                                               'no antigravity', 'cannot move',
                                               'cannot raise', 'unable to raise']):
            return 2
        return 1

    return 0


def parse_speech_changes(text: str) -> int:
    """
    Parse speech changes from physical exam text.
    FAST-ED scoring:
      0 = Absent
      1 = Mild to moderate
      2 = Severe, global aphasia or mute
    """
    text_lower = text.lower()

    # Check for most severe first - explicit severe aphasia/mute terms
    severe_speech_terms = ['global aphasia', 'complete aphasia', 'total aphasia',
                           'mute', 'no speech', 'no verbal output',
                           'cannot speak', 'unable to speak', 'barely speak',
                           'severe aphasia', 'profound aphasia', 'dense aphasia']
    if any(term in text_lower for term in severe_speech_terms):
        return 2

    # Check for combined expressive AND receptive aphasia (indicates global/severe)
    has_expressive = 'expressive' in text_lower and 'aphasia' in text_lower
    has_receptive = 'receptive' in text_lower and 'aphasia' in text_lower
    if has_expressive and has_receptive:
        return 2

    # Check for expressive and receptive mentioned together
    if re.search(r'expressive\s+and\s+receptive', text_lower):
        return 2

    # Check for Wernicke's or Broca's aphasia (always severe)
    if any(term in text_lower for term in ['wernicke', 'broca', 'non-fluent aphasia',
                                             'nonfluent aphasia']):
        return 2

    # Check for mild-moderate speech changes
    # IMPORTANT: Only upgrade to 2 based on explicit aphasia severity, NOT general
    # modifiers like 'profound', 'severe', 'dense' which may describe neglect or weakness
    mild_moderate_terms = ['aphasia', 'dysarthria', 'speech difficulty',
                           'slurred speech', 'word-finding',
                           'expressive aphasia', 'receptive aphasia',
                           'speech deficit', 'language deficit',
                           'inability to speak']
    if any(term in text_lower for term in mild_moderate_terms):
        return 1

    return 0


def parse_eye_deviation(text: str) -> int:
    """
    Parse eye deviation from physical exam text.
    FAST-ED scoring:
      0 = Absent
      1 = Partial
      2 = Forced deviation
    """
    text_lower = text.lower()

    # Check for forced deviation first (exact phrases)
    if any(term in text_lower for term in ['forced gaze', 'forced deviation', 'forced eye',
                                             'cannot cross midline', 'cannot cross the midline',
                                             'unable to cross midline', 'inability to cross midline',
                                             'forced conjugate']):
        return 2

    # Check for forced deviation using regex (e.g., 'forced left gaze', 'forced right gaze')
    if re.search(r'forced\s+(\w+\s+){0,3}gaze', text_lower):
        return 2
    if re.search(r'forced\s+(\w+\s+){0,3}deviation', text_lower):
        return 2

    # Check for gaze/deviation mentioned
    gaze_terms = ['gaze deviation', 'gaze preference', 'eye deviation',
                  'gaze palsy', 'conjugate gaze', 'eyes deviated',
                  'gaze', 'deviation']
    for term in gaze_terms:
        if term in text_lower:
            # Check for negation
            idx = text_lower.index(term)
            preceding = text_lower[max(0, idx-20):idx]
            if any(neg in preceding for neg in ['no ', 'without ', 'absent ']):
                return 0
            # If 'forced' nearby, score 2
            if 'forced' in text_lower[max(0, idx-30):idx+len(term)+30]:
                return 2
            # Context-based forced deviation: gaze deviation + dense hemiparesis + neglect
            # Complete MCA syndrome (hemiplegia + gaze + neglect/aphasia) suggests forced deviation
            has_no_antigravity = any(t in text_lower for t in ['no antigravity', 'no effort against gravity',
                                                                'without antigravity effort',
                                                                'no movement', 'flaccid', 'plegic'])
            has_neglect = 'neglect' in text_lower
            has_aphasia = 'aphasia' in text_lower
            if has_no_antigravity and (has_neglect or has_aphasia):
                return 2
            # Otherwise partial
            return 1

    return 0


def parse_denial_neglect(text: str) -> int:
    """
    Parse denial/neglect from physical exam text.
    FAST-ED scoring:
      0 = Absent
      1 = Extinction to bilateral simultaneous stimulation in only one sensory modality
      2 = Does not recognize own hand or orients only to one side of the body
    """
    text_lower = text.lower()

    # Check for severe neglect first
    if any(term in text_lower for term in ['does not recognize own hand', 'orients only to one side',
                                             'anosognosia', 'denies own hand',
                                             'complete neglect', 'severe neglect',
                                             'profound neglect', 'marked neglect',
                                             'pronounced neglect', 'dense neglect']):
        return 2

    # Check for extinction/moderate neglect - but must not be negated
    neglect_terms = ['extinction', 'neglect', 'hemi-inattention', 'hemispatial neglect',
                     'visual neglect', 'sensory neglect']
    for term in neglect_terms:
        if term in text_lower:
            # Check for negation
            idx = text_lower.index(term)
            preceding = text_lower[max(0, idx-15):idx]
            if any(neg in preceding for neg in ['no ', 'without ', 'absent ']):
                return 0
            if term == 'extinction':
                # Extinction alone is score 1, but with severe modifiers can be 2
                if any(mod in text_lower for mod in ['severe', 'complete', 'marked', 'pronounced', 'profound', 'dense']):
                    return 2
                return 1
            # For neglect and related terms, check for severity modifiers
            return 2 if any(mod in text_lower for mod in ['severe', 'complete', 'marked', 'pronounced', 'profound', 'dense']) else 1

    return 0


def calculate_fast_ed(physical_exam: str, additional_text: str = '') -> dict:
    """
    Calculate the FAST-ED score from physical examination text.
    Returns a dictionary with individual component scores, total, and interpretation.
    """
    # Combine physical exam with any additional clinical text
    combined_text = physical_exam
    if additional_text:
        combined_text = combined_text + ' ' + additional_text

    components = {
        'facial_palsy': {
            'score': parse_facial_palsy(combined_text),
            'options': {
                0: 'Normal or minor paralysis',
                1: 'Partial or complete paralysis'
            }
        },
        'arm_weakness': {
            'score': parse_arm_weakness(combined_text),
            'options': {
                0: 'No drift',
                1: 'Drift or some effort against gravity',
                2: 'No effort against gravity or no movement'
            }
        },
        'speech_changes': {
            'score': parse_speech_changes(combined_text),
            'options': {
                0: 'Absent',
                1: 'Mild to moderate',
                2: 'Severe, global aphasia or mute'
            }
        },
        'eye_deviation': {
            'score': parse_eye_deviation(combined_text),
            'options': {
                0: 'Absent',
                1: 'Partial',
                2: 'Forced deviation'
            }
        },
        'denial_neglect': {
            'score': parse_denial_neglect(combined_text),
            'options': {
                0: 'Absent',
                1: 'Extinction to bilateral simultaneous stimulation in one modality',
                2: 'Does not recognize own hand or orients only to one side'
            }
        }
    }

    total_score = sum(c['score'] for c in components.values())

    if total_score >= 4:
        lvos_probability = 'High'
        interpretation = ("High probability of large vessel occlusion (LVOS). "
                          "Prioritize direct transport to thrombectomy-capable or comprehensive "
                          "stroke center; activate neurointerventional team; immediate CTA recommended.")
    else:
        lvos_probability = 'Low to moderate'
        interpretation = ("Lower probability of LVOS. Transport to nearest appropriate stroke center "
                          "for further evaluation and management may be appropriate.")

    return {
        'components': components,
        'total_score': total_score,
        'lvos_probability': lvos_probability,
        'interpretation': interpretation
    }


async def main(patient_id: str):
    """Main function to calculate FAST-ED score for a given patient."""
    # Step 1: Retrieve patient data from EHR
    exam_data = await get_patient_exam_data(patient_id)

    if not exam_data:
        print(f"ERROR: No admission record found for patient {patient_id}", file=sys.stderr)
        sys.exit(1)

    physical_exam = exam_data.get('physical_examination', '') or ''
    intact_exam = exam_data.get('intact_physical_examination', '') or ''
    special_exam = exam_data.get('special_examination', '') or ''
    document_content = exam_data.get('document_content', '') or ''
    present_illness = exam_data.get('present_illness', '') or ''
    chief_complaints = exam_data.get('chief_complaints', '') or ''
    diagnosis_names = exam_data.get('diagnosis_names', '') or ''
    exam_report_text = exam_data.get('exam_report_text', '') or ''

    additional_text = ' '.join([intact_exam, special_exam, document_content, present_illness, chief_complaints,
                                 diagnosis_names, exam_report_text])

    if not physical_exam and not additional_text.strip():
        print(f"ERROR: No physical examination data found for patient {patient_id}", file=sys.stderr)
        sys.exit(1)

    # Step 2: Calculate FAST-ED score
    result = calculate_fast_ed(physical_exam, additional_text)

    # Step 3: Output results
    output = {
        'patient_id': patient_id,
        'fast_ed_score': result['total_score'],
        'lvos_probability': result['lvos_probability'],
        'interpretation': result['interpretation'],
        'components': {
            k: {'score': v['score'], 'description': v['options'][v['score']]}
            for k, v in result['components'].items()
        }
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate FAST-ED score for stroke triage"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR lookup"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
