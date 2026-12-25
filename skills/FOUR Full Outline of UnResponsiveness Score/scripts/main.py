#!/usr/bin/env python3
"""
FOUR (Full Outline of UnResponsiveness) Score Calculator

Calculates the FOUR Score from EHR clinical data for a given patient.
Components: Eye Response (0-4), Motor Response (0-4),
            Brainstem Reflexes (0-4), Respiration (0-4)
Total range: 0-16 (lower = worse neurological status)
"""

import os
import sys
import json
import re
import asyncio
from mymcp.manager import MCPManager


def unwrap_mcp_result(data):
    """Unwrap nested MCP SQL result format.

    Expected format: [{"sql_id": 0, "result": [{"field": "value", ...}]}]
    Returns the list of row dicts.
    """
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    return inner
        # Maybe it's already a list of rows
        if data and isinstance(data[0], dict) and any(k not in ("sql_id", "result") for k in data[0].keys()):
            return data
        return data
    elif isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, list):
            return inner
    return []


def extract_text_field(data, field_name):
    """Extract a text field from query result rows."""
    rows = unwrap_mcp_result(data)
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and field_name in row and row[field_name]:
                return str(row[field_name])
    return ""


def extract_all_text_fields(data, field_names):
    """Extract and concatenate multiple text fields from query result rows."""
    rows = unwrap_mcp_result(data)
    texts = []
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                for fn in field_names:
                    if fn in row and row[fn]:
                        texts.append(str(row[fn]))
    return " ".join(texts)


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical data relevant to FOUR Score calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for physical examination and neurological findings
    sql_admission = f"""
    SELECT patient_id, patient_name, admission_time, admission_dept_name,
           chief_complaints, present_illness, physical_examination,
           accessory_examination, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY create_time DESC LIMIT 3
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    # Query vital signs for respiratory data
    sql_vitals = f"""
    SELECT measure_time, breathe, pulse, heart_rate,
           systolic_pressure, diastolic_pressure, temperature
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC LIMIT 5
    """

    result_vitals = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_vitals}
    )

    # Query sedation/ventilation orders
    sql_orders = f"""
    SELECT order_name, frequency, usage, order_begin_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND (order_name ILIKE '%propofol%' OR order_name ILIKE '%fentanyl%'
           OR order_name ILIKE '%sedat%' OR order_name ILIKE '%ventilat%'
           OR order_name ILIKE '%intubat%')
    ORDER BY order_begin_time DESC LIMIT 10
    """

    result_orders = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_orders}
    )

    # Query examination reports for neurological findings
    sql_exams = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY exam_time DESC LIMIT 5
    """

    result_exams = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_exams}
    )

    # Query diagnostic records for additional neurological detail
    sql_diagnostic = f"""
    SELECT diagnosis_name, diagnosis_type, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC LIMIT 5
    """

    result_diagnostic = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_diagnostic}
    )

    await manager.cleanup()

    # Parse results - handle both string and dict returns
    def parse_result(r):
        if isinstance(r, str):
            try:
                return json.loads(r)
            except:
                return []
        return r if r else []

    return {
        "admission": parse_result(result_admission),
        "vitals": parse_result(result_vitals),
        "orders": parse_result(result_orders),
        "exams": parse_result(result_exams),
        "diagnostic": parse_result(result_diagnostic)
    }


