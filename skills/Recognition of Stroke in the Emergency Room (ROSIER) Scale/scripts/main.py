#!/usr/bin/env python3
"""
Recognition of Stroke in the Emergency Room (ROSIER) Scale Calculator

Calculates the ROSIER score to help differentiate acute stroke from stroke mimics
in the emergency department.

The ROSIER scale combines negative predictors (stroke mimics) and positive
predictors (true stroke signs) into a single scoring system.

Score range: -3 to +6
  - Negative predictors (each -1 if present): Loss of consciousness, Seizure, Headache
  - Positive predictors (each +1 if present): Face weakness, Arm weakness, Leg weakness,
    Speech disturbance, Visual field defect, Brainstem/cerebellar signs
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def execute_sql(query: str, manager: MCPManager) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if "result" in parsed[0]:
                    return parsed[0]["result"]
            return parsed
        except json.JSONDecodeError:
            return result
    return result


def assess_loss_of_consciousness(text: str) -> bool:
    """Check for loss of consciousness or syncope in clinical text."""
    if not text:
        return False
    patterns = [
        r'loss of consciousness', r'\bloc\b', r'syncope', r'unconscious',
        r'passed out', r'fainted', r'collapsed', r'意识丧失', r'晕厥',
        r'昏睡', r'昏迷'
    ]
    negation_patterns = [
        r'no\b\W+(?:\w+\W+){0,4}?(?:loss of consciousness|loc|syncope|unconscious|collapse)',
        r'denies\b\W+(?:\w+\W+){0,4}?(?:loss of consciousness|loc|syncope|unconscious|collapse)',
        r'without\b\W+(?:\w+\W+){0,4}?(?:loss of consciousness|loc|syncope|unconscious|collapse)',
        r'no seizure or syncope',
        r'无意识丧失', r'无晕厥'
    ]
    text_lower = text.lower()
    has_negation = any(re.search(p, text_lower) for p in negation_patterns)
    has_positive = any(re.search(p, text_lower) for p in patterns)
    if has_negation and has_positive:
        return False
    return has_positive


def assess_seizure(text: str) -> bool:
    """Check for seizure activity in clinical text."""
    if not text:
        return False
    patterns = [
        r'seizure', r'convuls', r'epilep', r'fit\b', r'抽搐', r'癫痫', r'惊厥'
    ]
    text_lower = text.lower()
    # Exclude negations
    negation_patterns = [
        r'no\b\W+(?:\w+\W+){0,5}?seizure', r'no h/o seizure', r'denies\b\W+(?:\w+\W+){0,4}?seizure',
        r'no history of seizure', r'without seizure', r'no convuls',
        r'无抽搐', r'无癫痫'
    ]
    has_negation = any(re.search(p, text_lower) for p in negation_patterns)
    has_positive = any(re.search(p, text_lower) for p in patterns)
    if has_negation and has_positive:
        return False
    return has_positive


def assess_headache(text: str) -> bool:
    """Check for new or worsening headache in clinical text."""
    if not text:
        return False
    patterns = [
        r'headache', r'cephalalgia', r'migraine', r'head pain',
        r'头痛', r'偏头痛'
    ]
    text_lower = text.lower()
    negation_patterns = [
        r'no\b\W+(?:\w+\W+){0,4}?headache', r'denies\b\W+(?:\w+\W+){0,4}?headache',
        r'without\b\W+(?:\w+\W+){0,4}?headache', r'no\b\W+(?:\w+\W+){0,4}?head pain',
        r'无头痛'
    ]
    has_negation = any(re.search(p, text_lower) for p in negation_patterns)
    has_positive = any(re.search(p, text_lower) for p in patterns)
    if has_negation and has_positive:
        return False
    return has_positive


def assess_face_weakness(text: str) -> bool:
    """Check for asymmetric facial weakness/droop."""
    if not text:
        return False
    patterns = [
        r'facial (?:weakness|droop|palsy|weak)', r'face (?:weakness|droop|palsy)',
        r'asymmetric.*face', r'face.*asymmetr',
        r'(?:left|right)\s*(?:facial|face)\s*(?:droop|weakness|palsy|weak)',
        r'(?:facial|face)\s*(?:droop|weakness|palsy|weak)\s*(?:left|right)',
        r'面瘫', r'口角.*歪', r'鼻唇沟.*浅', r'面部.*无力', r'面部.*下垂',
        r'facial.*asymmetr', r'droop.*face', r'face.*droop'
    ]
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in patterns)


def assess_arm_weakness(text: str) -> bool:
    """Check for unilateral arm weakness or drift."""
    if not text:
        return False
    patterns = [
        r'arm[/\\]leg (?:weakness|weak|drift|paresis)',
        r'arm (?:weakness|weak|drift|paresis)', r'(?:left|right) arm (?:weakness|weak|drift)',
        r'hemi.*arm', r'upper (?:extremity|limb) (?:weakness|weak|paresis)',
        r'pronator drift', r'hemiparesis', r'hemiplegia',
        r'arm.*(?:without antigravity|no antigravity|unable to move|without movement|paralysis|plegia)',
        r'(?:left|right)\s*(?:arm|upper).*(?:weakness|weak|drift|paresis|paralysis|plegia|without antigravity|no antigravity|unable to move|without movement)',
        r'arm and leg.*(?:weakness|weak|drift|paresis|without antigravity|no antigravity|unable to move|without movement|paralysis|plegia)',
        r'arm.*(?:cannot|can\'t|unable to).*(?:move|lift|raise|elevate)',
        r'上肢.*无力', r'胳膊.*无力', r'手臂.*无力'
    ]
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in patterns)


def assess_leg_weakness(text: str) -> bool:
    """Check for unilateral leg weakness or drift."""
    if not text:
        return False
    patterns = [
        r'arm[/\\]leg (?:weakness|weak|drift|paresis)',
        r'leg (?:weakness|weak|drift|paresis)', r'(?:left|right) leg (?:weakness|weak|drift)',
        r'hemi.*leg', r'lower (?:extremity|limb) (?:weakness|weak|paresis)',
        r'hemiparesis', r'hemiplegia',
        r'leg.*(?:without antigravity|no antigravity|unable to move|without movement|paralysis|plegia)',
        r'(?:left|right)\s*(?:leg|lower).*(?:weakness|weak|drift|paresis|paralysis|plegia|without antigravity|no antigravity|unable to move|without movement)',
        r'arm and leg.*(?:weakness|weak|drift|paresis|without antigravity|no antigravity|unable to move|without movement|paralysis|plegia)',
        r'leg.*(?:cannot|can\'t|unable to).*(?:move|lift|raise|elevate)',
        r'下肢.*无力', r'腿.*无力'
    ]
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in patterns)


def assess_speech_disturbance(text: str) -> bool:
    """Check for speech disturbance (aphasia, dysarthria, etc.)."""
    if not text:
        return False
    patterns = [
        r'aphasia', r'dysarthria', r'speech (?:difficulty|disturbance|problem|impairment)',
        r'unable to speak', r'slurred speech', r'word finding', r'expressive',
        r'receptive', r'global aphasia', r'言语.*障碍', r'失语', r'构音',
        r'言语不清', r'说话不清'
    ]
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in patterns)


def assess_visual_field_defect(text: str) -> bool:
    """Check for visual field defect (hemianopia, quadrantanopia, etc.)."""
    if not text:
        return False
    patterns = [
        r'hemianopia', r'hemianopsia', r'quadrantanopia', r'quadrantanopsia',
        r'hemi.?anopia', r'hemi.?anopsia',
        r'visual field (?:defect|cut|loss|deficit)', r'field (?:cut|defect|loss|deficit)',
        r'(?:left|right)\s*(?:homonymous|heteronymous)\s*(?:hemianopia|hemianopsia|quadrantanopia)',
        r'(?:homonymous|heteronymous)\s*(?:hemianopia|hemianopsia|quadrantanopia)',
        r'cortical blindness', r'视野.*缺损', r'偏盲', r'象限盲'
    ]
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in patterns)


def assess_brainstem_cerebellar_signs(text: str) -> bool:
    """Check for brainstem or cerebellar signs."""
    if not text:
        return False
    patterns = [
        r'ataxia', r'nystagmus', r'diplopia', r'double vision',
        r'dysphagia', r'dysmetria', r'vertigo', r'wallenberg',
        r'brainstem', r'cerebellar (?:sign|symptom|deficit)',
        r'共济失调', r'眼球震颤', r'复视', r'吞咽困难', r'眩晕'
    ]
    text_lower = text.lower()
    negation_patterns = [
        r'no\b\W+(?:\w+\W+){0,4}?ataxia', r'no\b\W+(?:\w+\W+){0,4}?nystagmus',
        r'no\b\W+(?:\w+\W+){0,4}?diplopia', r'no\b\W+(?:\w+\W+){0,4}?dysphagia',
        r'无共济', r'无眼震'
    ]
    has_negation = any(re.search(p, text_lower) for p in negation_patterns)
    has_positive = any(re.search(p, text_lower) for p in patterns)
    if has_negation and has_positive:
        return False
    return has_positive


async def calculate_rosier(patient_id: str) -> dict:
    """Calculate the ROSIER score for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission record for clinical details
        admission_query = f"""
        SELECT chief_complaints, present_illness, past_medical_history,
               physical_examination, admission_diagnosis, initial_diagnosis
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY create_time DESC LIMIT 1
        """
        admission_data = await execute_sql(admission_query, manager)

        # Query diagnostic records
        dx_query = f"""
        SELECT diagnosis_name, diagnosis_class_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY create_time DESC
        """
        dx_data = await execute_sql(dx_query, manager)

        # Query laboratory results for glucose
        glucose_query = f"""
        SELECT test_item_name, test_result, unit, abnormal_flag
        FROM laboratory_result
        WHERE patient_id = '{patient_id}' AND is_valid = true
          AND (test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%blood sugar%'
               OR test_item_name ILIKE '%血糖%' OR test_item_name ILIKE '%糖%')
        ORDER BY create_time DESC LIMIT 1
        """
        glucose_data = await execute_sql(glucose_query, manager)

        # Combine all clinical text for assessment
        clinical_text = ""
        if admission_data and isinstance(admission_data, list) and len(admission_data) > 0:
            rec = admission_data[0] if isinstance(admission_data[0], dict) else {}
            clinical_text = " ".join([
                str(rec.get("chief_complaints", "") or ""),
                str(rec.get("present_illness", "") or ""),
                str(rec.get("past_medical_history", "") or ""),
                str(rec.get("physical_examination", "") or ""),
                str(rec.get("admission_diagnosis", "") or ""),
                str(rec.get("initial_diagnosis", "") or ""),
            ])

        # Add diagnostic names to clinical text
        if dx_data and isinstance(dx_data, list):
            for dx in dx_data:
                if isinstance(dx, dict):
                    clinical_text += " " + str(dx.get("diagnosis_name", "") or "")

        # --- Assess ROSIER Components ---

        # Negative predictors (stroke mimics)
        loc_present = assess_loss_of_consciousness(clinical_text)
        seizure_present = assess_seizure(clinical_text)
        headache_present = assess_headache(clinical_text)

        # Positive predictors (stroke signs)
        face_weakness = assess_face_weakness(clinical_text)
        arm_weakness = assess_arm_weakness(clinical_text)
        leg_weakness = assess_leg_weakness(clinical_text)
        speech_disturbance = assess_speech_disturbance(clinical_text)
        visual_field_defect = assess_visual_field_defect(clinical_text)
        brainstem_signs = assess_brainstem_cerebellar_signs(clinical_text)

        # Calculate scores
        negative_score = 0
        if loc_present:
            negative_score -= 1
        if seizure_present:
            negative_score -= 1
        if headache_present:
            negative_score -= 1

        positive_score = 0
        if face_weakness:
            positive_score += 1
        if arm_weakness:
            positive_score += 1
        if leg_weakness:
            positive_score += 1
        if speech_disturbance:
            positive_score += 1
        if visual_field_defect:
            positive_score += 1
        if brainstem_signs:
            positive_score += 1

        total_score = negative_score + positive_score

        # Check glucose for hypoglycemia
        glucose_value = None
        glucose_unit = None
        is_hypoglycemic = False
        if glucose_data and isinstance(glucose_data, list) and len(glucose_data) > 0:
            grec = glucose_data[0] if isinstance(glucose_data[0], dict) else {}
            glucose_value = grec.get("test_result")
            glucose_unit = grec.get("unit")
            if glucose_value:
                try:
                    gval = float(glucose_value)
                    if glucose_unit and "mmol" in glucose_unit.lower():
                        is_hypoglycemic = gval < 3.3
                    else:
                        # Default assume mg/dL
                        is_hypoglycemic = gval < 60
                except (ValueError, TypeError):
                    pass

        # Interpretation
        if total_score >= 1:
            if is_hypoglycemic:
                interpretation = ("Likely acute stroke (score ≥ 1), BUT hypoglycemia detected – "
                                  "correct hypoglycemia first and reassess; stroke cannot be excluded.")
            else:
                interpretation = ("Likely acute stroke (score ≥ 1) – activate stroke pathway, "
                                  "urgent neuroimaging recommended.")
        else:
            if is_hypoglycemic:
                interpretation = ("Likely stroke mimic (score ≤ 0) with hypoglycemia – "
                                  "correct glucose and reassess; stroke still cannot be excluded.")
            else:
                interpretation = ("Likely stroke mimic (score ≤ 0) – but stroke cannot be excluded; "
                                  "neuroimaging still recommended.")

        # Build result
        result = {
            "patient_id": patient_id,
            "rosier_score": total_score,
            "interpretation": interpretation,
            "component_scores": {
                "negative_predictors": {
                    "loss_of_consciousness_or_syncope": {
                        "present": loc_present,
                        "score": -1 if loc_present else 0
                    },
                    "seizure_activity": {
                        "present": seizure_present,
                        "score": -1 if seizure_present else 0
                    },
                    "headache": {
                        "present": headache_present,
                        "score": -1 if headache_present else 0
                    },
                    "subtotal": negative_score
                },
                "positive_predictors": {
                    "face_weakness": {
                        "present": face_weakness,
                        "score": 1 if face_weakness else 0
                    },
                    "arm_weakness": {
                        "present": arm_weakness,
                        "score": 1 if arm_weakness else 0
                    },
                    "leg_weakness": {
                        "present": leg_weakness,
                        "score": 1 if leg_weakness else 0
                    },
                    "speech_disturbance": {
                        "present": speech_disturbance,
                        "score": 1 if speech_disturbance else 0
                    },
                    "visual_field_defect": {
                        "present": visual_field_defect,
                        "score": 1 if visual_field_defect else 0
                    },
                    "brainstem_or_cerebellar_signs": {
                        "present": brainstem_signs,
                        "score": 1 if brainstem_signs else 0
                    },
                    "subtotal": positive_score
                }
            },
            "glucose_assessment": {
                "glucose_value": glucose_value,
                "glucose_unit": glucose_unit,
                "is_hypoglycemic": is_hypoglycemic,
                "note": "Hypoglycemia must be excluded before applying ROSIER scale" if not is_hypoglycemic else "Hypoglycemia detected - correct and reassess"
            },
            "score_range": "-3 to +6"
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate ROSIER Scale for stroke recognition in the ED"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_rosier(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
