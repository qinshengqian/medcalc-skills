#!/usr/bin/env python3
"""
Young Mania Rating Scale (YMRS) Calculator

Calculates the YMRS score for a patient based on clinical data
extracted from the EHR database. The YMRS is an 11-item clinician-rated
scale for assessing the severity of manic symptoms in bipolar disorder.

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


def parse_mcp_result(result) -> list:
    """Parse the result from an MCP SQL query into a list of row dicts."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = result

    # Handle the format: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        # Already a list of row dicts
        return parsed

    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from the EHR database."""

    # Query examination reports (psychiatric assessments)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                       clinic_diag_name, medical_history, exam_time
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY exam_time DESC
            """
        }
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT measure_time, pulse, heart_rate, systolic_pressure,
                       diastolic_pressure, temperature, breathe
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC LIMIT 5
            """
        }
    )

    # Query visit info
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT visit_id, patient_name, gender, patient_age,
                       admission_time, admission_dept_name, major_diagnosis
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC LIMIT 1
            """
        }
    )

    # Parse results into list of row dicts
    exam_data = parse_mcp_result(exam_result)
    diag_data = parse_mcp_result(diag_result)
    vitals_data = parse_mcp_result(vitals_result)
    visit_data = parse_mcp_result(visit_result)

    return {
        "examinations": exam_data,
        "diagnoses": diag_data,
        "vitals": vitals_data,
        "visit": visit_data,
    }


def extract_clinical_text(patient_data: dict) -> str:
    """Extract all relevant clinical text from patient data for scoring."""
    clinical_texts = []

    # From examination reports
    exam_rows = patient_data.get("examinations", [])
    for row in exam_rows:
        if isinstance(row, dict):
            for field in ["exam_findings", "exam_conclusion", "medical_history", "clinic_diag_name"]:
                if row.get(field):
                    clinical_texts.append(str(row[field]))

    # From diagnostic records
    diag_rows = patient_data.get("diagnoses", [])
    for row in diag_rows:
        if isinstance(row, dict) and row.get("diagnosis_name"):
            clinical_texts.append(str(row["diagnosis_name"]))

    # From visit info
    visit_rows = patient_data.get("visit", [])
    for row in visit_rows:
        if isinstance(row, dict) and row.get("major_diagnosis"):
            clinical_texts.append(str(row["major_diagnosis"]))

    return " ".join(clinical_texts).lower()


def score_elevated_mood(text: str) -> dict:
    """Score Item 1: Elevated Mood (0-4)"""
    score = 0
    justification = ""

    if re.search(r"euphori", text):
        score = 4
        justification = "Euphoric mood; inappropriate to content"
    elif re.search(r"elevated.*mood|expansive|labile.*affect", text):
        score = 3
        justification = "Elevated mood with expansive/labile affect; inappropriate to content"
    elif re.search(r"mildly elevated|possibly elevated|subjective elevation", text):
        score = 2
        justification = "Definite subjective elevation in mood"
    elif re.search(r"mildly.*increased|possibly increased.*mood", text):
        score = 1
        justification = "Mildly or possibly increased mood"
    else:
        score = 0
        justification = "No evidence of elevated mood"

    return {"item": 1, "name": "Elevated Mood", "score": score, "max": 4, "justification": justification}


def score_motor_activity(text: str) -> dict:
    """Score Item 2: Increased Motor Activity/Energy (0-4)"""
    score = 0
    justification = ""

    if re.search(r"motor excitement|continuous.*hyperactiv|continuously active", text):
        score = 4
        justification = "Motor excitement; continuous hyperactivity"
    elif re.search(r"excessive energy|hyperactive|restless|pacing", text):
        score = 3
        justification = "Excessive energy; hyperactive at times; restless; pacing"
    elif re.search(r"animated|gestures increased", text):
        score = 2
        justification = "Animated; gestures increased"
    elif re.search(r"subjectively increased.*energy", text):
        score = 1
        justification = "Subjectively increased energy"
    else:
        score = 0
        justification = "No evidence of increased motor activity/energy"

    return {"item": 2, "name": "Increased Motor Activity/Energy", "score": score, "max": 4, "justification": justification}