def score_eye_response(physical_exam: str, present_illness: str, exam_findings: str) -> tuple:
    """
    Score Eye Response component of FOUR Score.

    4: Eyelids open or opened, tracking, or blinking to command
    3: Eyelids open but not tracking
    2: Eyelids closed but open to loud voice
    1: Eyelids closed but open to pain
    0: Eyelids remain closed with pain
    """
    combined = (physical_exam + " " + present_illness + " " + exam_findings).lower()

    # Check for no eye opening even to pain
    if re.search(r"eyelids? remain closed|no eye opening|eyes remain closed|eyes closed.*no.*open|no.*eye.*movement", combined):
        return 0, "No eye opening to pain"

    # Check for eye opening to pain only
    if re.search(r"open.*pain|opens? to painful|eyes?.*painful stimulation|eye.*pain|open to pain", combined):
        return 1, "Eye opening to painful stimulation only"

    # Check for eye opening to voice but not tracking
    if re.search(r"open.*voice|opens? to loud voice|open.*not tracking", combined):
        return 2, "Eye opening to voice, not tracking"

    # Check for open eyes but not tracking
    if re.search(r"open.*not tracking|eyes open.*no track", combined):
        return 3, "Eyes open but not tracking"

    # Check for tracking or blinking to command
    if re.search(r"track|blinks? to command|eyes.*open.*following", combined):
        return 4, "Eyes open, tracking or blinking to command"

    # Default fallback - try to infer from context
    if re.search(r"unresponsive|comatose|no response|deeply sedated", combined):
        return 1, "Eye opening to painful stimulation only (inferred from unresponsive state)"

    return None, "Unable to determine eye response from available data"


def score_motor_response(physical_exam: str, present_illness: str, exam_findings: str) -> tuple:
    """
    Score Motor Response component of FOUR Score.
    Uses BEST motor response observed.

    4: Thumbs-up, fist, or peace sign (hand gestures to command)
    3: Localizing to pain
    2: Flexion response to pain
    1: Extension response to pain
    0: No response to pain or generalized myoclonus status
    """
    combined = (physical_exam + " " + present_illness + " " + exam_findings).lower()

    # Check for following commands with hand gestures (highest priority if found)
    if re.search(r"thumbs.?up|peace sign|fist.*command|hand gestures|follows? commands|obey.*command", combined):
        return 4, "Hand gestures to command"

    # Check for localization
    if re.search(r"localiz|withdraws? purposefully|purposeful movement|localizes to pain|localizing to", combined):
        return 3, "Localizing to pain"

    # Check for flexion (decorticate)
    if re.search(r"flexion|flex(es)? to|flex.*pain|decorticate|abnormal flexion|effort against gravity|against gravity", combined):
        return 2, "Flexion response to pain (decorticate)"

    # Check for extension (decerebrate) - avoid false positives from radiological terms
    # like 'intraventricular extension', 'extension of hemorrhage', etc.
    if re.search(r"extension response|extensor|extends? to pain|decerebrate|decorticate.*extension|extension postur", combined):
        return 1, "Extension response to pain (decerebrate)"

    # Check for no motor response
    if re.search(r"no.*motor|no.*response.*pain|no movement|flaccid|myoclonus status|hemiplegia|plegic|no.*movement.*left|no.*movement.*right", combined):
        # Check if there's also a better response on the other side
        # FOUR uses best response, so if one side localizes and other has none, score is 3
        # This is handled by ordering: localization check comes before this
        return 0, "No motor response to pain"

    return None, "Unable to determine motor response from available data"


def score_brainstem_reflexes(physical_exam: str, present_illness: str, accessory_exam: str, exam_findings: str) -> tuple:
    """
    Score Brainstem Reflexes component of FOUR Score.

    4: Pupil and corneal reflexes present
    3: One pupil wide and fixed
    2: Pupil or corneal reflexes absent
    1: Pupil and corneal reflexes absent
    0: Absent pupil, corneal, and cough reflex
    """
    combined = (physical_exam + " " + present_illness + " " + accessory_exam + " " + exam_findings).lower()

    # Check for all three reflexes absent
    if re.search(r"absent pupil.*absent corneal.*absent cough|no pupil.*no corneal.*no cough|absent.*reflexes.*all", combined):
        return 0, "Absent pupil, corneal, and cough reflexes"

    # Check for both pupil and corneal reflexes absent
    if re.search(r"absent pupil.*absent corneal|no pupil.*no corneal|pupil and corneal.*absent", combined):
        return 1, "Pupil and corneal reflexes absent"

    # Check for one reflex absent (pupil OR corneal)
    if re.search(r"pupil.*absent.*corneal.*present|corneal.*absent.*pupil.*present|absent (pupil|corneal) reflex", combined):
        return 2, "One of pupil or corneal reflexes absent"

    # Check for one pupil wide and fixed (anisocoria)
    if re.search(r"one.*dilated.*nonreactive|one.*pupil.*wide.*fixed|one.*fixed.*dilated|anisocoria.*nonreactive|dilated and nonreactive.*contralateral|one.*pupil.*fixed|anisocoria.*nonreactive|one nonreactive pupil", combined):
        return 3, "One pupil wide and fixed (anisocoria)"

    # Check for all reflexes present
    if re.search(r"pupil.*corneal.*present|all reflexes present|reactive.*bilaterally|pupils.*reactive|brisk reflexes", combined):
        return 4, "Pupil and corneal reflexes present"

    # Try to infer from pupil findings
    if re.search(r"nonreactive|fixed.*dilated|dilated.*fixed", combined):
        return 3, "One pupil wide and fixed (inferred from anisocoria)"

    return None, "Unable to determine brainstem reflexes from available data"


