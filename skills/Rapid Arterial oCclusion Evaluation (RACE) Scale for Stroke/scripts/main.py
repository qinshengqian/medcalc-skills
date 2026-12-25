#!/usr/bin/env python3
"""
Rapid Arterial oCclusion Evaluation (RACE) Scale Calculator

Predicts the likelihood of large vessel occlusion (LVO) in acute ischemic stroke
based on clinical examination findings derived from the EHR.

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


def _parse_mcp_result(result) -> list:
    """Robustly parse MCP tool execution result into a list of record dicts."""
    if result is None:
        return []

    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    # The MCP SQL executor returns: [{"sql_id": 0, "result": [{...}, ...]}]
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    inner = []
            return inner if isinstance(inner, list) else [inner]
        # Maybe it's already a list of record dicts
        return result

    if isinstance(result, dict):
        for key in ["result", "data", "results", "rows"]:
            if key in result:
                inner = result[key]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        continue
                if isinstance(inner, list):
                    return inner
        return [result]

    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient physical examination and diagnostic data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission record for physical examination findings AND document_content
        sql_query = f"""
        SELECT patient_id, visit_id, physical_examination, document_content, special_examination, admission_diagnosis, initial_diagnosis
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_query}
        )

        admission_records = _parse_mcp_result(result)

        # Also query diagnostic record for laterality
        diag_query = f"""
        SELECT diagnosis_name, main_flag, diagnosis_class_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        LIMIT 10
        """

        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": diag_query}
        )

        diagnostic_records = _parse_mcp_result(diag_result)

        return {
            "admission_records": admission_records,
            "diagnostic_records": diagnostic_records
        }

    finally:
        await manager.cleanup()


def determine_stroke_laterality(admission_data: dict) -> str:
    """
    Determine if the stroke is LEFT hemisphere (dominant) or RIGHT hemisphere (non-dominant).
    Based on diagnosis text and physical examination findings.
    """
    # Check admission records for laterality clues
    records = admission_data.get("admission_records", [])
    if isinstance(records, str):
        try:
            records = json.loads(records)
        except:
            records = []
    if isinstance(records, dict):
        records = [records]

    for record in records:
        if isinstance(record, dict):
            for field in ["admission_diagnosis", "initial_diagnosis", "physical_examination", "document_content"]:
                text = record.get(field, "") or ""
                text_lower = text.lower()
                # If diagnosis mentions left MCA or left hemisphere
                if "left" in text_lower and ("mca" in text_lower or "hemisphere" in text_lower or "cerebral" in text_lower):
                    return "left"
                if "right" in text_lower and ("mca" in text_lower or "hemisphere" in text_lower or "cerebral" in text_lower):
                    return "right"

            # Check physical examination for right-sided deficits (implies left hemisphere)
            phys_exam = record.get("physical_examination", "") or ""
            phys_lower = phys_exam.lower()
            # Right-sided weakness → left hemisphere stroke
            if "right" in phys_lower and ("weakness" in phys_lower or "hemiparesis" in phys_lower or "hemiplegia" in phys_lower or "flaccid" in phys_lower):
                return "left"
            # Left-sided weakness → right hemisphere stroke
            if "left" in phys_lower and ("weakness" in phys_lower or "hemiparesis" in phys_lower or "hemiplegia" in phys_lower):
                return "right"

    # Check diagnostic records
    diag_records = admission_data.get("diagnostic_records", [])
    if isinstance(diag_records, str):
        try:
            diag_records = json.loads(diag_records)
        except:
            diag_records = []
    if isinstance(diag_records, dict):
        diag_records = [diag_records]

    for record in diag_records:
        if isinstance(record, dict):
            diag_name = record.get("diagnosis_name", "") or ""
            diag_lower = diag_name.lower()
            if "left" in diag_lower and ("mca" in diag_lower or "cerebral" in diag_lower):
                return "left"
            if "right" in diag_lower and ("mca" in diag_lower or "cerebral" in diag_lower):
                return "right"

    return "unknown"


