#!/usr/bin/env python3
"""
Glasgow Coma Scale (GCS) Calculator

Calculates GCS score based on neurological assessment documented in the EHR.
Parses physical examination text, examination reports, and diagnostic records
for eye, verbal, and motor response descriptions, as well as explicit GCS scores.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


# GCS component scoring mappings
EYE_RESPONSES = {
    4: ["spontaneous", "opens eyes spontaneously", "eyes open spontaneously", "awake and eyes open", "awake and alert", "alert and awake"],
    3: ["eyes open to voice", "opens eyes to voice", "eye opening to voice", "opening eyes to voice", "open to voice", "open to verbal", "to voice", "to verbal", "verbal stimulus", "arousable to voice", "arousable to stimulation", "drowsy but arousable", "arousable with minor stimulation", "arousable with stimulation"],
    2: ["eyes open to pain", "opens eyes to pain", "eye opening to pain", "open to pain", "to painful stimulus", "painful stimulus", "arousable to pain", "arousable only to pain", "opens to painful stimulation", "opens to painful stimulus", "eye opening to painful stimulation", "opens eyes to painful stimulation", "open to painful stimulation", "open to painful stimulus", "painful stimulation only", "painful stimulus only"],
    1: ["no eye opening", "no eye movement", "no eye", "unarousable", "not arousable"],
}

VERBAL_RESPONSES = {
    5: ["oriented x3", "oriented to person, place, and time", "alert and oriented x3", "fully oriented", "knows who where when"],
    4: ["confused", "disoriented", "disoriented but converses", "answers but confused", "speech sounds confused", "confused speech", "confused conversation", "speech confused", "oriented to person and place", "oriented to person and general place", "oriented to person", "partially oriented", "orientation errors"],
    3: ["inappropriate words", "inappropriate", "intelligible words but no conversation", "shouting", "cursing"],
    2: ["incomprehensible sounds", "incomprehensible", "moans", "groans", "groaning"],
    1: ["no verbal response", "no sounds", "intubated", "no verbal"],
}

MOTOR_RESPONSES = {
    6: ["obeys commands", "obey commands", "follows commands", "following commands", "obeys command", "obeying commands", "follows simple commands", "following simple commands", "follow commands", "follows command"],
    5: ["localizes pain", "localizes", "localizing", "purposeful movement", "reaches toward", "moves toward painful stimulus"],
    4: ["withdrawal", "withdraws", "withdraw", "pulls away", "hold without drift", "holds without drift", "holding without drift", "antigravity", "anti-gravity", "moves against gravity", "movement against gravity"],
    3: ["abnormal flexion", "decorticate", "flexor posturing", "flexor response", "flexion to painful", "flexion to noxious", "flexion to pain", "upper extremities exhibit flexion", "arms flex", "arms flex to", "flex to painful stimulation", "flexion to painful stimulation"],
    2: ["decerebrate", "extensor posturing", "extensor response"],
    1: ["no motor response", "no movement", "flaccid", "no motor", "no effort against gravity"],
}

# Patterns that should NOT trigger a GCS component match (false positive contexts)
MOTOR_FALSE_POSITIVE_PATTERNS = [
    r'\bextension\b(?=\s*(?:of|into|from|to|involving|present))',  # e.g., 'intraventricular extension'
    r'\bextension\b(?=.*(?:hemorrhage|hematoma|fracture|injury|SAH|IVH))',  # radiologic extension
    r'\bflexion\b(?=.*(?:neck|cervical|nuchal|limited))',  # neck flexion context
    r'\blimited\s+flexion\b',  # 'limited flexion' (neck stiffness)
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
    r'\bdisoriented\b',  # 'oriented' inside 'disoriented' should not match V=5
    r'\bdisoriented\b.*\boriented\b',  # disoriented followed by oriented still means confused
]

# Negation patterns that indicate a keyword is being negated (not present)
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
    r'unable\s+to\s+',
    r'does\s+not\s+answer\s+questions\s+or\s+',  # specific: 'does not answer questions or follow commands'
    r'unresponsive\s+',  # e.g., 'Unresponsive to voice' negates 'to voice'
]


def is_false_positive(text_lower, keyword, mapping):
    """Check if a keyword match is a false positive based on surrounding context."""
    if mapping == EYE_RESPONSES:
        # Check eye-specific false positive patterns
        for pattern in EYE_FALSE_POSITIVE_PATTERNS:
            if re.search(pattern, text_lower):
                if keyword in ['spontaneous', 'opens eyes spontaneously', 'eyes open spontaneously']:
                    return True
        # Extra check: 'spontaneous' near respiratory/ventilation context
        if keyword in ['spontaneous', 'opens eyes spontaneously', 'eyes open spontaneously', 'awake and alert', 'alert and awake']:
            idx = text_lower.find('spontaneous')
            if idx != -1:
                start = max(0, idx - 30)
                end = min(len(text_lower), idx + 60)
                context = text_lower[start:end]
                respiratory_terms = ['breath', 'respirat', 'ventilat', 'breathing']
                if any(term in context for term in respiratory_terms):
                    return True
    if mapping == VERBAL_RESPONSES:
        # Check verbal-specific false positive patterns
        for pattern in VERBAL_FALSE_POSITIVE_PATTERNS:
            if re.search(pattern, text_lower):
                if keyword in ['oriented', 'alert and oriented', 'oriented x', 'knows who where when']:
                    return True
        # Extra check: 'oriented' appearing only as part of 'disoriented'
        if keyword in ['oriented', 'alert and oriented', 'oriented x', 'knows who where when']:
            # Find all occurrences of 'oriented' and check if any is NOT preceded by 'dis'
            standalone_oriented = re.findall(r'(?<!dis)\boriented\b', text_lower)
            if not standalone_oriented:
                return True
    if mapping == MOTOR_RESPONSES:
        # Check motor-specific false positive patterns
        for pattern in MOTOR_FALSE_POSITIVE_PATTERNS:
            if re.search(pattern, text_lower):
                # If the matched keyword is one of the ambiguous ones
                if keyword in ['extension', 'flexion', 'flexor']:
                    return True
        # Extra check: 'extension' near radiologic terms
        if keyword == 'extension':
            # Find the position of 'extension' in text
            idx = text_lower.find('extension')
            # Check surrounding context (100 chars around)
            start = max(0, idx - 50)
            end = min(len(text_lower), idx + 60)
            context = text_lower[start:end]
            radiologic_terms = ['hemorrhage', 'hematoma', 'intraventricular', 'sulci', 'cistern',
                               'subarachnoid', 'fracture', 'injury', 'ivh', 'sah', 'ct', 'mri',
                               'scan', 'imaging', 'volume']
            if any(term in context for term in radiologic_terms):
                return True
        if keyword == 'flexion':
            idx = text_lower.find('flexion')
            start = max(0, idx - 50)
            end = min(len(text_lower), idx + 60)
            context = text_lower[start:end]
            neck_terms = ['neck', 'cervical', 'nuchal', 'limited', 'stiffness', 'meningeal']
            if any(term in context for term in neck_terms):
                return True
    return False


def is_negated(text_lower, keyword):
    """Check if a keyword is preceded by a negation pattern in the text.
    Only considers negation within the same clause (no sentence/clause boundary
    like semicolons, periods, or colons between the negation and the keyword).
    """
    idx = text_lower.find(keyword)
    if idx == -1:
        return False
    # Check the 60 characters before the keyword for negation patterns
    prefix = text_lower[max(0, idx - 60):idx]
    # Find the last clause boundary before the keyword
    clause_boundary_idx = -1
    for boundary_char in [';', '.', ':', '!', '?']:
        pos = prefix.rfind(boundary_char)
        if pos > clause_boundary_idx:
            clause_boundary_idx = pos
    # Only check the part of the prefix after the last clause boundary
    if clause_boundary_idx >= 0:
        prefix = prefix[clause_boundary_idx + 1:]
    for neg_pattern in NEGATION_PATTERNS:
        if re.search(neg_pattern, prefix):
            return True
    return False


def score_component(text, mapping):
    """
    Score a GCS component by matching text against keyword mappings.
    Searches ALL keywords sorted by length (longest first) across all score levels,
    then by score (highest first). This ensures that more specific phrases like
    'eyes open to voice' match before shorter generic ones like 'eyes open'.
    Also filters out false positive matches based on clinical context.
    Returns the score and the matched description.
    """
    text_lower = text.lower()

    # Collect all (keyword, score) pairs and sort by keyword length (descending)
    # then by score (descending) so the most specific, highest-scoring match wins
    all_keywords = []
    for score, keywords in mapping.items():
        for keyword in keywords:
            all_keywords.append((keyword, score))

    # Sort: longest keyword first, then highest score first
    all_keywords.sort(key=lambda x: (-len(x[0]), -x[1]))

    # Collect ALL valid (non-negated, non-false-positive) matches
    valid_matches = []
    for keyword, score in all_keywords:
        if keyword in text_lower:
            # Check for false positive context
            if is_false_positive(text_lower, keyword, mapping):
                continue
            # Check if the keyword is negated (e.g., 'does not follow commands')
            if is_negated(text_lower, keyword):
                continue
            valid_matches.append((score, keyword))

    if valid_matches:
        # Return the highest-scoring match (GCS uses best response)
        valid_matches.sort(key=lambda x: -x[0])
        best_score, best_keyword = valid_matches[0]
        return best_score, get_description(best_score, mapping)

    return None, None


def get_description(score, mapping):
    """Get the human-readable description for a given GCS score."""
    descriptions = {
        # Eye responses
        (4, 'eye'): 'Spontaneous',
        (3, 'eye'): 'To voice',
        (2, 'eye'): 'To pain',
        (1, 'eye'): 'None',
        # Verbal responses
        (5, 'verbal'): 'Oriented',
        (4, 'verbal'): 'Confused',
        (3, 'verbal'): 'Inappropriate words',
        (2, 'verbal'): 'Incomprehensible sounds',
        (1, 'verbal'): 'None',
        # Motor responses
        (6, 'motor'): 'Obeys commands',
        (5, 'motor'): 'Localizes pain',
        (4, 'motor'): 'Withdrawal',
        (3, 'motor'): 'Abnormal flexion',
        (2, 'motor'): 'Extension',
        (1, 'motor'): 'None',
    }

    # Determine which component this mapping is for
    if mapping == EYE_RESPONSES:
        component = 'eye'
    elif mapping == VERBAL_RESPONSES:
        component = 'verbal'
    elif mapping == MOTOR_RESPONSES:
        component = 'motor'
    else:
        component = 'unknown'

    return descriptions.get((score, component), 'Unknown')


def classify_severity(gcs_total):
    """Classify GCS total score into severity category."""
    if gcs_total >= 13:
        return "Mild (13-15)"
    elif gcs_total >= 9:
        return "Moderate (9-12)"
    else:
        return "Severe (3-8)"


def assess_spine_clearance_reliability(gcs_total):
    """Assess if the patient is reliable for clinical spinal clearance."""
    if gcs_total == 15:
        return "Patient is reliable for clinical spinal clearance (GCS 15)"
    elif gcs_total >= 13:
        return "Patient is NOT fully reliable for clinical spinal clearance - imaging recommended (GCS <15)"
    elif gcs_total >= 9:
        return "Patient is NOT reliable for clinical spinal clearance - imaging required (GCS <15)"
    else:
        return "Patient is NOT reliable for clinical spinal clearance - imaging required, consider intubation (GCS ≤8)"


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
        # Handle case where 'result' is a string (e.g., 'No results returned') instead of a list
        if isinstance(result_value, list):
            return result_value
        else:
            return []
    elif isinstance(result_data, list):
        return result_data
    return [result_data]


def extract_explicit_gcs(text):
    """Extract an explicit GCS score from text (e.g., 'GCS 13', 'GCS=13', 'GCS: 13')."""
    patterns = [
        r'[Gg][Cc][Ss]\s*[=:]?\s*(\d{1,2})\b',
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
    """Extract explicit GCS component scores from notation like 'E3 V4 M6', 'E=3 V=4 M=6', etc.
    Returns a dict with 'eye', 'verbal', 'motor' keys and integer scores, or None for missing.
    """
    # Match patterns like E3, E=3, E:3, E 3 (with optional separators)
    e_match = re.search(r'\bE\s*[=:]?\s*([1-4])\b', text, re.IGNORECASE)
    v_match = re.search(r'\bV\s*[=:]?\s*([1-5])\b', text, re.IGNORECASE)
    m_match = re.search(r'\bM\s*[=:]?\s*([1-6])\b', text, re.IGNORECASE)

    # Only return if at least one component is found AND the components are
    # in a GCS-like context (i.e., at least two of E/V/M are present together,
    # or the pattern looks like a GCS notation)
    components = {
        'eye': int(e_match.group(1)) if e_match else None,
        'verbal': int(v_match.group(1)) if v_match else None,
        'motor': int(m_match.group(1)) if m_match else None,
    }

    found_count = sum(1 for v in components.values() if v is not None)
    if found_count >= 2:
        return components
    elif found_count == 1:
        # Single component could be a false positive (e.g., 'M' in 'MRI')
        # Only accept if it's part of a clear GCS notation context
        # Check if the single match is near other GCS-related text
        return None
    return None


async def main(patient_id):
    """Main function to calculate GCS for a given patient."""

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Collect all text sources for GCS assessment
        combined_text = ""
        explicit_gcs = None
        gcs_source = None

        # 1. Query admission record for physical examination text
        sql_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT physical_examination, intact_physical_examination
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
            combined_text += physical_exam + ' ' + intact_exam + ' '

            # Check for explicit GCS in admission record
            found_gcs = extract_explicit_gcs(physical_exam + ' ' + intact_exam)
            if found_gcs:
                explicit_gcs = found_gcs
                gcs_source = "admission_record"

        # 2. Query examination_report for GCS data (medical_history, exam_findings, etc.)
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT medical_history, exam_findings, exam_conclusion, intact_exam_report, summary_note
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

            # Check for explicit GCS in examination reports
            if explicit_gcs is None:
                found_gcs = extract_explicit_gcs(exam_text)
                if found_gcs:
                    explicit_gcs = found_gcs
                    gcs_source = "examination_report"

        # 3. Query diagnostic_record for GCS data
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT diagnosis_name
                           FROM diagnostic_record
                           WHERE patient_id = '{patient_id}'"""
            }
        )

        diag_rows = parse_sql_result(diag_result)
        for drow in diag_rows:
            diag_text = drow.get('diagnosis_name', '') or ''
            combined_text += diag_text + ' '

            if explicit_gcs is None:
                found_gcs = extract_explicit_gcs(diag_text)
                if found_gcs:
                    explicit_gcs = found_gcs
                    gcs_source = "diagnostic_record"

        # 4. Query vital_signs for context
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

        # Detect intubation FIRST - this critically affects verbal scoring
        # Use word-boundary regex for short keywords (like 'ett') to avoid false
        # positive substring matches (e.g., 'ett' inside 'silhouette').
        intubation_keywords_substring = [
            'intubated', 'endotracheal tube', 'et tube', 'e.t.t.',
            'on ventilator', 'mechanical ventilation',
            'nonverbal due to ett', 'nonverbal due to endotracheal',
            'nonverbal due to intubation', 'cannot verbalize', 'unable to speak',
            'oral intubation', 'nasal intubation', 'tracheostomy', 'trach tube',
        ]
        # Short keywords that must match as whole words only (to avoid substring false positives)
        intubation_keywords_word_boundary = [
            r'\bett\b', r'\bventilated\b',
        ]
        text_lower_for_intubation = combined_text.lower()
        is_intubated = any(kw in text_lower_for_intubation for kw in intubation_keywords_substring)
        if not is_intubated:
            is_intubated = any(re.search(pattern, text_lower_for_intubation) for pattern in intubation_keywords_word_boundary)

        # Try extracting explicit GCS component notation (e.g., 'E3 V4 M6') from all text sources
        explicit_components = extract_explicit_gcs_components(combined_text)

        # Score GCS components from text using keyword matching
        e_score_kw, e_desc_kw = score_component(combined_text, EYE_RESPONSES)
        m_score_kw, m_desc_kw = score_component(combined_text, MOTOR_RESPONSES)

        # Verbal scoring: if intubated, standard convention is V=1T
        if is_intubated:
            v_score_kw = 1
            v_desc_kw = '1T (Intubated - cannot assess verbal response)'
        else:
            v_score_kw, v_desc_kw = score_component(combined_text, VERBAL_RESPONSES)

        # Prefer explicit component notation over keyword matching
        e_score = explicit_components['eye'] if explicit_components and explicit_components['eye'] is not None else e_score_kw
        e_desc = get_description(explicit_components['eye'], EYE_RESPONSES) if explicit_components and explicit_components['eye'] is not None and e_score_kw is None else (e_desc_kw or ('Explicit E=' + str(explicit_components['eye']) if explicit_components and explicit_components['eye'] is not None else None))
        if explicit_components and explicit_components['eye'] is not None and e_score_kw is None:
            e_desc = get_description(explicit_components['eye'], EYE_RESPONSES) + f' (explicit notation E={explicit_components["eye"]})'
        elif explicit_components and explicit_components['eye'] is not None and e_score_kw is not None:
            e_desc = e_desc_kw

        v_score = 1 if is_intubated else (explicit_components['verbal'] if explicit_components and explicit_components['verbal'] is not None else v_score_kw)
        if is_intubated:
            v_desc = '1T (Intubated - cannot assess verbal response)'
        elif explicit_components and explicit_components['verbal'] is not None and v_score_kw is None:
            v_desc = get_description(explicit_components['verbal'], VERBAL_RESPONSES) + f' (explicit notation V={explicit_components["verbal"]})'
        else:
            v_desc = v_desc_kw

        m_score = explicit_components['motor'] if explicit_components and explicit_components['motor'] is not None else m_score_kw
        if explicit_components and explicit_components['motor'] is not None and m_score_kw is None:
            m_desc = get_description(explicit_components['motor'], MOTOR_RESPONSES) + f' (explicit notation M={explicit_components["motor"]})'
        elif explicit_components and explicit_components['motor'] is not None and m_score_kw is not None:
            m_desc = m_desc_kw
        else:
            m_desc = m_desc_kw

        # Clinical inference for eye opening
        # Rule 1: Non-intubated patients - infer from motor and verbal responses
        #   if a patient follows commands (M=6) with verbal response >=4 (confused or oriented),
        #   they must have spontaneous eye opening (E=4) - you can't follow commands
        #   or converse meaningfully with eyes closed.
        # Rule 2: For intubated patients, if higher eye opening levels are explicitly
        #   negated (e.g., 'no spontaneous eye opening', 'unresponsive to voice')
        #   and no eye opening to pain is documented, infer E=1 with a clinical note.
        # Rule 3: For intubated patients with high motor scores (M≥5), infer eye opening
        #   from motor response if not contradicted by documented negations.
        def get_negated_eye_levels(text):
            """Check which eye opening levels are explicitly negated in the text."""
            text_lower = text.lower()
            negated_levels = set()
            for score, keywords in EYE_RESPONSES.items():
                for keyword in keywords:
                    if keyword in text_lower and is_negated(text_lower, keyword):
                        negated_levels.add(score)
                        break
            return negated_levels

        e_inferred = False
        negated_eye_levels = get_negated_eye_levels(combined_text) if e_score is None else set()

        if e_score is None and m_score is not None:
            if not is_intubated and v_score is not None:
                # Non-intubated: infer from motor + verbal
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
                # Intubated: infer from motor response if not contradicted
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

        # Fallback: if higher eye levels are explicitly negated and E is still None,
        # assign E=1 (no eye opening) since all documented higher levels are ruled out
        if e_score is None and negated_eye_levels and m_score is not None:
            max_negated = max(negated_eye_levels)
            if max_negated >= 2:
                e_score = 1
                negated_str = ', '.join(f'E={x}' for x in sorted(negated_eye_levels))
                e_desc = f'None (higher levels negated: {negated_str}; eye opening to pain not documented)'
                e_inferred = True

        # Calculate total GCS
        # For intubated patients, total = E + 1 + M (with T notation)
        component_gcs = None
        if e_score is not None and v_score is not None and m_score is not None:
            component_gcs = e_score + v_score + m_score

        # Prefer component-based GCS; fall back to explicit GCS if components incomplete
        if component_gcs is not None:
            gcs_total = component_gcs
            severity = classify_severity(gcs_total)
            spine_assessment = assess_spine_clearance_reliability(gcs_total)
            if is_intubated:
                calculation_method = f"Component-based (E + 1T + M) - Intubated: verbal scored as 1T"
            elif e_inferred:
                calculation_method = "Component-based (E + V + M) - Eye opening inferred from motor/verbal responses"
            else:
                calculation_method = "Component-based (E + V + M)"
        elif explicit_gcs is not None:
            gcs_total = explicit_gcs
            severity = classify_severity(gcs_total)
            spine_assessment = assess_spine_clearance_reliability(gcs_total)
            calculation_method = f"Explicit GCS found in {gcs_source}"
            # Mark individual components as derived if not found
            if e_score is None:
                e_desc = "Derived from explicit GCS"
            if v_score is None:
                v_desc = "Derived from explicit GCS"
            if m_score is None:
                m_desc = "Derived from explicit GCS"
        else:
            gcs_total = None
            severity = "Unable to calculate"
            spine_assessment = "Unable to assess"
            calculation_method = "Insufficient data"

        # Print results
        print("=" * 60)
        print("GLASGOW COMA SCALE (GCS) ASSESSMENT")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print("-" * 60)
        print()
        print("COMPONENT SCORES:")
        print(f"  Eye Opening Response (E):  {e_score if e_score else 'N/A':<4} - {e_desc if e_desc else 'Not documented'}")
        print(f"  Verbal Response (V):       {v_score if v_score else 'N/A':<4} - {v_desc if v_desc else 'Not documented'}")
        print(f"  Motor Response (M):        {m_score if m_score else 'N/A':<4} - {m_desc if m_desc else 'Not documented'}")
        print()
        print(f"TOTAL GCS SCORE: {gcs_total if gcs_total else 'N/A'}")
        print(f"SEVERITY: {severity}")
        print(f"CALCULATION METHOD: {calculation_method}")
        print()
        print("-" * 60)
        print("CLINICAL INTERPRETATION:")
        print(f"  {spine_assessment}")
        print()
        if gcs_total is not None:
            if is_intubated:
                print("  ⚠️  Intubated patient: Verbal response scored as 1T (cannot assess verbal response)")
                print("     The true GCS may be higher than the numerical score suggests.")
                print("     Consider documenting pre-intubation GCS if available for accuracy.")
            if gcs_total <= 8 and not is_intubated:
                print("  ⚠️  GCS ≤8: Consider definitive airway management (intubation)")
            if gcs_total < 15:
                print("  ⚠️  GCS <15: Cannot reliably clear spine clinically; imaging required")
            if gcs_total >= 13 and gcs_total < 15:
                print("  Note: Mild TBI category, but still not fully reliable for clinical decisions")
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
            "is_intubated": is_intubated,
            "eye_response": e_score,
            "eye_description": e_desc,
            "verbal_response": v_score,
            "verbal_description": v_desc,
            "motor_response": m_score,
            "motor_description": m_desc,
            "gcs_total": gcs_total,
            "severity": severity,
            "calculation_method": calculation_method,
            "spine_clearance_reliability": spine_assessment
        }
        print("\nSTRUCTURED OUTPUT:")
        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Glasgow Coma Scale (GCS) for a patient")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID to assess")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
