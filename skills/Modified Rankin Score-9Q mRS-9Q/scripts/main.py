#!/usr/bin/env python3
"""
Modified Rankin Score-9Q (mRS-9Q) Calculator

Determines the pre-stroke modified Rankin Scale score using a 9-question
binary decision tree applied to structured EHR data.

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


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient pre-stroke functional status data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission record for personal history and other relevant fields
        sql = f"""
        SELECT
            patient_id,
            patient_name,
            personal_history,
            past_medical_history,
            chief_complaints,
            present_illness,
            document_content
        FROM admission_record
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
        ORDER BY admission_time DESC
        LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )

        # Parse admission records - unwrap nested SQL result format
        # Format: [{"sql_id": 0, "result": [{patient_data...}]}]
        parsed = json.loads(result) if isinstance(result, str) else result
        if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
            if 'result' in parsed[0]:
                records = parsed[0]['result']
                # result field might be a JSON string
                if isinstance(records, str):
                    records = json.loads(records)
            else:
                records = parsed
        elif isinstance(parsed, dict) and 'result' in parsed:
            inner = parsed['result']
            records = json.loads(inner) if isinstance(inner, str) else inner
            # Unwrap another level if needed
            if isinstance(records, list) and len(records) > 0 and isinstance(records[0], dict) and 'result' in records[0]:
                records = records[0]['result']
                if isinstance(records, str):
                    records = json.loads(records)
        else:
            records = parsed if isinstance(parsed, list) else []

        # Also query examination reports for any functional assessment
        sql2 = f"""
        SELECT
            patient_id,
            medical_history,
            exam_findings,
            exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
        ORDER BY exam_time DESC
        LIMIT 5
        """

        result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql2}
        )

        # Parse exam records - unwrap nested SQL result format
        parsed2 = json.loads(result2) if isinstance(result2, str) else result2
        if isinstance(parsed2, list) and len(parsed2) > 0 and isinstance(parsed2[0], dict):
            if 'result' in parsed2[0]:
                exam_records = parsed2[0]['result']
                if isinstance(exam_records, str):
                    exam_records = json.loads(exam_records)
            else:
                exam_records = parsed2
        elif isinstance(parsed2, dict) and 'result' in parsed2:
            inner2 = parsed2['result']
            exam_records = json.loads(inner2) if isinstance(inner2, str) else inner2
            if isinstance(exam_records, list) and len(exam_records) > 0 and isinstance(exam_records[0], dict) and 'result' in exam_records[0]:
                exam_records = exam_records[0]['result']
                if isinstance(exam_records, str):
                    exam_records = json.loads(exam_records)
        else:
            exam_records = parsed2 if isinstance(parsed2, list) else []

        return {
            "admission_records": records,
            "exam_records": exam_records
        }
    finally:
        await manager.cleanup()


def _has_negation_before(text: str, phrase: str, window: int = 10) -> bool:
    """Check if a negation word appears shortly before the given phrase in text."""
    idx = text.find(phrase)
    if idx == -1:
        return False
    prefix = text[max(0, idx - window):idx]
    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "negative "]
    return any(neg in prefix for neg in negation_words)


def _contains_any(text: str, phrases: list, require_no_negation: bool = True) -> bool:
    """Check if text contains any of the phrases, optionally excluding negated ones."""
    for phrase in phrases:
        if phrase in text:
            if require_no_negation and _has_negation_before(text, phrase):
                continue
            return True
    return False


