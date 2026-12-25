#!/usr/bin/env python3
"""
FOUR (Full Outline of UnResponsiveness) Score Calculator

Calculates the FOUR Score for coma assessment based on EHR data.
FOUR Score components:
  - Eye Response (E): 0-4
  - Motor Response (M): 0-4
  - Brainstem Reflexes (B): 0-4
  - Respiration (R): 0-4
Total Score: 0-16 (lower = deeper coma)
"""

import os
import re
import sys
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    parsed = json.loads(result) if isinstance(result, str) else result
    # Handle nested structure: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    return parsed


def parse_eye_response(physical_exam, special_exam, intact_exam):
    """
    Parse eye response from clinical text.
    E=4: Tracking/blinking to command
    E=3: Open but not tracking
    E=2: Open to loud voice
    E=1: Open to pain
    E=0: No eye opening to pain
    """
    combined = f"{physical_exam} {special_exam} {intact_exam}".lower()

    if any(p in combined for p in ["no eye opening", "eyes remain closed", "no eye opening to pain"]):
        return 0, "No eye opening to pain"
    elif any(p in combined for p in ["opens to pain", "open to pain", "eye opening to pain", "opens to painful", "open to painful", "opens to noxious"]):
        return 1, "Eye opening to painful stimulation only"
    elif any(p in combined for p in ["open to loud voice", "open to voice", "opens to voice"]):
        return 2, "Eye opening to voice"
    elif any(p in combined for p in ["open but not tracking", "opens but not tracking", "eyes open but not tracking"]):
        return 3, "Eyes open but not tracking"
    elif any(p in combined for p in ["tracking", "blinks to command", "follows with eyes", "fixes and follows"]):
        return 4, "Eyes tracking/blinking to command"
    else:
        return None, "Could not determine eye response from records"


def parse_motor_response(physical_exam, special_exam, intact_exam):
    """
    Parse motor response from clinical text.
    M=4: Thumbs-up/fist/peace sign to command
    M=3: Localizing to pain
    M=2: Flexion to pain (decorticate)
    M=1: Extension to pain (decerebrate)
    M=0: No response to pain / myoclonus
    """
    combined = f"{physical_exam} {special_exam} {intact_exam}".lower()

    if any(p in combined for p in ["no response to pain", "no motor response", "flaccid", "no movement", "myoclonus"]):
        if "no purposeful" not in combined:
            return 0, "No motor response to pain"
    if any(p in combined for p in ["extension to pain", "extends to pain", "decerebrate", "extension response", "extends to painful"]):
        return 1, "Extension response to pain (decerebrate)"
    if any(p in combined for p in ["flexion to pain", "flexes to pain", "flexion withdrawal", "flexion to painful", "flexes to painful", "decorticate"]):
        return 2, "Flexion response to pain (decorticate)"
    if any(p in combined for p in ["localizing to pain", "localizes to pain", "withdrawal with localization"]):
        return 3, "Localizing to pain"
    if any(p in combined for p in ["thumbs-up", "thumbs up", "peace sign", "fist to command", "command following", "obeys commands"]):
        return 4, "Following commands (thumbs-up/fist/peace sign)"

    # Fallback: check for "no purposeful movements" with flexion
    if any(p in combined for p in ["no purposeful movements", "no purposeful movement"]):
        if any(p in combined for p in ["flexion"]):
            return 2, "Flexion response to pain without purposeful movements"
        return 0, "No purposeful movements observed"

    return None, "Could not determine motor response from records"


