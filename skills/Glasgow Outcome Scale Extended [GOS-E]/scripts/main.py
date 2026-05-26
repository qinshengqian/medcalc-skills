#!/usr/bin/env python3
"""
Glasgow Outcome Scale Extended (GOS-E) Calculator

Calculates the GOS-E score based on patient clinical data from the EHR.
The GOS-E stratifies functional outcome after acute brain injury into 8 categories.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient clinical data from EHR database for GOS-E assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for functional status and neurological exam
    sql_query = """
    SELECT 
        patient_id,
        document_content,
        physical_examination,
        present_illness,
        chief_complaints,
        admission_diagnosis
    FROM admission_record 
    WHERE patient_id = %s 
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query.replace("%s", f"'{patient_id}'")}
    )

    patient_data = {}
    if result:
        result_str = result if isinstance(result, str) else json.dumps(result)
        try:
            parsed = json.loads(result_str)
            if isinstance(parsed, list) and len(parsed) > 0:
                row = parsed[0]
                if isinstance(row, dict) and 'result' in row:
                    inner = row['result']
                    if isinstance(inner, list) and len(inner) > 0:
                        record = inner[0]
                        patient_data['document_content'] = record.get('document_content', '')
                        patient_data['physical_examination'] = record.get('physical_examination', '')
                        patient_data['present_illness'] = record.get('present_illness', '')
                        patient_data['chief_complaints'] = record.get('chief_complaints', '')
                        patient_data['admission_diagnosis'] = record.get('admission_diagnosis', '')
        except (json.JSONDecodeError, KeyError, IndexError):
            pass

    await manager.cleanup()
    return patient_data


def extract_gcs_components(text: str) -> dict:
    """Extract GCS components from clinical text."""
    gcs = {'E': None, 'V': None, 'M': None, 'total': None}

    # Look for GCS pattern like "GCS 9 (E3 V2 M4)"
    gcs_pattern = r'GCS\s*(\d+)\s*\(\s*E(\d+)\s*V(\d+)\s*M(\d+)\s*\)'
    match = re.search(gcs_pattern, text, re.IGNORECASE)
    if match:
        gcs['total'] = int(match.group(1))
        gcs['E'] = int(match.group(2))
        gcs['V'] = int(match.group(3))
        gcs['M'] = int(match.group(4))
        return gcs

    # Try individual component patterns
    e_match = re.search(r'E(?:ye)?\s*(?:opening)?\s*(\d)', text, re.IGNORECASE)
    v_match = re.search(r'V(?:erbal)?\s*(?:response)?\s*(\d)', text, re.IGNORECASE)
    m_match = re.search(r'M(?:otor)?\s*(?:response)?\s*(\d)', text, re.IGNORECASE)

    if e_match:
        gcs['E'] = int(e_match.group(1))
    if v_match:
        gcs['V'] = int(v_match.group(1))
    if m_match:
        gcs['M'] = int(m_match.group(1))

    if all(v is not None for v in [gcs['E'], gcs['V'], gcs['M']]):
        gcs['total'] = gcs['E'] + gcs['V'] + gcs['M']

    return gcs


def assess_consciousness(gcs: dict) -> dict:
    """Assess level of consciousness based on GCS components."""
    assessment = {
        'alive': True,
        'obeys_commands': False,
        'vegetative_state': False,
        'eye_opening': False,
        'verbal_response': False,
        'purposeful_movement': False
    }

    if gcs.get('total') is not None and gcs['total'] == 3:
        assessment['vegetative_state'] = True
        return assessment

    # Eye opening - any response above E1 indicates some awareness
    if gcs.get('E') is not None and gcs['E'] > 1:
        assessment['eye_opening'] = True

    # Verbal response - any response above V1 indicates some communication attempt
    if gcs.get('V') is not None and gcs['V'] > 1:
        assessment['verbal_response'] = True

    # Motor response - M6 = obeys commands
    if gcs.get('M') is not None:
        if gcs['M'] >= 6:
            assessment['obeys_commands'] = True
            assessment['purposeful_movement'] = True
        elif gcs['M'] >= 4:
            assessment['purposeful_movement'] = True  # Withdrawal is purposeful

    # Vegetative state = no eye opening to voice, no verbal response, no purposeful movement
    if not assessment['eye_opening'] and not assessment['verbal_response'] and not assessment['purposeful_movement']:
        assessment['vegetative_state'] = True

    return assessment


