#!/usr/bin/env python3
"""
Overall Neuropathy Limitations Scale (ONLS) Calculator

Calculates the ONLS score for a patient with peripheral neuropathy by:
1. Querying the EHR database for relevant clinical data
2. Determining the Arm grade (0-5) based on upper limb symptoms and function
3. Determining the Leg grade (0-7) based on walking, gait, and mobility
4. Computing total ONLS = Arm grade + Leg grade

References:
    Graham RC, Hughes RAC. A modified peripheral neuropathy scale: the Overall
    Neuropathy Limitations Scale. J Neurol Neurosurg Psychiatry. 2006;77(8):973-976.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP and return the result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    
    # Debug: print raw result type
    rows = []
    
    if isinstance(result, list):
        # Result is a list - could be [{"sql_id": 0, "result": [...]}]
        for item in result:
            if isinstance(item, dict):
                if "result" in item:
                    inner = item["result"]
                    if isinstance(inner, list):
                        rows.extend(inner)
                    else:
                        rows.append(inner)
                else:
                    rows.append(item)
            else:
                rows.append(item)
    elif isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, list):
                rows.extend(inner)
            else:
                rows.append(inner)
        else:
            rows.append(result)
    elif isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict) and "result" in item:
                        inner = item["result"]
                        if isinstance(inner, list):
                            rows.extend(inner)
                        else:
                            rows.append(inner)
                    else:
                        rows.append(item)
            elif isinstance(parsed, dict):
                if "result" in parsed:
                    inner = parsed["result"]
                    if isinstance(inner, list):
                        rows.extend(inner)
                    else:
                        rows.append(inner)
                else:
                    rows.append(parsed)
        except json.JSONDecodeError:
            pass
    
    return rows


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve all relevant clinical data for ONLS calculation."""
    data = {}
    
    # Get admission record with clinical details
    query = f"""
    SELECT patient_id, visit_id, chief_complaints, present_illness,
           physical_examination, admission_diagnosis, discharge_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC LIMIT 5
    """
    data["admission_records"] = await execute_sql(manager, query)
    
    # Get examination reports
    query = f"""
    SELECT patient_id, visit_id, exam_type, exam_findings, exam_conclusion, medical_history
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY exam_time DESC LIMIT 10
    """
    data["examination_reports"] = await execute_sql(manager, query)
    
    # Get diagnostic records
    query = f"""
    SELECT patient_id, visit_id, diagnosis_name, diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC LIMIT 10
    """
    data["diagnostic_records"] = await execute_sql(manager, query)
    
    return data