def parse_functional_status(data: dict) -> dict:
    """
    Parse EHR text fields to extract mRS-9Q answers.
    
    Analyzes personal_history, past_medical_history, document_content,
    and other text fields for keywords indicating functional status.
    """
    # Collect all relevant text
    all_text = ""
    for rec in data.get("admission_records", []):
        if rec.get("personal_history"):
            all_text += " " + rec["personal_history"]
        if rec.get("past_medical_history"):
            all_text += " " + rec["past_medical_history"]
        if rec.get("document_content"):
            all_text += " " + rec["document_content"]
        if rec.get("present_illness"):
            all_text += " " + rec["present_illness"]
    
    for rec in data.get("exam_records", []):
        if rec.get("medical_history"):
            all_text += " " + rec["medical_history"]
    
    all_text = all_text.lower()
    
    # --- Determine answers to mRS-9Q questions ---
    
    # Q1: Did the patient have any symptoms at all before the stroke?
    # Look for indicators of pre-existing symptoms/disability (excluding negated forms)
    symptoms_indicators = [
        "prior stroke", "previous stroke", "history of stroke",
        "residual deficit", "prior disability", "pre-existing disability",
        "chronic disability", "baseline disability", "prior symptoms",
        "pre-stroke disability", "existing symptoms", "long-standing",
        "history of tia", "prior tia", "previous tia"
    ]
    
    no_symptoms_indicators = [
        "no prior stroke", "no previous stroke", "no prior disability",
        "baseline independent", "lived independently", "independently",
        "no assistance", "no prior symptoms", "no history of stroke",
        "able to work", "no help required", "no functional limitation",
        "no assistance required for adl", "no assistance required for iadl"
    ]
    
    # Use negation-aware matching for symptoms
    has_symptoms = _contains_any(all_text, symptoms_indicators, require_no_negation=True)
    no_symptoms = any(ind in all_text for ind in no_symptoms_indicators)
    
    if no_symptoms and not has_symptoms:
        q1_symptoms_at_all = False  # No symptoms
    elif has_symptoms and not no_symptoms:
        q1_symptoms_at_all = True  # Had symptoms
    else:
        # Default: if explicit independence stated, assume no symptoms
        q1_symptoms_at_all = not no_symptoms
    
    # If no symptoms → mRS 0
    if not q1_symptoms_at_all:
        return {
            "q1_symptoms_at_all": False,
            "q2_symptoms_affect_activities": None,
            "q3_manage_affairs_without_help": None,
            "q4_needed_help_managing_affairs": None,
            "q5_needed_help_body_care": None,
            "q6_walk_without_help": None,
            "q7_walk_at_all_with_help": None,
            "q8_get_out_of_bed_alone": None,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 0,
            "reasoning": "No pre-stroke symptoms identified. Patient lived independently, able to work and pursue hobbies, no assistance required for ADLs/IADLs."
        }
    
    # Q2: Did symptoms affect ability to do daily activities or lifestyle?
    affects_activities = False  # Will be set based on text analysis
    activity_impairment_keywords = [
        "limited activities", "difficulty with activities", "unable to work",
        "reduced activities", "activity limitation", "functional limitation",
        "difficulty with adl", "impaired activities"
    ]
    no_activity_impairment_keywords = [
        "able to work", "no assistance", "independent", "no limitation",
        "carries out all", "all usual activities", "no difficulty"
    ]
    
    affects_activities = any(kw in all_text for kw in activity_impairment_keywords)
    no_affects = any(kw in all_text for kw in no_activity_impairment_keywords)
    
    if no_affects and not affects_activities:
        q2_affects_activities = False
    else:
        q2_affects_activities = affects_activities
    
    if not q2_affects_activities:
        return {
            "q1_symptoms_at_all": True,
            "q2_symptoms_affect_activities": False,
            "q3_manage_affairs_without_help": None,
            "q4_needed_help_managing_affairs": None,
            "q5_needed_help_body_care": None,
            "q6_walk_without_help": None,
            "q7_walk_at_all_with_help": None,
            "q8_get_out_of_bed_alone": None,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 1,
            "reasoning": "Pre-stroke symptoms present but did not significantly affect daily activities or lifestyle."
        }
    
    # Q3: Was the patient able to manage own affairs without help?
    independent_keywords = [
        "lived independently", "independent", "no assistance required",
        "able to manage", "self-sufficient", "no help", "manages own"
    ]
    needs_help_keywords = [
        "needed help", "requires assistance", "assistance with",
        "help with", "dependent", "caregiver", "cannot manage"
    ]
    
    can_manage = any(kw in all_text for kw in independent_keywords)
    needs_help = any(kw in all_text for kw in needs_help_keywords)
    
    q3_manage_without_help = can_manage and not needs_help
    
    if q3_manage_without_help:
        return {
            "q1_symptoms_at_all": True,
            "q2_symptoms_affect_activities": True,
            "q3_manage_affairs_without_help": True,
            "q4_needed_help_managing_affairs": None,
            "q5_needed_help_body_care": None,
            "q6_walk_without_help": None,
            "q7_walk_at_all_with_help": None,
            "q8_get_out_of_bed_alone": None,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 2,
            "reasoning": "Slight disability: unable to carry out some previous activities but able to manage own affairs without help."
        }
    
    # Q4: Did the patient need help from another person in managing affairs?
    q4_needs_help = needs_help
    
    if not q4_needs_help:
        return {
            "q1_symptoms_at_all": True,
            "q2_symptoms_affect_activities": True,
            "q3_manage_affairs_without_help": False,
            "q4_needed_help_managing_affairs": False,
            "q5_needed_help_body_care": None,
            "q6_walk_without_help": None,
            "q7_walk_at_all_with_help": None,
            "q8_get_out_of_bed_alone": None,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 2,
            "reasoning": "Slight disability: symptoms affect some activities but does not need help managing affairs."
        }
    
    # Q5: Did the patient need help with bodily care?
    body_care_keywords = [
        "help with bathing", "assistance with bathing", "help with toileting",
        "help with dressing", "assistance with adl", "help with body",
        "needs help with personal care", "assistance with personal care"
    ]
    no_body_care_keywords = [
        "no assistance with adl", "independent with adl", "no help with bathing",
        "self-care", "independent self-care"
    ]
    
    needs_body_care = any(kw in all_text for kw in body_care_keywords)
    no_body_care = any(kw in all_text for kw in no_body_care_keywords)
    
    q5_needs_body_care = needs_body_care and not no_body_care
    
    if not q5_needs_body_care:
        return {
            "q1_symptoms_at_all": True,
            "q2_symptoms_affect_activities": True,
            "q3_manage_affairs_without_help": False,
            "q4_needed_help_managing_affairs": True,
            "q5_needed_help_body_care": False,
            "q6_walk_without_help": None,
            "q7_walk_at_all_with_help": None,
            "q8_get_out_of_bed_alone": None,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 3,
            "reasoning": "Moderate disability: needs some help managing affairs but does not need help with bodily care; can walk without assistance."
        }
    
    # Q6: Was the patient able to walk without help?
    walk_independent_keywords = [
        "walks independently", "ambulates independently", "walks without help",
        "ambulatory", "walks without assistance", "no walking difficulty"
    ]
    walk_help_keywords = [
        "walks with assistance", "walker", "cane", "wheelchair",
        "unable to walk independently", "needs help walking"
    ]
    
    can_walk = any(kw in all_text for kw in walk_independent_keywords)
    needs_walk_help = any(kw in all_text for kw in walk_help_keywords)
    
    q6_walk_without_help = can_walk and not needs_walk_help
    
    if q6_walk_without_help:
        return {
            "q1_symptoms_at_all": True,
            "q2_symptoms_affect_activities": True,
            "q3_manage_affairs_without_help": False,
            "q4_needed_help_managing_affairs": True,
            "q5_needed_help_body_care": True,
            "q6_walk_without_help": True,
            "q7_walk_at_all_with_help": None,
            "q8_get_out_of_bed_alone": None,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 3,
            "reasoning": "Moderate disability: needs help with bodily care but can walk without assistance."
        }
    
    # Q7: Was the patient able to walk at all, even with help?
    walk_any_keywords = [
        "walks with assistance", "ambulates with help", "can walk with",
        "walk with assistance", "walk with help"
    ]
    cannot_walk_keywords = [
        "bedridden", "unable to walk", "cannot walk", "non-ambulatory",
        "wheelchair bound", "does not walk"
    ]
    
    can_walk_any = any(kw in all_text for kw in walk_any_keywords)
    cannot_walk = any(kw in all_text for kw in cannot_walk_keywords)
    
    q7_walk_at_all = can_walk_any and not cannot_walk
    
    if q7_walk_at_all:
        return {
            "q1_symptoms_at_all": True,
            "q2_symptoms_affect_activities": True,
            "q3_manage_affairs_without_help": False,
            "q4_needed_help_managing_affairs": True,
            "q5_needed_help_body_care": True,
            "q6_walk_without_help": False,
            "q7_walk_at_all_with_help": True,
            "q8_get_out_of_bed_alone": None,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 4,
            "reasoning": "Moderately severe disability: unable to walk without help and needs assistance with bodily care, but can walk with help."
        }
    
    # Q8: Was the patient able to get out of bed on their own?
    out_of_bed_keywords = [
        "gets out of bed", "out of bed", "transfers independently",
        "can transfer"
    ]
    bedridden_keywords = [
        "bedridden", "bedbound", "cannot get out of bed",
        "unable to transfer"
    ]
    
    can_get_out = any(kw in all_text for kw in out_of_bed_keywords)
    is_bedridden = any(kw in all_text for kw in bedridden_keywords)
    
    q8_get_out_of_bed = can_get_out and not is_bedridden
    
    if q8_get_out_of_bed:
        return {
            "q1_symptoms_at_all": True,
            "q2_symptoms_affect_activities": True,
            "q3_manage_affairs_without_help": False,
            "q4_needed_help_managing_affairs": True,
            "q5_needed_help_body_care": True,
            "q6_walk_without_help": False,
            "q7_walk_at_all_with_help": False,
            "q8_get_out_of_bed_alone": True,
            "q9_bedridden_incontinent_constant_care": None,
            "mrs_score": 4,
            "reasoning": "Moderately severe disability: cannot walk even with help but can get out of bed."
        }
    
    # Q9: Was the patient bedridden, incontinent, and needing constant nursing care?
    constant_care_keywords = [
        "bedridden", "incontinent", "constant nursing care",
        "constant care", "24-hour care", "nursing home"
    ]
    
    q9_constant_care = any(kw in all_text for kw in constant_care_keywords)
    
    if q9_constant_care:
        mrs_score = 5
        reasoning = "Severe disability: bedridden, incontinent, requires constant nursing care and attention."
    else:
        mrs_score = 4
        reasoning = "Moderately severe disability: unable to walk, unable to get out of bed without help, but not bedridden with constant care needs."
    
    return {
        "q1_symptoms_at_all": True,
        "q2_symptoms_affect_activities": True,
        "q3_manage_affairs_without_help": False,
        "q4_needed_help_managing_affairs": True,
        "q5_needed_help_body_care": True,
        "q6_walk_without_help": False,
        "q7_walk_at_all_with_help": False,
        "q8_get_out_of_bed_alone": False,
        "q9_bedridden_incontinent_constant_care": q9_constant_care,
        "mrs_score": mrs_score,
        "reasoning": reasoning
    }