def score_respiration(physical_exam: str, present_illness: str, orders_data) -> tuple:
    """
    Score Respiration component of FOUR Score.

    4: Not intubated, regular breathing pattern
    3: Not intubated, Cheyne-Stokes breathing pattern
    2: Not intubated, irregular breathing
    1: Breathes above ventilator rate (spontaneous breathing present)
    0: Breathes at ventilator rate or apnea
    """
    combined = (physical_exam + " " + present_illness).lower()

    # Check if intubated/on ventilator
    is_intubated = bool(re.search(r"intubat|ventilat|endotracheal|ett|mechanical ventilation", combined))

    # Also check orders
    orders_text = ""
    orders_rows = unwrap_mcp_result(orders_data)
    if isinstance(orders_rows, list):
        for row in orders_rows:
            if isinstance(row, dict):
                orders_text += " " + str(row.get("order_name", ""))
    orders_combined = orders_text.lower()

    is_ventilated_order = bool(re.search(r"ventilat|intubat", orders_combined))

    if is_intubated or is_ventilated_order:
        # Patient is on ventilator - FIRST check for absence of spontaneous breathing
        # Must check negation patterns BEFORE positive "spontaneous" to avoid
        # matching "without spontaneous breaths" as spontaneous
        if re.search(r"no spontaneous|without spontaneous|ventilator.?dependent|at ventilator rate|at set rate|breathes? at ventilator|apnea|no.*spontaneous breath", combined):
            return 0, "Breathes at ventilator rate (no spontaneous breathing)"

        # Then check for spontaneous breathing present
        if re.search(r"spontaneous breath|breathes? above|triggering|overbreathing|spontaneous respirations|spontaneous respirations?", combined):
            return 1, "Breathes above ventilator rate (spontaneous breathing present)"

        # Default for intubated patients without clear spontaneous breathing
        return 0, "Breathes at ventilator rate (intubated, no documented spontaneous breaths)"

    # Not intubated
    if re.search(r"cheyne.?stokes|periodic breathing", combined):
        return 3, "Cheyne-Stokes breathing pattern"

    if re.search(r"irregular|ataxic|biot", combined):
        return 2, "Irregular breathing pattern"

    if re.search(r"regular|normal breathing|eupneic", combined):
        return 4, "Regular breathing pattern (not intubated)"

    return None, "Unable to determine respiration pattern from available data"


def classify_severity(total_score: int) -> str:
    """Classify coma severity based on total FOUR Score."""
    if total_score >= 16:
        return "Normal (full consciousness)"
    elif total_score >= 12:
        return "Mild neurological impairment"
    elif total_score >= 8:
        return "Moderate coma"
    elif total_score >= 4:
        return "Severe coma"
    else:
        return "Very severe coma (imminent risk of brain death)"