def assess_arm_grade(clinical_text: str) -> dict:
    """
    Assess the ONLS Arm grade (0-5) based on clinical text.
    
    Arm grade scoring:
    0 = Normal
    1 = Minor symptoms in one or both arms but not affecting any of the functions listed
    2 = Disability in one or both arms affecting but not preventing any of the functions listed
    3 = Disability in one or both arms preventing at least one but not all functions listed
    4 = Disability in both arms preventing all functions listed but purposeful movement still possible
    5 = Disability in both arms preventing all purposeful movements
    """
    text = clinical_text.lower()
    
    # Check for arm/hand symptoms
    has_arm_symptoms = bool(re.search(
        r'(hand|arm|upper extremity|finger|grip|dexterity|distal.*weakness|'
        r'numbness.*hand|tingling.*hand|weakness.*hand|slowed.*ram|'
        r'sensory.*loss|areflexia|hyporeflexia|hand.*dysfunction|'
        r'distal.*hand|fine.*motor)',
        text
    ))
    
    # Check for specific functional limitations
    # Functions listed in ONLS: wash/brush hair, turn key, use cutlery, buttons/zips, dress upper body
    functions_prevented = []
    functions_affected = []
    
    prevented_patterns = [
        r'(unable|cannot|prevented|impossible).*(button|zip|dress|hair|key|cutlery|knife|fork)',
        r'(cannot|unable).*(use|perform|do).*(hand|arm|finger)',
    ]
    
    affected_patterns = [
        r'(difficulty|trouble|problem|affected|impairment|limited|slow).*(button|zip|dress|hair|key|cutlery|knife|fork|dexterity|fine.?motor)',
        r'(dexterity).*(difficult|problem|impair|limited)',
        r'(hand|arm).*(difficult|dysfunction|impair|limit|weakness)',
        r'(difficult|dysfunction|impair|limit|weakness).*(hand|arm|dexterity|grip)',
    ]
    
    for pattern in prevented_patterns:
        if re.search(pattern, text):
            functions_prevented.append(pattern)
            break  # Only need one match
    
    for pattern in affected_patterns:
        if re.search(pattern, text):
            functions_affected.append(pattern)
            break  # Only need one match
    
    # Check for no purposeful movement
    no_purposeful_movement = bool(re.search(
        r'(no purposeful movement|paralysis|paralyzed|unable to move.*arm|cannot move.*arm)',
        text
    ))
    
    # Determine grade
    if no_purposeful_movement:
        grade = 5
        reasoning = "Disability in both arms preventing all purposeful movements"
    elif len(functions_prevented) > 0:
        # Check if ALL functions are prevented
        all_prevented = bool(re.search(
            r'(all.*function|all.*task|unable.*all|cannot.*any|prevent.*all)',
            text
        ))
        if all_prevented:
            grade = 4
            reasoning = "Disability in both arms preventing all functions listed but purposeful movement still possible"
        else:
            grade = 3
            reasoning = "Disability in one or both arms preventing at least one but not all functions listed"
    elif has_arm_symptoms and len(functions_affected) > 0:
        grade = 2
        reasoning = "Disability in one or both arms affecting but not preventing any of the functions listed"
    elif has_arm_symptoms:
        # Check if symptoms affect function or not
        symptoms_affect_function = bool(re.search(
            r'(affect|impair|limit|difficult|trouble|problem|weakness|dysfunction|dexterity)',
            text
        ))
        if symptoms_affect_function:
            grade = 2
            reasoning = "Disability in one or both arms affecting but not preventing any of the functions listed"
        else:
            grade = 1
            reasoning = "Minor symptoms in one or both arms but not affecting any of the functions listed"
    else:
        grade = 0
        reasoning = "Normal - no arm symptoms"
    
    return {
        "grade": grade,
        "reasoning": reasoning,
        "has_arm_symptoms": has_arm_symptoms,
        "functions_affected": len(functions_affected) > 0,
        "functions_prevented": len(functions_prevented) > 0
    }


