#!/usr/bin/env python3
"""
NIH Stroke Scale/Score (NIHSS) Calculator

Calculates the NIHSS score based on neurological examination findings
extracted from the EHR admission record.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL result from MCP executor, handling nested formats."""
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        data = raw_result

    # If it's a dict with 'result' key, unwrap
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner
        else:
            return [data]

    # Now data should be a list
    if not isinstance(data, list) or len(data) == 0:
        return []

    # Check if list items have sql_id/result wrapper
    first_item = data[0]
    if isinstance(first_item, dict) and "result" in first_item:
        # Format: [{"sql_id": 0, "result": [{...}]}]
        rows = []
        for item in data:
            inner = item.get("result", [])
            if isinstance(inner, list):
                rows.extend(inner)
            elif isinstance(inner, dict):
                rows.append(inner)
        return rows
    else:
        # Format: [{...}, {...}]
        return data


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record
    sql = f"""
    SELECT
        patient_id, visit_id, chief_complaints, present_illness,
        physical_examination, accessory_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = parse_sql_result(result)
    admission_data = rows[0] if len(rows) > 0 else None

    # Query vital signs
    vs_sql = f"""
    SELECT systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 1
    """
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_sql}
    )
    vs_rows = parse_sql_result(vs_result)
    vs_record = vs_rows[0] if len(vs_rows) > 0 else None

    # Query lab results
    lab_sql = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 20
    """
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_sql}
    )
    lab_records = parse_sql_result(lab_result)

    # Query examination report
    ct_sql = f"""
    SELECT exam_item_name, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 5
    """
    ct_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ct_sql}
    )
    ct_records = parse_sql_result(ct_result)

    await manager.cleanup()

    return {
        "admission": admission_data,
        "vital_signs": vs_record,
        "labs": lab_records,
        "imaging": ct_records
    }


def is_negated(text: str, phrase: str) -> bool:
    """Check if a phrase is negated in the text (preceded by 'no', 'without', 'absent', etc.)."""
    idx = text.find(phrase)
    if idx == -1:
        return False
    # Check the 15 characters before the phrase for negation words
    prefix = text[max(0, idx - 15):idx]
    negation_words = ["no ", "without ", "absent", "denies ", "denied ", "negative for "]
    return any(neg in prefix for neg in negation_words)


def phrase_present_not_negated(text: str, phrases: list) -> bool:
    """Check if any phrase is present in text and NOT negated."""
    for phrase in phrases:
        if phrase in text and not is_negated(text, phrase):
            return True
    return False