def parse_brainstem_reflexes(physical_exam, special_exam, intact_exam):
    """
    Parse brainstem reflexes from clinical text.
    B=4: Pupil and corneal reflexes present
    B=3: One pupil wide and fixed
    B=2: Pupil OR corneal reflex absent (one type absent)
    B=1: Pupil AND corneal reflexes absent
    B=0: Absent pupil, corneal, AND cough reflexes
    """
    combined = f"{physical_exam} {special_exam} {intact_exam}".lower()

    has_pupil_reflex = None
    has_corneal_reflex = None
    has_cough_reflex = None
    one_fixed_pupil = False

    # Check for fixed/dilated pupil
    if any(p in combined for p in ["fixed and dilated", "fixed, dilated", "fixed dilated", "nonreactive", "non-reactive", "one pupil fixed", "dilated and nonreactive", "dilated and non-reactive"]):
        one_fixed_pupil = True
        has_pupil_reflex = False  # at least one side absent
    elif any(p in combined for p in ["pupil reactive", "pupils reactive", "pupils equal and reactive", "pupils brisk", "pupils constrict"]):
        has_pupil_reflex = True

    # Check for contralateral reactive pupil
    if one_fixed_pupil and any(p in combined for p in ["contralateral pupil reactive", "other pupil reactive", "other side reacts", "contralateral reacts"]):
        has_pupil_reflex = "partial"  # One side present, one absent

    # Check corneal reflex
    if any(p in combined for p in ["corneal reflex absent", "corneal reflexes absent", "no corneal"]):
        has_corneal_reflex = False
    elif any(p in combined for p in ["corneal reflex present", "corneal reflexes present", "corneal intact"]):
        has_corneal_reflex = True

    # Check cough reflex
    if any(p in combined for p in ["cough reflex absent", "no cough", "absent cough", "absent gag"]):
        has_cough_reflex = False
    elif any(p in combined for p in ["cough reflex present", "cough present", "gag present", "gag reflex present"]):
        has_cough_reflex = True

    # Score determination
    if has_cough_reflex is False and has_pupil_reflex is not True and has_corneal_reflex is not True:
        return 0, "Absent pupil, corneal, and cough reflexes"
    elif has_pupil_reflex is False and has_corneal_reflex is False:
        return 1, "Both pupil and corneal reflexes absent"
    elif has_pupil_reflex is False or has_corneal_reflex is False:
        return 2, "Pupil OR corneal reflexes absent"
    elif one_fixed_pupil:
        return 3, "One pupil wide and fixed (contralateral reactive)"
    elif has_pupil_reflex is True and (has_corneal_reflex is True or has_corneal_reflex is None):
        return 4, "Pupil and corneal reflexes present"
    elif has_pupil_reflex is None and has_corneal_reflex is None:
        return None, "Could not determine brainstem reflexes from records"
    else:
        return None, "Could not determine brainstem reflexes from records"


def parse_respiration(physical_exam, special_exam, intact_exam, vital_data, orders_data):
    """
    Parse respiration pattern from clinical text and orders.
    R=4: Not intubated, regular breathing
    R=3: Not intubated, Cheyne-Stokes
    R=2: Not intubated, irregular
    R=1: Breathes above ventilator rate
    R=0: Breathes at ventilator rate or apnea
    """
    combined = f"{physical_exam} {special_exam} {intact_exam}".lower()

    is_intubated = any(p in combined for p in ["intubated", "endotracheal tube", "mechanical ventilation", "ventilator"])

    # Check orders for ventilator
    ventilator_order = False
    for order in orders_data:
        order_name = str(order.get("order_name", "")).lower()
        if any(p in order_name for p in ["ventilat", "mechanical"]):
            ventilator_order = True

    if is_intubated or ventilator_order:
        if any(p in combined for p in ["breathes above ventilator", "breathing above vent", "spontaneous breaths above", "patient-triggered"]):
            return 1, "Breathes above ventilator rate"
        elif any(p in combined for p in ["breathes at ventilator rate", "breathes at the ventilator rate", "ventilator rate", "set rate", "no spontaneous"]):
            return 0, "Breathes at ventilator rate (no spontaneous respirations above set rate)"
        else:
            # Default for intubated on continuous sedation without noted spontaneous breathing
            return 0, "On mechanical ventilation at set rate (no spontaneous respirations noted)"
    else:
        if any(p in combined for p in ["cheyne-stokes", "cheyne stokes"]):
            return 3, "Cheyne-Stokes breathing pattern (not intubated)"
        elif any(p in combined for p in ["irregular breathing", "irregular respirations", "ataxic breathing"]):
            return 2, "Irregular breathing pattern (not intubated)"
        elif any(p in combined for p in ["regular breathing", "regular respirations", "normal breathing"]):
            return 4, "Regular breathing pattern (not intubated)"
        else:
            return None, "Could not determine respiration pattern from records"


def interpret_four_score(score):
    """Provide clinical interpretation of the FOUR Score."""
    if score is None:
        return "Unable to calculate FOUR Score - insufficient data"
    elif score >= 16:
        return "Normal consciousness, full responsiveness"
    elif score >= 12:
        return "Mild impairment, generally favorable prognosis"
    elif score >= 8:
        return "Moderate impairment, variable prognosis"
    elif score >= 4:
        return "Severe impairment, poor prognosis - consider aggressive neurocritical interventions"
    else:
        return "Deep coma or impending brain death - very poor prognosis; evaluate for brain death if score is 0-2"


def get_critical_findings(e_score, m_score, b_score, r_score):
    """Identify critical clinical findings from component scores."""
    findings = []
    if b_score is not None and b_score <= 3:
        findings.append("BRAINSTEM COMPROMISE: Abnormal brainstem reflexes suggest possible herniation - requires immediate neurosurgical evaluation")
    if b_score is not None and b_score <= 1:
        findings.append("CRITICAL: Severe brainstem dysfunction - pupil and corneal reflexes absent")
    if r_score is not None and r_score == 0:
        findings.append("NO SPONTANEOUS RESPIRATION: Patient breathes only at ventilator rate - indicates loss of respiratory drive")
    if m_score is not None and m_score <= 2:
        findings.append("ABNORMAL MOTOR POSTURING: Flexion (decorticate) or extension (decerebrate) indicates severe brain injury")
    if e_score is not None and e_score <= 1:
        findings.append("MINIMAL EYE OPENING: Only opens to pain or not at all - indicates deep coma")
    return findings