MRS_DESCRIPTIONS = {
    0: "No symptoms at all",
    1: "No significant disability despite symptoms; able to carry out all usual duties and activities",
    2: "Slight disability; unable to carry out all previous activities, but able to look after own affairs without assistance",
    3: "Moderate disability; requiring some help, but able to walk without assistance",
    4: "Moderately severe disability; unable to walk and attend to bodily needs without assistance",
    5: "Severe disability; bedridden, incontinent and requiring constant nursing care and attention",
}


async def calculate_mrs_9q(patient_id: str) -> dict:
    """Main calculation function for mRS-9Q."""
    # Step 1: Query patient data from EHR
    data = await query_patient_data(patient_id)
    
    if not data.get("admission_records"):
        return {
            "patient_id": patient_id,
            "error": "No admission records found for this patient."
        }
    
    # Step 2: Parse functional status from text
    answers = parse_functional_status(data)
    
    # Step 3: Build result
    mrs_score = answers["mrs_score"]
    
    # Extract key evidence from the records
    evidence_lines = []
    for rec in data.get("admission_records", []):
        if rec.get("personal_history"):
            evidence_lines.append(f"Personal history: {rec['personal_history']}")
        if rec.get("past_medical_history"):
            evidence_lines.append(f"Past medical history: {rec['past_medical_history']}")
    
    result = {
        "patient_id": patient_id,
        "calculator": "Modified Rankin Score-9Q (mRS-9Q)",
        "mrs_score": mrs_score,
        "mrs_category": MRS_DESCRIPTIONS.get(mrs_score, "Unknown"),
        "question_answers": {k: v for k, v in answers.items() if k.startswith("q")},
        "reasoning": answers["reasoning"],
        "evidence": evidence_lines,
        "clinical_interpretation": _interpret(mrs_score)
    }
    
    return result