def parse_nihss_from_exam(physical_exam: str, chief_complaints: str, present_illness: str) -> dict:
    """
    Parse NIHSS component scores from the physical examination text.
    Uses keyword-based parsing with negation handling to extract neurological
    findings and assign NIHSS subscores based on standardized criteria.
    """
    combined_text = f"{chief_complaints} {present_illness} {physical_exam}".lower()

    scores = {}

    # 1a. Level of Consciousness (0-3)
    if any(w in combined_text for w in ["unresponsive", "comatose"]):
        scores["1a_loc"] = 3
    elif any(w in combined_text for w in ["requires repeated stimulation", "stuporous"]):
        scores["1a_loc"] = 2
    elif any(w in combined_text for w in ["not alert", "obtunded", "arousable by minor"]):
        scores["1a_loc"] = 1
    else:
        scores["1a_loc"] = 0  # alert, following commands

    # 1b. LOC Questions (0-2)
    if any(w in combined_text for w in ["answers neither", "no verbal response"]):
        scores["1b_loc_questions"] = 2
    elif any(w in combined_text for w in ["aphasia", "word-finding difficulty", "answers one"]):
        scores["1b_loc_questions"] = 1
    else:
        scores["1b_loc_questions"] = 0

    # 1c. LOC Commands (0-2)
    if any(w in combined_text for w in ["performs neither", "no motor response"]):
        scores["1c_loc_commands"] = 2
    elif any(w in combined_text for w in ["performs one"]):
        scores["1c_loc_commands"] = 1
    else:
        scores["1c_loc_commands"] = 0  # follows commands

    # 2. Best Gaze (0-2)
    if phrase_present_not_negated(combined_text, ["forced deviation", "forced gaze"]):
        scores["2_gaze"] = 2
    elif phrase_present_not_negated(combined_text, ["gaze palsy", "partial gaze", "gaze deviation", "conjugate deviation"]):
        scores["2_gaze"] = 1
    else:
        scores["2_gaze"] = 0  # EOM intact, no gaze deviation

    # 3. Visual Fields (0-3)
    if phrase_present_not_negated(combined_text, ["bilateral hemianopia", "cortical blindness"]):
        scores["3_visual"] = 3
    elif phrase_present_not_negated(combined_text, ["complete hemianopia"]):
        scores["3_visual"] = 2
    elif phrase_present_not_negated(combined_text, ["partial hemianopia", "quadrantanopia", "visual field deficit", "hemianopsia"]):
        scores["3_visual"] = 1
    else:
        scores["3_visual"] = 0  # visual fields full

    # 4. Facial Palsy (0-3)
    if phrase_present_not_negated(combined_text, ["complete facial paralysis", "complete facial weakness"]):
        scores["4_facial"] = 3
    elif phrase_present_not_negated(combined_text, ["partial facial paralysis", "partial facial weakness"]):
        scores["4_facial"] = 2
    elif phrase_present_not_negated(combined_text, ["lower facial weakness", "flattened nasolabial",
                                                     "face drooping", "facial droop", "facial weakness"]):
        scores["4_facial"] = 1
    else:
        scores["4_facial"] = 0

    # Determine affected side
    right_affected = any(w in combined_text for w in ["right-sided", "right face", "right facial",
                                                         "right arm", "right leg", "right lower facial",
                                                         "right weakness"])
    left_affected = any(w in combined_text for w in ["left-sided", "left face", "left facial",
                                                       "left arm", "left leg", "left weakness"])

    # 5a. Motor Arm - Left (0-4)
    left_arm_score = 0
    if left_affected:
        if any(w in combined_text for w in ["no movement", "left arm no movement"]):
            left_arm_score = 4
        elif any(w in combined_text for w in ["no effort against gravity", "left arm no effort"]):
            left_arm_score = 3
        elif any(w in combined_text for w in ["some effort against gravity", "left arm some effort"]):
            left_arm_score = 2
        elif any(w in combined_text for w in ["drift", "left arm drift"]):
            left_arm_score = 1
    scores["5a_motor_arm_left"] = left_arm_score

    # 5b. Motor Arm - Right (0-4)
    right_arm_score = 0
    if right_affected:
        if any(w in combined_text for w in ["right arm no movement", "no movement"]):
            right_arm_score = 4
        elif any(w in combined_text for w in ["no effort against gravity"]):
            right_arm_score = 3
        elif any(w in combined_text for w in ["barely push against gravity",
                                                "some effort against gravity",
                                                "right arm weakness ~3/5", "~3/5"]):
            right_arm_score = 2
        elif any(w in combined_text for w in ["drift", "right arm drift", "right arm mild weakness"]):
            right_arm_score = 1
    scores["5b_motor_arm_right"] = right_arm_score

    # 6a. Motor Leg - Left (0-4)
    left_leg_score = 0
    if left_affected:
        if any(w in combined_text for w in ["no movement", "left leg no movement"]):
            left_leg_score = 4
        elif any(w in combined_text for w in ["no effort against gravity", "left leg no effort"]):
            left_leg_score = 3
        elif any(w in combined_text for w in ["some effort against gravity", "left leg some effort"]):
            left_leg_score = 2
        elif any(w in combined_text for w in ["drift", "left leg drift"]):
            left_leg_score = 1
    scores["6a_motor_leg_left"] = left_leg_score

    # 6b. Motor Leg - Right (0-4)
    right_leg_score = 0
    if right_affected:
        if any(w in combined_text for w in ["right leg no movement"]):
            right_leg_score = 4
        elif any(w in combined_text for w in ["no effort against gravity"]):
            right_leg_score = 3
        elif any(w in combined_text for w in ["some effort against gravity"]):
            right_leg_score = 2
        elif any(w in combined_text for w in ["drift", "mild weakness with drift",
                                                "weakness with drift", "right leg drift"]):
            right_leg_score = 1
    scores["6b_motor_leg_right"] = right_leg_score

    # 7. Limb Ataxia (0-2) - with negation handling
    if phrase_present_not_negated(combined_text, ["ataxia in two", "ataxia in four", "bilateral ataxia"]):
        scores["7_ataxia"] = 2
    elif phrase_present_not_negated(combined_text, ["ataxia"]):
        scores["7_ataxia"] = 1
    else:
        scores["7_ataxia"] = 0

    # 8. Sensory (0-2)
    if phrase_present_not_negated(combined_text, ["severe sensory loss", "total sensory loss"]):
        scores["8_sensory"] = 2
    elif phrase_present_not_negated(combined_text, ["mild sensory loss", "moderate sensory loss",
                                                     "sensory deficit", "decreased sensation", "numbness"]):
        scores["8_sensory"] = 1
    else:
        scores["8_sensory"] = 0  # sensation intact

    # 9. Best Language (0-3)
    if any(w in combined_text for w in ["mute", "no speech", "global aphasia"]):
        scores["9_language"] = 3
    elif any(w in combined_text for w in ["severe aphasia"]):
        scores["9_language"] = 2
    elif phrase_present_not_negated(combined_text, ["aphasia", "word-finding difficulty",
                                                     "mild-to-moderate aphasia", "mild aphasia",
                                                     "moderate aphasia"]):
        scores["9_language"] = 1
    else:
        scores["9_language"] = 0

    # 10. Dysarthria (0-2) - with negation handling
    if phrase_present_not_negated(combined_text, ["unintelligible", "severe dysarthria", "anarthria"]):
        scores["10_dysarthria"] = 2
    elif phrase_present_not_negated(combined_text, ["dysarthria", "slurred speech", "slurring"]):
        scores["10_dysarthria"] = 1
    else:
        scores["10_dysarthria"] = 0

    # 11. Extinction/Inattention (0-2) - with negation handling
    if phrase_present_not_negated(combined_text, ["profound inattention", "extinction to more than one",
                                                     "hemispatial neglect severe", "severe neglect"]):
        scores["11_inattention"] = 2
    elif phrase_present_not_negated(combined_text, ["neglect", "inattention", "extinction", "hemispatial"]):
        scores["11_inattention"] = 1
    else:
        scores["11_inattention"] = 0

    return scores