def parse_facial_palsy(physical_exam: str) -> int:
    """
    Parse facial palsy from physical examination text.
    0 = absent, 1 = mild-moderate, 2 = severe/complete
    """
    text = physical_exam.lower()

    # No facial palsy
    if re.search(r'no facial', text) or re.search(r'facial.*normal', text):
        return 0

    # Severe/complete facial palsy - use word boundary to avoid matching 'severely aphasic...facial'
    # Must have severe/complete directly modifying facial (within ~3 words)
    if re.search(r'severe\s+facial', text) or re.search(r'complete\s+facial', text) or re.search(r'facial\s+severe', text) or re.search(r'facial\s+complete', text) or re.search(r'facial\s+paralysis', text):
        return 2
    # Also check "facial droop" with severe qualifier nearby (within same sentence)
    # Use negated character class [^.!?] to avoid matching across sentence boundaries
    if re.search(r'severe\s+facial\s+droop', text) or re.search(r'facial\s+droop[^.!?]*severe', text):
        return 2

    # Mild-moderate facial palsy
    if re.search(r'facial\s+weakness', text) or re.search(r'facial\s+droop', text) or re.search(r'facial\s+palsy', text) or re.search(r'lower\s+facial', text):
        return 1

    return 0


def parse_arm_motor(physical_exam: str) -> int:
    """
    Parse arm motor function from physical examination text.
    0 = normal, 1 = mild-moderate paresis, 2 = severe/no antigravity
    """
    text = physical_exam.lower()
    # Normalize common abbreviations: RUE/LUE/UE → arm equivalents
    text = re.sub(r'\brue\b', 'right arm', text)
    text = re.sub(r'\blue\b', 'left arm', text)
    text = re.sub(r'\bue\b', 'arm', text)

    # Hemiplegia = complete paralysis → severe (score 2)
    if re.search(r'hemiplegia', text):
        return 2

    # Severe: flaccid, no antigravity, cannot raise, no effort against gravity
    if re.search(r'\barm\b.*flaccid', text) or re.search(r'flaccid.*\barm\b', text):
        return 2
    if re.search(r'\barm\b.*no antigravity', text) or re.search(r'without antigravity.*\barm\b', text) or re.search(r'\barm\b.*without antigravity', text) or re.search(r'cannot.*\barm\b', text) or re.search(r'\barm\b.*cannot', text):
        return 2
    # "no effort against gravity" = severe (cannot sustain against gravity)
    if re.search(r'\barm\b.*no effort', text) or re.search(r'no effort.*\barm\b', text):
        return 2
    if re.search(r'\barm\b.*no effort', text) or re.search(r'no effort.*\barm\b', text):
        return 2
    if re.search(r'no effort against gravity', text) and re.search(r'\barm\b', text):
        return 2
    if re.search(r'\barm\b[^,.;!?]*severe', text) or re.search(r'severe[^,.;!?]*\barm\b', text):
        return 2
    # "right arm flaccid without antigravity movement"
    if re.search(r'flaccid', text) and re.search(r'\barm\b', text):
        return 2
    # "no antigravity movement" near arm
    if re.search(r'no antigravity', text) and re.search(r'\barm\b', text):
        return 2
    if re.search(r'without antigravity movement', text) and re.search(r'\barm\b', text):
        return 2

    # MRC strength grade parsing for arm
    # Grades 0-1/5 = no movement or trace = RACE 2 (severe)
    # Grade 2/5 = movement with gravity eliminated only = RACE 2 (severe)
    # Grade 3/5 = movement against gravity but not resistance = borderline
    #   - "barely" or "trace" antigravity → RACE 2
    #   - Otherwise → RACE 1 (mild-moderate)
    # Grade 4-5/5 = normal or near-normal → RACE 0 or 1
    mrc_arm = re.search(r'arm[^)]*?(\d)/5', text)
    if mrc_arm:
        grade = int(mrc_arm.group(1))
        if grade <= 2:
            return 2
        elif grade == 3:
            # Check for "barely" antigravity qualifiers suggesting RACE 2
            if re.search(r'barely.*antigravity', text) or re.search(r'barely.*push.*gravity', text) or re.search(r'barely.*against.*gravity', text):
                return 2
            return 1
        elif grade >= 4:
            return 1 if re.search(r'\barm\b.*weakness', text) or re.search(r'\barm\b.*drift', text) else 0

    # Hemiparesis = partial weakness → mild-moderate (score 1)
    if re.search(r'hemiparesis', text):
        return 1

    # "barely" antigravity patterns → severe (score 2)
    if re.search(r'barely.*antigravity', text) and re.search(r'\barm\b', text):
        return 2
    if re.search(r'barely.*push.*gravity', text) or re.search(r'barely.*against.*gravity', text):
        return 2

    # Mild-moderate: drift, some weakness but can raise
    # "some antigravity" = can hold against gravity with effort → mild-moderate (1)
    if re.search(r'\barm\b.*some antigravity', text) or re.search(r'some antigravity.*\barm\b', text):
        return 1
    if re.search(r'\barm\b.*drift', text) or re.search(r'\barm\b.*mild', text) or re.search(r'\barm\b.*moderate', text):
        return 1
    if re.search(r'\barm\b.*weakness', text) and not re.search(r'flaccid', text) and not re.search(r'no antigravity', text) and not re.search(r'without antigravity', text):
        return 1

    return 0


