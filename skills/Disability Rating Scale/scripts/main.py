#!/usr/bin/env python3
"""
Disability Rating Scale (DRS) Calculator

Calculates the DRS score for a traumatic brain injury patient based on
clinical findings extracted from the EHR database.

DRS tracks recovery from coma to community across 8 items:
1. Eye Opening (0-3)
2. Communication Ability (0-4)
3. Motor Response (0-5)
4. Feeding - Cognitive Ability (0-3)
5. Toileting - Cognitive Ability (0-3)
6. Grooming - Cognitive Ability (0-3)
7. Level of Functioning (0-5)
8. Employability (0-3)

Total score range: 0 (no disability) to 29 (extreme vegetative state)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool result into a list of row dicts.

    The SQL executor returns results in format:
    [{"sql_id": 0, "result": [{col1: val1, ...}, ...]}, ...]
    or as a string containing such JSON.
    """
    if result is None:
        return []

    # If string, try JSON decode
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    # If it's a list, take the first element (the query result wrapper)
    if isinstance(result, list):
        if len(result) == 0:
            return []
        result = result[0]

    # Now result should be a dict like {"sql_id": 0, "result": [...]}
    if isinstance(result, dict):
        # Navigate to the 'result' key which contains the row data
        rows = result.get("result", result)
        if isinstance(rows, str):
            try:
                rows = json.loads(rows)
            except json.JSONDecodeError:
                return []
        if isinstance(rows, list):
            return rows
        if isinstance(rows, dict):
            return [rows]

    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant patient data from EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for physical examination findings
    sql_admission = f"""
    SELECT physical_examination, special_examination, intact_physical_examination,
           admission_diagnosis, present_illness, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY record_time DESC
    LIMIT 1
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    # Query visit_inpatient for discharge status
    sql_visit = f"""
    SELECT major_diagnosis, discharge_time, current_dept_name
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC
    LIMIT 1
    """

    result_visit = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_visit}
    )

    await manager.cleanup()

    # Parse results using robust parser
    admission_rows = parse_mcp_result(result_admission)
    visit_rows = parse_mcp_result(result_visit)

    data = {
        "admission": admission_rows[0] if admission_rows else None,
        "visit": visit_rows[0] if visit_rows else None
    }

    return data


def extract_clinical_findings(data: dict) -> dict:
    """Extract relevant clinical findings from EHR data for DRS scoring."""
    findings = {
        "eye_opening": "unknown",
        "communication": "unknown",
        "motor_response": "unknown",
        "feeding_cognitive": "unknown",
        "toileting_cognitive": "unknown",
        "grooming_cognitive": "unknown",
        "level_of_functioning": "unknown",
        "employability": "unknown"
    }

    # Combine all text fields for parsing
    text_sources = []
    if data.get("admission"):
        for key in ["physical_examination", "special_examination",
                     "intact_physical_examination", "document_content",
                     "present_illness", "admission_diagnosis"]:
            val = data["admission"].get(key, "")
            if val:
                text_sources.append(str(val))

    combined_text = " ".join(text_sources).lower()

    # If no text available, log warning
    if not combined_text:
        print("[WARNING] No clinical text found for DRS scoring. Results will use defaults.")

    # 1. Eye Opening
    # Look for positive eye opening indicators in the full text (current/recovery state)
    has_eye_opening = bool(re.search(r'opens? eyes|arousable|intermittently.*opens?', combined_text))
    has_no_spontaneous = bool(re.search(r'no spontaneous eye opening', combined_text))
    has_no_eye_opening = bool(re.search(r'no eye opening|eyes? (do not|don\'t|never) open|never opens', combined_text))
    
    if has_eye_opening:
        # Patient can open eyes - determine the level
        if re.search(r'spontaneous.*eye|eye.*spontaneous', combined_text) and not has_no_spontaneous:
            findings["eye_opening"] = "spontaneous"
        elif re.search(r'opens? to speech|eye opening to speech|to verbal|opens? to voice', combined_text):
            findings["eye_opening"] = "to speech"
        elif re.search(r'opens? to painful|eye opening to pain|opens? to pain', combined_text):
            findings["eye_opening"] = "to pain"
        else:
            # Opens eyes with stimulation (arousable) but exact level not specified
            findings["eye_opening"] = "to speech"
    elif has_no_eye_opening:
        findings["eye_opening"] = "none"
    elif has_no_spontaneous:
        # Has no spontaneous eye opening but may open to stimulation
        findings["eye_opening"] = "to pain"
    elif re.search(r'opens? to painful|eye opening to pain|opens? to pain', combined_text):
        findings["eye_opening"] = "to pain"
    elif re.search(r'opens? to speech|eye opening to speech|to verbal|opens? to voice', combined_text):
        findings["eye_opening"] = "to speech"
    elif re.search(r'spontaneous.*eye|eye.*spontaneous', combined_text):
        findings["eye_opening"] = "spontaneous"
    elif re.search(r'eyes? closed.*painful', combined_text):
        findings["eye_opening"] = "to pain"

    # 2. Communication Ability
    # Check for functional communication status (recovery state)
    if re.search(r'confused', combined_text) and not re.search(r'nonverbal|no verbal|cannot verbalize|not verbaliz|intubated', combined_text.split('confused')[0] if 'confused' in combined_text else ''):
        # Confused but able to communicate
        findings["communication"] = "confused"
    elif re.search(r'nonverbal|no verbal|cannot verbalize|not verbaliz', combined_text):
        # Intubated patients who cannot speak - assess neurologic communication ability
        # But check if they can communicate in any form (writing, gestures)
        if re.search(r'follows?.*commands?|able to communicate|can follow', combined_text):
            findings["communication"] = "inappropriate"
        else:
            findings["communication"] = "none"
    elif re.search(r'incomprehensible', combined_text):
        findings["communication"] = "incomprehensible"
    elif re.search(r'inappropriate', combined_text):
        findings["communication"] = "inappropriate"
    elif re.search(r'confused', combined_text):
        findings["communication"] = "confused"
    elif re.search(r'oriented', combined_text) and re.search(r'verbal|speak', combined_text):
        findings["communication"] = "oriented"

    # 3. Motor Response
    # Check for obeys commands FIRST, but only if not negated
    if re.search(r'extension posturing|decerebrate', combined_text):
        findings["motor_response"] = "extension posturing"
    elif re.search(r'flexion posturing|decorticate', combined_text):
        findings["motor_response"] = "flexion posturing"
    elif re.search(r'flexion (to|with|and).*pain|flexion.*painful|flexion withdrawal', combined_text):
        findings["motor_response"] = "flexion withdrawal"
    elif re.search(r'localizes|localizing', combined_text):
        findings["motor_response"] = "localizes"
    elif (re.search(r'obeys? commands?|command following|follows? commands?', combined_text)
          and not re.search(r'does not follow|doesn\'t follow|not follow|no command following|cannot follow|unable to follow|inconsistently follows', combined_text)):
        findings["motor_response"] = "obeys commands"
    elif re.search(r'no (purposeful |motor )?movement|no motor|flaccid', combined_text):
        findings["motor_response"] = "none"
    elif re.search(r'flexion.*stimulation|upper extremities.*flexion', combined_text):
        findings["motor_response"] = "flexion withdrawal"
    # Check for withdrawal to pain (most common in obtunded patients)
    if findings["motor_response"] == "unknown" and re.search(r'withdraws? to (deep )?(noxious|painful|pain|stimulation)|withdrawal to (deep )?(pain|stimulation)', combined_text):
        findings["motor_response"] = "flexion withdrawal"

    # 4-6. Self-care items (Cognitive Ability)
    # Check for specific self-care levels first (recovery state)
    if re.search(r'partial assistance.*feeding|feeding.*partial assistance|assistance with eating', combined_text):
        findings["feeding_cognitive"] = "requires assistance"
    elif re.search(r'supervision.*feeding|feeding.*supervision', combined_text):
        findings["feeding_cognitive"] = "requires supervision"
    elif re.search(r'independent.*feeding|feeding.*independent|feeds? self', combined_text):
        findings["feeding_cognitive"] = "independent"
    
    if re.search(r'partial assistance.*toileting|toileting.*partial assistance|assistance with toileting', combined_text):
        findings["toileting_cognitive"] = "requires assistance"
    elif re.search(r'supervision.*toileting|toileting.*supervision', combined_text):
        findings["toileting_cognitive"] = "requires supervision"
    elif re.search(r'independent.*toileting|toileting.*independent', combined_text):
        findings["toileting_cognitive"] = "independent"
    
    if re.search(r'partial assistance.*grooming|grooming.*partial assistance|assistance with.*bathing|assistance with.*grooming', combined_text):
        findings["grooming_cognitive"] = "requires assistance"
    elif re.search(r'supervision.*grooming|grooming.*supervision', combined_text):
        findings["grooming_cognitive"] = "requires supervision"
    elif re.search(r'independent.*grooming|grooming.*independent', combined_text):
        findings["grooming_cognitive"] = "independent"
    
    # For acute ICU patients who are comatose/deeply sedated, these are all dependent
    # (only apply if not already set from above)
    if findings["feeding_cognitive"] == "unknown" and re.search(r'deeply sedated|coma|unresponsive|intubated.*no command|no command.*intubated', combined_text):
        findings["feeding_cognitive"] = "dependent"
    if findings["toileting_cognitive"] == "unknown" and re.search(r'deeply sedated|coma|unresponsive|intubated.*no command|no command.*intubated', combined_text):
        findings["toileting_cognitive"] = "dependent"
    if findings["grooming_cognitive"] == "unknown" and re.search(r'deeply sedated|coma|unresponsive|intubated.*no command|no command.*intubated', combined_text):
        findings["grooming_cognitive"] = "dependent"

    # 7. Level of Functioning
    # Check for recovery state descriptions first
    if re.search(r'extremely disabled|not conscious|constant nursing care', combined_text) and not re.search(r'does not require constant nursing', combined_text):
        findings["level_of_functioning"] = "extremely disabled"
    elif re.search(r'markedly dependent|assistance for all activities|requires assistance for all', combined_text):
        findings["level_of_functioning"] = "markedly dependent"
    elif re.search(r'moderately dependent|moderate.*assistance|another person for ambulation|needs moderate overall', combined_text):
        findings["level_of_functioning"] = "moderately dependent"
    elif re.search(r'mildly dependent|limited assistance|mildly dependent', combined_text):
        findings["level_of_functioning"] = "mildly dependent"
    elif re.search(r'independent in modified environment|modified environment', combined_text):
        findings["level_of_functioning"] = "independent in modified environment"
    elif re.search(r'completely independent', combined_text):
        findings["level_of_functioning"] = "completely independent"
    # Fallback for acute ICU states
    elif re.search(r'totally dependent|deeply sedated.*no command|no command following', combined_text):
        findings["level_of_functioning"] = "extremely disabled"
    elif re.search(r'intubated.*painful stimulation only|painful stimulation only.*intubated', combined_text):
        findings["level_of_functioning"] = "extremely disabled"
    elif re.search(r'no purposeful|unresponsive', combined_text):
        findings["level_of_functioning"] = "extremely disabled"

    # 8. Employability
    if findings["level_of_functioning"] in ["extremely disabled", "markedly dependent"]:
        findings["employability"] = "not employable"
    elif re.search(r'not employable', combined_text):
        findings["employability"] = "not employable"
    elif re.search(r'sheltered', combined_text):
        findings["employability"] = "sheltered"
    elif re.search(r'competitive.*restricted|restricted.*competitive', combined_text):
        findings["employability"] = "selected jobs"

    return findings


def calculate_drs(findings: dict) -> dict:
    """Calculate DRS score from extracted clinical findings."""

    # 1. Eye Opening (0-3)
    eye_opening_map = {
        "spontaneous": 0,
        "to speech": 1,
        "to pain": 2,
        "none": 3
    }
    drs_eye = eye_opening_map.get(findings["eye_opening"], 2)  # Default to pain if unknown

    # 2. Communication Ability (0-4)
    communication_map = {
        "oriented": 0,
        "confused": 1,
        "inappropriate": 2,
        "incomprehensible": 3,
        "none": 4,
        "none_intubated": 4  # Intubated with no communication = none
    }
    drs_comm = communication_map.get(findings["communication"], 4)

    # 3. Motor Response (0-5)
    motor_map = {
        "obeys commands": 0,
        "localizes": 1,
        "flexion withdrawal": 2,
        "flexion posturing": 3,
        "extension posturing": 4,
        "none": 5
    }
    drs_motor = motor_map.get(findings["motor_response"], 5)

    # 4. Feeding - Cognitive Ability (0-3)
    feeding_map = {
        "independent": 0,
        "requires supervision": 1,
        "requires assistance": 2,
        "dependent": 3
    }
    drs_feeding = feeding_map.get(findings["feeding_cognitive"], 3)

    # 5. Toileting - Cognitive Ability (0-3)
    toileting_map = {
        "independent": 0,
        "requires supervision": 1,
        "requires assistance": 2,
        "dependent": 3
    }
    drs_toileting = toileting_map.get(findings["toileting_cognitive"], 3)

    # 6. Grooming - Cognitive Ability (0-3)
    grooming_map = {
        "independent": 0,
        "requires supervision": 1,
        "requires assistance": 2,
        "dependent": 3
    }
    drs_grooming = grooming_map.get(findings["grooming_cognitive"], 3)

    # 7. Level of Functioning (0-5)
    functioning_map = {
        "completely independent": 0,
        "independent in modified environment": 1,
        "mildly dependent": 2,
        "moderately dependent": 3,
        "markedly dependent": 4,
        "extremely disabled": 5
    }
    drs_functioning = functioning_map.get(findings["level_of_functioning"], 5)

    # 8. Employability (0-3)
    employability_map = {
        "not restricted": 0,
        "selected jobs": 1,
        "sheltered": 2,
        "not employable": 3
    }
    drs_employability = employability_map.get(findings["employability"], 3)

    # Total
    drs_total = (drs_eye + drs_comm + drs_motor + drs_feeding +
                 drs_toileting + drs_grooming + drs_functioning + drs_employability)

    # Interpretation
    if drs_total == 0:
        category = "No disability"
    elif drs_total == 1:
        category = "Mild"
    elif drs_total <= 3:
        category = "Partial"
    elif drs_total <= 6:
        category = "Moderate"
    elif drs_total <= 11:
        category = "Moderately severe"
    elif drs_total <= 16:
        category = "Severe"
    elif drs_total <= 21:
        category = "Extremely severe"
    elif drs_total <= 24:
        category = "Vegetative state"
    else:
        category = "Extreme vegetative state"

    return {
        "items": {
            "eye_opening": {"score": drs_eye, "finding": findings["eye_opening"]},
            "communication": {"score": drs_comm, "finding": findings["communication"]},
            "motor_response": {"score": drs_motor, "finding": findings["motor_response"]},
            "feeding_cognitive": {"score": drs_feeding, "finding": findings["feeding_cognitive"]},
            "toileting_cognitive": {"score": drs_toileting, "finding": findings["toileting_cognitive"]},
            "grooming_cognitive": {"score": drs_grooming, "finding": findings["grooming_cognitive"]},
            "level_of_functioning": {"score": drs_functioning, "finding": findings["level_of_functioning"]},
            "employability": {"score": drs_employability, "finding": findings["employability"]}
        },
        "total_score": drs_total,
        "category": category
    }


async def main_async(patient_id: str):
    """Main async function to calculate DRS for a patient."""
    # Fetch patient data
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
    print("Item Scores:")
    for item_name, item_data in result["items"].items():
        print(f"  {item_name}: {item_data['score']} (finding: {item_data['finding']})")
    print("-" * 60)
    print(f"Total DRS Score: {result['total_score']}")
    print(f"Category: {result['category']}")
    print("=" * 60)
    print()
    print("Interpretation Reference:")
    print("  0       = No disability")
    print("  1       = Mild")
    print("  2-3     = Partial")
    print("  4-6     = Moderate")
    print("  7-11    = Moderately severe")
    print("  12-16   = Severe")
    print("  17-21   = Extremely severe")
    print("  22-24   = Vegetative state")
    print("  25-29   = Extreme vegetative state")
    print()
    print("Note: DRS should be interpreted with caution in patients")
    print("under the influence of sedation, anesthesia, or recent seizure.")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Disability Rating Scale (DRS) for a TBI patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
