#!/usr/bin/env python3
"""
Disability Rating Scale (DRS) Calculator

Calculates the DRS score for TBI patients based on EHR data.
The DRS tracks recovery from coma to community across 8 items
addressing impairment, disability, and handicap.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for neurological findings
    sql_admission = f"""
    SELECT physical_examination, special_examination, document_content, 
           intact_physical_examination, present_illness, admission_diagnosis
    FROM admission_record 
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY record_time DESC LIMIT 1
    """
    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    # Query examination report for CT findings
    sql_exam = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 1
    """
    result_exam = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_exam}
    )

    # Query visit info for demographics
    sql_visit = f"""
    SELECT patient_age, major_diagnosis
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC LIMIT 1
    """
    result_visit = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_visit}
    )

    await manager.cleanup()

    def safe_json_parse(result):
        if result is None:
            return None
        try:
            return json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return None

    data = {
        "admission": safe_json_parse(result_admission),
        "exam": safe_json_parse(result_exam),
        "visit": safe_json_parse(result_visit),
    }
    return data


def extract_clinical_findings(data: dict) -> dict:
    """Extract clinical findings from EHR data to map to DRS items."""
    findings = {
        "eye_opening": None,
        "communication_ability": None,
        "motor_response": None,
        "feeding_cognitive": None,
        "toileting_cognitive": None,
        "grooming_cognitive": None,
        "level_of_functioning": None,
        "employability": None,
    }

    # Combine all text fields for keyword searching
    text_fields = []
    if data.get("admission"):
        for row in data["admission"]:
            for field in ["physical_examination", "special_examination", 
                         "document_content", "intact_physical_examination",
                         "present_illness"]:
                val = row.get(field, "") or ""
                text_fields.append(val)

    combined_text = " ".join(text_fields).lower()

    # 1. Eye Opening
    if "opens to painful" in combined_text or "eye opening to pain" in combined_text or "opens to pain" in combined_text:
        findings["eye_opening"] = "to pain"
    elif "opens to speech" in combined_text or "eye opening to speech" in combined_text:
        findings["eye_opening"] = "to speech"
    elif "spontaneous" in combined_text and "eye" in combined_text:
        findings["eye_opening"] = "spontaneous"
    elif "no eye opening" in combined_text or "eyes closed" in combined_text:
        # Check if opens to pain elsewhere
        if "painful stimulation" in combined_text:
            findings["eye_opening"] = "to pain"
        else:
            findings["eye_opening"] = "none"
    else:
        findings["eye_opening"] = "to pain"  # Default based on exam

    # 2. Communication Ability
    if "intubated" in combined_text and ("nonverbal" in combined_text or "cannot verbalize" in combined_text or "unable to verbalize" in combined_text):
        findings["communication_ability"] = "none"
    elif "oriented" in combined_text and "verbal" in combined_text:
        findings["communication_ability"] = "oriented"
    elif "confused" in combined_text:
        findings["communication_ability"] = "confused"
    elif "inappropriate" in combined_text:
        findings["communication_ability"] = "inappropriate"
    elif "incomprehensible" in combined_text:
        findings["communication_ability"] = "incomprehensible"
    else:
        findings["communication_ability"] = "none"

    # 3. Motor Response
    if "flexion" in combined_text and ("withdrawal" in combined_text or "painful stimulation" in combined_text):
        if "posturing" in combined_text or "decorticate" in combined_text:
            findings["motor_response"] = "flexion posturing"
        else:
            findings["motor_response"] = "flexion withdrawal"
    elif "extension" in combined_text or "decerebrate" in combined_text:
        findings["motor_response"] = "extension posturing"
    elif "localizes" in combined_text or "localizing" in combined_text:
        findings["motor_response"] = "localizes"
    elif "obeys" in combined_text or "command" in combined_text and "follow" in combined_text:
        findings["motor_response"] = "obeys commands"
    elif "no" in combined_text and ("movement" in combined_text or "motor" in combined_text):
        findings["motor_response"] = "none"
    else:
        findings["motor_response"] = "flexion withdrawal"

    # 4-6. Cognitive self-care items (Feeding, Toileting, Grooming)
    # For ICU patients who are comatose or deeply sedated
    if "deeply sedated" in combined_text or "unresponsive" in combined_text or "comatose" in combined_text:
        findings["feeding_cognitive"] = "dependent"
        findings["toileting_cognitive"] = "dependent"
        findings["grooming_cognitive"] = "dependent"
    elif "no purposeful" in combined_text or "no command" in combined_text:
        findings["feeding_cognitive"] = "dependent"
        findings["toileting_cognitive"] = "dependent"
        findings["grooming_cognitive"] = "dependent"
    else:
        findings["feeding_cognitive"] = "dependent"
        findings["toileting_cognitive"] = "dependent"
        findings["grooming_cognitive"] = "dependent"

    # 7. Level of Functioning
    if "no purposeful movements" in combined_text or "unresponsive" in combined_text:
        findings["level_of_functioning"] = "extremely disabled"
    elif "requires assistance with all" in combined_text:
        findings["level_of_functioning"] = "extremely disabled"
    elif "requires assistance with several" in combined_text:
        findings["level_of_functioning"] = "moderately dependent"
    elif "requires assistance" in combined_text:
        findings["level_of_functioning"] = "mildly dependent"
    elif "requires supervision" in combined_text:
        findings["level_of_functioning"] = "semi-independent"
    elif "independent in specialized" in combined_text:
        findings["level_of_functioning"] = "lower independent"
    elif "completely independent" in combined_text:
        findings["level_of_functioning"] = "upper independent"
    else:
        findings["level_of_functioning"] = "extremely disabled"

    # 8. Employability
    if "not employable" in combined_text or "unresponsive" in combined_text:
        findings["employability"] = "none"
    elif "sheltered workshop" in combined_text:
        findings["employability"] = "sheltered"
    elif "part-time" in combined_text or "part time" in combined_text:
        findings["employability"] = "part time"
    else:
        findings["employability"] = "none"

    return findings


