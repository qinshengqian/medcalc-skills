#!/usr/bin/env python3
"""
Critical-Care Pain Observation Tool (CPOT) Calculator

Calculates CPOT score for ICU patients based on EHR data.
CPOT evaluates 4 domains: facial expression, body movements,
vocalization/ventilator compliance, and muscle tension.
Total score ranges from 0-8; score >2 suggests pain.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_database(sql_query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_query}
        )
        # Parse the result - handle nested MCP response structures
        data = result
        # If string, try to parse as JSON
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                return []
        # Navigate through nested result wrappers
        # Common pattern: {"result": [{"sql_id": 0, "result": [...]}]}
        if isinstance(data, dict):
            if "result" in data:
                data = data["result"]
                if isinstance(data, str):
                    try:
                        data = json.loads(data)
                    except json.JSONDecodeError:
                        return []
        # If we have a list with sql_id/result structure
        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and "result" in data[0]:
                inner_result = data[0]["result"]
                if isinstance(inner_result, str):
                    try:
                        inner_result = json.loads(inner_result)
                    except json.JSONDecodeError:
                        return []
                return inner_result if isinstance(inner_result, list) else []
            return data
        return data if isinstance(data, list) else []
    finally:
        await manager.cleanup()


def assess_facial_expression(physical_exam: str, present_illness: str) -> dict:
    """
    Assess CPOT Domain 1: Facial Expression (0-2)
    0 = No muscular tension (relaxed)
    1 = Frowning, brow lowering, orbit tightening, levator contraction (tense)
    2 = Grimacing, eyelids tightly closed
    """
    combined = (physical_exam + " " + present_illness).lower()

    score = 0
    rationale = ""

    # Check for grimacing (score 2)
    if any(kw in combined for kw in ["grimacing", "grimace", "eyelid tightly closed", "eyes tightly closed", "clenched jaw"]):
        if "no facial grimacing" in combined or "without facial grimacing" in combined:
            score = 0
            rationale = "No facial grimacing observed."
        elif "minimal facial grimace" in combined:
            score = 1
            rationale = "Minimal/tense facial expression noted (brow lowering/tension without full grimacing)."
        else:
            score = 2
            rationale = "Facial grimacing observed (eyelids tightly closed, severe tension)."
    # Check for tense/frowning (score 1)
    elif any(kw in combined for kw in ["frown", "brow lowering", "orbit tightening", "tense", "anxious", "worried expression"]):
        score = 1
        rationale = "Facial tension noted: frowning, brow lowering, or anxious expression."
    else:
        score = 0
        rationale = "No facial tension observed; relaxed expression."

    return {"score": score, "rationale": rationale, "domain": "Facial Expression"}


def assess_body_movements(physical_exam: str, present_illness: str) -> dict:
    """
    Assess CPOT Domain 2: Body Movements (0-2)
    0 = No movement at all
    1 = Slow, cautious movements; touching/rubbing pain site
    2 = Restless; pulling tubes, attempting to sit up, thrashing, striking out
    """
    combined = (physical_exam + " " + present_illness).lower()

    score = 0
    rationale = ""

    # Check for severe restlessness (score 2)
    if any(kw in combined for kw in ["thrashing", "striking out", "pulling tubes", "attempting to sit up", "agitated", "combativ"]):
        score = 2
        rationale = "Severe restlessness observed: pulling at lines, thrashing, or attempting to sit up."
    # Check for moderate restlessness (score 1)
    elif any(kw in combined for kw in ["restless", "fidgeting", "rubbing", "touching pain site"]):
        if "intermittently restless" in combined:
            score = 1
            rationale = "Intermittently restless with slow/cautious movements; not thrashing or pulling at lines."
        else:
            score = 1
            rationale = "Restless movements observed but not severe (no thrashing/tube pulling)."
    # Check for slow/cautious movements (score 1)
    elif any(kw in combined for kw in ["slow", "cautious", "guarding"]):
        score = 1
        rationale = "Slow or cautious movements observed."
    else:
        # Check for no movements explicitly stated
        if any(kw in combined for kw in ["no spontaneous movements", "does not move", "no movement"]):
            score = 0
            rationale = "No spontaneous body movements observed."
        else:
            score = 0
            rationale = "No significant body movements observed; appears still."

    return {"score": score, "rationale": rationale, "domain": "Body Movements"}


def assess_vocalization(physical_exam: str, present_illness: str, is_intubated: bool) -> dict:
    """
    Assess CPOT Domain 3: Vocalization (extubated) or Ventilator Compliance (intubated) (0-2)

    Extubated:
    0 = Talking in normal tone or no sound
    1 = Sighing, moaning
    2 = Crying out, sobbing

    Intubated:
    0 = Easy adaptation to ventilator
    1 = Coughing but triggering occasionally
    2 = Fighting ventilator
    """
    combined = (physical_exam + " " + present_illness).lower()

    score = 0
    rationale = ""

    if is_intubated:
        if any(kw in combined for kw in ["fighting ventilator", "dyssynchrony", "asynchrony", "bucking vent"]):
            score = 2
            rationale = "Fighting the ventilator (patient-ventilator dyssynchrony)."
        elif any(kw in combined for kw in ["coughing", "triggering ventilator", "occasional trigger"]):
            score = 1
            rationale = "Coughing or occasionally triggering the ventilator."
        else:
            score = 0
            rationale = "Easy adaptation to ventilator; no coughing or dyssynchrony."
    else:
        # Extubated patient
        if any(kw in combined for kw in ["crying out", "sobbing", "screaming", "yelling"]):
            score = 2
            rationale = "Crying out or sobbing."
        elif any(kw in combined for kw in ["moaning", "sighing", "groaning"]):
            score = 1
            rationale = "Sighing or moaning vocalizations."
        elif any(kw in combined for kw in ["yawning"]):
            # Yawning is a withdrawal sign, not typically scored as pain vocalization in CPOT
            score = 0
            rationale = "Repeated yawning present (withdrawal sign, not a pain-related vocalization per CPOT); no moaning/sighing/crying."
        else:
            score = 0
            rationale = "No pain-related vocalizations; talking in normal tone or no sound."

    return {"score": score, "rationale": rationale, "domain": "Vocalization" if not is_intubated else "Ventilator Compliance"}


def assess_muscle_tension(physical_exam: str, present_illness: str) -> dict:
    """
    Assess CPOT Domain 4: Muscle Tension on passive movement (0-2)
    0 = No resistance to passive movements (relaxed)
    1 = Resistance to passive movements (increased tone)
    2 = Strong resistance; inability to complete passive movements (rigid)
    """
    combined = (physical_exam + " " + present_illness).lower()

    score = 0
    rationale = ""

    # Check for strong resistance/rigidity (score 2)
    if any(kw in combined for kw in ["rigid", "strong resistance", "unable to complete passive", "stiff"]):
        score = 2
        rationale = "Strong resistance to passive movement; rigidity present."
    # Check for increased tone/resistance (score 1)
    elif any(kw in combined for kw in ["tremor", "increased tone", "resistance", "hypertonicity", "spasticity", "tense"]):
        score = 1
        rationale = "Mild to moderate resistance to passive movement; increased tone or tremor present."
    # Check for relaxed (score 0)
    elif any(kw in combined for kw in ["relaxed tone", "relaxed muscle tone", "no resistance", "flaccid"]):
        score = 0
        rationale = "No resistance to passive movements; relaxed muscle tone."
    else:
        # Default based on available clinical context
        if any(kw in combined for kw in ["diaphoretic", "anxious", "restless"]):
            # Anxiety and restlessness often accompany some muscle tension
            score = 1
            rationale = "Mild muscle tension likely given anxiety and diaphoresis (clinical inference)."
        else:
            score = 0
            rationale = "No evidence of increased muscle tension; appears relaxed."

    return {"score": score, "rationale": rationale, "domain": "Muscle Tension"}


def interpret_cpot(total_score: int, has_opioid_history: bool = False) -> str:
    """Interpret the CPOT total score with clinical context."""
    if total_score <= 2:
        base = f"CPOT score of {total_score}: No significant pain indicated by behavioral observation alone."
    else:
        base = f"CPOT score of {total_score}: Pain likely present; consider analgesic intervention and reassess within 30-60 minutes."

    if has_opioid_history:
        caveat = (
            " IMPORTANT CAVEAT: This patient has known opioid use disorder and/or opioid withdrawal "
            "documented. Withdrawal symptoms (diaphoresis, restlessness, mydriasis, rhinorrhea, "
            "tearing, yawning, tremor) can inflate the CPOT score because "
            "many withdrawal behaviors (restlessness, muscle tension, facial tension) overlap with "
            "pain behaviors. A concurrent withdrawal assessment tool (e.g., COWS - Clinical Opiate "
            "Withdrawal Scale) should be used alongside CPOT to differentiate pain from withdrawal. "
            "Undertreated pain and withdrawal may coexist and both require treatment."
        )
        return base + caveat
    return base


def determine_intubation_status(physical_exam: str, present_illness: str) -> bool:
    """
    Determine if patient is CURRENTLY intubated.
    Must distinguish between historical intubation and current status.
    """
    combined = (physical_exam + " " + present_illness).lower()
    
    # Check for extubation indicators
    is_extubated = any(kw in combined for kw in [
        "extubated", "nasal cannula", "on nasal cannula", "weaned",
        "awake on nasal", "spontaneously breathing", "room air"
    ])
    
    # Check physical exam for breathing support indicators
    if any(kw in physical_exam.lower() for kw in [
        "nasal cannula", "nc", "room air", "spontaneously breathing",
        "spo2 on", "on 2 l", "on 4 l"
    ]):
        is_extubated = True
    
    if is_extubated:
        return False
    
    # Check for current intubation indicators
    current_intubation_kws = [
        "currently intubated", "remains intubated", "on ventilator",
        "mechanical ventilation", "endotracheal tube in place",
        "intubated and mechanically"
    ]
    
    # Only consider intubated if there's a clear current indicator
    # and no mention of being weaned/extubated
    return any(kw in combined for kw in current_intubation_kws)


async def calculate_cpot(patient_id: str) -> dict:
    """Main function to calculate CPOT for a given patient."""
    
    # Query admission record for clinical context
    admission_sql = f"""
    SELECT chief_complaints, present_illness, past_medical_history,
           physical_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC LIMIT 1
    """

    # Query vital signs
    vitals_sql = f"""
    SELECT measure_time, breathe, pulse, heart_rate, temperature,
           systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC LIMIT 5
    """

    # Query diagnostic records
    diag_sql = f"""
    SELECT diagnosis_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC LIMIT 10
    """

    # Query medication orders
    orders_sql = f"""
    SELECT order_name, once_dose, dose_unit, frequency, usage, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    ORDER BY order_begin_time DESC LIMIT 10
    """

    admission_data = await query_database(admission_sql)
    vitals_data = await query_database(vitals_sql)
    diag_data = await query_database(diag_sql)
    orders_data = await query_database(orders_sql)

    # Extract clinical information
    physical_exam = ""
    present_illness = ""
    past_medical_history = ""
    admission_diagnosis = ""

    if admission_data and isinstance(admission_data, list):
        for row in admission_data:
            if isinstance(row, dict):
                physical_exam += " " + (row.get("physical_examination") or "")
                present_illness += " " + (row.get("present_illness") or "")
                past_medical_history += " " + (row.get("past_medical_history") or "")
                admission_diagnosis += " " + (row.get("admission_diagnosis") or "")

    # Determine if patient is currently intubated
    is_intubated = determine_intubation_status(physical_exam, present_illness)

    # Check for opioid use disorder / withdrawal context
    all_clinical_text = ((physical_exam + " " + present_illness).lower() + " " + 
                         past_medical_history.lower() + " " + 
                         admission_diagnosis.lower())
    has_opioid_history = any(kw in all_clinical_text
                            for kw in ["opioid use disorder", "opioid withdrawal", 
                                       "long-term opioid", "chronic opioid"])

    # Assess each CPOT domain
    facial = assess_facial_expression(physical_exam, present_illness)
    body = assess_body_movements(physical_exam, present_illness)
    vocal = assess_vocalization(physical_exam, present_illness, is_intubated)
    muscle = assess_muscle_tension(physical_exam, present_illness)

    total_score = facial["score"] + body["score"] + vocal["score"] + muscle["score"]

    interpretation = interpret_cpot(total_score, has_opioid_history)

    # Build result
    result = {
        "patient_id": patient_id,
        "assessment_tool": "Critical-Care Pain Observation Tool (CPOT)",
        "is_currently_intubated": is_intubated,
        "has_opioid_use_disorder": has_opioid_history,
        "domains": {
            "facial_expression": facial,
            "body_movements": body,
            "vocalization_or_ventilator_compliance": vocal,
            "muscle_tension": muscle
        },
        "total_score": total_score,
        "score_range": "0-8",
        "pain_threshold": ">2 suggests pain",
        "interpretation": interpretation,
        "clinical_context": {
            "vital_signs": vitals_data if vitals_data else "Not available",
            "diagnoses": diag_data if diag_data else "Not available",
            "active_medications": orders_data if orders_data else "Not available"
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate CPOT score for ICU patients from EHR data"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_cpot(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