def assess_leg_grade(clinical_text: str) -> dict:
    """
    Assess the ONLS Leg grade (0-7) based on clinical text.
    
    Leg grade scoring:
    0 = Walking/climbing stairs/running not affected
    1 = Walking/climbing stairs/running is affected, but gait does not look abnormal
    2 = Walks independently but gait looks abnormal
    3 = Requires unilateral support to walk 10 metres (stick, single crutch, one arm)
    4 = Requires bilateral support to walk 10 metres (sticks, crutches, crutch and arm, frame)
    5 = Requires wheelchair to travel 10 metres but able to stand and walk 1 metre with help of one person
    6 = Restricted to wheelchair, unable to stand and walk 1 metre with help of one person, but able to make some purposeful leg movements
    7 = Restricted to wheelchair or bed most of the day, unable to make any purposeful movements of the legs
    """
    text = clinical_text.lower()
    
    # Step 1: Difficulty running or climbing stairs?
    difficulty_running_stairs = bool(re.search(
        r'(difficult|trouble|problem|unable|cannot|limit).*(run|running|climb|climbing|stairs)',
        text
    ))
    
    # Step 2: Difficulty walking?
    difficulty_walking = bool(re.search(
        r'(difficult|trouble|problem|unable|cannot|unsteady|instability|limit).*(walk|walking|gait|ambulat)',
        text
    )) or bool(re.search(
        r'(unsteady|instability).*(gait|walk)',
        text
    )) or bool(re.search(
        r'(gait).*(instability|unsteady|difficult|problem|abnormal)',
        text
    ))
    
    # Step 3: Gait looks abnormal?
    gait_abnormal = bool(re.search(
        r'(abnormal.*gait|gait.*abnormal|wide.?based|cautious.*gait|gait.*cautious|'
        r'ataxic|ataxia|unsteady.*gait|gait.*unsteady|limp|shuffling|'
        r'reduced.?push.?off|lateral.?sway|steppage|foot.?drop.*gait|waddling|'
        r'sensory.*ataxia|gait.*wide|unsteady)',
        text
    ))
    
    # Step 4: How do they mobilize for 10m?
    uses_wheelchair = bool(re.search(
        r'(wheelchair|chair.?bound|bed.?bound)',
        text
    ))
    
    uses_bilateral_support = bool(re.search(
        r'(two.?stick|two.?crutch|bilateral.*support|frame|walker|'
        r'both.*crutch|pair.*crutch|pair.*stick|'
        r'two.*stick|two.*crutch|rolling.?walker)',
        text
    ))
    
    uses_unilateral_support = bool(re.search(
        r'(one.?stick|single.*crutch|one.?crutch|holding.*arm|'
        r'someone.?s?arm|cane|single.?point.?cane|unilateral.*support|'
        r'one.*stick|one.*crutch|holding.*someone|stick.crutch|crutch.*arm)',
        text
    ))
    
    walks_without_aid = bool(re.search(
        r'(without aid|without assist|without.*device|without.*support|'
        r'no aid|no assist|no.*device|independent.*ambulat|'
        r'ambulat.*without|mobiliz.*without|without.*assistive)',
        text
    ))
    
    # Step 5: AFOs/braces?
    # Check for AFO/brace use, but handle negations
    uses_afo = bool(re.search(
        r'(ankle.?foot.?orthos|afo|kafo)',
        text
    )) and not bool(re.search(
        r'(no.*ankle.?foot.?orthos|no.*afo|without.*orthos|no.*brace|no.*kafo)',
        text
    ))
    
    # Determine grade based on current functional status
    # Important: We assess the CURRENT visit status, not prior
    if uses_wheelchair:
        can_walk_1m_with_help = bool(re.search(
            r'(stand.*walk.*1.?m|walk.*few.*step|walk.*short|stand.*help)',
            text
        ))
        if can_walk_1m_with_help:
            grade = 5
            reasoning = "Requires wheelchair to travel 10m but able to stand and walk 1m with help of one person"
        else:
            purposeful_leg_movements = bool(re.search(
                r'(purposeful.*leg|move.*leg|reposition.*leg)',
                text
            ))
            if purposeful_leg_movements:
                grade = 6
                reasoning = "Restricted to wheelchair, unable to stand and walk 1m with help, but able to make some purposeful leg movements"
            else:
                grade = 7
                reasoning = "Restricted to wheelchair or bed, unable to make any purposeful movements of the legs"
    elif uses_bilateral_support:
        grade = 4
        reasoning = "Requires bilateral support to walk 10m"
    elif uses_unilateral_support and not walks_without_aid:
        grade = 3
        reasoning = "Requires unilateral support to walk 10m (stick, single crutch, or holding someone's arm)"
    elif (difficulty_running_stairs or difficulty_walking) and gait_abnormal:
        # Walks without aid but gait is abnormal
        if walks_without_aid:
            grade = 2
            reasoning = "Walks independently (without aid) but gait looks abnormal"
        else:
            # Default to grade 2 if gait is abnormal and they have walking difficulty
            grade = 2
            reasoning = "Walks independently but gait looks abnormal"
    elif difficulty_running_stairs or difficulty_walking:
        grade = 1
        reasoning = "Walking/climbing stairs/running is affected, but gait does not look abnormal"
    else:
        grade = 0
        reasoning = "Walking/climbing stairs/running not affected"
    
    return {
        "grade": grade,
        "reasoning": reasoning,
        "difficulty_running_stairs": difficulty_running_stairs,
        "difficulty_walking": difficulty_walking,
        "gait_abnormal": gait_abnormal,
        "walks_without_aid": walks_without_aid,
        "uses_unilateral_support": uses_unilateral_support,
        "uses_bilateral_support": uses_bilateral_support,
        "uses_wheelchair": uses_wheelchair,
        "uses_afo": uses_afo
    }