def score_sexual_interest(text: str) -> dict:
    """Score Item 3: Sexual Interest (0-4)"""
    score = 0
    justification = ""

    if re.search(r"overt sexual|sexual act", text):
        score = 4
        justification = "Overt sexual acts"
    elif re.search(r"frequent.*sexual|spontaneously.*sexual|hypersex", text):
        score = 3
        justification = "Frequent/spontaneous sexual interest"
    elif re.search(r"definite.*subjective.*sexual|increased.*libido|increased.*sexual interest", text):
        score = 2
        justification = "Definite subjective increase in sexual interest"
    elif re.search(r"mildly.*increased.*sexual|possibly.*increased.*sexual", text):
        score = 1
        justification = "Mildly or possibly increased sexual interest"
    else:
        score = 0
        justification = "No evidence of increased sexual interest"

    return {"item": 3, "name": "Sexual Interest", "score": score, "max": 4, "justification": justification}


def score_sleep(text: str) -> dict:
    """Score Item 4: Sleep (0-4)"""
    score = 0
    justification = ""

    if re.search(r"denies need for sleep|no need for sleep", text):
        score = 4
        justification = "Denies need for sleep"
    elif re.search(r"decreased need for sleep|decreased sleep|minimal sleep|2.3 hours|2-3 hours|sleeping.*2|sleeping.*3|1.{0,2}2 hours|barely sleep|couple hours|without fatigue|up for days|not sleeping|little sleep|sleep deprivation", text):
        score = 3
        justification = "Reports decreased need for sleep; sleeping only 2-3 hours per night"
    elif re.search(r"sleeping less.*more than 1 hour|severely reduced sleep", text):
        score = 2
        justification = "Sleeping less than normal by more than 1 hour"
    elif re.search(r"sleeping less.*up to 1 hour|mildly reduced sleep", text):
        score = 1
        justification = "Sleeping less than normal by up to 1 hour"
    else:
        score = 0
        justification = "No evidence of decreased sleep"

    return {"item": 4, "name": "Sleep", "score": score, "max": 4, "justification": justification}


def score_irritability(text: str) -> dict:
    """Score Item 5: Irritability (0-8)"""
    score = 0
    justification = ""

    if re.search(r"hostile|uncooperative|interview impossible", text):
        score = 8
        justification = "Hostile; uncooperative; interview impossible"
    elif re.search(r"irritable throughout|cannot be calmed", text):
        score = 6
        justification = "Irritable throughout interview; briefly calms"
    elif re.search(r"frequently irritable|irritable.*mood|irritab", text):
        score = 4
        justification = "Frequently irritable; elevated and irritable mood"
    elif re.search(r"irritable at times|occasionally irritable", text):
        score = 2
        justification = "Irritable at times"
    else:
        score = 0
        justification = "No evidence of irritability"

    return {"item": 5, "name": "Irritability", "score": score, "max": 8, "justification": justification}


def score_speech(text: str) -> dict:
    """Score Item 6: Speech - Rate and Amount (0-8)"""
    score = 0
    justification = ""

    if re.search(r"cannot be interrupted|pressured.*cannot", text):
        score = 8
        justification = "Pressured speech; cannot be interrupted"
    elif re.search(r"pressured|rapid.*speech|loud.*speech|talking.*mile|push.*speech|difficult to interrupt", text):
        score = 6
        justification = "Pressured, rapid, loud speech; difficult to interrupt but redirectable"
    elif re.search(r"increased rate|increased amount|talkative", text):
        score = 4
        justification = "Increased rate or amount of speech at times"
    elif re.search(r"feels talkative|mildly increased speech", text):
        score = 2
        justification = "Feels talkative"
    else:
        score = 0
        justification = "No increase in speech rate or amount"

    return {"item": 6, "name": "Speech (Rate and Amount)", "score": score, "max": 8, "justification": justification}


def score_language_thought(text: str) -> dict:
    """Score Item 7: Language-Thought Disorder (0-8)"""
    score = 0
    justification = ""

    if re.search(r"incoherent|communication impossible", text):
        score = 8
        justification = "Incoherent; communication impossible"
    elif re.search(r"flight of ideas|tangential|loose association", text):
        score = 6
        justification = "Flight of ideas; tangentiality; loose associations"
    elif re.search(r"loss of goal|distractib", text):
        score = 4
        justification = "Loss of goal; distractible"
    elif re.search(r"circumstantial|mildly distract", text):
        score = 2
        justification = "Circumstantial; mild distractibility"
    else:
        score = 0
        justification = "No evidence of language-thought disorder"

    return {"item": 7, "name": "Language-Thought Disorder", "score": score, "max": 8, "justification": justification}