def parse_leg_motor(physical_exam: str) -> int:
    """
    Parse leg motor function from physical examination text.
    0 = normal, 1 = mild-moderate paresis, 2 = severe/no antigravity
    """
    text = physical_exam.lower()
    # Normalize common abbreviations: RLE/LLE/LE → leg equivalents
    text = re.sub(r'\brle\b', 'right leg', text)
    text = re.sub(r'\blle\b', 'left leg', text)
    text = re.sub(r'\ble\b', 'leg', text)

    # Hemiplegia = complete paralysis → severe (score 2)
    if re.search(r'hemiplegia', text):
        return 2

    # Severe: cannot sustain against gravity, no antigravity
    if re.search(r'\bleg\b.*no antigravity', text) or re.search(r'\bleg\b.*cannot', text) or re.search(r'\bleg\b.*flaccid', text):
        return 2
    if re.search(r'without[^.!?]*antigravity[^.!?]*\bleg\b', text) or re.search(r'\bleg\b[^.!?]*without[^.!?]*antigravity', text) or re.search(r'\bleg\b[^.!?]*without sustained antigravity', text):
        return 2
    if re.search(r'\bleg\b[^,.;!?]*severe', text) or re.search(r'severe[^,.;!?]*\bleg\b', text):
        return 2
    # 'no effort against gravity' must be in same clause as 'leg' to apply
    # Use proximity check - not just co-occurrence in full text
    if re.search(r'\bleg\b[^,.;!?]*no effort against gravity', text) or re.search(r'no effort against gravity[^,.;!?]*\bleg\b', text):
        return 2
    # Proximity-based check for shorter phrases like 'leg no effort'
    if re.search(r'\bleg\b.{0,15}no effort', text) or re.search(r'no effort.{0,15}\bleg\b', text):
        m = re.search(r'(no effort.{0,15}\bleg\b|\bleg\b.{0,15}no effort)', text)
        if m and not re.search(r'[;.]', m.group()):
            return 2
    # "right leg weak without sustained antigravity strength"
    if re.search(r'\bleg\b.*weak without', text) or re.search(r'weak without.*antigravity.*\bleg\b', text):
        return 2
    # "without sustained antigravity" near leg
    if re.search(r'without sustained antigravity', text) and re.search(r'\bleg\b', text):
        return 2

    # MRC strength grade parsing for leg
    # Grades 0-1/5 = no movement or trace = RACE 2 (severe)
    # Grade 2/5 = movement with gravity eliminated only = RACE 2 (severe)
    # Grade 3/5 = movement against gravity but not resistance = borderline
    # Grade 4-5/5 = normal or near-normal → RACE 0 or 1
    mrc_leg = re.search(r'leg[^)]*?(\d)/5', text)
    if mrc_leg:
        grade = int(mrc_leg.group(1))
        if grade <= 2:
            return 2
        elif grade == 3:
            if re.search(r'barely.*antigravity', text) or re.search(r'barely.*push.*gravity', text):
                return 2
            return 1
        elif grade >= 4:
            return 1 if re.search(r'\bleg\b.*weakness', text) or re.search(r'\bleg\b.*drift', text) else 0

    # Hemiparesis = partial weakness → mild-moderate (score 1)
    if re.search(r'hemiparesis', text):
        return 1

    # Mild-moderate
    # "some antigravity" = can hold against gravity with effort → mild-moderate (1)
    if re.search(r'\bleg\b.*some antigravity', text) or re.search(r'some antigravity.*\bleg\b', text):
        return 1
    if re.search(r'\bleg\b.*some effort against gravity', text) or re.search(r'some effort against gravity.*\bleg\b', text):
        return 1
    if re.search(r'\bleg\b.*drift', text) or re.search(r'\bleg\b.*mild', text) or re.search(r'\bleg\b.*moderate', text):
        return 1
    if re.search(r'\bleg\b.*weak', text) and not re.search(r'without', text) and not re.search(r'no antigravity', text) and not re.search(r'flaccid', text):
        return 1

    return 0