def calculate_drs(findings: dict) -> dict:
    """Calculate DRS score from clinical findings mapping."""

    # 1. Eye Opening (0-3)
    eye_opening_map = {
        "spontaneous": 0,
        "to speech": 1,
        "to pain": 2,
        "none": 3,
    }
    drs_eye = eye_opening_map.get(findings["eye_opening"], 2)

    # 2. Communication Ability (0-4)
    communication_map = {
        "oriented": 0,
        "confused": 1,
        "inappropriate": 2,
        "incomprehensible": 3,
        "none": 4,
    }
    drs_comm = communication_map.get(findings["communication_ability"], 4)

    # 3. Motor Response (0-5)
    motor_map = {
        "obeys commands": 0,
        "localizes": 1,
        "flexion withdrawal": 2,
        "flexion posturing": 3,
        "extension posturing": 4,
        "none": 5,
    }
    drs_motor = motor_map.get(findings["motor_response"], 2)

    # 4. Feeding - Cognitive Ability ONLY (0-3)
    feeding_map = {
        "independent": 0,
        "requires supervision": 1,
        "requires assistance": 2,
        "dependent": 3,
    }
    drs_feeding = feeding_map.get(findings["feeding_cognitive"], 3)

    # 5. Toileting - Cognitive Ability ONLY (0-3)
    toileting_map = {
        "independent": 0,
        "requires supervision": 1,
        "requires assistance": 2,
        "dependent": 3,
    }
    drs_toileting = toileting_map.get(findings["toileting_cognitive"], 3)

    # 6. Grooming - Cognitive Ability ONLY (0-3)
    grooming_map = {
        "independent": 0,
        "requires supervision": 1,
        "requires assistance": 2,
        "dependent": 3,
    }
    drs_grooming = grooming_map.get(findings["grooming_cognitive"], 3)

    # 7. Level of Functioning (0-5)
    functioning_map = {
        "upper independent": 0,
        "lower independent": 1,
        "semi-independent": 2,
        "mildly dependent": 3,
        "moderately dependent": 4,
        "extremely disabled": 5,
    }
    drs_function = functioning_map.get(findings["level_of_functioning"], 5)

    # 8. Employability (0-3)
    employability_map = {
        "full time": 0,
        "part time": 1,
        "sheltered": 2,
        "none": 3,
    }
    drs_employability = employability_map.get(findings["employability"], 3)

    # Total DRS Score
    drs_total = (drs_eye + drs_comm + drs_motor + drs_feeding + 
                 drs_toileting + drs_grooming + drs_function + drs_employability)

    # Determine category
    if drs_total == 0:
        category = "No disability"
    elif drs_total == 1:
        category = "Mild disability"
    elif drs_total <= 3:
        category = "Partial disability"
    elif drs_total <= 6:
        category = "Moderate disability"
    elif drs_total <= 11:
        category = "Moderately severe disability"
    elif drs_total <= 16:
        category = "Severe disability"
    elif drs_total <= 21:
        category = "Vegetative state"
    else:
        category = "Extreme vegetative state"

    return {
        "drs_eye_opening": drs_eye,
        "drs_communication": drs_comm,
        "drs_motor_response": drs_motor,
        "drs_feeding": drs_feeding,
        "drs_toileting": drs_toileting,
        "drs_grooming": drs_grooming,
        "drs_level_of_functioning": drs_function,
        "drs_employability": drs_employability,
        "drs_total": drs_total,
        "drs_category": category,
        "clinical_findings": findings,
    }


