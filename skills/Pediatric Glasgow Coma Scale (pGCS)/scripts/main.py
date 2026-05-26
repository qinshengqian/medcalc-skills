#!/usr/bin/env python3
"""
Pediatric Glasgow Coma Scale (pGCS) Calculator

Calculates pGCS score based on age-appropriate neurological assessment
documented in the EHR. Uses age-adjusted verbal response scoring for
pediatric patients (0-2 years, 2-5 years, 5+ years).
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime
from mymcp.manager import MCPManager


# =============================================================================
# GCS Component Scoring Mappings
# =============================================================================

# Eye opening response — same for all ages
EYE_RESPONSES = {
    4: ["spontaneous", "opens eyes spontaneously", "eyes open spontaneously",
        "awake and eyes open", "awake and alert", "alert and awake"],
    3: ["eyes open to voice", "opens eyes to voice", "eye opening to voice",
        "opening eyes to voice", "open to voice", "open to verbal", "to voice",
        "to verbal", "verbal stimulus", "arousable to voice",
        "arousable to stimulation", "drowsy but arousable",
        "arousable with minor stimulation", "arousable with stimulation"],
    2: ["eyes open to pain", "opens eyes to pain", "eye opening to pain",
        "open to pain", "to painful stimulus", "painful stimulus",
        "arousable to pain", "arousable only to pain",
        "opens to painful stimulation", "opens to painful stimulus",
        "eye opening to painful stimulation", "opens eyes to painful stimulation",
        "open to painful stimulation", "open to painful stimulus",
        "painful stimulation only", "painful stimulus only"],
    1: ["no eye opening", "no eye movement", "no eye", "unarousable",
        "not arousable"],
}

# Verbal responses for age 5+ (same as adult GCS)
VERBAL_RESPONSES_5PLUS = {
    5: ["oriented x3", "oriented to person, place, and time",
        "alert and oriented x3", "fully oriented", "knows who where when"],
    4: ["confused", "disoriented", "disoriented but converses",
        "answers but confused", "speech sounds confused", "confused speech",
        "confused conversation", "speech confused",
        "oriented to person and place", "oriented to person and general place",
        "oriented to person", "partially oriented", "orientation errors"],
    3: ["inappropriate words", "inappropriate",
        "intelligible words but no conversation", "shouting", "cursing"],
    2: ["incomprehensible sounds", "incomprehensible", "moans", "groans",
        "groaning", "incomprehensible vocalization"],
    1: ["no verbal response", "no sounds", "intubated", "no verbal"],
}

# Verbal responses for age 2-5 years (developing language)
VERBAL_RESPONSES_2TO5 = {
    5: ["appropriate words", "appropriate phrases", "uses words appropriately",
        "appropriate words or phrases"],
    4: ["inappropriate words", "inappropriate", "inappropriate words but not phrases"],
    3: ["cries and screams", "crying and screaming", "cries persistently",
        "persistent crying", "crying persistently", "screams",
        "crying", "cries"],
    2: ["grunts", "grunting", "moans", "groans", "groaning", "moaning"],
    1: ["no vocal response", "no verbal response", "no sounds", "intubated",
        "no verbal", "no vocalization"],
}

# Verbal responses for age 0-2 years (pre-verbal)
VERBAL_RESPONSES_0TO2 = {
    5: ["coos and babbles", "coos", "babbles", "coos/babbles",
        "coos and babbles appropriately", "babbles appropriately"],
    4: ["irritable cry", "consolable", "irritable but consolable",
        "cry consolable", "consolable cry", "irritable cry consolable"],
    3: ["cries persistently to pain", "cries to pain", "persistent cry to pain",
        "cries persistently", "persistent crying", "crying to pain",
        "inconsolable cry", "inconsolable crying"],
    2: ["moans to pain", "moans", "groans", "groaning", "moaning",
        "moans or groans"],
    1: ["no vocal response", "no verbal response", "no sounds", "intubated",
        "no verbal", "no vocalization"],
}

# Motor response — same for all ages
MOTOR_RESPONSES = {
    6: ["obeys commands", "obey commands", "follows commands",
        "following commands", "obeys command", "obeying commands",
        "follows simple commands", "following simple commands",
        "follow commands", "follows command"],
    5: ["localizes pain", "localizes", "localizing", "purposeful movement",
        "reaches toward", "moves toward painful stimulus"],
    4: ["withdrawal", "withdraws", "withdraw", "pulls away",
        "hold without drift", "holds without drift", "holding without drift",
        "antigravity", "anti-gravity", "moves against gravity",
        "movement against gravity"],
    3: ["abnormal flexion", "decorticate", "flexor posturing",
        "flexor response", "flexion to painful", "flexion to noxious",
        "flexion to pain", "upper extremities exhibit flexion",
        "arms flex", "arms flex to", "flex to painful stimulation",
        "flexion to painful stimulation"],
    2: ["decerebrate", "extensor posturing", "extensor response"],
    1: ["no motor response", "no movement", "flaccid", "no motor",
        "no effort against gravity"],
}

# False positive patterns
MOTOR_FALSE_POSITIVE_PATTERNS = [
    r'\bextension\b(?=\s*(?:of|into|from|to|involving|present))',
    r'\bextension\b(?=.*(?:hemorrhage|hematoma|fracture|injury|SAH|IVH))',
    r'\bflexion\b(?=.*(?:neck|cervical|nuchal|limited))',
    r'\blimited\s+flexion\b',
    r'\bintraventricular\s+extension\b',
    r'\bextension\s+of\b',
]

EYE_FALSE_POSITIVE_PATTERNS = [
    r'\bno\s+spontaneous\s+(?:breaths?|respirations?)\b',
    r'\bspontaneous\s+(?:breaths?|respirations?)\b',
    r'\bwithout\s+spontaneous\s+(?:breaths?|respirations?)\b',
    r'\bspontaneous\s+(?:ventilation|breathing)\b',
]

VERBAL_FALSE_POSITIVE_PATTERNS = [
    r'\bdisoriented\b',
    r'\bdisoriented\b.*\boriented\b',
]

# Negation patterns
NEGATION_PATTERNS = [
    r'does\s+not\s+',
    r'do\s+not\s+',
    r'not\s+',
    r'unable\s+to\s+',
    r'cannot\s+',
    r'can\s+not\s+',
    r'no\s+',
    r'fails\s+to\s+',
    r'failed\s+to\s+',
    r'failure\s+to\s+',
    r'unresponsive\s+',
]


def get_verbal_mapping(age_years):
    """Return the appropriate verbal response mapping based on patient age."""
    if age_years is None:
        # Default to adult scale if age unknown
        return VERBAL_RESPONSES_5PLUS, "5+ years (adult scale, age unknown)"
    elif age_years < 2:
        return VERBAL_RESPONSES_0TO2, "0-2 years (pre-verbal)"
    elif age_years < 5:
        return VERBAL_RESPONSES_2TO5, "2-5 years (developing language)"
    else:
        return VERBAL_RESPONSES_5PLUS, "5+ years (adult scale)"


def is_false_positive(text_lower, keyword, mapping):
    """Check if a keyword match is a false positive based on surrounding context."""
    if mapping == EYE_RESPONSES:
        for pattern in EYE_FALSE_POSITIVE_PATTERNS:
            if re.search(pattern, text_lower):
                if keyword in ['spontaneous', 'opens eyes spontaneously',
                               'eyes open spontaneously']:
                    return True
        if keyword in ['spontaneous', 'opens eyes spontaneously',
                       'eyes open spontaneously', 'awake and alert',
                       'alert and awake']:
            idx = text_lower.find('spontaneous')
            if idx != -1:
                start = max(0, idx - 30)
                end = min(len(text_lower), idx + 60)
                context = text_lower[start:end]
                respiratory_terms = ['breath', 'respirat', 'ventilat', 'breathing']
                if any(term in context for term in respiratory_terms):
                    return True
    if mapping in [VERBAL_RESPONSES_5PLUS, VERBAL_RESPONSES_2TO5,
                   VERBAL_RESPONSES_0TO2]:
        for pattern in VERBAL_FALSE_POSITIVE_PATTERNS:
            if re.search(pattern, text_lower):
                if keyword in ['oriented', 'alert and oriented',
                               'oriented x', 'knows who where when']:
                    return True
        if keyword in ['oriented', 'alert and oriented', 'oriented x',
                       'knows who where when']:
            standalone_oriented = re.findall(r'(?<!dis)\boriented\b', text_lower)
            if not standalone_oriented:
                return True
    if mapping == MOTOR_RESPONSES:
        for pattern in MOTOR_FALSE_POSITIVE_PATTERNS:
            if re.search(pattern, text_lower):
                if keyword in ['extension', 'flexion', 'flexor']:
                    return True
        if keyword == 'extension':
            idx = text_lower.find('extension')
            start = max(0, idx - 50)
            end = min(len(text_lower), idx + 60)
            context = text_lower[start:end]
            radiologic_terms = ['hemorrhage', 'hematoma', 'intraventricular',
                               'sulci', 'cistern', 'subarachnoid', 'fracture',
                               'injury', 'ivh', 'sah', 'ct', 'mri',
                               'scan', 'imaging', 'volume']
            if any(term in context for term in radiologic_terms):
                return True
        if keyword == 'flexion':
            idx = text_lower.find('flexion')
            start = max(0, idx - 50)
            end = min(len(text_lower), idx + 60)
            context = text_lower[start:end]
            neck_terms = ['neck', 'cervical', 'nuchal', 'limited',
                         'stiffness', 'meningeal']
            if any(term in context for term in neck_terms):
                return True
    return False


def is_negated(text_lower, keyword):
    """Check if a keyword is preceded by a negation pattern in the text."""
    idx = text_lower.find(keyword)
    if idx == -1:
        return False
    prefix = text_lower[max(0, idx - 60):idx]
    clause_boundary_idx = -1
    for boundary_char in [';', '.', ':', '!', '?']:
        pos = prefix.rfind(boundary_char)
        if pos > clause_boundary_idx:
            clause_boundary_idx = pos
    if clause_boundary_idx >= 0:
        prefix = prefix[clause_boundary_idx + 1:]
    for neg_pattern in NEGATION_PATTERNS:
        if re.search(neg_pattern, prefix):
            return True
    return False


def score_component(text, mapping):
    """Score a GCS component by matching text against keyword mappings."""
    text_lower = text.lower()
    all_keywords = []
    for score, keywords in mapping.items():
        for keyword in keywords:
            all_keywords.append((keyword, score))
    all_keywords.sort(key=lambda x: (-len(x[0]), -x[1]))
    valid_matches = []
    for keyword, score in all_keywords:
        if keyword in text_lower:
            if is_false_positive(text_lower, keyword, mapping):
                continue
            if is_negated(text_lower, keyword):
                continue
            valid_matches.append((score, keyword))
    if valid_matches:
        valid_matches.sort(key=lambda x: -x[0])
        best_score, best_keyword = valid_matches[0]
        return best_score, get_description(best_score, mapping)
    return None, None


def get_description(score, mapping):
    """Get the human-readable description for a given pGCS score."""
    descriptions = {
        # Eye responses
        (4, 'eye'): 'Spontaneous',
        (3, 'eye'): 'To voice',
        (2, 'eye'): 'To pain',
        (1, 'eye'): 'None',
        # Verbal responses - 5+ years (adult)
        (5, 'verbal_5plus'): 'Oriented',
        (4, 'verbal_5plus'): 'Confused',
        (3, 'verbal_5plus'): 'Inappropriate words',
        (2, 'verbal_5plus'): 'Incomprehensible sounds',
        (1, 'verbal_5plus'): 'None',
        # Verbal responses - 2-5 years
        (5, 'verbal_2to5'): 'Appropriate words/phrases',
        (4, 'verbal_2to5'): 'Inappropriate words',
        (3, 'verbal_2to5'): 'Cries and/or screams',
        (2, 'verbal_2to5'): 'Grunts',
        (1, 'verbal_2to5'): 'No vocal response',
        # Verbal responses - 0-2 years
        (5, 'verbal_0to2'): 'Coos/babbles appropriately',
        (4, 'verbal_0to2'): 'Irritable cry, consolable',
        (3, 'verbal_0to2'): 'Cries persistently to pain',
        (2, 'verbal_0to2'): 'Moans to pain',
        (1, 'verbal_0to2'): 'No vocal response',
        # Motor responses
        (6, 'motor'): 'Obeys commands',
        (5, 'motor'): 'Localizes pain',
        (4, 'motor'): 'Withdrawal',
        (3, 'motor'): 'Abnormal flexion',
        (2, 'motor'): 'Extension',
        (1, 'motor'): 'None',
    }

    if mapping == EYE_RESPONSES:
        component = 'eye'
    elif mapping == VERBAL_RESPONSES_5PLUS:
        component = 'verbal_5plus'
    elif mapping == VERBAL_RESPONSES_2TO5:
        component = 'verbal_2to5'
    elif mapping == VERBAL_RESPONSES_0TO2:
        component = 'verbal_0to2'
    elif mapping == MOTOR_RESPONSES:
        component = 'motor'
    else:
        component = 'unknown'

    return descriptions.get((score, component), 'Unknown')


def classify_severity(pgcs_total):
    """Classify pGCS total score into severity category."""
    if pgcs_total >= 13:
        return "Mild (13-15)"
    elif pgcs_total >= 9:
        return "Moderate (9-12)"
    else:
        return "Severe (3-8)"


def assess_airway_need(pgcs_total):
    """Assess whether the patient likely needs airway protection."""
    if pgcs_total is None:
        return "Unable to assess"
    if pgcs_total <= 8:
        return "Airway protection strongly recommended (pGCS ≤8)"
    elif pgcs_total <= 10:
        return "Close airway monitoring required; prepare for possible intubation (pGCS 9-10)"
    else:
        return "Airway likely stable; continue monitoring (pGCS ≥11)"


def parse_sql_result(sql_result):
    """Parse SQL result from MCP executor, handling nested structures."""
    if isinstance(sql_result, str):
        result_data = json.loads(sql_result)
    else:
        result_data = sql_result

    if not result_data or len(result_data) == 0:
        return []

    first_item = result_data[0] if isinstance(result_data, list) else result_data
    if isinstance(first_item, dict) and 'result' in first_item:
        result_value = first_item['result']
        if isinstance(result_value, list):
            return result_value
        else:
            return []
    elif isinstance(result_data, list):
        return result_data
    return [result_data]


def extract_explicit_pgcs(text):
    """Extract an explicit pGCS/GCS score from text."""
    patterns = [
        r'[Pp]?[Gg][Cc][Ss]\s*[=:]?\s*(\d{1,2})\b',
        r'[Pp]ediatric\s+[Gg]lasgow\s+[Cc]oma\s+[Ss]cale\s*[=:]?\s*(\d{1,2})\b',
        r'[Gg]lasgow\s+[Cc]oma\s+[Ss]cale\s*[=:]?\s*(\d{1,2})\b',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            score = int(match.group(1))
            if 3 <= score <= 15:
                return score
    return None


def extract_explicit_gcs_components(text):
    """Extract explicit GCS component scores from notation like 'E3 V4 M6'."""
    e_match = re.search(r'\bE\s*[=:]?\s*([1-4])\b', text, re.IGNORECASE)
    v_match = re.search(r'\bV\s*[=:]?\s*([1-5])\b', text, re.IGNORECASE)
    m_match = re.search(r'\bM\s*[=:]?\s*([1-6])\b', text, re.IGNORECASE)

    components = {
        'eye': int(e_match.group(1)) if e_match else None,
        'verbal': int(v_match.group(1)) if v_match else None,
        'motor': int(m_match.group(1)) if m_match else None,
    }

    found_count = sum(1 for v in components.values() if v is not None)
    if found_count >= 2:
        return components
    return None


async def main(patient_id):
    """Main function to calculate Pediatric GCS for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        combined_text = ""
        explicit_pgcs = None
        pgcs_source = None

        # =========================================================================
        # Step 1: Determine patient age
        # =========================================================================
        age_years = None
        age_source = None

        # Try patient_information.birth_date first
        pi_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT birth_date FROM patient_information
                           WHERE patient_id = '{patient_id}' LIMIT 1"""
            }
        )
        pi_rows = parse_sql_result(pi_result)
        if pi_rows and len(pi_rows) > 0:
            birth_date = pi_rows[0].get('birth_date')
            if birth_date:
                if isinstance(birth_date, str):
                    birth_date = datetime.strptime(birth_date, '%Y-%m-%d').date()
                age_years = (datetime.now().date() - birth_date).days / 365.25
                age_source = "patient_information.birth_date"

        # Also check examination_report for age
        if age_years is None:
            er_age_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""SELECT patient_age, patient_age_unit
                               FROM examination_report
                               WHERE patient_id = '{patient_id}'
                               AND patient_age IS NOT NULL
                               LIMIT 1"""
                }
            )
            er_age_rows = parse_sql_result(er_age_result)
            if er_age_rows and len(er_age_rows) > 0:
                pa = er_age_rows[0].get('patient_age')
                pau = (er_age_rows[0].get('patient_age_unit') or '').lower()
                if pa is not None:
                    if 'year' in pau or pau == '':
                        age_years = float(pa)
                    elif 'month' in pau:
                        age_years = float(pa) / 12.0
                    elif 'day' in pau:
                        age_years = float(pa) / 365.25
                    age_source = "examination_report.patient_age"

        # =========================================================================
        # Step 2: Collect clinical text from EHR
        # =========================================================================

        # 2a. Admission record
        sql_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT physical_examination, intact_physical_examination,
                           chief_complaints, present_illness
                           FROM admission_record
                           WHERE patient_id = '{patient_id}'
                           LIMIT 1"""
            }
        )
        rows = parse_sql_result(sql_result)
        if rows and len(rows) > 0:
            row = rows[0]
            physical_exam = row.get('physical_examination', '') or ''
            intact_exam = row.get('intact_physical_examination', '') or ''
            chief_complaints = row.get('chief_complaints', '') or ''
            present_illness = row.get('present_illness', '') or ''
            combined_text += (physical_exam + ' ' + intact_exam + ' '
                            + chief_complaints + ' ' + present_illness + ' ')
            found_pgcs = extract_explicit_pgcs(
                physical_exam + ' ' + intact_exam)
            if found_pgcs:
                explicit_pgcs = found_pgcs
                pgcs_source = "admission_record"

        # 2b. Examination reports
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT medical_history, exam_findings, exam_conclusion,
                           intact_exam_report, summary_note
                           FROM examination_report
                           WHERE patient_id = '{patient_id}'
                           ORDER BY exam_time ASC"""
            }
        )
        exam_rows = parse_sql_result(exam_result)
        for erow in exam_rows:
            exam_text = ' '.join([
                erow.get('medical_history', '') or '',
                erow.get('exam_findings', '') or '',
                erow.get('exam_conclusion', '') or '',
                erow.get('intact_exam_report', '') or '',
                erow.get('summary_note', '') or '',
            ])
            combined_text += exam_text + ' '
            if explicit_pgcs is None:
                found_pgcs = extract_explicit_pgcs(exam_text)
                if found_pgcs:
                    explicit_pgcs = found_pgcs
                    pgcs_source = "examination_report"

        # 2c. Diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT diagnosis_name FROM diagnostic_record
                           WHERE patient_id = '{patient_id}'"""
            }
        )
        diag_rows = parse_sql_result(diag_result)
        for drow in diag_rows:
            diag_text = drow.get('diagnosis_name', '') or ''
            combined_text += diag_text + ' '
            if explicit_pgcs is None:
                found_pgcs = extract_explicit_pgcs(diag_text)
                if found_pgcs:
                    explicit_pgcs = found_pgcs
                    pgcs_source = "diagnostic_record"

        # 2d. Vital signs for context
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT systolic_pressure, heart_rate, breathe
                           FROM vital_signs
                           WHERE patient_id = '{patient_id}'
                           ORDER BY measure_time ASC LIMIT 1"""
            }
        )
        vs_rows = parse_sql_result(vs_result)
        vs_row = vs_rows[0] if vs_rows and len(vs_rows) > 0 else {}

        # =========================================================================
        # Step 3: Detect intubation
        # =========================================================================
        intubation_keywords_substring = [
            'intubated', 'endotracheal tube', 'et tube', 'e.t.t.',
            'on ventilator', 'mechanical ventilation',
            'nonverbal due to ett', 'nonverbal due to endotracheal',
            'nonverbal due to intubation', 'cannot verbalize',
            'unable to speak', 'oral intubation', 'nasal intubation',
            'tracheostomy', 'trach tube',
        ]
        intubation_keywords_word_boundary = [
            r'\bett\b', r'\bventilated\b',
        ]
        text_lower_for_intubation = combined_text.lower()
        is_intubated = any(kw in text_lower_for_intubation
                          for kw in intubation_keywords_substring)
        if not is_intubated:
            is_intubated = any(
                re.search(pattern, text_lower_for_intubation)
                for pattern in intubation_keywords_word_boundary)

        # =========================================================================
        # Step 4: Get age-appropriate verbal mapping
        # =========================================================================
        verbal_mapping, verbal_scale_name = get_verbal_mapping(age_years)

        # =========================================================================
        # Step 5: Score GCS components
        # =========================================================================
        explicit_components = extract_explicit_gcs_components(combined_text)

        # Eye opening
        e_score_kw, e_desc_kw = score_component(combined_text, EYE_RESPONSES)
        # Motor response
        m_score_kw, m_desc_kw = score_component(combined_text, MOTOR_RESPONSES)
        # Verbal response (age-appropriate)
        if is_intubated:
            v_score_kw = 1
            v_desc_kw = '1T (Intubated - cannot assess verbal response)'
        else:
            v_score_kw, v_desc_kw = score_component(combined_text, verbal_mapping)

        # Prefer explicit component notation over keyword matching
        e_score = (explicit_components['eye']
                   if explicit_components and explicit_components['eye'] is not None
                   else e_score_kw)
        if explicit_components and explicit_components['eye'] is not None and e_score_kw is None:
            e_desc = get_description(explicit_components['eye'], EYE_RESPONSES) + \
                     f' (explicit notation E={explicit_components["eye"]})'
        elif explicit_components and explicit_components['eye'] is not None and e_score_kw is not None:
            e_desc = e_desc_kw
        else:
            e_desc = e_desc_kw

        v_score = 1 if is_intubated else (
            explicit_components['verbal']
            if explicit_components and explicit_components['verbal'] is not None
            else v_score_kw)
        if is_intubated:
            v_desc = '1T (Intubated - cannot assess verbal response)'
        elif explicit_components and explicit_components['verbal'] is not None and v_score_kw is None:
            v_desc = get_description(explicit_components['verbal'],
                                     verbal_mapping) + \
                     f' (explicit notation V={explicit_components["verbal"]})'
        else:
            v_desc = v_desc_kw

        m_score = (explicit_components['motor']
                   if explicit_components and explicit_components['motor'] is not None
                   else m_score_kw)
        if explicit_components and explicit_components['motor'] is not None and m_score_kw is None:
            m_desc = get_description(explicit_components['motor'],
                                     MOTOR_RESPONSES) + \
                     f' (explicit notation M={explicit_components["motor"]})'
        elif explicit_components and explicit_components['motor'] is not None and m_score_kw is not None:
            m_desc = m_desc_kw
        else:
            m_desc = m_desc_kw

        # =========================================================================
        # Step 6: Clinical inference for eye opening
        # =========================================================================
        def get_negated_eye_levels(text):
            text_lower = text.lower()
            negated_levels = set()
            for score, keywords in EYE_RESPONSES.items():
                for keyword in keywords:
                    if keyword in text_lower and is_negated(text_lower, keyword):
                        negated_levels.add(score)
                        break
            return negated_levels

        e_inferred = False
        negated_eye_levels = get_negated_eye_levels(
            combined_text) if e_score is None else set()

        if e_score is None and m_score is not None:
            if not is_intubated and v_score is not None:
                if m_score >= 6 and v_score >= 4:
                    e_score = 4
                    e_desc = 'Spontaneous (inferred from motor/verbal responses)'
                    e_inferred = True
                elif m_score >= 5 and v_score >= 3:
                    e_score = 3
                    e_desc = 'To voice (inferred from motor/verbal responses)'
                    e_inferred = True
                elif m_score >= 4:
                    e_score = 2
                    e_desc = 'To pain (inferred from motor/verbal responses)'
                    e_inferred = True
            elif is_intubated:
                if m_score >= 6 and 4 not in negated_eye_levels:
                    e_score = 4
                    e_desc = 'Spontaneous (inferred from motor response)'
                    e_inferred = True
                elif m_score >= 5 and 3 not in negated_eye_levels:
                    e_score = 3
                    e_desc = 'To voice (inferred from motor response)'
                    e_inferred = True
                elif m_score >= 5 and 2 not in negated_eye_levels:
                    e_score = 2
                    e_desc = 'To pain (inferred from motor response)'
                    e_inferred = True

        if e_score is None and negated_eye_levels and m_score is not None:
            max_negated = max(negated_eye_levels)
            if max_negated >= 2:
                e_score = 1
                negated_str = ', '.join(f'E={x}' for x in sorted(negated_eye_levels))
                e_desc = f'None (higher levels negated: {negated_str}; eye opening to pain not documented)'
                e_inferred = True

        # =========================================================================
        # Step 7: Calculate total pGCS
        # =========================================================================
        component_pgcs = None
        if e_score is not None and v_score is not None and m_score is not None:
            component_pgcs = e_score + v_score + m_score

        if component_pgcs is not None:
            pgcs_total = component_pgcs
            severity = classify_severity(pgcs_total)
            airway_assessment = assess_airway_need(pgcs_total)
            if is_intubated:
                calculation_method = "Component-based (E + 1T + M) - Intubated: verbal scored as 1T"
            elif e_inferred:
                calculation_method = "Component-based (E + V + M) - Eye opening inferred"
            else:
                calculation_method = "Component-based (E + V + M)"
        elif explicit_pgcs is not None:
            pgcs_total = explicit_pgcs
            severity = classify_severity(pgcs_total)
            airway_assessment = assess_airway_need(pgcs_total)
            calculation_method = f"Explicit pGCS found in {pgcs_source}"
            if e_score is None:
                e_desc = "Derived from explicit pGCS"
            if v_score is None:
                v_desc = "Derived from explicit pGCS"
            if m_score is None:
                m_desc = "Derived from explicit pGCS"
        else:
            pgcs_total = None
            severity = "Unable to calculate"
            airway_assessment = "Unable to assess"
            calculation_method = "Insufficient data"

        # =========================================================================
        # Step 8: Print results
        # =========================================================================
        print("=" * 60)
        print("PEDIATRIC GLASGOW COMA SCALE (pGCS) ASSESSMENT")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        if age_years is not None:
            if age_years < 1:
                age_display = f"{age_years * 12:.1f} months"
            else:
                age_display = f"{age_years:.1f} years"
        else:
            age_display = "Unknown"
        print(f"Patient Age: {age_display}")
        print(f"Verbal Scale Used: {verbal_scale_name}")
        print(f"Age Source: {age_source or 'Not found'}")
        print("-" * 60)
        print()
        print("COMPONENT SCORES:")
        print(f"  Eye Opening Response (E):  {e_score if e_score else 'N/A':<4} - {e_desc if e_desc else 'Not documented'}")
        print(f"  Verbal Response (V):       {v_score if v_score else 'N/A':<4} - {v_desc if v_desc else 'Not documented'}")
        print(f"  Motor Response (M):        {m_score if m_score else 'N/A':<4} - {m_desc if m_desc else 'Not documented'}")
        print()
        print(f"TOTAL pGCS SCORE: {pgcs_total if pgcs_total else 'N/A'}")
        print(f"SEVERITY: {severity}")
        print(f"CALCULATION METHOD: {calculation_method}")
        print()
        print("-" * 60)
        print("CLINICAL INTERPRETATION:")
        print(f"  {airway_assessment}")
        print()
        if pgcs_total is not None:
            if is_intubated:
                print("  ⚠️  Intubated patient: Verbal response scored as 1T")
                print("     The true pGCS may be higher than the numerical score suggests.")
                print("     Consider documenting pre-intubation pGCS if available.")
            if pgcs_total <= 8 and not is_intubated:
                print("  ⚠️  pGCS ≤8: Consider definitive airway management (intubation)")
            if pgcs_total < 15:
                print("  ⚠️  pGCS <15: Cannot reliably clear spine clinically; imaging required")
        print()
        print("-" * 60)
        print("INITIAL VITALS (for context):")
        if vs_row:
            print(f"  SBP: {vs_row.get('systolic_pressure', 'N/A')} mmHg")
            print(f"  HR:  {vs_row.get('heart_rate', 'N/A')} bpm")
            print(f"  RR:  {vs_row.get('breathe', 'N/A')}/min")
        else:
            print("  No vital signs data available")
        print()
        print("=" * 60)

        # Return structured result
        result = {
            "patient_id": patient_id,
            "age_years": round(age_years, 1) if age_years is not None else None,
            "age_source": age_source,
            "verbal_scale_used": verbal_scale_name,
            "is_intubated": is_intubated,
            "eye_response": e_score,
            "eye_description": e_desc,
            "verbal_response": v_score,
            "verbal_description": v_desc,
            "motor_response": m_score,
            "motor_description": m_desc,
            "pgcs_total": pgcs_total,
            "severity": severity,
            "calculation_method": calculation_method,
            "airway_assessment": airway_assessment
        }
        print("\nSTRUCTURED OUTPUT:")
        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Pediatric Glasgow Coma Scale (pGCS) for a patient")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID to assess")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