def parse_head_gaze_deviation(physical_exam: str) -> int:
    """
    Parse head and gaze deviation from physical examination text.
    0 = absent, 1 = present
    """
    text = physical_exam.lower()

    # Explicit negation patterns - must check FIRST
    if re.search(r'no gaze deviation', text) or re.search(r'no gaze pref', text) or re.search(r'no head deviation', text):
        return 0
    if re.search(r'without gaze deviation', text) or re.search(r'without head deviation', text):
        return 0
    if re.search(r'normal gaze', text) or re.search(r'gaze.*normal', text):
        return 0

    # Positive patterns - forced gaze or gaze deviation
    if re.search(r'forced.*gaze', text) or re.search(r'gaze.*forced', text):
        return 1
    if re.search(r'gaze.*deviation', text) or re.search(r'head.*deviation', text):
        return 1
    if re.search(r'gaze.*pref', text) or re.search(r'gaze.*lateral', text):
        return 1

    # Directional gaze patterns (e.g., "left gaze", "right gaze" suggesting deviation)
    if re.search(r'left gaze', text) or re.search(r'right gaze', text):
        return 1

    return 0


def parse_agnosia(physical_exam: str) -> int:
    """
    Parse agnosia/neglect from physical examination text.
    0 = absent, 1 = present
    """
    text = physical_exam.lower()

    # Explicit no neglect/agnosia
    if re.search(r'no neglect', text) or re.search(r'no agnosia', text) or re.search(r'neglect.*absent', text) or re.search(r'agnosia.*absent', text):
        return 0

    # Present neglect/agnosia
    if re.search(r'hemi.inattent', text) or re.search(r'neglect', text) or re.search(r'agnosia', text) or re.search(r'extinction', text):
        return 1

    return 0


def parse_aphasia(physical_exam: str) -> int:
    """
    Parse aphasia from physical examination text.
    0 = absent, 1 = mild-moderate, 2 = severe
    """
    text = physical_exam.lower()

    # Severe aphasia - handle both noun (aphasia) and adjective (aphasic) forms
    # Also handle 'severe' separated from 'aphasia' by intervening words (e.g., 'severe expressive and receptive aphasia')
    if re.search(r'severe\w*\s+aphas\w+', text) or re.search(r'severe\s+\w+\s+aphas\w+', text) or re.search(r'severe\s+\w+\s+\w+\s+aphas\w+', text) or re.search(r'severe\s+\w+\s+\w+\s+\w+\s+aphas\w+', text) or re.search(r'aphas\w+.*severe', text) or re.search(r'global\s+aphas\w+', text) or re.search(r'cannot.*speak', text) or re.search(r'unable to speak', text) or re.search(r'mute', text) or re.search(r'inability to speak', text):
        return 2
    # "speech severely impaired" → severe aphasia
    if re.search(r'speech\s+severe', text) or re.search(r'severe\s+speech', text) or re.search(r'speech.*severe.*impair', text):
        return 2
    # "severely impaired speech", "language severely impaired"
    if re.search(r'severe\w*\s+impair.*speech', text) or re.search(r'severe\w*\s+impair.*language', text) or re.search(r'speech.*severe.*impair', text) or re.search(r'language.*severe.*impair', text):
        return 2
    # "severe language impairment" (severe → language → impairment word order)
    if re.search(r'severe\w*\s+language\s+impair', text) or re.search(r'severe\w*\s+speech\s+impair', text):
        return 2
    # "language impairment severe", "speech impairment severe"
    if re.search(r'language.*impair.*severe', text) or re.search(r'speech.*impair.*severe', text):
        return 2
    # "unable to answer", "cannot answer", "cannot follow commands" with speech/language context
    if (re.search(r'unable to answer', text) or re.search(r'cannot answer', text) or re.search(r'cannot follow', text)) and (re.search(r'speech', text) or re.search(r'language', text) or re.search(r'aphas', text)):
        return 2

    # Mild-moderate aphasia
    if re.search(r'aphas\w+', text) or re.search(r'difficulty.*speak', text) or re.search(r'difficulty.*communicat', text):
        return 1
    # "speech impaired" or "speech difficulty" without severe qualifier
    if re.search(r'speech.*impair', text) or re.search(r'impair.*speech', text) or re.search(r'speech.*difficult', text):
        return 1
    # "language impairment", "language difficulty"
    if re.search(r'language.*impair', text) or re.search(r'language.*difficult', text):
        return 1

    return 0