def assess_functional_status(text: str) -> dict:
    """Assess functional status from clinical text for GOS-E domains."""
    text_lower = text.lower()

    functional = {
        'homebound': False,
        'can_be_left_alone': False,
        'independent_at_home': False,
        'returned_to_work': False,
        'able_to_work_different': False,
        'social_leisure_activities': False,
        'bothersome_symptoms': True,  # Default to true for brain injury patients
        'considerable_assistance': False,
        'bed_more_than_half_day': False,
        'limited_walking': False
    }

    # Homebound assessment
    if any(phrase in text_lower for phrase in ['homebound', 'home bound', 'home-bound']):
        functional['homebound'] = True

    # Can be left alone
    if any(phrase in text_lower for phrase in ['can be left alone', 'left alone for periods']):
        functional['can_be_left_alone'] = True
    if any(phrase in text_lower for phrase in ['cannot be left alone', 'cannot be left', 'needs constant']):
        functional['can_be_left_alone'] = False

    # Independent at home (shopping, cooking, etc.)
    if any(phrase in text_lower for phrase in ['independent', 'self-care', 'performs adl']):
        functional['independent_at_home'] = True
    if any(phrase in text_lower for phrase in ['requires assistance', 'considerable assistance', 
                                                 'needs help', 'dependent']):
        functional['independent_at_home'] = False

    # Bed more than half day
    if any(phrase in text_lower for phrase in ['in bed more than half', 'bed more than half', 
                                                 'bedbound', 'confined to bed']):
        functional['bed_more_than_half_day'] = True

    # Limited walking
    if any(phrase in text_lower for phrase in ['limited walking', 'difficulty walking', 
                                                 'impaired mobility', 'immobile']):
        functional['limited_walking'] = True

    # Considerable assistance
    if any(phrase in text_lower for phrase in ['considerable assistance', 'major assistance', 
                                                 'requires help']):
        functional['considerable_assistance'] = True

    # Returned to work
    if any(phrase in text_lower for phrase in ['returned to work', 'working', 'employed']):
        functional['returned_to_work'] = True

    # Social/leisure
    if any(phrase in text_lower for phrase in ['decreased social activity', 'no social activity', 
                                                 'socially withdrawn']):
        functional['social_leisure_activities'] = False
    elif any(phrase in text_lower for phrase in ['social activity', 'leisure activities']):
        functional['social_leisure_activities'] = True

    return functional


def calculate_gos_e(consciousness: dict, functional: dict, gcs: dict) -> dict:
    """
    Calculate GOS-E score using the structured interview algorithm.
    
    Algorithm:
    1. Is the patient alive? If No → Score 1 (Dead)
    2. Does the patient obey simple commands? If No → Score 2 (VS) if vegetative; Score 3 (Lower SD) if not vegetative but homebound
    3. Is the patient homebound? If No → assess work/social functioning
    4. Can the patient be left alone? If No → Score 3 (Lower Severe Disability)
    5. Is the patient independent at home? If No → Score 4 (Upper Severe Disability)
    6. Has the patient returned to previous work fully? If Yes → Score 7-8
    7. Is the patient able to work at all? If Yes → Score 5-6
    8. Bothersome symptoms? Used to distinguish upper vs lower tiers
    """

    GOS_E_CATEGORIES = {
        1: "Dead",
        2: "Vegetative State",
        3: "Lower Severe Disability",
        4: "Upper Severe Disability",
        5: "Lower Moderate Disability",
        6: "Upper Moderate Disability",
        7: "Lower Good Recovery",
        8: "Upper Good Recovery"
    }

    reasoning = []

    # Step 1: Is the patient alive?
    if not consciousness['alive']:
        score = 1
        reasoning.append("Patient is not alive → Dead")
    # Step 2: Does the patient obey simple commands?
    elif not consciousness['obeys_commands']:
        if consciousness['vegetative_state']:
            score = 2
            reasoning.append("Patient does not obey commands and shows no signs of awareness → Vegetative State")
        elif functional['homebound']:
            score = 3
            reasoning.append("Patient does not obey commands but shows some awareness (not vegetative) and is homebound → Lower Severe Disability")
        else:
            score = 2
            reasoning.append("Patient does not obey commands and shows no meaningful interaction → Vegetative State")
    # Step 3: Is the patient homebound?
    elif not functional['homebound']:
        # Not homebound - assess work and social functioning
        if functional['returned_to_work']:
            if functional['bothersome_symptoms']:
                score = 7
                reasoning.append("Patient returned to work but has bothersome symptoms → Lower Good Recovery")
            else:
                score = 8
                reasoning.append("Patient returned to work without significant symptoms → Upper Good Recovery")
        elif functional['able_to_work_different']:
            score = 6
            reasoning.append("Patient can work at a different job → Upper Moderate Disability")
        elif functional['social_leisure_activities']:
            score = 5
            reasoning.append("Patient participates in social/leisure activities but cannot work → Lower Moderate Disability")
        else:
            score = 4
            reasoning.append("Patient is not homebound but cannot work or participate socially → Upper Severe Disability")
    else:
        # Homebound - assess level of independence
        # Step 4: Can the patient be left alone?
        if not functional['can_be_left_alone']:
            score = 3
            reasoning.append("Patient is homebound and cannot be left alone → Lower Severe Disability")
        # Step 5: Is the patient independent at home?
        elif not functional['independent_at_home']:
            score = 4
            reasoning.append("Patient is homebound, can be left alone, but is not independent at home → Upper Severe Disability")
        else:
            # Homebound but independent at home
            if functional['bothersome_symptoms']:
                score = 5
                reasoning.append("Patient is homebound but independent at home with bothersome symptoms → Lower Moderate Disability")
            else:
                score = 6
                reasoning.append("Patient is homebound but independent at home without significant symptoms → Upper Moderate Disability")

    category = GOS_E_CATEGORIES.get(score, "Unknown")
    outcome_classification = "Favorable" if score >= 5 else "Unfavorable"

    result = {
        'gos_e_score': score,
        'gos_e_category': category,
        'outcome_classification': outcome_classification,
        'gcs': gcs,
        'consciousness_assessment': consciousness,
        'functional_assessment': functional,
        'reasoning': reasoning
    }

    return result


