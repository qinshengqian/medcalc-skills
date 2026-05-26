#!/usr/bin/env python3
"""
Behavioral Pain Scale (BPS) Calculator for Intubated Patients

Calculates BPS scores based on three behavioral domains:
1. Facial Expression (1-4)
2. Upper Limb Movement (1-4)
3. Compliance with Ventilation (1-4)

Total score range: 3 (no pain) to 12 (maximum pain)
Score >= 5 suggests clinically significant pain requiring intervention.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


# BPS Domain Scoring Definitions
FACIAL_EXPRESSION = {
    1: "Relaxed",
    2: "Partially tightened (e.g., brow lowering)",
    3: "Fully tightened (e.g., eyelid closing)",
    4: "Grimacing"
}

UPPER_LIMBS = {
    1: "No movement",
    2: "Partial bending (includes finger movements)",
    3: "Fully bent with finger flexion",
    4: "Permanently retracted"
}

COMPLIANCE_VENTILATION = {
    1: "Tolerating movement",
    2: "Coughing but tolerating ventilation for most of the time",
    3: "Fighting ventilator",
    4: "Unable to control ventilation"
}


def interpret_bps(score):
    """Interpret the BPS score."""
    if score == 3:
        return "No pain indicators"
    elif score <= 5:
        return "Mild pain; consider non-pharmacologic interventions and monitoring"
    elif score <= 8:
        return "Moderate pain; analgesic intervention recommended"
    else:
        return "Severe pain; urgent analgesic intervention required"


def analyze_facial_expression(text):
    """Analyze clinical text for facial expression indicators and return BPS score."""
    text_lower = text.lower()

    # Score 4: Grimacing
    if any(p in text_lower for p in ['grimac', 'facial grimacing', 'face grimacing']):
        return 4

    # Score 3: Fully tightened
    if any(p in text_lower for p in ['fully tightened', 'eyelid closing', 'eyes tightly closed', 'teeth clenching', 'face tightened', 'facial tightening']):
        return 3

    # Score 2: Partially tightened
    if any(p in text_lower for p in ['partially tightened', 'brow lowering', 'frowning', 'frown', 'anxious', 'diaphoretic', 'tearing', 'lacrimation', 'rhinorrhea']):
        return 2

    # Score 1: Relaxed
    if any(p in text_lower for p in ['relaxed', 'neutral', 'facial expression relaxed', 'face relaxed']):
        return 1

    return None


def analyze_upper_limbs(text):
    """Analyze clinical text for upper limb movement indicators and return BPS score."""
    text_lower = text.lower()

    # Check for partial qualifier first - 'partially flexed', 'partially bent', 'partial flexion' = score 2
    has_partial_qualifier = any(p in text_lower for p in ['partially flex', 'partial flex', 'partially bent', 'partial bent', 'partial bending'])

    # Score 4: Permanently retracted
    if any(p in text_lower for p in ['permanently retracted', 'limb retracted', 'arm retracted']):
        return 4

    # If partially qualified, score as 2 (Partial bending) regardless of other flex/bent keywords
    if has_partial_qualifier:
        return 2

    # Score 3: Fully bent with finger flexion
    if any(p in text_lower for p in ['fully bent', 'finger flexion', 'finger clenching', 'flexion with finger', 'arm flex', 'arms flex', 'upper extremity flexion', 'bilateral upper extremity flexion', 'very tense', 'rigid', 'tense/rigid', 'protective guarding']):
        return 3

    # Score 2: Partial bending
    if any(p in text_lower for p in ['partial bending', 'finger movement', 'increased muscle tone', 'increased tone', 'increased muscle tension', 'tense', 'fidgety', 'protective movement', 'protective body movement', 'tremor', 'fine tremor', 'guarding', 'muscle tension']):
        return 2

    # Score 1: No movement
    if any(p in text_lower for p in ['no movement', 'limb still', 'arm still', 'no limb']):
        return 1

    return None


def analyze_ventilation_compliance(text, context='full'):
    """Analyze clinical text for ventilation compliance indicators and return BPS score.
    
    context: 'full' for overall, 'rest' for at-rest assessment, 'procedure' for during noxious procedure.
    At rest, qualifiers like 'mild', 'occasional', 'intermittent' may lower the score.
    """
    text_lower = text.lower()

    # Score 4: Unable to control ventilation
    if any(p in text_lower for p in ['unable to control ventilation', 'unable to control vent', 'severe asynchron', 'severe dyssynchron', 'severe patient-ventilator asynchron']):
        return 4

    # Score 3: Fighting ventilator
    # For at-rest context, if fighting is only 'occasional' or 'mild', score as 2 instead
    has_fighting = any(p in text_lower for p in ['fighting ventilator', 'fighting the ventilator', 'fighting vent', 'fighting the vent', 'breathe against the ventilator', 'breathe against ventilator', 'bucking vent', 'patient-ventilator asynchron', 'ventilator dyssynchrony', 'ventilator dyssync', 'dyssynchrony', 'asynchrony', 'asynchron', 'dyssync'])
    has_mild_qualifier = any(p in text_lower for p in ['mild dyssync', 'mild asynchron', 'mild ventilator', 'occasional fighting', 'occasional labored', 'intermittent fighting', 'brief hyperventilation', 'occasional cough'])
    
    if has_fighting:
        if context == 'rest' and has_mild_qualifier:
            # At rest with only mild/occasional dyssynchrony, score as 2
            pass  # Fall through to score 2 check
        else:
            return 3

    # Score 2: Coughing but tolerating
    if any(p in text_lower for p in ['coughing but tolerating', 'cough but tolerating', 'occasional cough', 'intermittent cough', 'labored breathing', 'hyperventilation', 'brief hyperventilation', 'mild dyssynchron', 'mild asynchron', 'mild ventilator dyssync', 'occasional fighting', 'occasional labored', 'intermittent fighting']) or (has_fighting and has_mild_qualifier and context == 'rest'):
        return 2

    # Score 1: Tolerating
    if any(p in text_lower for p in ['tolerating', 'tolerance', 'normal respiration', 'comfortable on vent', 'no respiratory distress', 'ventilator tolerance']):
        return 1

    return None


def parse_sql_result(result):
    """Parse SQL result from MCP executor format."""
    if isinstance(result, str):
        result = json.loads(result)
    # Handle format: [{"sql_id": 0, "result": [...]}]
    if isinstance(result, list) and len(result) > 0:
        item = result[0]
        if isinstance(item, dict) and 'result' in item:
            return item['result']
    return result


async def calculate_bps(patient_id: str):
    """Calculate BPS scores for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient information
        patient_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"SELECT * FROM patient_information WHERE patient_id = '{patient_id}' LIMIT 1;"}
        )
        patient_data = parse_sql_result(patient_result)

        # Query vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"SELECT * FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC NULLS LAST LIMIT 5;"}
        )
        vitals_data = parse_sql_result(vitals_result)

        # Query admission records for clinical context
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"SELECT patient_id, patient_name, admission_ward_name, chief_complaints, present_illness, physical_examination, admission_diagnosis FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1;"}
        )
        admission_data = parse_sql_result(admission_result)

        # Query examination reports for behavioral pain assessment observations
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"SELECT report_id, exam_item_name, exam_findings, exam_conclusion, intact_exam_report, summary_note, exam_time FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY exam_time DESC NULLS LAST;"}
        )
        exam_data = parse_sql_result(exam_result)

        # Combine all clinical text for analysis
        clinical_text = ""
        if admission_data and len(admission_data) > 0:
            record = admission_data[0] if isinstance(admission_data, list) else admission_data
            for field in ['chief_complaints', 'present_illness', 'physical_examination']:
                if record.get(field):
                    clinical_text += " " + record[field]

        # Add examination report findings to clinical text
        exam_texts = {}
        if exam_data and isinstance(exam_data, list):
            for exam in exam_data:
                exam_item = exam.get('exam_item_name', '')
                combined = ""
                for field in ['exam_findings', 'intact_exam_report', 'summary_note', 'exam_conclusion']:
                    if exam.get(field):
                        combined += " " + exam[field]
                exam_texts[exam_item] = combined
                clinical_text += " " + combined

        # Find the most relevant BPS assessment (while ventilated)
        ventilated_exam_text = ""
        extubated_exam_text = ""
        withdrawal_exam_text = ""
        for exam_item, text in exam_texts.items():
            item_lower = exam_item.lower()
            if 'ventilated' in item_lower or 'vent' in item_lower:
                ventilated_exam_text = text
            elif 'extubat' in item_lower:
                extubated_exam_text = text
            elif 'withdrawal' in item_lower:
                withdrawal_exam_text = text

        # Analyze each BPS domain
        # We assess both "during procedure" and "at rest" states
        # Split clinical text into procedural and resting contexts

        # For procedural context (during suctioning/noxious care)
        procedural_keywords = ['suction', 'care', 'procedure', 'during', 'noxious', 'with stimulation', 'with minimal stimulation']
        procedural_text = ""
        resting_text = ""

        # Split sentences into procedural vs resting contexts
        sentences = re.split(r'[.!?;]', clinical_text)
        for sentence in sentences:
            if any(kw in sentence.lower() for kw in procedural_keywords):
                procedural_text += " " + sentence
            else:
                resting_text += " " + sentence

        # If no procedural context found, use full text
        if not procedural_text.strip():
            procedural_text = clinical_text
        if not resting_text.strip():
            resting_text = clinical_text

        # Use ventilated exam text for BPS scoring if available
        # BPS is designed for intubated/ventilated patients
        bps_text = ventilated_exam_text if ventilated_exam_text.strip() else clinical_text

        # Calculate BPS during procedure (use procedural text or BPS-specific text)
        proc_text = ventilated_exam_text if ventilated_exam_text.strip() else procedural_text
        proc_facial = analyze_facial_expression(proc_text)
        proc_limbs = analyze_upper_limbs(proc_text)
        proc_vent = analyze_ventilation_compliance(proc_text, context='procedure')

        # Calculate BPS at rest
        rest_facial = analyze_facial_expression(resting_text)
        rest_limbs = analyze_upper_limbs(resting_text)
        rest_vent = analyze_ventilation_compliance(resting_text, context='rest')

        # Build results
        result = {
            "patient_id": patient_id,
            "patient_name": patient_data[0].get('patient_name', 'Unknown') if isinstance(patient_data, list) and len(patient_data) > 0 else 'Unknown',
            "bps_during_procedure": {
                "facial_expression": {
                    "score": proc_facial,
                    "description": FACIAL_EXPRESSION.get(proc_facial, "Unable to determine") if proc_facial else "Not documented"
                },
                "upper_limbs": {
                    "score": proc_limbs,
                    "description": UPPER_LIMBS.get(proc_limbs, "Unable to determine") if proc_limbs else "Not documented"
                },
                "compliance_with_ventilation": {
                    "score": proc_vent,
                    "description": COMPLIANCE_VENTILATION.get(proc_vent, "Unable to determine") if proc_vent else "Not documented"
                },
                "total_score": (proc_facial or 0) + (proc_limbs or 0) + (proc_vent or 0) if all([proc_facial, proc_limbs, proc_vent]) else None,
                "interpretation": None
            },
            "bps_at_rest": {
                "facial_expression": {
                    "score": rest_facial,
                    "description": FACIAL_EXPRESSION.get(rest_facial, "Unable to determine") if rest_facial else "Not documented"
                },
                "upper_limbs": {
                    "score": rest_limbs,
                    "description": UPPER_LIMBS.get(rest_limbs, "Unable to determine") if rest_limbs else "Not documented"
                },
                "compliance_with_ventilation": {
                    "score": rest_vent,
                    "description": COMPLIANCE_VENTILATION.get(rest_vent, "Unable to determine") if rest_vent else "Not documented"
                },
                "total_score": (rest_facial or 0) + (rest_limbs or 0) + (rest_vent or 0) if all([rest_facial, rest_limbs, rest_vent]) else None,
                "interpretation": None
            }
        }

        # Add interpretations
        if result["bps_during_procedure"]["total_score"] is not None:
            result["bps_during_procedure"]["interpretation"] = interpret_bps(result["bps_during_procedure"]["total_score"])

        if result["bps_at_rest"]["total_score"] is not None:
            result["bps_at_rest"]["interpretation"] = interpret_bps(result["bps_at_rest"]["total_score"])

        # Print formatted output
        print("=" * 70)
        print("BEHAVIORAL PAIN SCALE (BPS) ASSESSMENT")
        print("=" * 70)
        print(f"Patient ID:   {result['patient_id']}")
        print(f"Patient Name: {result['patient_name']}")
        print()

        if result["bps_during_procedure"]["total_score"] is not None:
            print("--- BPS During Noxious Procedure (e.g., Suctioning) ---")
            bps_proc = result["bps_during_procedure"]
            print(f"  Facial Expression:              {bps_proc['facial_expression']['score']} - {bps_proc['facial_expression']['description']}")
            print(f"  Upper Limbs:                    {bps_proc['upper_limbs']['score']} - {bps_proc['upper_limbs']['description']}")
            print(f"  Compliance with Ventilation:    {bps_proc['compliance_with_ventilation']['score']} - {bps_proc['compliance_with_ventilation']['description']}")
            print(f"  \u2500" * 35)
            print(f"  TOTAL BPS Score:                {bps_proc['total_score']}/12")
            print(f"  Interpretation:                 {bps_proc['interpretation']}")
            print()

        if result["bps_at_rest"]["total_score"] is not None:
            print("--- BPS At Rest ---")
            bps_rest = result["bps_at_rest"]
            print(f"  Facial Expression:              {bps_rest['facial_expression']['score']} - {bps_rest['facial_expression']['description']}")
            print(f"  Upper Limbs:                    {bps_rest['upper_limbs']['score']} - {bps_rest['upper_limbs']['description']}")
            print(f"  Compliance with Ventilation:    {bps_rest['compliance_with_ventilation']['score']} - {bps_rest['compliance_with_ventilation']['description']}")
            print(f"  \u2500" * 35)
            print(f"  TOTAL BPS Score:                {bps_rest['total_score']}/12")
            print(f"  Interpretation:                 {bps_rest['interpretation']}")
            print()

        # Clinical significance
        if result["bps_during_procedure"]["total_score"] is not None and result["bps_at_rest"]["total_score"] is not None:
            delta = result["bps_during_procedure"]["total_score"] - result["bps_at_rest"]["total_score"]
            print("--- Clinical Significance ---")
            print(f"  BPS Change (Procedure vs Rest): {delta} points")
            print(f"  Clinically meaningful change (>=2 points): {'Yes' if delta >= 2 else 'No'}")
            if result["bps_during_procedure"]["total_score"] >= 5:
                print(f"  ACTION: Procedural pain is significant (BPS >= 5). Consider pre-medicating")
                print(f"          before noxious procedures and escalating analgesic regimen.")
            if delta >= 2:
                print(f"  ACTION: Pain significantly increases during procedures. Ensure adequate")
                print(f"          analgesia prior to suctioning, turning, or other noxious interventions.")
            print()

        # If no total score could be computed, show individual domain results
        if result["bps_at_rest"]["total_score"] is None and result["bps_during_procedure"]["total_score"] is None:
            print("--- Individual Domain Scores (incomplete assessment) ---")
            for context, label in [("bps_at_rest", "At Rest"), ("bps_during_procedure", "During Procedure")]:
                bps = result[context]
                print(f"  [{label}]")
                for domain_key, domain_name in [("facial_expression", "Facial Expression"), ("upper_limbs", "Upper Limbs"), ("compliance_with_ventilation", "Compliance with Ventilation")]:
                    score = bps[domain_key]['score']
                    desc = bps[domain_key]['description']
                    print(f"    {domain_name}: {score if score else 'N/A'} - {desc}")
            print()

        print("=" * 70)
        print("BPS Scoring Reference:")
        print("  Score 3      = No pain indicators")
        print("  Score 4-5    = Mild pain")
        print("  Score 6-8    = Moderate pain (analgesic intervention recommended)")
        print("  Score 9-12   = Severe pain (urgent analgesic intervention required)")
        print("  Change >= 2  = Clinically meaningful change in pain status")
        print("=" * 70)

        return result

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Behavioral Pain Scale (BPS) for intubated patients")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for BPS calculation")
    args = parser.parse_args()

    asyncio.run(calculate_bps(args.patient_id))