def _interpret(score: int) -> str:
    """Provide clinical interpretation of the mRS score."""
    if score == 0:
        return (
            "Pre-stroke mRS = 0: Fully independent with no symptoms. "
            "Patient was functioning at full capacity before the stroke. "
            "This supports aggressive intervention (IV tPA, mechanical thrombectomy) "
            "given favorable baseline functional status."
        )
    elif score == 1:
        return (
            "Pre-stroke mRS = 1: Functionally independent with minimal symptoms. "
            "Patient could carry out all usual duties and activities. "
            "This supports aggressive intervention similar to mRS 0."
        )
    elif score == 2:
        return (
            "Pre-stroke mRS = 2: Slight disability but still independent. "
            "Unable to carry out some previous activities but can manage own affairs. "
            "Generally supports aggressive intervention, though risk-benefit "
            "discussion should account for pre-existing limitations."
        )
    elif score == 3:
        return (
            "Pre-stroke mRS = 3: Moderate disability requiring some help, "
            "but able to walk without assistance. Aggressive intervention may "
            "still be appropriate, but goals-of-care discussion is important "
            "given the already diminished baseline function."
        )
    elif score == 4:
        return (
            "Pre-stroke mRS = 4: Moderately severe disability; unable to walk "
            "and attend to bodily needs without assistance. Aggressive "
            "intervention decisions require careful risk-benefit analysis and "
            "goals-of-care discussion, as the potential for functional "
            "improvement is more limited."
        )
    elif score == 5:
        return (
            "Pre-stroke mRS = 5: Severe disability; bedridden, incontinent, "
            "requiring constant nursing care. Aggressive intervention is "
            "generally not recommended unless specific goals of care support it. "
            "Palliative approaches may be more appropriate."
        )
    return "Unable to interpret score."


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Modified Rankin Score-9Q (mRS-9Q)"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID to calculate mRS-9Q for"
    )
    args = parser.parse_args()
    
    result = asyncio.run(calculate_mrs_9q(args.patient_id))
    
    # Pretty print
    print("=" * 60)
    print("Modified Rankin Score-9Q (mRS-9Q) Assessment")
    print("=" * 60)
    print(f"Patient ID:       {result.get('patient_id', 'N/A')}")
    print(f"\nPre-stroke mRS:   {result.get('mrs_score', 'N/A')}")
    print(f"Category:         {result.get('mrs_category', 'N/A')}")
    print(f"\n--- Question Answers ---")
    for q, a in result.get('question_answers', {}).items():
        print(f"  {q}: {a}")
    print(f"\n--- Reasoning ---")
    print(f"  {result.get('reasoning', 'N/A')}")
    print(f"\n--- Evidence from EHR ---")
    for line in result.get('evidence', []):
        print(f"  {line}")
    print(f"\n--- Clinical Interpretation ---")
    print(f"  {result.get('clinical_interpretation', 'N/A')}")
    print("=" * 60)


if __name__ == "__main__":
    main()