def score_content(text: str) -> dict:
    """Score Item 8: Content (0-8)"""
    score = 0
    justification = ""

    has_delusions = bool(re.search(r"delusion", text))
    has_hallucinations = bool(re.search(r"hallucination|voices|auditory hallucin|visual hallucin|visual phenomena", text))
    has_grandiose_paranoid = bool(re.search(r"grandiose|paranoid|ideas of reference|suspicious", text))

    if has_delusions and has_hallucinations:
        score = 8
        justification = "Delusions and hallucinations present"
    elif has_hallucinations and has_grandiose_paranoid:
        score = 8
        justification = "Grandiose/paranoid ideation with hallucinations present"
    elif has_hallucinations:
        score = 8
        justification = "Hallucinations present"
    elif has_delusions or has_grandiose_paranoid:
        score = 6
        justification = "Grandiose or paranoid ideas/delusions present"
    elif re.search(r"special project|overinvolved", text):
        score = 4
        justification = "Special projects; overinvolved"
    elif re.search(r"questionable plan|new interest", text):
        score = 2
        justification = "Questionable plans; new interests"
    else:
        score = 0
        justification = "Normal content"

    return {"item": 8, "name": "Content", "score": score, "max": 8, "justification": justification}


def score_disruptive_aggressive(text: str) -> dict:
    """Score Item 9: Disruptive-Aggressive Behavior (0-8)"""
    score = 0
    justification = ""

    if re.search(r"assaultive|destructive", text):
        score = 8
        justification = "Assaultive; destructive"
    elif re.search(r"threatening|disruptive|de-escalation|aggress|acting out", text):
        score = 6
        justification = "Threatening; disruptive"
    elif re.search(r"demanding|intrusive", text):
        score = 4
        justification = "Demanding; intrusive behavior"
    elif re.search(r"sarcastic|loud", text):
        score = 2
        justification = "Sarcastic; loud"
    else:
        score = 0
        justification = "No evidence of disruptive-aggressive behavior"

    return {"item": 9, "name": "Disruptive-Aggressive Behavior", "score": score, "max": 8, "justification": justification}


def score_appearance(text: str) -> dict:
    """Score Item 10: Appearance (0-4)"""
    score = 0
    justification = ""

    if re.search(r"extremely unkempt|bizarrely dressed|decorated|flamboyant", text):
        score = 4
        justification = "Extremely unkempt; decorated or bizarrely dressed"
    elif re.search(r"disheveled|inadequately dressed", text):
        score = 3
        justification = "Disheveled; inadequately dressed"
    elif re.search(r"poorly groomed|moderately disheveled", text):
        score = 2
        justification = "Poorly groomed; moderately disheveled"
    elif re.search(r"minimally unkempt", text):
        score = 1
        justification = "Minimally unkempt"
    else:
        # If fair grooming or no negative appearance noted
        if re.search(r"fair grooming|appropriate grooming|appropriate appearance", text):
            score = 0
            justification = "Appropriate grooming"
        else:
            score = 0
            justification = "No evidence of appearance abnormality"

    return {"item": 10, "name": "Appearance", "score": score, "max": 4, "justification": justification}


def score_insight(text: str) -> dict:
    """Score Item 11: Insight (0-4)"""
    score = 0
    justification = ""

    if re.search(r"denies any behavior change|denies illness|no insight|absent insight", text):
        score = 4
        justification = "Denies any behavior change; markedly impaired insight"
    elif re.search(r"admits possible change.*denies illness|impaired insight|poor insight|markedly impaired|insight.{0,5}poor|poor.{0,5}judgment|poor.{0,5}insight", text):
        score = 3
        justification = "Admits possible change in behavior but denies illness; impaired insight"
    elif re.search(r"admits behavior change but denies illness|limited insight", text):
        score = 2
        justification = "Admits behavior change but denies illness"
    elif re.search(r"admits possible change", text):
        score = 1
        justification = "Admits possible change in behavior"
    else:
        score = 0
        justification = "Insight present; admits illness"

    # Check for involuntary hold as additional indicator
    if re.search(r"involuntary", text) and score < 4:
        score = max(score, 4)
        justification += "; involuntary hold indicates severely impaired insight"

    return {"item": 11, "name": "Insight", "score": score, "max": 4, "justification": justification}


