#!/usr/bin/env python3
"""
NIH Stroke Scale/Score (NIHSS) Calculator

Calculates the NIHSS score for a stroke patient based on clinical
examination findings retrieved from the EHR database.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import argparse
import asyncio
import re

from mymcp.manager import MCPManager


def _parse_mcp_result(result) -> list:
    """Parse MCP query result into a list of row dicts."""
    if not result:
        return []
    try:
        parsed = json.loads(result) if isinstance(result, str) else result
    except (json.JSONDecodeError, TypeError):
        return []
    # Result may be a list like [{"sql_id": 0, "result": "[...]"}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            try:
                rows = json.loads(inner) if isinstance(inner, str) else inner
            except (json.JSONDecodeError, TypeError):
                return []
            return rows if isinstance(rows, list) else []
        return parsed  # Already a list of rows
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from the EHR database."""
    data = {}

    # Query admission record for neurological examination
    admission_sql = f"""
    SELECT patient_id, visit_id, chief_complaints, present_illness,
           physical_examination, accessory_examination, admission_diagnosis,
           document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_sql}
    )
    rows = _parse_mcp_result(result)
    if rows:
        data["admission_record"] = rows[0]

    # Query vital signs
    vitals_sql = f"""
    SELECT patient_id, systolic_pressure, diastolic_pressure, pulse, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_sql}
    )
    rows = _parse_mcp_result(result)
    if rows:
        data["vital_signs"] = rows[0]

    # Query examination reports (CT/MRI)
    exam_sql = f"""
    SELECT patient_id, exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 5
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_sql}
    )
    rows = _parse_mcp_result(result)
    if rows:
        data["examination_reports"] = rows

    # Query laboratory results
    lab_sql = f"""
    SELECT patient_id, test_item_name, test_result, unit, abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 20
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_sql}
    )
    rows = _parse_mcp_result(result)
    if rows:
        data["laboratory_results"] = rows

    # Query diagnostic records
    diag_sql = f"""
    SELECT patient_id, diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC LIMIT 10
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_sql}
    )
    rows = _parse_mcp_result(result)
    if rows:
        data["diagnostic_records"] = rows

    return data


def normalize_text(text: str) -> str:
    """Normalize Unicode characters for consistent regex matching."""
    # Replace en-dash (U+2013) and em-dash (U+2014) with regular hyphen
    text = text.replace('\u2013', '-').replace('\u2014', '-')
    # Replace other common Unicode dashes
    text = text.replace('\u2212', '-')  # minus sign
    text = text.replace('\u2010', '-')  # hyphen
    text = text.replace('\u2011', '-')  # non-breaking hyphen
    # Replace semicolons and commas with periods so [^.]* boundaries work correctly
    # Clinical text often uses semicolons and commas to separate distinct findings
    text = text.replace(';', '.')
    text = text.replace(',', '.')
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    return text


def parse_neuro_exam(physical_exam: str) -> dict:
    """Parse key neurological findings from the physical examination text."""
    findings = {}
    text = physical_exam.lower() if physical_exam else ""
    text = normalize_text(text)

    # Level of consciousness
    if re.search(r'alert|awake|conscious(?!ness)', text):
        findings['loc'] = 'alert'
    elif re.search(r'lethargic|drowsy|somnolent', text):
        findings['loc'] = 'lethargic'
    elif re.search(r'stupor|obtunded|opens? eyes to (pain|noxious)|eyes to pain|eye opening to (pain|noxious)|arousable only (by|to) (pain|noxious)|depressed (level of )?consciousness|no eye opening to voice|no spontaneous eye opening|unresponsive to voice|unresponsive to (minor|verbal|auditory)', text):
        findings['loc'] = 'stuporous'
    elif re.search(r'coma|unresponsive to noxious|unresponsive to pain|no response to (noxious|pain)|no eye opening(?! to voice)', text):
        findings['loc'] = 'comatose'
    else:
        findings['loc'] = 'unknown'

    # Following commands (check NEGATION patterns FIRST)
    if re.search(r'unable to follow commands|can.?t follow commands|cannot follow commands|does not follow|no command following|not follow commands|does not follow commands|unable to follow any', text):
        findings['following_commands'] = False
        findings['loc_commands_explicit'] = 2  # Performs neither
    elif re.search(r'follows (one|1) of (two|2)|follows 1 of 2|performs? (one|1) of (two|2)|able to perform (one|1) of (two|2)', text):
        findings['following_commands'] = False
        findings['loc_commands_explicit'] = 1  # Performs one correctly
    elif re.search(r'follows commands with prompting|follows commands with assistance|follows simple commands with', text):
        findings['following_commands'] = False
        findings['loc_commands_explicit'] = 1  # Needs prompting = 1 (performs one correctly)
    elif re.search(r'follows commands inconsistently|inconsistently follows|follows.*inconsistent|inconsistent.*following commands', text):
        findings['following_commands'] = False
        findings['loc_commands_explicit'] = 1  # Inconsistent = performs one correctly
    elif re.search(r'following commands|follows (simple )?commands|able to follow|can follow', text):
        findings['following_commands'] = True
    else:
        findings['following_commands'] = False

    # Gaze (check negated patterns first)
    if re.search(r'no gaze deviation|without gaze deviation|eom intact|extraocular.*intact', text):
        findings['gaze'] = 'normal'
    elif re.search(r'forced.*gaze|forced deviation|total gaze palsy|conjugate deviation.*not overcome|not overcome (to |)midline|unable to cross midline|inability to cross midline|cannot cross midline|unable to deviate|cannot deviate|cannot be overcome|cannot be overcome.*midline|deviation.*cannot.*overcome', text):
        findings['gaze'] = 'forced_deviation'
    elif re.search(r'gaze deviation|gaze preference|partial gaze palsy|gaze palsy|conjugate deviation|gaze limitation|gaze limited', text):
        findings['gaze'] = 'partial_deviation'
    elif re.search(r'\bpreference\b', text):
        # Standalone 'preference' (e.g., 'leftward preference') implies partial gaze
        findings['gaze'] = 'partial_deviation'
    else:
        findings['gaze'] = 'unknown'

    # Visual fields
    if re.search(r'visual fields full|vf full|intact visual', text):
        findings['visual_fields'] = 'full'
    elif re.search(r'complete hemianopia|total hemianopia|dense hemianopia|full hemianopia|homonymous hemianopia(?!.*(partial|suspected))', text):
        findings['visual_fields'] = 'complete_hemianopia'
    elif re.search(r'partial hemianopia|hemianopsia|quadrantanopia|quadrant anopia|partial[^.]*hemianopia', text):
        findings['visual_fields'] = 'partial_hemianopia'
    elif re.search(r'no blink.to.threat bilaterally|bilaterally.*no blink.to.threat|absent blink.to.threat bilateral|bilateral.*absent blink.to.threat|bilateral hemianopia|double hemianopia|cortical blindness', text):
        findings['visual_fields'] = 'bilateral_hemianopia'
    elif re.search(r'absent blink.to.threat|blink.to.threat absent|no blink.to.threat|suspected hemianopia|hemianopia suspected', text):
        findings['visual_fields'] = 'complete_hemianopia'
    elif re.search(r'partial[^.]*visual field|partial[^.]*homonymous|homonymous[^.]*(deficit|defect|hemianopia|hemianopsia|loss|cut)|visual field deficit|visual field defect|visual field cut|visual field loss|field (deficit|defect|cut)', text):
        findings['visual_fields'] = 'partial_hemianopia'
    elif re.search(r'hemianopia|visual field (cut|defect|loss)|visual disturb|visual deficit|field cut', text):
        findings['visual_fields'] = 'complete_hemianopia'  # Default unspecified hemianopia to complete
    else:
        findings['visual_fields'] = 'unknown'

    # Facial weakness
    if re.search(r'facial weakness|face.*droop|facial droop|facial palsy|no volitional facial', text):
        if re.search(r'complete[^.;]*facial|total[^.;]*facial|severe\s+facial|dense[^.;]*(facial|face|droop)|no volitional facial', text):
            findings['facial_palsy'] = 'complete'
        elif re.search(r'lower facial|partial facial|moderate facial|facial droop|face droop', text):
            findings['facial_palsy'] = 'partial'
        else:
            findings['facial_palsy'] = 'partial'  # Default to partial if facial droop/weakness mentioned without severity
    elif re.search(r'no facial|face.*normal|facial symmetry( preserved)?|facial.*symmetric|symmetric face|facial.*intact', text):
        findings['facial_palsy'] = 'none'
    else:
        findings['facial_palsy'] = 'unknown'

    # Motor findings
    # NOTE: text is already lowercased, so all patterns must use lowercase
    # STEP 1: Pre-parse abbreviated motor notation FIRST (highest precision)
    # e.g., "lue/lle 5/5, rue 2/5, rle 3/5" - this is precise clinical shorthand
    def _muscle_grade_to_nihss(grade):
        """Convert muscle strength grade (0-5) to NIHSS motor score (0-4)."""
        grade_map = {5: 0, 4: 1, 3: 2, 2: 3, 1: 3, 0: 4}
        return grade_map.get(grade, 'unknown')

    # Combined notation: "lue/lle X/5" (same grade for both arm and leg on one side)
    for side_pattern, arm_key, leg_key in [
        (r'\b(lue)/(lle)\s+(\d)/5\b', 'motor_arm_left', 'motor_leg_left'),
        (r'\b(rue)/(rle)\s+(\d)/5\b', 'motor_arm_right', 'motor_leg_right'),
    ]:
        m = re.search(side_pattern, text)
        if m:
            grade = int(m.group(3))
            findings[arm_key] = _muscle_grade_to_nihss(grade)
            findings[leg_key] = _muscle_grade_to_nihss(grade)

    # Individual notation: "lue X/5", "rue X/5", "lle X/5", "rle X/5"
    for abbrev, key in [('lue', 'motor_arm_left'), ('lle', 'motor_leg_left'),
                         ('rue', 'motor_arm_right'), ('rle', 'motor_leg_right')]:
        m = re.search(r'\b' + abbrev + r'\s+(\d)/5\b', text)
        if m:
            grade = int(m.group(1))
            findings[key] = _muscle_grade_to_nihss(grade)

    # Full-word notation: "right arm X/5", "left arm X/5", "right leg X/5", "left leg X/5"
    for full, key in [('right arm', 'motor_arm_right'), ('left arm', 'motor_arm_left'),
                       ('right leg', 'motor_leg_right'), ('left leg', 'motor_leg_left')]:
        m = re.search(r'\b' + re.escape(full) + r'\s+(\d)/5\b', text)
        if m and (findings.get(key) == 'unknown' or findings.get(key) is None):
            grade = int(m.group(1))
            findings[key] = _muscle_grade_to_nihss(grade)

    # Combined full-word notation: "left arm/leg X/5" (same grade for arm and leg on one side)
    for side, arm_key, leg_key in [('left', 'motor_arm_left', 'motor_leg_left'),
                                    ('right', 'motor_arm_right', 'motor_leg_right')]:
        m = re.search(r'\b' + side + r' arm/leg\s+(\d)/5\b', text)
        if m:
            grade = int(m.group(1))
            nihss_score = _muscle_grade_to_nihss(grade)
            if findings.get(arm_key) == 'unknown' or findings.get(arm_key) is None:
                findings[arm_key] = nihss_score
            if findings.get(leg_key) == 'unknown' or findings.get(leg_key) is None:
                findings[leg_key] = nihss_score

    # "left/right strength X/5" pattern (affects both arm and leg on that side)
    for side, arm_key, leg_key in [('left', 'motor_arm_left', 'motor_leg_left'),
                                    ('right', 'motor_arm_right', 'motor_leg_right')]:
        m = re.search(r'\b' + side + r' strength\s+(\d)/5\b', text)
        if m:
            grade = int(m.group(1))
            nihss_score = _muscle_grade_to_nihss(grade)
            if findings.get(arm_key) == 'unknown' or findings.get(arm_key) is None:
                findings[arm_key] = nihss_score
            if findings.get(leg_key) == 'unknown' or findings.get(leg_key) is None:
                findings[leg_key] = nihss_score

    # Handle "X/5 strength in right/left UE/LE" pattern (grade before body part, with optional range like "0-1/5")
    for side, arm_key, leg_key in [('right', 'motor_arm_right', 'motor_leg_right'),
                                    ('left', 'motor_arm_left', 'motor_leg_left')]:
        m = re.search(r'(\d)(?:-\d)?/5\s+strength\s+(?:in\s+)?' + side + r'\s+(?:ue/le|arm/leg)', text)
        if m and (findings.get(arm_key) == 'unknown' or findings.get(arm_key) is None):
            grade = int(m.group(1))
            findings[arm_key] = _muscle_grade_to_nihss(grade)
            findings[leg_key] = _muscle_grade_to_nihss(grade)
        # Handle "X/5 right/left side" pattern (grade before side, e.g., "5/5 left side")
        m = re.search(r'(\d)(?:-\d)?/5\s+' + side + r'\s+side\b', text)
        if m and (findings.get(arm_key) == 'unknown' or findings.get(arm_key) is None):
            grade = int(m.group(1))
            findings[arm_key] = _muscle_grade_to_nihss(grade)
            findings[leg_key] = _muscle_grade_to_nihss(grade)

    # Expand clinical abbreviations for limb references (after STEP 1 X/5 parsing)
    # Handle combined forms first, then individual abbreviations
    text = re.sub(r'\blue/lle\b', 'left arm and leg', text)
    text = re.sub(r'\brue/rle\b', 'right arm and leg', text)
    text = re.sub(r'\brue\b', 'right arm', text)
    text = re.sub(r'\brle\b', 'right leg', text)
    text = re.sub(r'\blue\b', 'left arm', text)
    text = re.sub(r'\blle\b', 'left leg', text)
    # Expand compound 'upper or lower extremities' shorthand first
    text = re.sub(r'left upper or left lower extremities', 'left arm and left leg', text)
    text = re.sub(r'right upper or right lower extremities', 'right arm and right leg', text)
    text = re.sub(r'left upper or lower extremities', 'left arm and left leg', text)
    text = re.sub(r'right upper or lower extremities', 'right arm and right leg', text)
    # Expand 'limbs' and 'extremities' references
    text = re.sub(r'\bleft limbs\b', 'left arm and leg', text)
    text = re.sub(r'\bright limbs\b', 'right arm and leg', text)
    text = re.sub(r'\bright upper and lower extremities\b', 'right arm and leg', text)
    text = re.sub(r'\bleft upper and lower extremities\b', 'left arm and leg', text)
    text = re.sub(r'\bright upper and lower extremity\b', 'right arm and leg', text)
    text = re.sub(r'\bleft upper and lower extremity\b', 'left arm and leg', text)
    text = re.sub(r'\bright extremities\b', 'right arm and leg', text)
    text = re.sub(r'\bleft extremities\b', 'left arm and leg', text)
    # Compound forms with shared 'extremities' (e.g., 'left upper or left lower extremities')
    text = re.sub(r'left upper or left lower extremities', 'left arm and leg', text)
    text = re.sub(r'right upper or right lower extremities', 'right arm and leg', text)
    text = re.sub(r'left upper or lower extremities', 'left arm and leg', text)
    text = re.sub(r'right upper or lower extremities', 'right arm and leg', text)
    # Plural forms - map to singular 'arm'/'leg' since regex patterns use singular
    text = re.sub(r'\bright upper extremities\b', 'right arm', text)
    text = re.sub(r'\bright lower extremities\b', 'right leg', text)
    text = re.sub(r'\bleft upper extremities\b', 'left arm', text)
    text = re.sub(r'\bleft lower extremities\b', 'left leg', text)
    # Singular forms
    text = re.sub(r'\bright upper extremity\b', 'right arm', text)
    text = re.sub(r'\bright lower extremity\b', 'right leg', text)
    text = re.sub(r'\bleft upper extremity\b', 'left arm', text)
    text = re.sub(r'\bleft lower extremity\b', 'left leg', text)

    # STEP 2: General motor patterns - only set if still unknown
    # Right arm (match 'right arm', 'right ue')
    # Note: 'no antigravity movement' = score 3 (some movement but no effort against gravity), NOT score 4
    if findings.get('motor_arm_right') == 'unknown' or findings.get('motor_arm_right') is None:
        if re.search(r'(right (arm|ue))[^.]*no movement(?! to )|(right (arm|ue))[^.]*flaccid|(right (arm|ue))[^.]*paralysis|(right (arm|ue))[^.]*without movement', text):
            findings['motor_arm_right'] = 4
        elif re.search(r'(right (arm|ue))[^.]*no (effort )?against gravity|(right (arm|ue))[^.]*no antigravity|(right (arm|ue))[^.]*without antigravity|(right (arm|ue))[^.]*without effort against gravity|(right (arm|ue))[^.]*(minimal|trace|1)/5|(right (arm|ue))[^.]*minimal movement|(right (arm|ue))[^.]*(0.{0,3}1)/5|(right (arm|ue))[^.]*dense[^.]*weakness|(right (arm|ue))[^.]*significant[^.]*weakness|(right (arm|ue))[^.]*severe[^.]*weakness', text):
            findings['motor_arm_right'] = 3
        elif re.search(r'(right (arm|ue))[^.]*some (effort )?against gravity|(right (arm|ue))[^.]*some antigravity|(right (arm|ue))[^.]*(2|barely).*gravity|(right (arm|ue))[^.]*barely pushes against gravity|(right (arm|ue))[^.]*drifts? to (the )?bed|(right (arm|ue))[^.]*withdraw(al)? to pain|(right (arm|ue))[^.]*withdraws? to (pain|noxious)|(right (arm|ue))[^.]*localizes to (painful|pain|noxious)', text):
            findings['motor_arm_right'] = 2
        elif re.search(r'(right (arm|ue))[^.]*4/5|(right (arm|ue))[^.]*((?<!without )(?<!no ))drift', text):
            findings['motor_arm_right'] = 1
        elif re.search(r'(right (arm|ue))[^.]*(normal|5/5|no drift|without drift|full strength)', text):
            findings['motor_arm_right'] = 0
        else:
            findings['motor_arm_right'] = 'unknown'

    # Left arm (match 'left arm', 'left ue')
    if findings.get('motor_arm_left') == 'unknown' or findings.get('motor_arm_left') is None:
        if re.search(r'(left (arm|ue))[^.]*no movement(?! to )|(left (arm|ue))[^.]*flaccid|(left (arm|ue))[^.]*paralysis|(left (arm|ue))[^.]*without movement', text):
            findings['motor_arm_left'] = 4
        elif re.search(r'(left (arm|ue))[^.]*no (effort )?against gravity|(left (arm|ue))[^.]*no antigravity|(left (arm|ue))[^.]*without antigravity|(left (arm|ue))[^.]*without effort against gravity|(left (arm|ue))[^.]*(minimal|trace|1)/5|(left (arm|ue))[^.]*minimal movement|(left (arm|ue))[^.]*(0.{0,3}1)/5|(left (arm|ue))[^.]*dense[^.]*weakness|(left (arm|ue))[^.]*significant[^.]*weakness|(left (arm|ue))[^.]*severe[^.]*weakness', text):
            findings['motor_arm_left'] = 3
        elif re.search(r'(left (arm|ue))[^.]*some (effort )?against gravity|(left (arm|ue))[^.]*some antigravity|(left (arm|ue))[^.]*(2|barely).*gravity|(left (arm|ue))[^.]*barely pushes against gravity|(left (arm|ue))[^.]*drifts? to (the )?bed|(left (arm|ue))[^.]*withdraw(al)? to pain|(left (arm|ue))[^.]*withdraws? to (pain|noxious)|(left (arm|ue))[^.]*localizes to (painful|pain|noxious)', text):
            findings['motor_arm_left'] = 2
        elif re.search(r'(left (arm|ue))[^.]*4/5|(left (arm|ue))[^.]*((?<!without )(?<!no ))drift', text):
            findings['motor_arm_left'] = 1
        elif re.search(r'(left (arm|ue))[^.]*(normal|5/5|no drift|without drift|full strength)', text):
            findings['motor_arm_left'] = 0
        else:
            findings['motor_arm_left'] = 'unknown'

    # Right leg (match 'right leg', 'right le')
    if findings.get('motor_leg_right') == 'unknown' or findings.get('motor_leg_right') is None:
        if re.search(r'(right (leg|le))[^.]*no movement(?! to )|(right (leg|le))[^.]*flaccid|(right (leg|le))[^.]*paralysis|(right (leg|le))[^.]*without movement', text):
            findings['motor_leg_right'] = 4
        elif re.search(r'(right (leg|le))[^.]*no (effort )?against gravity|(right (leg|le))[^.]*no antigravity|(right (leg|le))[^.]*without antigravity|(right (leg|le))[^.]*without effort against gravity|(right (leg|le))[^.]*(minimal|trace|1)/5|(right (leg|le))[^.]*minimal movement|(right (leg|le))[^.]*dense[^.]*weakness|(right (leg|le))[^.]*severe[^.]*weakness', text):
            findings['motor_leg_right'] = 3
        elif re.search(r'(right (leg|le))[^.]*some (effort )?against gravity|(right (leg|le))[^.]*some antigravity|(right (leg|le))[^.]*(2|barely).*gravity|(right (leg|le))[^.]*barely pushes against gravity|(right (leg|le))[^.]*minimal antigravity|(right (leg|le))[^.]*without sustained antigravity|(right (leg|le))[^.]*weak without sustained|(right (leg|le))[^.]*drifts? to (the )?bed|(right (leg|le))[^.]*withdraw(al)? to pain|(right (leg|le))[^.]*withdraws? to (pain|noxious)', text):
            findings['motor_leg_right'] = 2
        elif re.search(r'(right (leg|le))[^.]*~?4/5|(right (leg|le))[^.]*((?<!without )(?<!no ))drift', text):
            findings['motor_leg_right'] = 1
        elif re.search(r'(right (leg|le))[^.]*(normal|5/5|no drift|without drift|full strength)', text):
            findings['motor_leg_right'] = 0
        else:
            findings['motor_leg_right'] = 'unknown'

    # Left leg (match 'left leg', 'left le')
    if findings.get('motor_leg_left') == 'unknown' or findings.get('motor_leg_left') is None:
        if re.search(r'(left (leg|le))[^.]*no movement(?! to )|(left (leg|le))[^.]*flaccid|(left (leg|le))[^.]*paralysis|(left (leg|le))[^.]*without movement', text):
            findings['motor_leg_left'] = 4
        elif re.search(r'(left (leg|le))[^.]*no (effort )?against gravity|(left (leg|le))[^.]*no antigravity|(left (leg|le))[^.]*without antigravity|(left (leg|le))[^.]*without effort against gravity|(left (leg|le))[^.]*(minimal|trace|1)/5|(left (leg|le))[^.]*minimal movement|(left (leg|le))[^.]*no movement(?! to )|(left (leg|le))[^.]*dense[^.]*weakness|(left (leg|le))[^.]*severe[^.]*weakness', text):
            findings['motor_leg_left'] = 3
        elif re.search(r'(left (leg|le))[^.]*some (effort )?against gravity|(left (leg|le))[^.]*some antigravity|(left (leg|le))[^.]*(2|barely).*gravity|(left (leg|le))[^.]*barely pushes against gravity|(left (leg|le))[^.]*without sustained antigravity|(left (leg|le))[^.]*weak without sustained|(left (leg|le))[^.]*drifts? to (the )?bed|(left (leg|le))[^.]*withdraw(al)? to pain|(left (leg|le))[^.]*withdraws? to (pain|noxious)', text):
            findings['motor_leg_left'] = 2
        elif re.search(r'(left (leg|le))[^.]*~?4/5|(left (leg|le))[^.]*((?<!without )(?<!no ))drift', text):
            findings['motor_leg_left'] = 1
        elif re.search(r'(left (leg|le))[^.]*(normal|5/5|no drift|without drift|full strength)', text):
            findings['motor_leg_left'] = 0
        else:
            findings['motor_leg_left'] = 'unknown'

    # STEP 2b: Reverse-order motor patterns - 'no movement of the [limb]' syntax
    # Clinical text often puts the finding before the body part
    if findings.get('motor_arm_right') == 'unknown' or findings.get('motor_arm_right') is None:
        if re.search(r'no movement of (the )?right (arm|ue)|no movement of (the )?right upper', text):
            findings['motor_arm_right'] = 4
    if findings.get('motor_leg_right') == 'unknown' or findings.get('motor_leg_right') is None:
        if re.search(r'no movement of (the )?right (leg|le)|no movement of (the )?right lower', text):
            findings['motor_leg_right'] = 4
    if findings.get('motor_arm_left') == 'unknown' or findings.get('motor_arm_left') is None:
        if re.search(r'no movement of (the )?left (arm|ue)|no movement of (the )?left upper', text):
            findings['motor_arm_left'] = 4
    if findings.get('motor_leg_left') == 'unknown' or findings.get('motor_leg_left') is None:
        if re.search(r'no movement of (the )?left (leg|le)|no movement of (the )?left lower', text):
            findings['motor_leg_left'] = 4

    # STEP 3: Compound patterns - only set if still unknown
    # Handle compound 'arm and leg' patterns (e.g., 'Right arm and leg without antigravity movement')
    # Reverse-order compound patterns (e.g., 'no movement of the left arm and leg')
    if re.search(r'no movement (of )?(the )?left arm and leg|without movement (of )?(the )?left arm and leg', text):
        if findings.get('motor_arm_left') == 'unknown' or findings.get('motor_arm_left') is None:
            findings['motor_arm_left'] = 4
        if findings.get('motor_leg_left') == 'unknown' or findings.get('motor_leg_left') is None:
            findings['motor_leg_left'] = 4
    if re.search(r'no movement (of )?(the )?right arm and leg|without movement (of )?(the )?right arm and leg', text):
        if findings.get('motor_arm_right') == 'unknown' or findings.get('motor_arm_right') is None:
            findings['motor_arm_right'] = 4
        if findings.get('motor_leg_right') == 'unknown' or findings.get('motor_leg_right') is None:
            findings['motor_leg_right'] = 4
    if re.search(r'right arm and leg[^.]*no movement at all|right arm and leg[^.]*flaccid|right arm and leg[^.]*paralysis|right arm and leg[^.]*without movement(?! at all)', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 4
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 4
    elif re.search(r'right arm and leg[^.]*no (effort )?against gravity|right arm and leg[^.]*no antigravity|right arm and leg[^.]*without antigravity', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 3
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 3
    elif re.search(r'right arm and leg[^.]*some effort against gravity|right arm and leg[^.]*withdraw(al)? to (pain|noxious)|right arm and leg[^.]*withdraws? to (pain|noxious)', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 2
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 2
    elif re.search(r'right arm and leg[^.]*drifts? to bed|right arm[/ ]leg drifts? to bed', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 2
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 2
    elif re.search(r'right arm and leg[^.]*((?<!without )(?<!no ))drift', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 1
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 1
    elif re.search(r'right arm and leg[^.]*(full strength|normal|5/5|without drift|no drift)', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 0
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 0

    if re.search(r'left arm and leg[^.]*no movement at all|left arm and leg[^.]*flaccid|left arm and leg[^.]*paralysis|left arm and leg[^.]*without movement(?! at all)', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 4
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 4
    elif re.search(r'left arm and leg[^.]*no (effort )?against gravity|left arm and leg[^.]*no antigravity|left arm and leg[^.]*without antigravity', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 3
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 3
    elif re.search(r'left arm and leg[^.]*some effort against gravity|left arm and leg[^.]*withdraw(al)? to (pain|noxious)|left arm and leg[^.]*withdraws? to (pain|noxious)', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 2
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 2
    elif re.search(r'left arm and leg[^.]*drifts? to bed|left arm[/ ]leg drifts? to bed', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 2
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 2
    elif re.search(r'left arm and leg[^.]*((?<!without )(?<!no ))drift', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 1
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 1
    elif re.search(r'left arm and leg[^.]*(full strength|normal|5/5|without drift|no drift)', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 0
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 0

    # Reversed-order compound patterns: 'No movement of the X or Y'
    # These patterns match when the descriptor comes before the body parts
    if re.search(r'no movement of the right arm( or right leg)?|no movement of the right arm and right leg', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 4
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 4
    if re.search(r'no movement of the left arm( or left leg)?|no movement of the left arm and left leg', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 4
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 4

    # Handle 'Motor: left 5/5' / 'right 5/5' shorthand (affects both arm and leg on that side)
    if re.search(r'\bleft\s+5/5\b', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 0
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 0
    if re.search(r'\bright\s+5/5\b', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 0
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 0

    # Handle 'arm/leg drift' or 'arm and leg drift' shorthand patterns
    # These are MORE SPECIFIC than hemiparesis, so process them FIRST
    if re.search(r'right arm[/ ]leg drifts? to (the )?bed|right arm and leg drifts? to (the )?bed', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 2
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 2
    elif re.search(r'right arm[/ ]leg drift|right arm and leg drift', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 1
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 1
    if re.search(r'left arm[/ ]leg drifts? to (the )?bed|left arm and leg drifts? to (the )?bed', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 2
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 2
    elif re.search(r'left arm[/ ]leg drift|left arm and leg drift', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 1
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 1

    # Handle 'all extremities' / 'all limbs' / 'bilaterally' patterns (affects all 4 limbs)
    if re.search(r'all (four )?(extremit|limb)[^.]*no movement at all|all (four )?(extremit|limb)[^.]*flaccid|all (four )?(extremit|limb)[^.]*paralysis|all (four )?(extremit|limb)[^.]*without movement(?! at all)', text):
        for key in ['motor_arm_left', 'motor_arm_right', 'motor_leg_left', 'motor_leg_right']:
            if findings.get(key) == 'unknown' or findings.get(key) is None:
                findings[key] = 4
    elif re.search(r'no antigravity movement.*all (extremit|limb)|all (extremit|limb).*no antigravity|no antigravity movement (in )?all|all (four )?(extremit|limb)[^.]*no (effort )?against gravity|all (four )?(extremit|limb)[^.]*no antigravity|all (four )?(extremit|limb)[^.]*without antigravity|bilaterally[^.]*no antigravity|bilateral[^.]*no antigravity', text):
        for key in ['motor_arm_left', 'motor_arm_right', 'motor_leg_left', 'motor_leg_right']:
            if findings.get(key) == 'unknown' or findings.get(key) is None:
                findings[key] = 3
    elif re.search(r'all (four )?(extremit|limb)[^.]*some effort against gravity|all (four )?(extremit|limb)[^.]*withdraws? to (pain|noxious)', text):
        for key in ['motor_arm_left', 'motor_arm_right', 'motor_leg_left', 'motor_leg_right']:
            if findings.get(key) == 'unknown' or findings.get(key) is None:
                findings[key] = 2

    # Handle hemiplegia/hemiparesis patterns (affects arm AND leg on same side)
    # These are LESS SPECIFIC than drift, so process AFTER drift patterns
    if re.search(r'right hemiplegia', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 3
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 3
    elif re.search(r'profound[^.]*right hemiparesis|dense[^.]*right hemiparesis|severe[^.]*right hemiparesis|significant[^.]*right hemiparesis|marked[^.]*right hemiparesis|right hemiparesis[^.]*profound|right hemiparesis[^.]*dense|right hemiparesis[^.]*severe', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 3
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 3
    elif re.search(r'right hemiparesis', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 2
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 2

    if re.search(r'left hemiplegia', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 3
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 3
    elif re.search(r'profound[^.]*left hemiparesis|dense[^.]*left hemiparesis|severe[^.]*left hemiparesis|significant[^.]*left hemiparesis|marked[^.]*left hemiparesis|left hemiparesis[^.]*profound|left hemiparesis[^.]*dense|left hemiparesis[^.]*severe', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 3
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 3
    elif re.search(r'left hemiparesis', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 2
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 2

    # Handle 'left extremities full strength' / 'right extremities full strength' patterns
    if re.search(r'left extremities[^.]*full strength|left extremities[^.]*normal|left side[^.]*full strength|left side[^.]*normal strength', text):
        if findings.get('motor_arm_left') == 'unknown':
            findings['motor_arm_left'] = 0
        if findings.get('motor_leg_left') == 'unknown':
            findings['motor_leg_left'] = 0
    if re.search(r'right extremities[^.]*full strength|right extremities[^.]*normal|right side[^.]*full strength|right side[^.]*normal strength', text):
        if findings.get('motor_arm_right') == 'unknown':
            findings['motor_arm_right'] = 0
        if findings.get('motor_leg_right') == 'unknown':
            findings['motor_leg_right'] = 0

    # Ataxia
    if re.search(r'no \w* ?ataxia|ataxia.*absent|without ataxia', text):
        findings['ataxia'] = 'absent'
    elif re.search(r'ataxia|dysmetria|finger.?to.?nose|heel.?to.?shin', text):
        findings['ataxia'] = 'present'
    else:
        findings['ataxia'] = 'absent'  # Default absent if not mentioned

    # Sensory
    if re.search(r'sensation intact|sensory intact|intact sensation|no sensory', text):
        findings['sensory'] = 'intact'
    elif re.search(r'severe[^.]*sensory|total[^.]*sensory|dense sensory|grimace.*withdrawal.*deep pressure only|withdrawal.*deep pressure only|responses to noxious stimulation only|noxious stimulation only|sens(?:ory|ation)[^.]*pain only|sens(?:ory|ation)[^.]*deep pressure only|sensation limited to (pain|deep|noxious)|sensory limited to (pain|deep|noxious)', text):
        findings['sensory'] = 'severe_loss'
    elif re.search(r'limited by coma|sensation limited|sensory limited', text):
        findings['sensory'] = 'mild_loss'
    elif re.search(r'mildly reduced|sensation.*mildly|sensory.*mildly|mild.*sensory|partial.*sensory|decreased sensation|diminished sensation|sensory decreased|sensation decreased|sensation blunted|sensory blunted|decreased.*sens|diminished.*sens|sensation.*reduced|sensory.*reduced|sensory.*loss|sensory loss|decreased.*(light touch|pinprick|sensation)|mild.to.moderate.*(decreased|loss|reduced|diminished)', text):
        findings['sensory'] = 'mild_loss'
    else:
        findings['sensory'] = 'unknown'

    # Language/Aphasia (check most severe patterns first)
    if re.search(r'global aphasia|mute|no speech|no purposeful speech|nonverbal|expressive and receptive (aphasia|language)', text):
        findings['language'] = 'global_aphasia'
    elif re.search(r'severe.*aphasia|speech severely impaired|severely impaired speech|severe.*language impairment|severe.*language deficit|severe impairment in language|severe.*impairment.*language|severe (expressive|receptive) (aphasia|language)', text):
        findings['language'] = 'severe_aphasia'
    elif re.search(r'mild.to.moderate aphasia|moderate.*aphasia|mild.*aphasia|moderately impaired speech|speech moderately impaired', text):
        findings['language'] = 'mild_moderate_aphasia'
    elif re.search(r'no aphasia|language.*normal|normal speech|speech.*intact', text):
        findings['language'] = 'normal'
    elif re.search(r'\baphasia\b|speech difficult|difficulty speaking|difficulty with speech|unable to speak|speech problem|language problem|language impairment|language deficit', text):
        findings['language'] = 'mild_moderate_aphasia'  # Default to mild-moderate if unspecified aphasia
    else:
        findings['language'] = 'unknown'

    # Dysarthria
    if re.search(r'dysarthria', text):
        if re.search(r'severe dysarthria|marked dysarthria', text):
            findings['dysarthria'] = 'severe'
        elif re.search(r'mild[-\u2013\u2014]?moderate dysarthria|mild dysarthria|minimal dysarthria|slight dysarthria', text):
            findings['dysarthria'] = 'mild_moderate'
        else:
            findings['dysarthria'] = 'mild_moderate'
    elif re.search(r'no dysarthria|speech.*clear|articulation.*normal', text):
        findings['dysarthria'] = 'absent'
    elif re.search(r'intubat|endotracheal|mechanical ventilation|ventilator', text):
        findings['dysarthria'] = 'severe'  # Intubated patients cannot be assessed; scored as severe
    else:
        findings['dysarthria'] = 'unknown'

    # Neglect/Inattention (check negated patterns first)
    if re.search(r'no \w* ?neglect|no \w* ?inattention|no \w* ?extinction|without neglect|no \w+ or neglect|no \w+ and neglect|no clear neglect|no obvious neglect|no apparent neglect|neglect[^.]*none|neglect[^.]*absent|inattention[^.]*none|inattention[^.]*absent|extinction[^.]*none|extinction[^.]*absent', text):
        findings['neglect'] = 'absent'
    elif re.search(r'profound[^.]*neglect|complete[^.]*neglect|dense[^.]*neglect|profound[^.]*inattention|complete[^.]*inattention|severe[^.]*neglect|severe[^.]*inattention|profound[^.]*extinction|complete[^.]*extinction|total[^.]*neglect|total[^.]*inattention|bilateral[^.]*neglect|bilateral[^.]*inattention|bilateral[^.]*extinction|neglect[^.]*profound|neglect[^.]*complete|neglect[^.]*severe|multimodal inattention|multimodal neglect|multimodal extinction|inattention to more than one modality|inattention.*multiple modalit', text):
        findings['neglect'] = 'severe'
    elif re.search(r'neglect|inattention|extinction|hemi.?inattention', text):
        findings['neglect'] = 'present'
    elif findings.get('loc') in ['comatose', 'stuporous']:
        findings['neglect'] = 'severe'  # Cannot assess in coma/stupor; scored as severe
    else:
        findings['neglect'] = 'absent'  # Default absent if not mentioned

    # LOC Questions - direct parsing or infer from aphasia/LOC
    if re.search(r'unable to correctly state orientation|unable to answer orientation|cannot answer orientation|cannot state orientation', text):
        findings['loc_questions'] = 2  # Answers neither correctly
    elif re.search(r'answers (one|1) correctly|answers (one|1) of (two|2)|only (one|1) orientation', text):
        findings['loc_questions'] = 1  # Answers one correctly
    elif re.search(r'orientation intact|oriented.*person.*place.*time|answers both|correctly states orientation', text):
        findings['loc_questions'] = 0
    elif findings.get('language') in ['global_aphasia', 'severe_aphasia']:
        findings['loc_questions'] = 2
    elif findings.get('language') in ['mild_moderate_aphasia']:
        findings['loc_questions'] = 1  # Answers one correctly
    elif findings.get('language') == 'normal':
        findings['loc_questions'] = 0
    elif findings.get('loc') in ['stuporous', 'comatose']:
        findings['loc_questions'] = 2  # Cannot answer questions when stuporous/comatose
    else:
        findings['loc_questions'] = 'unknown'

    # LOC Commands - infer from explicit statement, aphasia, or LOC
    if findings.get('following_commands'):
        findings['loc_commands'] = 0
    elif findings.get('loc_commands_explicit') is not None:
        findings['loc_commands'] = findings['loc_commands_explicit']
    elif findings.get('language') in ['global_aphasia', 'severe_aphasia']:
        findings['loc_commands'] = 2  # Can't follow commands due to severe aphasia
    elif findings.get('loc') in ['stuporous', 'comatose']:
        findings['loc_commands'] = 2  # Cannot follow commands when stuporous/comatose
    else:
        findings['loc_commands'] = 'unknown'

    return findings


def calculate_nihss(findings: dict) -> dict:
    """Calculate NIHSS score from parsed neurological findings."""
    scores = {}

    # 1a. Level of Consciousness (0-3)
    loc_map = {'alert': 0, 'lethargic': 1, 'stuporous': 2, 'comatose': 3}
    scores['1a_LOC'] = loc_map.get(findings.get('loc', 'unknown'), 0)

    # 1b. LOC Questions (0-2)
    loc_q = findings.get('loc_questions', 0)
    scores['1b_LOC_Questions'] = loc_q if isinstance(loc_q, int) else 0

    # 1c. LOC Commands (0-2)
    loc_c = findings.get('loc_commands', 0)
    scores['1c_LOC_Commands'] = loc_c if isinstance(loc_c, int) else 0

    # 2. Best Gaze (0-2)
    gaze_map = {'normal': 0, 'partial_deviation': 1, 'forced_deviation': 2}
    scores['2_Best_Gaze'] = gaze_map.get(findings.get('gaze', 'unknown'), 0)

    # 3. Visual Fields (0-3)
    vf_map = {'full': 0, 'partial_hemianopia': 1, 'complete_hemianopia': 2, 'bilateral_hemianopia': 3}
    scores['3_Visual_Fields'] = vf_map.get(findings.get('visual_fields', 'unknown'), 0)

    # 4. Facial Palsy (0-3)
    fp_map = {'none': 0, 'mild': 1, 'partial': 2, 'complete': 3}
    scores['4_Facial_Palsy'] = fp_map.get(findings.get('facial_palsy', 'unknown'), 0)

    # 5a. Motor Arm Left (0-4)
    mal = findings.get('motor_arm_left', 0)
    scores['5a_Motor_Arm_Left'] = mal if isinstance(mal, int) else 0

    # 5b. Motor Arm Right (0-4)
    mar = findings.get('motor_arm_right', 0)
    scores['5b_Motor_Arm_Right'] = mar if isinstance(mar, int) else 0

    # 6a. Motor Leg Left (0-4)
    mll = findings.get('motor_leg_left', 0)
    scores['6a_Motor_Leg_Left'] = mll if isinstance(mll, int) else 0

    # 6b. Motor Leg Right (0-4)
    mlr = findings.get('motor_leg_right', 0)
    scores['6b_Motor_Leg_Right'] = mlr if isinstance(mlr, int) else 0

    # 7. Limb Ataxia (0-2)
    ataxia_map = {'absent': 0, 'present': 1}
    scores['7_Limb_Ataxia'] = ataxia_map.get(findings.get('ataxia', 'unknown'), 0)

    # 8. Sensory (0-2)
    sensory_map = {'intact': 0, 'mild_loss': 1, 'severe_loss': 2}
    scores['8_Sensory'] = sensory_map.get(findings.get('sensory', 'unknown'), 0)

    # 9. Best Language (0-3)
    lang_map = {'normal': 0, 'mild_moderate_aphasia': 1, 'severe_aphasia': 2, 'global_aphasia': 3}
    scores['9_Best_Language'] = lang_map.get(findings.get('language', 'unknown'), 0)

    # 10. Dysarthria (0-2)
    dys_map = {'absent': 0, 'mild_moderate': 1, 'severe': 2}
    scores['10_Dysarthria'] = dys_map.get(findings.get('dysarthria', 'unknown'), 0)

    # 11. Extinction/Inattention (0-2)
    neg_map = {'absent': 0, 'present': 1, 'severe': 2}
    scores['11_Extinction_Inattention'] = neg_map.get(findings.get('neglect', 'unknown'), 0)

    total = sum(scores.values())

    # Severity classification
    if total == 0:
        severity = "No stroke symptoms"
    elif total <= 4:
        severity = "Minor stroke"
    elif total <= 15:
        severity = "Moderate stroke"
    elif total <= 20:
        severity = "Moderate-to-severe stroke"
    else:
        severity = "Severe stroke"

    return {
        "nihss_total_score": total,
        "severity_classification": severity,
        "item_scores": scores
    }


async def main_async(patient_id: str):
    """Main async function to compute NIHSS score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data from EHR
        data = await query_patient_data(patient_id, manager)

        if not data.get("admission_record"):
            print(f"ERROR: No admission record found for patient {patient_id}")
            return

        # Parse neurological findings from physical examination
        physical_exam = data["admission_record"].get("physical_examination", "")
        findings = parse_neuro_exam(physical_exam)

        # Also check document_content for detailed neurological findings
        document_content = data["admission_record"].get("document_content", "")
        if document_content:
            doc_findings = parse_neuro_exam(document_content)
            # Merge findings: document_content is the complete clinical note and
            # takes precedence over the abbreviated physical_exam summary when
            # it has a non-'unknown', non-None value
            for key, value in doc_findings.items():
                if value is None or value == 'unknown':
                    continue  # No useful info from document_content
                existing = findings.get(key)
                if existing is None or existing == 'unknown':
                    findings[key] = value
                elif isinstance(value, int) and isinstance(existing, int):
                    # For integer motor scores, document_content is more precise
                    # (e.g., doc says leg has minimal antigravity = 2, while
                    # physical_exam inferred 3 from 'hemiparesis')
                    findings[key] = value
                elif isinstance(value, str) and isinstance(existing, str):
                    # For categorical findings, prefer document_content as it's
                    # more detailed (e.g., global_aphasia > mild_moderate_aphasia,
                    # forced_deviation > partial_deviation)
                    severity_order = {
                        'loc': ['alert', 'lethargic', 'stuporous', 'comatose'],
                        'language': ['normal', 'mild_moderate_aphasia', 'severe_aphasia', 'global_aphasia'],
                        'gaze': ['normal', 'partial_deviation', 'forced_deviation'],
                        'facial_palsy': ['none', 'mild', 'partial', 'complete'],
                        'visual_fields': ['full', 'partial_hemianopia', 'complete_hemianopia', 'bilateral_hemianopia'],
                        'sensory': ['intact', 'mild_loss', 'severe_loss'],
                        'dysarthria': ['absent', 'mild_moderate', 'severe'],
                        'neglect': ['absent', 'present', 'severe'],
                    }
                    if key in severity_order:
                        order = severity_order[key]
                        try:
                            val_idx = order.index(value)
                            exist_idx = order.index(existing)
                            if val_idx > exist_idx:
                                findings[key] = value
                        except ValueError:
                            findings[key] = value  # Prefer doc if unknown category
                elif isinstance(value, bool) and isinstance(existing, bool):
                    # For boolean findings (e.g., following_commands), prefer
                    # document_content as it's more detailed and explicit
                    findings[key] = value

        # Also check chief_complaints and present_illness for additional context
        chief_complaints = data["admission_record"].get("chief_complaints", "")
        present_illness = data["admission_record"].get("present_illness", "")
        combined_text = f"{chief_complaints} {present_illness}"
        combined_findings = parse_neuro_exam(combined_text)

        # Merge findings, preferring explicit physical exam/document_content findings
        for key, value in combined_findings.items():
            if findings.get(key) == 'unknown' or findings.get(key) is None:
                findings[key] = value

        # Calculate NIHSS score
        result = calculate_nihss(findings)

        # Output results
        print("=" * 60)
        print("NIH STROKE SCALE/SCORE (NIHSS) ASSESSMENT")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Individual Item Scores:")
        print("-" * 40)
        for item, score in result["item_scores"].items():
            label = item.replace("_", " ")
            print(f"  {label}: {score}")
        print("-" * 40)
        print(f"  TOTAL NIHSS SCORE: {result['nihss_total_score']}")
        print()
        print(f"Severity Classification: {result['severity_classification']}")
        print()

        # Clinical context
        if data.get("vital_signs"):
            vs = data["vital_signs"]
            print(f"Blood Pressure: {vs.get('systolic_pressure', 'N/A')}/{vs.get('diastolic_pressure', 'N/A')} mmHg")
            print(f"Pulse: {vs.get('pulse', 'N/A')} bpm")

        if data.get("examination_reports"):
            for report in data["examination_reports"]:
                if "CT" in report.get("exam_type", "") or "ct" in report.get("exam_item_name", "").lower():
                    print(f"\nCT Findings: {report.get('exam_conclusion', 'N/A')}")
                    break

        if data.get("laboratory_results"):
            for lab in data["laboratory_results"]:
                if "glucose" in lab.get("test_item_name", "").lower():
                    print(f"Glucose: {lab.get('test_result', 'N/A')} {lab.get('unit', '')}")
                    break

        print()
        print("Clinical Interpretation:")
        if result['nihss_total_score'] >= 6:
            print("  - Score >= 6: Consider endovascular thrombectomy if large vessel occlusion present")
        if result['nihss_total_score'] <= 25:
            print("  - Score within range for IV tPA consideration (if within window and no contraindications)")
        print("  - A change of >= 2 points is considered clinically significant")

        print()
        print("=" * 60)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="NIH Stroke Scale/Score (NIHSS) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
