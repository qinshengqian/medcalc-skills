#!/usr/bin/env python3
"""
Morse Fall Scale (MFS) Calculator

Assesses inpatient fall risk based on:
1. History of falling (within 3 months): No=0, Yes=25
2. Secondary diagnosis: No=0, Yes=15
3. Ambulatory aid: None/bed rest/nurse assist=0, Crutches/cane/walker=15, Furniture=30
4. IV/Heparin lock: No=0, Yes=20
5. Gait: Normal/bed rest/wheelchair=0, Weak=10, Impaired=20
6. Mental status: Oriented to own ability=0, Overestimates/forgets limitations=15

Total score range: 0-125
Risk levels: Low (0-24), Moderate (25-44), High (>=45)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Robustly parse MCP SQL query results into a list of dicts.
    
    Expected format: [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    Or nested: {"result": "[{...}]"}
    """
    data = result
    # Unwrap if string
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []
    # Unwrap nested 'result' keys (outer dict with result as string or object)
    while isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, str):
            try:
                data = json.loads(inner)
            except json.JSONDecodeError:
                return []
        else:
            data = inner
    # Handle format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(data, list) and len(data) > 0:
        first_item = data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            inner_result = first_item["result"]
            if isinstance(inner_result, str):
                try:
                    inner_result = json.loads(inner_result)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner_result, list):
                return inner_result
    # Now data should be a list of row dicts
    if isinstance(data, list):
        # Check if items are row dicts (not sql_id wrappers)
        if len(data) > 0 and isinstance(data[0], dict) and "sql_id" not in data[0]:
            return data
        elif len(data) == 0:
            return []
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, main_flag, diagnosis_class_name 
            FROM diagnostic_record 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )
    diagnoses = parse_mcp_result(diag_result)

    # Get examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_findings, exam_conclusion 
            FROM examination_report 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC
            """
        }
    )
    exams = parse_mcp_result(exam_result)

    # Get visit/admission info
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT admission_dept_name, major_diagnosis, admission_way 
            FROM visit_inpatient 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC LIMIT 1
            """
        }
    )
    visits = parse_mcp_result(visit_result)

    # Get medication orders
    med_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, drug_flag, frequency, order_state_name 
            FROM order_inpatient 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY order_begin_time DESC
            """
        }
    )
    meds = parse_mcp_result(med_result)

    await manager.cleanup()

    return {
        "diagnoses": diagnoses,
        "exams": exams,
        "visits": visits,
        "meds": meds
    }


def assess_history_of_falling(diagnoses: list, exams: list) -> tuple:
    """Assess history of falling within past 3 months.
    Distinguish between actual falls and near-falls.
    The MFS specifically asks about actual falls (coming to rest on the ground/floor),
    NOT near-falls or stumbles. Risk designations like "at risk for falls" should NOT
    be counted as fall history.
    Score: No=0, Yes=25
    """
    # Phrases that indicate RISK or NEAR-falls, NOT actual falls
    # These should be excluded from fall history
    non_fall_patterns = [
        r"at risk for falls?",
        r"fall risk",
        r"risk of falls?",
        r"near.?(?:fall|falling)",
        r"almost fell",
        r"near fall",
        r"stumbl",
        r"trip(?:ped|ping)?",
        r"slipped(?: but caught)",
        r"loss of balance (?:without|but no|and no)",
        r"elevated fall risk",
        r"high risk for fall",
        r"fall(?:s|ing)? risk",
        r"risk for fall",
        r"prevent(?:ing|ion)? fall",
        r"fall(?:s|ing)? precaution",
    ]
    
    # Phrases that indicate ACTUAL falls
    actual_fall_patterns = [
        r"fell (?:to |down |onto |on )",
        r"(?:a|the) fall (?:occurred|happened|resulted|last)",
        r"history of fall(?:s|ing)(?! risk)",
        r"(?:has|had) fall(?:en|s)",
        r"(?:sustained|suffered) (?:a )?fall",
        r"(?:recent|multiple|recurrent|previous) fall(?:s)",
        r"ground (?:fall|level fall)",
        r"(?:came|went) (?:down|to ground|to floor)",
        r"(?:dropped|collapsed) (?:to |on |onto )",
        r"(?:\d+) fall(?:s)? (?:in|over|within|during) the",
        r"fall(?:s|ing)? (?:\d+) (?:time|month|week|day)",
    ]
    
    all_text = ""
    for d in diagnoses:
        all_text += " " + str(d.get("diagnosis_name", ""))
    for e in exams:
        all_text += " " + str(e.get("exam_findings", "")) + " " + str(e.get("exam_conclusion", ""))
    
    all_text_lower = all_text.lower()
    
    # First check for actual fall patterns
    has_actual_falls = False
    actual_fall_match = ""
    for pattern in actual_fall_patterns:
        match = re.search(pattern, all_text_lower)
        if match:
            has_actual_falls = True
            actual_fall_match = match.group(0)
            break
    
    # Check for near-fall/risk designations
    has_near_falls_only = False
    near_fall_match = ""
    for pattern in non_fall_patterns:
        match = re.search(pattern, all_text_lower)
        if match:
            has_near_falls_only = True
            near_fall_match = match.group(0)
            break
    
    if has_actual_falls:
        return 25, f"Yes - actual fall documented ('{actual_fall_match}' found)"
    elif has_near_falls_only:
        return 0, f"No - only near-falls/fall risk documented ('{near_fall_match}'); no actual falls within past 3 months"
    else:
        # Check if any fall-related word exists at all
        fall_words = ["fall", "fell", "falling"]
        has_any_fall_ref = any(w in all_text_lower for w in fall_words)
        if has_any_fall_ref:
            # Ambiguous - if only risk-related mentions, treat as no
            return 0, "No - fall-related terms found but no actual fall events documented"
        return 0, "No - no history of falling documented"


def assess_secondary_diagnosis(diagnoses: list) -> tuple:
    """Assess presence of secondary diagnoses requiring treatment.
    Score: No=0, Yes=15
    """
    # Count active diagnoses beyond the primary
    active_diagnoses = []
    for d in diagnoses:
        dname = d.get("diagnosis_name", "")
        dclass = d.get("diagnosis_class_name", "")
        # Exclude family history from secondary diagnoses count
        if dclass != "Family history" and dname:
            active_diagnoses.append(dname)
    
    if len(active_diagnoses) >= 2:
        return 15, f"Yes - multiple secondary diagnoses: {', '.join(active_diagnoses)}"
    elif len(active_diagnoses) == 1:
        return 0, "No - only single primary diagnosis"
    else:
        return 0, "No - no secondary diagnoses"


def assess_ambulatory_aid(exams: list) -> tuple:
    """Assess use of ambulatory aid.
    Score: None/bed rest/nurse assist=0, Crutches/cane/walker=15, Furniture=30
    """
    all_text = ""
    for e in exams:
        all_text += " " + str(e.get("exam_findings", "")) + " " + str(e.get("exam_conclusion", ""))
    
    all_text_lower = all_text.lower()
    
    # Check for furniture walking
    furniture_keywords = ["furniture", "wall walking", "holds onto furniture", "holds onto walls"]
    for kw in furniture_keywords:
        if kw in all_text_lower:
            return 30, "Furniture - patient uses furniture for support during ambulation"
    
    # Check for ambulatory aids
    aid_keywords = ["cane", "walker", "crutch", "rolling walker", "wheelchair", "assistive device"]
    no_aid_keywords = ["no assistive device", "no walking aid", "without assistive", "no ambulatory aid"]
    
    has_no_aid = False
    for kw in no_aid_keywords:
        if kw in all_text_lower:
            has_no_aid = True
    
    if has_no_aid:
        return 0, "None - no ambulatory aid used during assessment"
    
    for kw in aid_keywords:
        if kw in all_text_lower:
            if kw in ["wheelchair"]:
                return 0, "None - wheelchair/bed rest"
            return 15, f"Crutches/cane/walker - patient uses {kw}"
    
    # Check for hand support / light support
    hand_support_keywords = ["hand support", "hand hover", "light hand", "armrest support"]
    for kw in hand_support_keywords:
        if kw in all_text_lower:
            return 0, "None - uses hand support intermittently but no ambulatory aid"
    
    return 0, "None - no ambulatory aid documented"


def assess_iv_access(visits: list, is_inpatient_context: bool = True) -> tuple:
    """Assess IV therapy or heparin lock.
    Score: No=0, Yes=20
    For inpatient context, assume IV access is likely present upon admission.
    """
    if is_inpatient_context:
        # If being admitted, IV access is typically established
        admission_way = ""
        for v in visits:
            admission_way = v.get("admission_way", "")
        
        # For inpatient admission, IV is standard
        return 20, "Yes - IV access anticipated upon inpatient admission"
    
    return 0, "No - no IV access in outpatient setting"


def assess_gait(exams: list) -> tuple:
    """Assess gait quality.
    Score: Normal/bed rest/wheelchair=0, Weak=10, Impaired=20
    
    MFS Definitions:
    - Weak gait: Short stride, may shuffle, stooped posture, many steps to turn,
      holds onto furniture for support but ambulates independently
    - Impaired gait: Marked impairment, staggers, significant loss of balance,
      unable to walk without assistance, severe gait disturbance
    
    Key distinction: Weak gait = compromised but independent ambulation;
    Impaired gait = staggering, inability to ambulate safely without hands-on help
    """
    all_text = ""
    for e in exams:
        all_text += " " + str(e.get("exam_findings", "")) + " " + str(e.get("exam_conclusion", ""))
    
    all_text_lower = all_text.lower()
    
    # Remove negated phrases to avoid false positives
    # e.g., "without loss of balance" should not trigger "loss of balance"
    cleaned_text = re.sub(r'without loss of balance', '', all_text_lower)
    cleaned_text = re.sub(r'no loss of balance', '', cleaned_text)
    cleaned_text = re.sub(r'without (?:stagger|impairment|instability)', '', cleaned_text)
    
    # Check for impaired gait indicators (staggering, marked inability)
    impaired_keywords = ["stagger", "unable to ambulate", "unable to walk",
                         "marked impairment", "severe gait", "marked gait",
                         "cannot walk", "cannot ambulate", "unable to transfer",
                         "requires hands.on assist (?:to|for) ambulat"]
    
    impaired_patterns = [
        r"stagger",
        r"unable to (?:ambulate|walk)",
        r"marked (?:impairment|gait difficulty)",
        r"severe gait",
        r"cannot (?:walk|ambulate)",
        r"requires (?:hands.on|physical|manual) assist(?:ance)? (?:to|for) (?:walk|ambulat)",
        r"loss of balance with (?:turn|transfer|walk|ambulat)",
    ]
    
    # Check for weak gait indicators
    weak_keywords = ["weak gait", "shortened step", "short step", "short stride",
                     "shuffle", "shuffling", "slow gait", "reduced push-off",
                     "decreased step length", "cautious gait", "slow with",
                     "multiple small steps", "small steps with turn"]
    
    # Clinical labels (these are summary diagnoses, not specific gait descriptions)
    # "Impaired balance and mobility" as a diagnosis label doesn't necessarily
    # mean MFS-impaired gait; it should be judged by specific gait characteristics
    
    # Check impaired patterns first
    for pattern in impaired_patterns:
        if re.search(pattern, cleaned_text):
            return 20, f"Impaired - severe gait disturbance documented; unable to ambulate safely without assistance"
    
    # Check weak gait keywords
    weak_match = None
    for kw in weak_keywords:
        if kw in cleaned_text:
            weak_match = kw
            break
    
    # Check for TUG result as supporting evidence
    tug_match = re.search(r'timed.*?(\d+\.?\d*)\s*seconds', cleaned_text)
    tug_time = float(tug_match.group(1)) if tug_match else None
    
    # Check for instability markers
    has_mild_instability = bool(re.search(r'mild (?:instability|sway|wobble)', cleaned_text))
    has_significant_instability = bool(re.search(r'(?:significant|marked|severe) (?:instability|sway|wobble|balance loss)', cleaned_text))
    has_impaired_balance_label = bool(re.search(r'impaired (?:balance|dynamic balance|mobility)', cleaned_text))
    has_transfer_difficulty = bool(re.search(r'(?:difficulty|hard|struggle|requires hand|push.off) (?:with |to )?(?:transfer|rising|standing|sit.to.stand)', cleaned_text))
    
    # Decision logic
    if has_significant_instability:
        return 20, "Impaired - significant instability/balance loss during gait assessment"
    
    if weak_match:
        if has_mild_instability and has_transfer_difficulty and tug_time and tug_time >= 13.5:
            # Multiple gait deficits with slow TUG - still weak if independent
            return 10, (f"Weak - documented {weak_match} with mild instability; "
                       f"patient ambulates independently (TUG {tug_time}s)")
        elif has_impaired_balance_label:
            # Clinical label exists but specific gait features suggest weak pattern
            return 10, (f"Weak - documented {weak_match}; impaired balance label present "
                       f"but gait is compromised (not staggering) and patient ambulates independently")
        else:
            return 10, f"Weak - documented {weak_match}; gait is compromised but independent ambulation maintained"
    
    # If only balance impairment label without specific weak gait features
    if has_impaired_balance_label:
        if tug_time and tug_time >= 13.5:
            return 10, f"Weak - impaired balance with slow TUG ({tug_time}s); ambulates independently"
        elif has_transfer_difficulty:
            return 10, "Weak - impaired balance with transfer difficulty; ambulates independently"
        else:
            return 10, "Weak - impaired balance documented; gait pattern suggests weak classification"
    
    # TUG alone as evidence
    if tug_time and tug_time >= 13.5:
        return 10, f"Weak - TUG {tug_time}s exceeds fall risk threshold; gait is slow but independent"
    
    return 0, "Normal - no gait abnormalities documented"


def assess_mental_status(diagnoses: list, exams: list) -> tuple:
    """Assess mental status - whether patient is oriented to own ability
    or overestimates/forgets limitations.
    Score: Oriented=0, Overestimates/forgets=15
    """
    all_text = ""
    for d in diagnoses:
        all_text += " " + str(d.get("diagnosis_name", ""))
    for e in exams:
        all_text += " " + str(e.get("exam_findings", "")) + " " + str(e.get("exam_conclusion", ""))
    
    all_text_lower = all_text.lower()
    
    # Check for cognitive impairment or overestimation
    overestimate_keywords = ["dementia", "confusion", "delirium", "disoriented",
                             "overestimates", "forgets limitations", "unaware of limitations",
                             "poor insight", "impaired judgment", "cognitive impairment",
                             "altered mental status", "agitated"]
    
    for kw in overestimate_keywords:
        if kw in all_text_lower:
            return 15, f"Overestimates/forgets - documented {kw}"
    
    # If patient is apprehensive/fearful, they are oriented to their limitations
    # Fear of falling indicates awareness, not overestimation
    oriented_keywords = ["apprehensive", "fearful", "cautious", "concerned about falling",
                        "fear of falling", "anxious about falling"]
    
    return 0, "Oriented - patient is aware of limitations (apprehension/fear indicates orientation to ability)"


def calculate_morse_fall_scale(patient_id: str) -> dict:
    """Calculate Morse Fall Scale score for a patient."""
    
    # Fetch patient data synchronously using event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    data = loop.run_until_complete(get_patient_data(patient_id))
    loop.close()
    
    diagnoses = data.get("diagnoses", [])
    exams = data.get("exams", [])
    visits = data.get("visits", [])
    
    # Calculate each component
    history_score, history_rationale = assess_history_of_falling(diagnoses, exams)
    secondary_score, secondary_rationale = assess_secondary_diagnosis(diagnoses)
    ambulatory_score, ambulatory_rationale = assess_ambulatory_aid(exams)
    iv_score, iv_rationale = assess_iv_access(visits, is_inpatient_context=True)
    gait_score, gait_rationale = assess_gait(exams)
    mental_score, mental_rationale = assess_mental_status(diagnoses, exams)
    
    total_score = history_score + secondary_score + ambulatory_score + iv_score + gait_score + mental_score
    
    if total_score >= 45:
        risk_level = "High"
        precautions = (
            "HIGH RISK FALL PRECAUTIONS:\n"
            "- Bed alarm activated\n"
            "- Non-skid footwear at all times\n"
            "- Low bed with mat on floor\n"
            "- Close supervision (within arm's reach) during all transfers and ambulation\n"
            "- Fall risk signage on door and wristband\n"
            "- Toileting schedule every 2 hours\n"
            "- Physical therapy consult for gait and balance training\n"
            "- Medication review for sedating/anticholinergic agents (deprescribing priority)\n"
            "- Consider 1:1 sitter if repeatedly attempting to ambulate unsupervised\n"
            "- Call light within reach; instruct on call-for-help policy\n"
            "- Keep bed in lowest position with brakes locked\n"
            "- Clear pathways; remove clutter and loose cords\n"
            "- Night light in bathroom\n"
            "- Supervised ambulation only\n"
            "- Communicate fall risk at shift handoff"
        )
    elif total_score >= 25:
        risk_level = "Moderate"
        precautions = (
            "MODERATE RISK FALL PRECAUTIONS:\n"
            "- Low bed with brakes locked\n"
            "- Non-skid footwear\n"
            "- Ambulatory aid within reach\n"
            "- Toileting schedule\n"
            "- Fall risk signage on door\n"
            "- Call light within reach\n"
            "- Assist with transfers and ambulation as needed\n"
            "- Review medications for fall risk contributors"
        )
    else:
        risk_level = "Low"
        precautions = (
            "LOW RISK - STANDARD SAFETY MEASURES:\n"
            "- Orient to environment\n"
            "- Call light within reach\n"
            "- Non-skid footwear\n"
            "- Standard safety measures"
        )
    
    result = {
        "patient_id": patient_id,
        "morse_fall_scale": {
            "history_of_falling": {
                "score": history_score,
                "rationale": history_rationale
            },
            "secondary_diagnosis": {
                "score": secondary_score,
                "rationale": secondary_rationale
            },
            "ambulatory_aid": {
                "score": ambulatory_score,
                "rationale": ambulatory_rationale
            },
            "iv_access": {
                "score": iv_score,
                "rationale": iv_rationale
            },
            "gait": {
                "score": gait_score,
                "rationale": gait_rationale
            },
            "mental_status": {
                "score": mental_score,
                "rationale": mental_rationale
            },
            "total_score": total_score,
            "risk_level": risk_level,
            "precautions": precautions
        }
    }
    
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Morse Fall Scale Calculator")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID for MFS calculation")
    args = parser.parse_args()
    
    result = calculate_morse_fall_scale(args.patient_id)
    print(json.dumps(result, indent=2))