def calculate_race_score(facial_palsy: int, arm_motor: int, leg_motor: int,
                         head_gaze: int, agnosia: int, aphasia: int,
                         laterality: str) -> dict:
    """
    Calculate the RACE score based on component scores and stroke laterality.

    For LEFT hemisphere (dominant) stroke: use Aphasia score (not Agnosia)
    For RIGHT hemisphere (non-dominant) stroke: use Agnosia score (not Aphasia)
    """
    # Base score: facial palsy + arm motor + leg motor + head/gaze deviation
    base_score = facial_palsy + arm_motor + leg_motor + head_gaze

    if laterality == "left":
        # Dominant hemisphere → use Aphasia
        cognitive_score = aphasia
        cognitive_type = "Aphasia"
        cognitive_value = aphasia
    elif laterality == "right":
        # Non-dominant hemisphere → use Agnosia
        cognitive_score = agnosia
        cognitive_type = "Agnosia"
        cognitive_value = agnosia
    else:
        # Unknown laterality - use the higher of the two
        cognitive_score = max(aphasia, agnosia)
        cognitive_type = "Max(Aphasia, Agnosia) [laterality unknown]"
        cognitive_value = cognitive_score

    total_score = base_score + cognitive_score

    # Interpretation
    if total_score >= 5:
        lvo_probability = "High - Strongly suggestive of large vessel occlusion; activate interventional team and expedite CTA/MRA"
    elif total_score >= 3:
        lvo_probability = "Moderate - Intermediate probability of LVO; expedite vascular imaging"
    else:
        lvo_probability = "Low - Unlikely LVO; standard acute stroke pathway, IV thrombolysis if indicated"

    return {
        "components": {
            "Facial Palsy": facial_palsy,
            "Arm Motor": arm_motor,
            "Leg Motor": leg_motor,
            "Head/Gaze Deviation": head_gaze,
            "Cognitive Assessment ({})".format(cognitive_type): cognitive_value
        },
        "total_score": total_score,
        "laterality": laterality,
        "lvo_probability": lvo_probability,
        "cognitive_type_used": cognitive_type
    }


