#!/usr/bin/env python3
"""
Berg Balance Scale (BBS) Calculator

Calculates the Berg Balance Scale score for a patient based on
rehabilitation evaluation findings or functional mobility observations
stored in the EHR database.

The BBS consists of 14 items, each scored 0-4, for a maximum of 56 points.
Lower scores indicate greater balance impairment and higher fall risk.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def split_sentences_preserve_decimals(text: str) -> list:
    """Split text into sentences on '.' and ';', preserving decimal numbers."""
    # Temporarily replace decimal points (digit.digit) to protect them
    protected = re.sub(r'(\d)\.(\d)', r'\1DECIMAL\2', text)
    # Split on sentence-ending punctuation
    raw_sentences = re.split(r'[.;]', protected)
    # Restore decimal points and strip whitespace
    sentences = [s.replace('DECIMAL', '.').strip() for s in raw_sentences if s.strip()]
    return sentences


def find_context(findings_lower: str, keywords: list) -> str:
    """Find the most relevant sentence(s) containing any of the keywords."""
    sentences = split_sentences_preserve_decimals(findings_lower)
    for sentence in sentences:
        for kw in keywords:
            if kw in sentence:
                return sentence
    return ""


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient examination and vital signs data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for rehabilitation evaluation
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_type, exam_item_name, exam_findings, exam_conclusion, exam_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
                AND (
                    exam_type IN ('Rehabilitation', 'Physical Therapy Evaluation', 'Physical Therapy', 'Physical therapy assessment', 'Functional assessment', 'Functional Mobility Evaluation')
                    OR (exam_type = 'Clinical evaluation' AND exam_item_name ILIKE '%mobility%balance%')
                    OR (exam_type = 'Clinical evaluation' AND exam_item_name ILIKE '%functional mobility%')
                    OR (exam_type = 'Clinical evaluation' AND exam_item_name ILIKE '%balance%')
                )
            ORDER BY exam_time DESC
            LIMIT 1
            """
        }
    )

    # Query admission records for functional mobility observations
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, document_content, physical_examination, special_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )

    # Query vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, systolic_pressure, diastolic_pressure, pulse,
                   heart_rate, height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    # Query patient info
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, ethnicity
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )

    await manager.cleanup()

    # Parse results - MCP returns list of dicts with sql_id and result keys
    def parse_mcp_result(raw):
        if raw is None:
            return []
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return []
        if isinstance(raw, list) and len(raw) > 0:
            item = raw[0]
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                        return inner if isinstance(inner, list) else []
                    except json.JSONDecodeError:
                        return []
                return []
            # The items themselves might be the result rows
            return raw
        if isinstance(raw, dict):
            # Might be a single result dict
            if "result" in raw:
                inner = raw["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                        return inner if isinstance(inner, list) else []
                    except json.JSONDecodeError:
                        return []
            return [raw]
        return []

    exam_rows = parse_mcp_result(exam_result)
    admission_rows = parse_mcp_result(admission_result)
    vs_rows = parse_mcp_result(vs_result)
    diag_rows = parse_mcp_result(diag_result)
    patient_rows = parse_mcp_result(patient_result)

    return {
        "examination": exam_rows,
        "admission": admission_rows,
        "vital_signs": vs_rows,
        "diagnoses": diag_rows,
        "patient_info": patient_rows,
    }


def parse_exam_findings(exam_data) -> str:
    """Extract the exam_findings text from the examination data."""
    if not exam_data:
        return ""
    if isinstance(exam_data, list) and len(exam_data) > 0:
        return exam_data[0].get("exam_findings", "")
    return ""


def extract_functional_mobility_from_admission(admission_data) -> str:
    """Extract functional mobility observations from admission record.

    Checks special_examination and document_content in priority order:
    1. special_examination 'Balance and mobility:' section (most detailed)
    2. document_content 'Functional mobility (observed):' section
    3. document_content 'Functional status:' section
    """
    if not admission_data or not isinstance(admission_data, list) or len(admission_data) == 0:
        return ""
    row = admission_data[0]

    # Collect findings from all available sources and combine them
    combined_findings = []

    # Source 1: Check special_examination for balance/mobility/gait sections
    special_exam = row.get("special_examination", "")
    if special_exam:
        match = re.search(r'(?:Balance and mobility|Mobility[/ ]balance|Gait and balance|Gait[/ ]balance|Functional balance assessment)\s*[:/]\s*(.+?)(?=\.\s*(?:Cognition|Diagnostics|Assessment|Plan|Skin|Neurologic|$)|$)', special_exam, re.DOTALL)
        if match:
            combined_findings.append(match.group(1).strip())
        # If no section header match but special_exam starts with balance-related content,
        # use the entire special_examination as findings
        elif not combined_findings and ('balance' in special_exam.lower() or 'sit-to-stand' in special_exam.lower() or 'tandem' in special_exam.lower() or 'single-leg' in special_exam.lower()):
            combined_findings.append(special_exam.strip())

    doc_content = row.get("document_content", "")

    # Source 2: Check document_content for 'Balance/Transfers:' section
    if doc_content:
        match = re.search(r'Balance[/ ]Transfers\s*[:/]\s*(.+?)(?=\.\s*(?:Diagnostic|Assessment|Plan|Review)|$)', doc_content, re.DOTALL)
        if match:
            combined_findings.append(match.group(1).strip())

    # Source 3: Check document_content for 'Functional mobility (observed):' section
    if doc_content:
        match = re.search(r'Functional mobility \(observed\):\s*(.+?)(?=\.\s*(?:Diagnostics|Assessment|Plan)|$)', doc_content, re.DOTALL)
        if match:
            combined_findings.append(match.group(1).strip())

    # Source 4: Check document_content for 'Functional status:' section
    if doc_content:
        match = re.search(r'Functional status:\s*(.+?)(?=\.\s*(?:Diagnostics|Assessment|Plan)|$)', doc_content, re.DOTALL)
        if match:
            combined_findings.append(match.group(1).strip())

    if combined_findings:
        return "; ".join(combined_findings)

    return ""


def extract_direct_bbs_score(findings: str) -> int:
    """Extract a direct BBS total score from findings text, e.g. 'Balance score 42/56'."""
    match = re.search(r'[Bb]alance\s+score\s+(\d+)\s*/\s*56', findings)
    if match:
        return int(match.group(1))
    # Also try 'BBS 42/56' or 'BBS: 42/56' or 'Berg score 42/56'
    match = re.search(r'(?:BBS|Berg)\s*(?::|score)?\s*(\d+)\s*/\s*56', findings, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def score_bbs(findings: str) -> dict:
    """
    Score each of the 14 BBS items based on clinical findings text.

    Scoring criteria (0-4 for each item):
    Each item is scored based on the description of performance in the
    rehabilitation evaluation findings or functional mobility observations.
    Uses sentence-level context matching to avoid cross-item contamination.
    """
    findings_lower = findings.lower()
    # Normalize common patterns
    findings_lower = findings_lower.replace('\u2013', '-').replace('\u2014', '-')  # en-dash, em-dash
    findings_lower = findings_lower.replace('\u201c', '"').replace('\u201d', '"')  # smart quotes

    scores = {}

    # Item 1: Sitting to standing
    # 0=needs moderate/max assist, 1=needs minimal assist, 2=able after several tries using hands,
    # 3=able independently using hands to push off, 4=able without hand use
    ctx1 = find_context(findings_lower, ["chair rise", "sit to stand", "sit-to-stand", "sitting to standing", "sit-to stand", "sit to-stand", "rise from sitting", "rise from chair", "standing up", "able to stand"])
    if "without hand" in ctx1 and ("rise" in ctx1 or "stand" in ctx1):
        scores["sitting_to_standing"] = 4
    elif "hand support" in ctx1 or ("using hands" in ctx1 and ("stand" in ctx1 or "rise" in ctx1)):
        if "several tries" in ctx1 or "several attempts" in ctx1:
            scores["sitting_to_standing"] = 2
        else:
            scores["sitting_to_standing"] = 3
    elif "minimal assist" in ctx1 and ("rise" in ctx1 or "stand" in ctx1 or "sitting" in ctx1):
        scores["sitting_to_standing"] = 1
    elif ("push-off" in ctx1 or "push off" in ctx1 or "armrest" in ctx1 or "thigh" in ctx1) and ("rise" in ctx1 or "stand" in ctx1):
        if "several tries" in ctx1 or "several attempts" in ctx1:
            scores["sitting_to_standing"] = 2
        else:
            scores["sitting_to_standing"] = 3
    elif "able to stand using hands" in ctx1:
        if "several attempts" in ctx1 or "several tries" in ctx1:
            scores["sitting_to_standing"] = 2
        else:
            scores["sitting_to_standing"] = 3
    elif "minimal assist" in ctx1:
        scores["sitting_to_standing"] = 1
    elif "moderate" in ctx1 or "max assist" in ctx1:
        scores["sitting_to_standing"] = 0
    else:
        scores["sitting_to_standing"] = 3  # Default for patients who use hands

    # Item 2: Standing unsupported
    # 0=unable 30sec, 1=several tries for 30sec, 2=30sec unsupported,
    # 3=2min with supervision, 4=2min safely
    ctx2 = find_context(findings_lower, ["standing unsupported", "stands unsupported", "stand unsupported", "standing unsupported"])
    if "stable unsupported" in ctx2:
        scores["standing_unsupported"] = 4
    elif re.search(r'2.?min(?:utes)?', ctx2) and ("safely" in ctx2 or "safe" in ctx2):
        scores["standing_unsupported"] = 4
    elif re.search(r'2.?min(?:utes)?', ctx2) and "supervision" in ctx2:
        scores["standing_unsupported"] = 3
    elif re.search(r'2.?min(?:utes)?', ctx2):
        # If able to stand unsupported for 2 min with no mention of supervision, score 4
        if ("able to" in ctx2 or "unsupported" in ctx2) and "supervision" not in ctx2:
            scores["standing_unsupported"] = 4  # 2 min safely, independently
        else:
            scores["standing_unsupported"] = 3  # 2 min with supervision
    elif "30 sec" in ctx2 and "unsupported" in ctx2:
        scores["standing_unsupported"] = 2
    elif "several tries" in ctx2 and "30" in ctx2:
        scores["standing_unsupported"] = 1
    else:
        scores["standing_unsupported"] = 4  # Default for stable patients

    # Item 3: Sitting unsupported (feet on floor or stool)
    # 0=unable, 1=10sec, 2=30sec, 3=2min supervised, 4=2min safely
    scores["sitting_unsupported"] = 4  # Default: most patients can sit unsupported

    # Item 4: Standing to sitting
    # 0=needs assist, 1=uncontrolled descent, 2=uses back of legs,
    # 3=controls descent using hands, 4=sits safely with minimal hand use
    ctx4 = find_context(findings_lower, ["stand to sit", "stand-to-sit", "standing to sitting", "sit down", "descent", "sit using"])
    if "controlled" in ctx4 and ("descent" in ctx4 or "sit" in ctx4):
        scores["standing_to_sitting"] = 3
    elif "sits safely" in ctx4 and "minimal" in ctx4:
        scores["standing_to_sitting"] = 4
    elif "back of legs" in ctx4:
        scores["standing_to_sitting"] = 2
    elif "uncontrolled" in ctx4:
        scores["standing_to_sitting"] = 1
    elif "using hands" in ctx4 and ("sit" in ctx4 or "descent" in ctx4):
        scores["standing_to_sitting"] = 3  # Controlled using hands
    else:
        scores["standing_to_sitting"] = 3

    # Item 5: Transfers
    # 0=needs 2-person assist, 1=needs 1-person assist, 2=verbal cueing/supervision,
    # 3=needs hands definitely, 4=minor use of hands
    ctx5 = find_context(findings_lower, ["transfer", "chair to chair"])
    if ctx5:
        if "minor use" in ctx5 or "independently" in ctx5:
            scores["transfers"] = 4
        elif "hand support" in ctx5 or ("hand" in ctx5 and ("push-off" in ctx5 or "push off" in ctx5 or "armrest" in ctx5)):
            scores["transfers"] = 3
        elif "verbal cue" in ctx5 or "supervision" in ctx5:
            scores["transfers"] = 2
        elif "1-person" in ctx5 or "minimal assist" in ctx5:
            scores["transfers"] = 1
        elif "2-person" in ctx5 or "moderate assist" in ctx5:
            scores["transfers"] = 0
        else:
            scores["transfers"] = 3
    else:
        scores["transfers"] = 3  # Default: needs hands for transfers

    # Item 6: Standing with eyes closed
    # 0=needs assist, 1=<3sec, 2=3sec, 3=10sec supervised, 4=10sec safely
    ctx6 = find_context(findings_lower, ["eyes closed", "eye closed", "eyes-closed", "eye-closed"])
    if ctx6:
        # Try to extract time
        time_match = re.search(r'(\d+(?:\.\d+)?)\s*s(?:ec|econds)?', ctx6)
        if time_match:
            t = float(time_match.group(1))
            if t >= 10 and "safely" in ctx6:
                scores["standing_eyes_closed"] = 4
            elif t >= 10:
                scores["standing_eyes_closed"] = 3  # 10 sec but not explicitly safe
            elif t >= 3:
                scores["standing_eyes_closed"] = 2
            else:
                scores["standing_eyes_closed"] = 1
        elif "mild sway" in ctx6:
            scores["standing_eyes_closed"] = 3
        else:
            scores["standing_eyes_closed"] = 3
    else:
        scores["standing_eyes_closed"] = 3

    # Item 7: Standing with feet together
    # 0=needs assist to position, 1=15sec with help, 2=<30sec independently,
    # 3=1min supervised, 4=1min safely
    ctx7 = find_context(findings_lower, ["feet together", "feet-together", "narrow base"])
    if ctx7:
        if "stepped out before 30" in ctx7 or "briefly" in ctx7:
            scores["standing_feet_together"] = 2
        elif re.search(r'1.?min(?:ute)?', ctx7) and "safely" in ctx7:
            scores["standing_feet_together"] = 4
        elif re.search(r'1.?min(?:ute)?', ctx7) and "supervision" in ctx7:
            scores["standing_feet_together"] = 3
        elif re.search(r'1.?min(?:ute)?', ctx7):
            scores["standing_feet_together"] = 3  # 1 min without explicit safety/supervision
        elif "30 sec" in ctx7 and "independent" in ctx7:
            scores["standing_feet_together"] = 2
        elif "15 sec" in ctx7:
            scores["standing_feet_together"] = 1
        else:
            scores["standing_feet_together"] = 2
    else:
        scores["standing_feet_together"] = 2

    # Item 8: Reaching forward
    # 0=needs assist, 1=supervised reach, 2=>5cm safely, 3=>12.5cm safely, 4=>25cm confidently
    ctx8 = find_context(findings_lower, ["forward reach", "reaching forward", "reach forward", "reaches forward"])
    if ctx8:
        # Extract reach distance from the relevant sentence only
        reach_match = re.search(r'(\d+(?:\.\d+)?)\s*cm', ctx8)
        if reach_match:
            reach_cm = float(reach_match.group(1))
            # 'about X cm safely' implies approximately X cm done safely;
            # use >=5 for score 2 since 'about 5 cm' clinically means ~5 cm
            if reach_cm >= 25:
                scores["reaching_forward"] = 4
            elif reach_cm >= 12.5:
                scores["reaching_forward"] = 3
            elif reach_cm >= 5:
                scores["reaching_forward"] = 2
            elif reach_cm > 0 and ("safely" in ctx8 or "safe" in ctx8):
                scores["reaching_forward"] = 2  # Small but safe reach
            else:
                scores["reaching_forward"] = 1
        elif "confidently" in ctx8:
            scores["reaching_forward"] = 4
        else:
            scores["reaching_forward"] = 3
    else:
        scores["reaching_forward"] = 3

    # Item 9: Pick up object from floor
    # 0=needs assist, 1=supervised reach, 2=2-5cm from object, 3=picks up with supervision, 4=picks up easily
    ctx9 = find_context(findings_lower, ["pick up", "picking object", "pick object", "pick an object", "object from floor"])
    if ctx9:
        if ("unable to pick" in ctx9 or "cannot pick" in ctx9) and ("2-5 cm" in ctx9 or "2\u20135 cm" in ctx9 or "within 2" in ctx9 or "2 to 5 cm" in ctx9):
            scores["pick_up_object"] = 2  # Reaches within 2-5 cm but can't pick up
        elif "easily" in ctx9 or "without assistance" in ctx9:
            if "cautiously" in ctx9:
                scores["pick_up_object"] = 3
            else:
                scores["pick_up_object"] = 4
        elif "supervision" in ctx9 or "with supervision" in ctx9:
            scores["pick_up_object"] = 3
        elif "2-5 cm" in ctx9 or "2\u20135 cm" in ctx9 or "2 to 5 cm" in ctx9:
            scores["pick_up_object"] = 2
        elif "unable" in ctx9 and ("reach" in ctx9 or "2" in ctx9 or "5" in ctx9 or "cm" in ctx9):
            scores["pick_up_object"] = 2  # Unable to pick up but can reach near it
        elif "unable" in ctx9:
            scores["pick_up_object"] = 2  # Unable but maintaining balance
        elif "supervised" in ctx9:
            scores["pick_up_object"] = 1
        else:
            scores["pick_up_object"] = 3
    else:
        scores["pick_up_object"] = 3

    # Item 10: Turning to look behind (over shoulders)
    # 0=needs assist, 1=needs supervision, 2=turns sideways only,
    # 3=turns both sides with sway, 4=turns both sides with good weight shift
    ctx10 = find_context(findings_lower, ["looks behind", "look behind", "looking behind", "over shoulder", "turn.*shoulder", "turning"])
    if ctx10:
        # Disambiguate: if context is about 360-degree turn, skip it (belongs to Item 11)
        if "360" in ctx10 or "turn in place" in ctx10:
            scores["turning_look_behind"] = 3  # Default - no specific look-behind data
        elif "good weight shift" in ctx10 or ("well" in ctx10 and ("look behind" in ctx10 or "turn" in ctx10)):
            scores["turning_look_behind"] = 4
        elif "sway" in ctx10:
            scores["turning_look_behind"] = 3
        elif "sideways only" in ctx10 or "turns sideways" in ctx10 or "one side only" in ctx10 or "looks behind one side" in ctx10:
            scores["turning_look_behind"] = 2
        elif "close supervision" in ctx10 or "supervision" in ctx10:
            scores["turning_look_behind"] = 1
        else:
            scores["turning_look_behind"] = 3
    else:
        scores["turning_look_behind"] = 3  # Default if no specific data

    # Item 11: Turn 360 degrees
    # 0=needs assist, 1=close supervision, 2=slowly (>4sec both), 3=<=4sec one direction, 4=<=4sec both
    ctx11 = find_context(findings_lower, ["360", "turning", "turn in place"])
    if ctx11:
        # Disambiguate: if the context is about 'look behind', skip it (belongs to Item 10)
        if "look behind" in ctx11 or "over shoulder" in ctx11:
            scores["turn_360"] = 2  # Default - this sentence is for Item 10
        elif "close supervision" in ctx11:
            scores["turn_360"] = 1
        elif "one side only" in ctx11 or "one direction only" in ctx11:
            # Safe turn on one side only = score 3 (<=4sec one direction)
            scores["turn_360"] = 3
        elif "instability" in ctx11 or "increased number of steps" in ctx11:
            scores["turn_360"] = 2
        else:
            # Extract time for 360 turn
            turn_time_match = re.search(r'(\d+(?:\.\d+)?)\s*s(?:ec|econds)?', ctx11)
            if turn_time_match:
                turn_sec = float(turn_time_match.group(1))
                if turn_sec <= 4:
                    scores["turn_360"] = 4
                else:
                    scores["turn_360"] = 2  # >4 sec = slow
            elif "slowly" in ctx11 or "slow" in ctx11:
                scores["turn_360"] = 2
            else:
                scores["turn_360"] = 2
    else:
        scores["turn_360"] = 2

    # Item 12: Alternate foot on stool (stepping)
    # 0=needs assist, 1=2 steps with minimal assist, 2=4 steps without assist,
    # 3=8 steps >20sec, 4=8 steps <=20sec
    ctx12 = find_context(findings_lower, ["alternate foot", "foot on step", "foot on stool", "stepping", "alternate step", "step-ups", "step up", "step-up"])
    if ctx12:
        if "light hand support" in ctx12 or "hand support" in ctx12 or "hand hovering" in ctx12:
            scores["alternate_foot_stool"] = 2
        else:
            # Try to extract "8 steps/step-ups in/within X s" format
            steps_time_match = re.search(r'8\s*step[- ]?ups?\s+in\s+(\d+(?:\.\d+)?)\s*s(?:ec)?', ctx12)
            if not steps_time_match:
                steps_time_match = re.search(r'8\s*steps?\s+in\s+(\d+(?:\.\d+)?)\s*s(?:ec)?', ctx12)
            if steps_time_match:
                steps_sec = float(steps_time_match.group(1))
                if steps_sec <= 20:
                    scores["alternate_foot_stool"] = 4
                else:
                    scores["alternate_foot_stool"] = 3
            elif re.search(r'8\s*step[- ]?ups?.*\u226420\s*s(?:ec)?', ctx12):
                scores["alternate_foot_stool"] = 4
            elif re.search(r'8\s*step[- ]?ups?.*>20\s*s(?:ec)?', ctx12):
                scores["alternate_foot_stool"] = 3
            elif re.search(r'8\s*steps?.*\u226420\s*s(?:ec)?', ctx12):
                scores["alternate_foot_stool"] = 4
            elif re.search(r'8\s*steps?.*>20\s*s(?:ec)?', ctx12):
                scores["alternate_foot_stool"] = 3
            elif "8 step" in ctx12 or "8 steps" in ctx12:
                scores["alternate_foot_stool"] = 3  # 8 steps but time unknown
            elif "4 steps" in ctx12 or "4 alternate steps" in ctx12 or "four step" in ctx12:
                scores["alternate_foot_stool"] = 2
            elif "2 steps" in ctx12 or "two step" in ctx12:
                scores["alternate_foot_stool"] = 1
            else:
                scores["alternate_foot_stool"] = 2
    else:
        scores["alternate_foot_stool"] = 2

    # Item 13: Standing with one foot in front (tandem stance)
    # 0=needs assist/loses balance, 1=steps holds with help 15sec,
    # 2=small step holds 1sec, 3=tandem holds a few sec, 4=tandem holds 30sec
    ctx13 = find_context(findings_lower, ["tandem"])
    if ctx13:
        # Extract any time associated with tandem stance
        tandem_time_match = re.search(r'(\d+(?:\.\d+)?)\s*s(?:ec|econds)?', ctx13)
        tandem_sec = float(tandem_time_match.group(1)) if tandem_time_match else None

        # Check for 'needs help to step into tandem' - this means patient cannot independently
        # get into tandem position and needs physical assistance = score 1 (steps, holds with help)
        if "needs help to step" in ctx13 or "needs assistance to step" in ctx13:
            scores["tandem_stance"] = 1
        elif "small step" in ctx13:
            # Small step position: regardless of hold time, this is score 2 per BBS criteria
            scores["tandem_stance"] = 2
        elif "loses balance" in ctx13:
            scores["tandem_stance"] = 0
        elif tandem_sec is not None:
            # Use extracted time to determine score
            if tandem_sec >= 30 and "wobble" not in ctx13 and "small step" not in ctx13:
                scores["tandem_stance"] = 4
            elif tandem_sec >= 10:
                scores["tandem_stance"] = 3
            elif tandem_sec >= 1:
                scores["tandem_stance"] = 2
            else:
                scores["tandem_stance"] = 1
        elif "full tandem" in ctx13 and ("30 sec" in ctx13 or "30 seconds" in ctx13 or "30 s" in ctx13) and "wobble" not in ctx13 and "small step" not in ctx13:
            scores["tandem_stance"] = 4
        elif "full tandem" in ctx13 and ("<10 sec" in ctx13 or "<10" in ctx13 or "wobble" in ctx13):
            scores["tandem_stance"] = 3
        elif "semi-tandem" in ctx13 and ("10 sec" in ctx13 or "10 seconds" in ctx13 or "10 s" in ctx13):
            scores["tandem_stance"] = 3
        elif "holds" in ctx13:
            # Check hold time
            hold_match = re.search(r'holds?\s+(\d+(?:\.\d+)?)\s*s(?:ec)?', ctx13)
            if hold_match:
                hold_sec = float(hold_match.group(1))
                if hold_sec >= 30:
                    scores["tandem_stance"] = 4
                elif hold_sec >= 10:
                    scores["tandem_stance"] = 3
                elif hold_sec >= 1:
                    scores["tandem_stance"] = 2
                else:
                    scores["tandem_stance"] = 1
            else:
                scores["tandem_stance"] = 3
        else:
            scores["tandem_stance"] = 3
    else:
        scores["tandem_stance"] = 3

    # Item 14: Standing on one leg
    # 0=needs assist, 1=tries <3sec, 2=1-4sec, 3=5-10sec, 4=>10sec
    ctx14 = find_context(findings_lower, ["single-leg", "single leg", "one leg"])
    if ctx14:
        # Check for 'less than X' or 'unable to hold X seconds' pattern first
        # 'unable to hold X seconds' means the patient could NOT sustain X seconds = <X seconds
        less_than_match = re.search(r'less than\s+(\d+(?:\.\d+)?)\s*s(?:ec|econds)?', ctx14)
        unable_hold_match = re.search(r'unable to hold[^;]*?(\d+(?:\.\d+)?)\s*s(?:ec|econds)?', ctx14)
        leg_match = re.search(r'(\d+(?:\.\d+)?)\s*s(?:ec|econds)?', ctx14)
        if unable_hold_match:
            # 'unable to hold X seconds' means time is below X
            leg_sec_upper = float(unable_hold_match.group(1))
            if leg_sec_upper <= 3:
                scores["single_leg_stance"] = 1  # <3 sec = BBS score 1
            elif leg_sec_upper <= 5:
                scores["single_leg_stance"] = 2  # 1-4 sec range
            elif leg_sec_upper <= 11:
                scores["single_leg_stance"] = 3  # 5-10 sec range
            else:
                scores["single_leg_stance"] = 4
        elif less_than_match:
            # 'Less than X seconds' means the actual time is below X
            # Use upper bound directly against BBS thresholds (value is BELOW the upper bound)
            leg_sec_upper = float(less_than_match.group(1))
            if leg_sec_upper <= 3:
                scores["single_leg_stance"] = 1  # <3 sec = BBS score 1 (tries, <3 sec)
            elif leg_sec_upper <= 5:
                scores["single_leg_stance"] = 2  # 1-4 sec range = BBS score 2
            elif leg_sec_upper <= 11:
                scores["single_leg_stance"] = 3  # 5-10 sec range = BBS score 3
            else:
                scores["single_leg_stance"] = 4  # >10 sec = BBS score 4
        elif leg_match:
            leg_sec = float(leg_match.group(1))
            if leg_sec > 10:
                scores["single_leg_stance"] = 4
            elif leg_sec >= 5:
                scores["single_leg_stance"] = 3
            elif leg_sec >= 1:
                scores["single_leg_stance"] = 2
            else:
                scores["single_leg_stance"] = 1
        elif "hand hovering" in ctx14 or "hovering" in ctx14:
            scores["single_leg_stance"] = 3  # Need some support
        else:
            scores["single_leg_stance"] = 3
    else:
        scores["single_leg_stance"] = 3

    # Calculate total
    total = sum(scores.values())

    return {
        "item_scores": scores,
        "total_score": total,
        "max_score": 56,
    }


def classify_fall_risk(total_score: int) -> dict:
    """Classify fall risk based on total BBS score."""
    if total_score >= 41:
        risk_category = "Low"
        risk_description = "Low fall risk; generally independent balance function"
    elif total_score >= 21:
        risk_category = "Medium"
        risk_description = "Moderate fall risk; may need assistance with some balance tasks"
    else:
        risk_category = "High"
        risk_description = "High fall risk; likely requires significant assistance or assistive device"

    # Also note the <=45 cutoff commonly used for fall risk
    at_risk_cutoff = total_score <= 45

    return {
        "risk_category": risk_category,
        "risk_description": risk_description,
        "at_risk_by_45_cutoff": at_risk_cutoff,
    }


async def calculate_bbs(patient_id: str) -> dict:
    """Main function to calculate BBS for a given patient."""
    # Query patient data
    data = await query_patient_data(patient_id)

    # Extract exam findings from rehabilitation examination or admission record
    findings = parse_exam_findings(data.get("examination", {}))
    findings_source = "examination_report (Rehabilitation)"

    if not findings:
        # Try to extract functional mobility observations from admission record
        findings = extract_functional_mobility_from_admission(data.get("admission", []))
        findings_source = "admission_record (Functional mobility observed)"

    if not findings:
        return {
            "patient_id": patient_id,
            "error": "No rehabilitation evaluation or functional mobility findings found for this patient",
            "total_score": None,
            "fall_risk": None,
        }

    # Check for direct BBS score in findings first
    direct_score = extract_direct_bbs_score(findings)

    if direct_score is not None:
        # Use the directly reported BBS total score
        total_score = direct_score
        fall_risk = classify_fall_risk(total_score)

        return {
            "patient_id": patient_id,
            "total_score": total_score,
            "max_score": 56,
            "percentage": round(total_score / 56 * 100, 1),
            "item_details": None,
            "fall_risk": fall_risk,
            "exam_findings_source": findings_source,
            "findings_excerpt": findings[:500] + "..." if len(findings) > 500 else findings,
            "data_source": findings_source,
            "scoring_method": "direct_score_extraction",
            "note": "Total score extracted directly from findings; individual item scores not available.",
        }

    # Score BBS item by item
    bbs_result = score_bbs(findings)

    # Classify fall risk
    fall_risk = classify_fall_risk(bbs_result["total_score"])

    # Build item descriptions
    item_descriptions = {
        "sitting_to_standing": "Sitting to standing",
        "standing_unsupported": "Standing unsupported",
        "sitting_unsupported": "Sitting unsupported (feet on floor/stool)",
        "standing_to_sitting": "Standing to sitting",
        "transfers": "Transfers (chair to chair)",
        "standing_eyes_closed": "Standing with eyes closed",
        "standing_feet_together": "Standing with feet together",
        "reaching_forward": "Reaching forward with outstretched arm",
        "pick_up_object": "Pick up object from floor",
        "turning_look_behind": "Turning to look behind over both shoulders",
        "turn_360": "Turn 360 degrees",
        "alternate_foot_stool": "Place alternate foot on stool",
        "tandem_stance": "Standing with one foot in front (tandem)",
        "single_leg_stance": "Standing on one leg",
    }

    # Format results
    item_details = []
    for key, description in item_descriptions.items():
        item_details.append({
            "item_number": list(item_descriptions.keys()).index(key) + 1,
            "item_name": description,
            "score": bbs_result["item_scores"][key],
            "max_score": 4,
        })

    return {
        "patient_id": patient_id,
        "total_score": bbs_result["total_score"],
        "max_score": bbs_result["max_score"],
        "percentage": round(bbs_result["total_score"] / bbs_result["max_score"] * 100, 1),
        "item_details": item_details,
        "fall_risk": fall_risk,
        "exam_findings_source": findings_source,
        "findings_excerpt": findings[:500] + "..." if len(findings) > 500 else findings,
        "data_source": findings_source,
        "scoring_method": "item_by_item_scoring",
    }


def main():
    parser = argparse.ArgumentParser(description="Berg Balance Scale Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(calculate_bbs(args.patient_id))

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