async def calculate_four_score(patient_id):
    """Main function to calculate FOUR Score for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission record
        admission_query = f"""
        SELECT physical_examination, intact_physical_examination, special_examination, accessory_examination
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY create_time DESC LIMIT 1
        """
        admission_result = await execute_sql(manager, admission_query)

        if not admission_result or len(admission_result) == 0:
            print(f"ERROR: No admission record found for patient {patient_id}")
            return

        admission = admission_result[0]
        physical_exam = admission.get("physical_examination", "") or ""
        intact_exam = admission.get("intact_physical_examination", "") or ""
        special_exam = admission.get("special_examination", "") or ""
        accessory_exam = admission.get("accessory_examination", "") or ""

        # Query vital signs
        vitals_query = f"""
        SELECT breathe, pulse, heart_rate
        FROM vital_signs
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY measure_time DESC LIMIT 1
        """
        vitals_result = await execute_sql(manager, vitals_query)

        # Query orders for sedation/ventilation
        orders_query = f"""
        SELECT order_name, order_type, frequency
        FROM order_inpatient
        WHERE patient_id = '{patient_id}' AND is_valid = true
        AND (order_name ILIKE '%ventilat%' OR order_name ILIKE '%intubat%' OR order_name ILIKE '%sedat%'
             OR order_name ILIKE '%propofol%' OR order_name ILIKE '%fentanyl%')
        ORDER BY order_begin_time DESC
        """
        orders_result = await execute_sql(manager, orders_query)
        orders_data = orders_result if orders_result else []

        # Parse each component
        e_score, e_desc = parse_eye_response(physical_exam, special_exam, intact_exam)
        m_score, m_desc = parse_motor_response(physical_exam, special_exam, intact_exam)
        b_score, b_desc = parse_brainstem_reflexes(physical_exam, special_exam, intact_exam)
        r_score, r_desc = parse_respiration(physical_exam, special_exam, intact_exam, vitals_result, orders_data)

        # Calculate total
        scores = [e_score, m_score, b_score, r_score]
        if None in scores:
            total_score = None
        else:
            total_score = sum(scores)

        # Generate interpretation
        interpretation = interpret_four_score(total_score)
        critical_findings = get_critical_findings(e_score, m_score, b_score, r_score)

        # Output results
        print("=" * 70)
        print("FOUR (Full Outline of UnResponsiveness) Score Assessment")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print()
        print("COMPONENT SCORES:")
        print(f"  Eye Response (E):      {e_score if e_score is not None else 'N/A'}/4  — {e_desc}")
        print(f"  Motor Response (M):    {m_score if m_score is not None else 'N/A'}/4  — {m_desc}")
        print(f"  Brainstem Reflexes (B): {b_score if b_score is not None else 'N/A'}/4  — {b_desc}")
        print(f"  Respiration (R):       {r_score if r_score is not None else 'N/A'}/4  — {r_desc}")
        print("-" * 70)
        print(f"  TOTAL FOUR SCORE:      {total_score if total_score is not None else 'N/A'}/16")
        print()
        print("INTERPRETATION:")
        print(f"  {interpretation}")
        print()

        if critical_findings:
            print("CRITICAL FINDINGS:")
            for finding in critical_findings:
                print(f"  ⚠ {finding}")
            print()

        # Clinical context
        print("CLINICAL CONTEXT:")
        if total_score is not None and total_score <= 7:
            print("  • This score indicates SEVERE neurological impairment")
            print("  • The brainstem reflex component captures the fixed pupil - a red flag for")
            print("    uncal herniation that the GCS verbal score cannot assess")
            print("  • The respiration component documents loss of ventilatory drive")
            print("  • Consider: ICP optimization, emergent neurosurgical intervention,")
            print("    and serial FOUR Score monitoring to track trajectory")
            if b_score is not None and b_score <= 3:
                print("  • URGENT: The abnormal brainstem score with fixed pupil suggests")
                print("    possible uncal herniation - immediate neurosurgical consultation warranted")
            if r_score == 0 and m_score <= 2:
                print("  • Absent spontaneous respiration with abnormal motor posturing")
                print("    suggests severe brainstem and hemispheric dysfunction")
        elif total_score is not None and total_score <= 11:
            print("  • This score indicates MODERATE neurological impairment")
            print("  • Continue close monitoring and serial assessments")
        print("=" * 70)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate FOUR Score for a patient")
    parser.add_argument("--patient_id", required=True, help="The patient ID to calculate FOUR Score for")
    args = parser.parse_args()
    asyncio.run(calculate_four_score(args.patient_id))


if __name__ == "__main__":
    main()