async def calculate_four_score(patient_id: str):
    """Main function to calculate FOUR Score for a given patient."""

    print("=" * 70)
    print("FOUR (Full Outline of UnResponsiveness) Score Calculation")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print()

    # Query patient data
    data = await query_patient_data(patient_id)

    # Extract key clinical text fields
    physical_exam = extract_text_field(data.get("admission", {}), "physical_examination")
    present_illness = extract_text_field(data.get("admission", {}), "present_illness")
    accessory_exam = extract_text_field(data.get("admission", {}), "accessory_examination")
    
    # Also extract exam findings for additional neurological detail
    exam_findings = extract_all_text_fields(data.get("exams", {}), ["exam_findings", "exam_conclusion"])

    print("--- Clinical Data Summary ---")
    print(f"Physical Examination: {physical_exam[:500]}")
    print(f"Present Illness: {present_illness[:500]}")
    print(f"Accessory Examination: {accessory_exam[:500]}")
    print(f"Exam Findings: {exam_findings[:500]}")
    print()

    # Score each component
    eye_score, eye_desc = score_eye_response(physical_exam, present_illness, exam_findings)
    motor_score, motor_desc = score_motor_response(physical_exam, present_illness, exam_findings)
    brainstem_score, brainstem_desc = score_brainstem_reflexes(physical_exam, present_illness, accessory_exam, exam_findings)
    respiration_score, respiration_desc = score_respiration(physical_exam, present_illness, data.get("orders", {}))

    # Calculate total
    scores = [eye_score, motor_score, brainstem_score, respiration_score]
    component_names = ["Eye Response", "Motor Response", "Brainstem Reflexes", "Respiration"]
    descriptions = [eye_desc, motor_desc, brainstem_desc, respiration_desc]

    print("--- FOUR Score Components ---")
    for name, score, desc in zip(component_names, scores, descriptions):
        if score is not None:
            print(f"  {name}: {score}/4  ({desc})")
        else:
            print(f"  {name}: N/A  ({desc})")
    print()

    # Calculate total
    valid_scores = [s for s in scores if s is not None]
    if len(valid_scores) == 4:
        total = sum(valid_scores)
        severity = classify_severity(total)
        print("--- Result ---")
        print(f"  Total FOUR Score: {total}/16")
        print(f"  Severity Category: {severity}")
    else:
        total = None
        print("--- Result ---")
        print("  Total FOUR Score: Unable to calculate (missing components)")
        print(f"  Valid components: {len(valid_scores)}/4")

    print()
    print("--- Clinical Interpretation ---")
    if total is not None:
        if brainstem_score is not None and brainstem_score <= 2:
            print(f"  WARNING - CRITICAL: Significant brainstem dysfunction (score {brainstem_score}/4). ")
            print("    This indicates brainstem compromise, potentially from herniation.")
        if brainstem_score == 3:
            print("  WARNING: Anisocoria with one fixed pupil (score 3/4). ")
            print("    Suggests uncal herniation compressing CN III - neurosurgical emergency.")
        if motor_score is not None and motor_score <= 1:
            print(f"  WARNING - CRITICAL: Extension or no motor response (score {motor_score}/4). ")
            print("    Portends poor neurological outcome.")
        if respiration_score is not None and respiration_score == 0:
            print("  WARNING - CRITICAL: No spontaneous respiratory drive (score 0/4). ")
            print("    Indicates severe brainstem failure; patient fully ventilator-dependent.")
        if total <= 7:
            print("  WARNING - SEVERE: FOUR Score <=7 indicates severe coma with high mortality risk.")
            print("    Aggressive intracranial pressure management is essential.")
        if total <= 3:
            print("  WARNING - EXTREME: FOUR Score 0-3 suggests imminent risk of brain death.")
            print("    Consider evaluation for brain death if persistent.")

    # Output structured result
    result = {
        "patient_id": patient_id,
        "eye_response_score": eye_score,
        "eye_response_description": eye_desc,
        "motor_response_score": motor_score,
        "motor_response_description": motor_desc,
        "brainstem_reflexes_score": brainstem_score,
        "brainstem_reflexes_description": brainstem_desc,
        "respiration_score": respiration_score,
        "respiration_description": respiration_desc,
        "total_four_score": total,
        "severity_category": classify_severity(total) if total is not None else None
    }

    print()
    print("--- Structured Output ---")
    print(json.dumps(result, indent=2))

    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Calculate FOUR Score for a patient")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(calculate_four_score(args.patient_id))