def calculate_onls(patient_data: dict) -> dict:
    """
    Calculate the ONLS score from patient data.
    
    Combines all clinical text sources and determines:
    - Arm grade (0-5)
    - Leg grade (0-7)
    - Total ONLS (0-12)
    """
    # Aggregate clinical text from all sources
    clinical_texts = []
    
    # From admission records
    for record in patient_data.get("admission_records", []):
        if isinstance(record, dict):
            for field in ["chief_complaints", "present_illness", "physical_examination",
                          "admission_diagnosis", "discharge_diagnosis"]:
                if record.get(field):
                    clinical_texts.append(str(record[field]))
    
    # From examination reports
    for report in patient_data.get("examination_reports", []):
        if isinstance(report, dict):
            for field in ["exam_findings", "exam_conclusion", "medical_history"]:
                if report.get(field):
                    clinical_texts.append(str(report[field]))
    
    # From diagnostic records
    for diag in patient_data.get("diagnostic_records", []):
        if isinstance(diag, dict):
            if diag.get("diagnosis_name"):
                clinical_texts.append(str(diag["diagnosis_name"]))
    
    combined_text = " | ".join(clinical_texts)
    
    # Calculate arm and leg grades
    arm_result = assess_arm_grade(combined_text)
    leg_result = assess_leg_grade(combined_text)
    
    total_onls = arm_result["grade"] + leg_result["grade"]
    
    return {
        "arm_grade": arm_result["grade"],
        "arm_reasoning": arm_result["reasoning"],
        "arm_details": {
            "has_arm_symptoms": arm_result["has_arm_symptoms"],
            "functions_affected": arm_result["functions_affected"],
            "functions_prevented": arm_result["functions_prevented"]
        },
        "leg_grade": leg_result["grade"],
        "leg_reasoning": leg_result["reasoning"],
        "leg_details": {
            "difficulty_running_stairs": leg_result["difficulty_running_stairs"],
            "difficulty_walking": leg_result["difficulty_walking"],
            "gait_abnormal": leg_result["gait_abnormal"],
            "walks_without_aid": leg_result["walks_without_aid"],
            "uses_unilateral_support": leg_result["uses_unilateral_support"],
            "uses_bilateral_support": leg_result["uses_bilateral_support"],
            "uses_wheelchair": leg_result["uses_wheelchair"],
            "uses_afo": leg_result["uses_afo"]
        },
        "total_onls": total_onls,
        "interpretation": interpret_onls(total_onls)
    }


def interpret_onls(score: int) -> str:
    """Interpret the total ONLS score."""
    if score == 0:
        return "No disability"
    elif score <= 3:
        return "Mild disability"
    elif score <= 6:
        return "Moderate disability"
    elif score <= 9:
        return "Severe disability"
    else:
        return "Very severe/maximum disability"


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Overall Neuropathy Limitations Scale (ONLS) score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()
    
    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Get patient data from EHR
        patient_data = await get_patient_data(manager, args.patient_id)
        
        # Calculate ONLS score
        result = calculate_onls(patient_data)
        
        # Output results
        print("=" * 60)
        print("OVERALL NEUROPATHY LIMITATIONS SCALE (ONLS)")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("--- ARM GRADE (0-5) ---")
        print(f"Score: {result['arm_grade']}")
        print(f"Reasoning: {result['arm_reasoning']}")
        print(f"  - Has arm symptoms: {result['arm_details']['has_arm_symptoms']}")
        print(f"  - Functions affected: {result['arm_details']['functions_affected']}")
        print(f"  - Functions prevented: {result['arm_details']['functions_prevented']}")
        print()
        print("--- LEG GRADE (0-7) ---")
        print(f"Score: {result['leg_grade']}")
        print(f"Reasoning: {result['leg_reasoning']}")
        print(f"  - Difficulty running/climbing stairs: {result['leg_details']['difficulty_running_stairs']}")
        print(f"  - Difficulty walking: {result['leg_details']['difficulty_walking']}")
        print(f"  - Gait abnormal: {result['leg_details']['gait_abnormal']}")
        print(f"  - Walks without aid: {result['leg_details']['walks_without_aid']}")
        print(f"  - Uses unilateral support: {result['leg_details']['uses_unilateral_support']}")
        print(f"  - Uses bilateral support: {result['leg_details']['uses_bilateral_support']}")
        print(f"  - Uses wheelchair: {result['leg_details']['uses_wheelchair']}")
        print(f"  - Uses AFO/braces: {result['leg_details']['uses_afo']}")
        print()
        print("--- TOTAL ONLS SCORE ---")
        print(f"Arm grade ({result['arm_grade']}) + Leg grade ({result['leg_grade']}) = {result['total_onls']}")
        print(f"Interpretation: {result['interpretation']}")
        print("=" * 60)
        print()
        print("Note: Total score ranges from 0 (no disability) to 12 (maximum disability).")
        print("A 1-point change in either subscale represents a clinically meaningful change,")
        print("except for changes between 0 and 1 on the arm scale.")
        
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