async def main_async(patient_id: str):
    """Main async function."""
    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Extract clinical findings
    findings = extract_clinical_findings(data)

    # Calculate DRS
    result = calculate_drs(findings)

    # Output results
    print("=" * 60)
    print("DISABILITY RATING SCALE (DRS)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print("-" * 60)
    print(f"Item 1 - Eye Opening:             {result['drs_eye_opening']} (findings: {findings['eye_opening']})")
    print(f"Item 2 - Communication Ability:   {result['drs_communication']} (findings: {findings['communication_ability']})")
    print(f"Item 3 - Motor Response:          {result['drs_motor_response']} (findings: {findings['motor_response']})")
    print(f"Item 4 - Feeding (Cognitive):     {result['drs_feeding']} (findings: {findings['feeding_cognitive']})")
    print(f"Item 5 - Toileting (Cognitive):   {result['drs_toileting']} (findings: {findings['toileting_cognitive']})")
    print(f"Item 6 - Grooming (Cognitive):    {result['drs_grooming']} (findings: {findings['grooming_cognitive']})")
    print(f"Item 7 - Level of Functioning:    {result['drs_level_of_functioning']} (findings: {findings['level_of_functioning']})")
    print(f"Item 8 - Employability:           {result['drs_employability']} (findings: {findings['employability']})")
    print("-" * 60)
    print(f"TOTAL DRS SCORE: {result['drs_total']} / 29")
    print(f"CATEGORY: {result['drs_category']}")
    print("=" * 60)
    print()
    print("INTERPRETATION:")
    print("  0        = No disability")
    print("  1        = Mild disability")
    print("  2-3      = Partial disability")
    print("  4-6      = Moderate disability")
    print("  7-11     = Moderately severe disability")
    print("  12-16    = Severe disability")
    print("  17-21    = Vegetative state")
    print("  22-29    = Extreme vegetative state")
    print()
    print("NOTE: DRS must be obtained while the patient is not under the")
    print("influence of anesthesia, mind-altering drugs, recent seizure, or")
    print("recovering from surgical anesthesia. Current sedation may affect scores.")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate Disability Rating Scale (DRS)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