async def main():
    parser = argparse.ArgumentParser(description="RACE Scale Calculator for Stroke LVO Prediction")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    print(f"=" * 70)
    print(f"RACE Scale Calculator - Patient: {patient_id}")
    print(f"=" * 70)
    print()

    # Step 1: Query patient data from EHR
    print("[Step 1] Querying EHR database for patient data...")
    admission_data = await query_patient_data(patient_id)

    # Parse admission records
    records = admission_data.get("admission_records", [])
    if isinstance(records, str):
        try:
            records = json.loads(records)
        except:
            records = []
    if isinstance(records, dict):
        records = [records]

    if not records:
        print(f"ERROR: No admission records found for patient {patient_id}")
        sys.exit(1)

    record = records[0] if isinstance(records, list) and len(records) > 0 else records
    physical_exam = record.get("physical_examination", "") or ""
    document_content = record.get("document_content", "") or ""
    special_exam = record.get("special_examination", "") or ""

    # Use document_content for parsing if physical_examination references it or lacks detail
    exam_for_parsing = document_content if document_content and (
        "document_content" in physical_exam.lower() or len(physical_exam) < 100
    ) else physical_exam
    # Combine all sources for laterality determination and parsing
    combined_exam = (physical_exam + " " + document_content + " " + special_exam).strip()

    print(f"  Physical Examination: {physical_exam[:300]}")
    if document_content:
        print(f"  Document Content (exam source): {document_content[:300]}...")
    print()

    # Step 2: Determine stroke laterality
    print("[Step 2] Determining stroke laterality...")
    laterality = determine_stroke_laterality(admission_data)
    laterality_desc = "LEFT (dominant hemisphere)" if laterality == "left" else "RIGHT (non-dominant hemisphere)" if laterality == "right" else "UNKNOWN"
    print(f"  Stroke Laterality: {laterality_desc}")
    print()

    # Step 3: Parse RACE components from physical examination
    print("[Step 3] Parsing RACE Scale components from physical examination...")

    facial_palsy = parse_facial_palsy(combined_exam)
    arm_motor = parse_arm_motor(combined_exam)
    leg_motor = parse_leg_motor(combined_exam)
    head_gaze = parse_head_gaze_deviation(combined_exam)
    agnosia = parse_agnosia(combined_exam)
    aphasia = parse_aphasia(combined_exam)

    print(f"  Facial Palsy:          {facial_palsy}  (0=absent, 1=mild-mod, 2=severe)")
    print(f"  Arm Motor:             {arm_motor}  (0=normal, 1=mild-mod, 2=severe)")
    print(f"  Leg Motor:             {leg_motor}  (0=normal, 1=mild-mod, 2=severe)")
    print(f"  Head/Gaze Deviation:   {head_gaze}  (0=absent, 1=present)")
    print(f"  Agnosia:               {agnosia}  (0=absent, 1=present)")
    print(f"  Aphasia:               {aphasia}  (0=absent, 1=mild-mod, 2=severe)")
    print()

    # Step 4: Calculate RACE score
    print("[Step 4] Calculating RACE Score...")
    result = calculate_race_score(facial_palsy, arm_motor, leg_motor,
                                  head_gaze, agnosia, aphasia, laterality)

    print()
    print(f"=" * 70)
    print(f"RACE SCALE RESULT")
    print(f"=" * 70)
    for component, score in result["components"].items():
        print(f"  {component:35s} : {score}")
    print(f"  {'─' * 45}")
    print(f"  {'TOTAL RACE SCORE':35s} : {result['total_score']}")
    print()
    print(f"  Stroke Laterality: {laterality_desc}")
    print(f"  Cognitive Assessment Used: {result['cognitive_type_used']}")
    print()
    print(f"  LVO Probability: {result['lvo_probability']}")
    print()

    # Interpretation guidance
    score = result["total_score"]
    print(f"=" * 70)
    print(f"CLINICAL INTERPRETATION")
    print(f"=" * 70)
    if score >= 5:
        print(f"  The RACE score of {score} suggests a HIGH probability of large vessel")
        print(f"  occlusion. Strong consideration should be given to:")
        print(f"  - Early activation of the neurointerventional team")
        print(f"  - Expedited CTA/MRA to confirm LVO and assess collateral circulation")
        print(f"  - Concurrent preparation for IV thrombolysis if within window")
        print(f"  - Planning for mechanical thrombectomy if LVO confirmed")
    elif score >= 3:
        print(f"  The RACE score of {score} suggests a MODERATE probability of LVO.")
        print(f"  - Expedite vascular imaging (CTA/MRA)")
        print(f"  - Consider interventional team notification")
    else:
        print(f"  The RACE score of {score} suggests a LOW probability of LVO.")
        print(f"  - Proceed with standard acute stroke pathway")
        print(f"  - IV thrombolysis if within treatment window and no contraindications")
        print(f"  - Vascular imaging still recommended but less urgent")
    print(f"=" * 70)

    # Return structured result as JSON
    output = {
        "patient_id": patient_id,
        "race_score": result["total_score"],
        "components": result["components"],
        "laterality": laterality,
        "lvo_probability": "High" if score >= 5 else ("Moderate" if score >= 3 else "Low"),
        "interpretation": result["lvo_probability"]
    }
    print()
    print(f"JSON Output:")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())