async def main(patient_id: str):
    """Main function to calculate GOS-E for a given patient."""
    # Get patient data from EHR
    patient_data = await get_patient_data(patient_id)

    # Combine all text for analysis
    clinical_text = " ".join([
        patient_data.get('document_content', ''),
        patient_data.get('physical_examination', ''),
        patient_data.get('present_illness', ''),
        patient_data.get('chief_complaints', ''),
        patient_data.get('admission_diagnosis', '')
    ])

    # Extract GCS components
    gcs = extract_gcs_components(clinical_text)

    # Assess consciousness level
    consciousness = assess_consciousness(gcs)

    # Assess functional status
    functional = assess_functional_status(clinical_text)

    # Calculate GOS-E
    result = calculate_gos_e(consciousness, functional, gcs)

    # Output results
    print("=" * 60)
    print("GLASGOW OUTCOME SCALE EXTENDED (GOS-E)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- GCS Assessment ---")
    if gcs.get('total'):
        print(f"GCS Total: {gcs['total']} (E{gcs['E']} V{gcs['V']} M{gcs['M']})")
    print(f"Obeys Commands: {consciousness['obeys_commands']}")
    print(f"Vegetative State: {consciousness['vegetative_state']}")
    print(f"Eye Opening to Voice: {consciousness['eye_opening']}")
    print(f"Purposeful Movement: {consciousness['purposeful_movement']}")
    print()
    print("--- Functional Assessment ---")
    print(f"Homebound: {functional['homebound']}")
    print(f"Can Be Left Alone: {functional['can_be_left_alone']}")
    print(f"Independent at Home: {functional['independent_at_home']}")
    print(f"Bed More Than Half Day: {functional['bed_more_than_half_day']}")
    print(f"Considerable Assistance: {functional['considerable_assistance']}")
    print()
    print("--- GOS-E Result ---")
    print(f"GOS-E Score: {result['gos_e_score']}")
    print(f"GOS-E Category: {result['gos_e_category']}")
    print(f"Outcome Classification: {result['outcome_classification']}")
    print()
    print("--- Reasoning ---")
    for step in result['reasoning']:
        print(f"  • {step}")
    print()
    print("--- Interpretation ---")
    score = result['gos_e_score']
    if score <= 2:
        print("Patient has no meaningful interaction with environment.")
    elif score <= 4:
        print("Patient is conscious but severely disabled and dependent for daily activities.")
        if score == 3:
            print("Lower Severe Disability: Cannot be left alone; requires constant assistance.")
        else:
            print("Upper Severe Disability: Can be left alone but still requires significant assistance.")
    elif score <= 6:
        print("Patient has some independence but is limited in work/social roles.")
    else:
        print("Patient has good recovery with minor residual symptoms possible.")
    print("=" * 60)

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate GOS-E score for a patient")
    parser.add_argument("--patient_id", type=str, required=True, help="The unique patient identifier")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