def calculate_ymrs(clinical_text: str) -> dict:
    """Calculate the full YMRS score from clinical text."""
    items = [
        score_elevated_mood(clinical_text),
        score_motor_activity(clinical_text),
        score_sexual_interest(clinical_text),
        score_sleep(clinical_text),
        score_irritability(clinical_text),
        score_speech(clinical_text),
        score_language_thought(clinical_text),
        score_content(clinical_text),
        score_disruptive_aggressive(clinical_text),
        score_appearance(clinical_text),
        score_insight(clinical_text),
    ]

    total_score = sum(item["score"] for item in items)

    # Determine severity category
    if total_score <= 12:
        severity = "Remission / Minimal symptoms"
    elif total_score <= 19:
        severity = "Mild mania"
    elif total_score <= 25:
        severity = "Moderate mania"
    elif total_score <= 37:
        severity = "Marked mania"
    else:
        severity = "Severe mania"

    # Domain breakdown
    subjective_total = sum(item["score"] for item in items[:4])
    subjective_max = sum(item["max"] for item in items[:4])
    observational_total = sum(item["score"] for item in items[4:])
    observational_max = sum(item["max"] for item in items[4:])

    return {
        "items": items,
        "total_score": total_score,
        "max_score": 60,
        "severity_category": severity,
        "subjective_items_score": f"{subjective_total}/{subjective_max}",
        "observational_items_score": f"{observational_total}/{observational_max}",
    }


def format_output(result: dict, patient_id: str) -> str:
    """Format the YMRS result for display."""
    lines = []
    lines.append("=" * 70)
    lines.append("YOUNG MANIA RATING SCALE (YMRS) - DETAILED SCORING")
    lines.append("=" * 70)
    lines.append(f"Patient ID: {patient_id}")
    lines.append("")

    for item in result["items"]:
        lines.append(f"Item {item['item']}: {item['name']}")
        lines.append(f"  Score: {item['score']}/{item['max']}")
        lines.append(f"  Justification: {item['justification']}")
        lines.append("")

    lines.append("=" * 70)
    lines.append(f"TOTAL YMRS SCORE: {result['total_score']}/{result['max_score']}")
    lines.append("=" * 70)
    lines.append("")
    lines.append("INTERPRETATION:")
    lines.append(f"  Severity Category: {result['severity_category']}")
    lines.append(f"  Subjective Items (1-4): {result['subjective_items_score']}")
    lines.append(f"  Observational Items (5-11): {result['observational_items_score']}")
    lines.append("")

    # Treatment implications
    total = result["total_score"]
    if total >= 38:
        lines.append("TREATMENT IMPLICATIONS:")
        lines.append("  - SEVERE mania: Immediate and aggressive pharmacologic intervention required")
        lines.append("  - Antipsychotic initiation strongly indicated (especially with psychotic features)")
        lines.append("  - Mood stabilizer initiation recommended")
        lines.append("  - Benzodiazepine for acute agitation/sleep")
        lines.append("  - Close observation and environmental safety measures")
        lines.append("  - Involuntary hold appropriate given impaired insight and safety risk")
    elif total >= 26:
        lines.append("TREATMENT IMPLICATIONS:")
        lines.append("  - MARKED mania: Aggressive pharmacologic intervention required")
        lines.append("  - Antipsychotic and mood stabilizer recommended")
        lines.append("  - Inpatient care recommended with close monitoring")
    elif total >= 20:
        lines.append("TREATMENT IMPLICATIONS:")
        lines.append("  - MODERATE mania: Acute pharmacologic intervention likely needed")
        lines.append("  - Consider hospitalization; mood stabilizer adjustment")
    elif total >= 13:
        lines.append("TREATMENT IMPLICATIONS:")
        lines.append("  - MILD mania: May warrant adjustment of maintenance therapy")
        lines.append("  - Outpatient management may suffice with close follow-up")
    else:
        lines.append("TREATMENT IMPLICATIONS:")
        lines.append("  - MINIMAL symptoms: Consistent with remission or euthymia")
        lines.append("  - Continue maintenance therapy; routine follow-up")

    return "\n".join(lines)


async def main(patient_id: str):
    """Main function to calculate YMRS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        patient_data = await query_patient_data(patient_id, manager)

        # Extract clinical text
        clinical_text = extract_clinical_text(patient_data)

        if not clinical_text.strip():
            print(f"ERROR: No clinical data found for patient {patient_id}")
            return

        # Calculate YMRS
        result = calculate_ymrs(clinical_text)

        # Format and print output
        output = format_output(result, patient_id)
        print(output)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Young Mania Rating Scale (YMRS)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