def classify_severity(total_score: int) -> str:
    """Classify stroke severity based on total NIHSS score."""
    if total_score == 0:
        return "No stroke symptoms"
    elif total_score <= 4:
        return "Minor stroke"
    elif total_score <= 15:
        return "Moderate stroke"
    elif total_score <= 20:
        return "Moderate-to-severe stroke"
    else:
        return "Severe stroke"


def compute_nihss(scores: dict) -> int:
    """Compute total NIHSS score from component scores."""
    return sum(scores.values())


async def main_async(patient_id: str):
    """Main async function to compute NIHSS for a patient."""
    print("=" * 50)
    print("NIH Stroke Scale/Score (NIHSS) Calculator")
    print("=" * 50)
    print(f"\nPatient ID: {patient_id}")

    # Fetch patient data
    data = await get_patient_data(patient_id)

    if not data["admission"]:
        print(f"\nERROR: No admission record found for patient {patient_id}")
        return

    admission = data["admission"]
    physical_exam = admission.get("physical_examination", "") or ""
    chief_complaints = admission.get("chief_complaints", "") or ""
    present_illness = admission.get("present_illness", "") or ""

    if not physical_exam:
        print(f"\nERROR: No physical examination data found for patient {patient_id}")
        return

    print(f"\n--- Source Data ---")
    print(f"Chief Complaints: {chief_complaints}")
    print(f"Physical Examination: {physical_exam}")

    # Parse NIHSS components from exam text
    scores = parse_nihss_from_exam(physical_exam, chief_complaints, present_illness)

    # Calculate total
    total_score = compute_nihss(scores)
    severity = classify_severity(total_score)

    # Display results
    print(f"\n--- NIHSS Component Scores ---")
    component_labels = {
        "1a_loc": "1a. Level of Consciousness",
        "1b_loc_questions": "1b. LOC Questions",
        "1c_loc_commands": "1c. LOC Commands",
        "2_gaze": "2. Best Gaze",
        "3_visual": "3. Visual Fields",
        "4_facial": "4. Facial Palsy",
        "5a_motor_arm_left": "5a. Motor Arm (Left)",
        "5b_motor_arm_right": "5b. Motor Arm (Right)",
        "6a_motor_leg_left": "6a. Motor Leg (Left)",
        "6b_motor_leg_right": "6b. Motor Leg (Right)",
        "7_ataxia": "7. Limb Ataxia",
        "8_sensory": "8. Sensory",
        "9_language": "9. Best Language",
        "10_dysarthria": "10. Dysarthria",
        "11_inattention": "11. Extinction/Inattention",
    }

    for key, label in component_labels.items():
        print(f"  {label}: {scores[key]}")

    print(f"\n--- Results ---")
    print(f"Total NIHSS Score: {total_score}")
    print(f"Severity Classification: {severity}")

    # Output JSON result
    result = {
        "patient_id": patient_id,
        "nihss_components": scores,
        "total_nihss_score": total_score,
        "severity_classification": severity
    }
    print(f"\n--- JSON Output ---")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description="NIHSS Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
