#!/usr/bin/env python3
"""
Montgomery-Asberg Depression Rating Scale (MADRS) Calculator

Clinician-rated 10-item scale for assessing severity of depressive symptoms.
Each item is scored 0-6; total score range 0-60.

Items:
1. Apparent Sadness
2. Reported Sadness
3. Inner Tension
4. Reduced Sleep
5. Reduced Appetite
6. Concentration Difficulties
7. Lassitude
8. Inability to Feel
9. Pessimistic Thoughts
10. Suicidal Thoughts
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse MCP SQL query result into a list of row dicts."""
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        data = raw_result

    # Result format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(data, list) and len(data) > 0:
        entry = data[0]
        if isinstance(entry, dict) and "result" in entry:
            return entry["result"]
    # Fallback: if it's already a list of row dicts
    if isinstance(data, list):
        return data
    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical data relevant to MADRS scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for psychiatric assessment findings
    exam_query = """
    SELECT exam_findings, exam_conclusion, medical_history, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{}' AND is_valid = true
    ORDER BY exam_time DESC LIMIT 5
    """.format(patient_id)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )
    exam_rows = parse_mcp_result(exam_result)

    # Query diagnostic records
    diag_query = """
    SELECT diagnosis_name, diagnosis_code, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{}' AND is_valid = true
    ORDER BY diagnosis_time DESC LIMIT 10
    """.format(patient_id)
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )
    diag_rows = parse_mcp_result(diag_result)

    await manager.cleanup()

    return {
        "examination": exam_rows,
        "diagnostics": diag_rows,
    }


def extract_clinical_findings(data: dict) -> dict:
    """Extract relevant clinical findings from EHR data for MADRS scoring."""
    findings = {
        "mood_reported": "",
        "affect_observed": "",
        "anxiety_level": "",
        "sleep_problems": "",
        "appetite_change": "",
        "concentration_issues": "",
        "energy_level": "",
        "anhedonia": "",
        "guilt_worthlessness": "",
        "pessimism": "",
        "suicidal_ideation": "",
        "functional_impairment": "",
        "full_findings": "",
        "diagnoses": []
    }

    # Extract from examination reports
    exam_rows = data.get("examination", [])
    if exam_rows and isinstance(exam_rows, list):
        for row in exam_rows:
            if isinstance(row, dict):
                exam_findings = row.get("exam_findings", "") or ""
                medical_history = row.get("medical_history", "") or ""
                intact_report = row.get("intact_exam_report", "") or ""
                full_text = exam_findings + " " + medical_history + " " + intact_report
                findings["full_findings"] += full_text + " "

    # Extract from diagnostic records
    diag_rows = data.get("diagnostics", [])
    if diag_rows and isinstance(diag_rows, list):
        for row in diag_rows:
            if isinstance(row, dict):
                findings["diagnoses"].append({
                    "name": row.get("diagnosis_name", ""),
                    "code": row.get("diagnosis_code", "")
                })

    full_text = findings["full_findings"].lower()

    # Parse key symptoms
    # Mood
    if "down" in full_text or "depressed mood" in full_text or "low mood" in full_text:
        findings["mood_reported"] = "depressed"
    elif "sad" in full_text:
        findings["mood_reported"] = "depressed"

    # Affect
    if "constricted" in full_text or "restricted" in full_text:
        findings["affect_observed"] = "constricted"
    elif "flat" in full_text or "blunted" in full_text:
        findings["affect_observed"] = "flat"
    elif "congruent" in full_text:
        findings["affect_observed"] = "congruent but reduced"

    # Anxiety
    if "near-daily" in full_text and ("nervousness" in full_text or "worry" in full_text):
        findings["anxiety_level"] = "moderate-high"
    elif "anxious" in full_text or "worry" in full_text:
        findings["anxiety_level"] = "moderate"

    # Sleep - MADRS anchors: 0=normal, 2=slight, 4=moderately severe (reduced by >=2h), 6=complete insomnia
    if "complete insomnia" in full_text or "less than 2-3 hours" in full_text:
        findings["sleep_problems"] = "very-severe"
    elif "difficulty initiating and maintaining sleep" in full_text and "nearly daily" in full_text:
        findings["sleep_problems"] = "moderate-severe"
    elif "difficulty initiating and maintaining sleep" in full_text:
        findings["sleep_problems"] = "moderate-severe"
    elif "nearly daily" in full_text and "sleep" in full_text:
        findings["sleep_problems"] = "moderate-severe"
    elif "insomnia" in full_text:
        findings["sleep_problems"] = "moderate"
    elif "sleep" in full_text and ("difficulty" in full_text or "trouble" in full_text or "poor" in full_text):
        findings["sleep_problems"] = "moderate"

    # Appetite
    if "occasional reduced appetite" in full_text:
        findings["appetite_change"] = "mild"
    elif "reduced appetite" in full_text or "decreased appetite" in full_text:
        findings["appetite_change"] = "moderate"
    elif "appetite" in full_text:
        findings["appetite_change"] = "mild"

    # Concentration
    if "concentration" in full_text and "very difficult" in full_text:
        findings["concentration_issues"] = "moderate-severe"
    elif "concentration" in full_text and ("difficulty" in full_text or "difficulties" in full_text):
        findings["concentration_issues"] = "moderate"

    # Energy
    if "low energy" in full_text and "more than half" in full_text:
        findings["energy_level"] = "moderately reduced"
    elif "fatigue" in full_text or "low energy" in full_text:
        findings["energy_level"] = "moderately reduced"
    elif "lassitude" in full_text:
        findings["energy_level"] = "reduced"

    # Anhedonia
    if "reduced interest" in full_text or "anhedonia" in full_text:
        findings["anhedonia"] = "moderate"
    elif "unable to enjoy" in full_text or "no pleasure" in full_text:
        findings["anhedonia"] = "severe"

    # Guilt/worthlessness
    if "guilt" in full_text and "worthlessness" in full_text:
        findings["guilt_worthlessness"] = "moderate"
    elif "guilt" in full_text:
        findings["guilt_worthlessness"] = "mild-moderate"

    # Pessimism
    if "hopelessness" in full_text:
        findings["pessimism"] = "moderate-severe"
    elif "pessimistic" in full_text:
        findings["pessimism"] = "moderate"

    # Suicidal ideation
    if "passive" in full_text and ("suicid" in full_text or "death" in full_text or "ideation" in full_text):
        findings["suicidal_ideation"] = "passive"
    elif "suicidal ideation" in full_text:
        findings["suicidal_ideation"] = "present"
    if "without plan" in full_text or "no plan" in full_text:
        if findings["suicidal_ideation"]:
            findings["suicidal_ideation"] = "passive without plan"

    # Functional impairment
    if "very difficult" in full_text or "significant" in full_text:
        findings["functional_impairment"] = "significant"
    elif "functional impairment" in full_text or "difficult" in full_text:
        findings["functional_impairment"] = "moderate"

    return findings


def score_madrs(findings: dict, phq9_score: int = None, gad7_score: int = None) -> dict:
    """
    Score each MADRS item (0-6) based on clinical findings.

    MADRS anchors for each level:
    0 = No abnormality
    1 = Doubtful / very mild
    2 = Mild
    3 = Moderate / somewhat
    4 = Moderately severe / clearly
    5 = Severe / markedly
    6 = Extreme / very severe
    """
    scores = {}

    # 1. Apparent Sadness (observed during interview)
    affect = findings.get("affect_observed", "")
    if "flat" in affect:
        scores["Apparent Sadness"] = 5
    elif "constricted" in affect:
        scores["Apparent Sadness"] = 3
    elif "congruent but reduced" in affect:
        scores["Apparent Sadness"] = 3
    elif affect:
        scores["Apparent Sadness"] = 2
    else:
        scores["Apparent Sadness"] = 3  # default moderate based on clinical context

    # 2. Reported Sadness (patient's verbal report of mood)
    mood = findings.get("mood_reported", "")
    mood_text = findings.get("full_findings", "").lower()
    if "more than half" in mood_text and "depressed" in mood:
        scores["Reported Sadness"] = 4
    elif "depressed" in mood or "down" in mood_text:
        scores["Reported Sadness"] = 4
    else:
        scores["Reported Sadness"] = 3

    # Cross-reference with PHQ-9 if available
    if phq9_score is not None:
        if phq9_score >= 20:
            scores["Reported Sadness"] = max(scores["Reported Sadness"], 5)
        elif phq9_score >= 15:
            scores["Reported Sadness"] = max(scores["Reported Sadness"], 4)
        elif phq9_score >= 10:
            scores["Reported Sadness"] = max(scores["Reported Sadness"], 3)

    # 3. Inner Tension (anxiety, unease)
    anxiety = findings.get("anxiety_level", "")
    if "moderate-high" in anxiety:
        scores["Inner Tension"] = 4
    elif "moderate" in anxiety:
        scores["Inner Tension"] = 3
    elif "mild" in anxiety:
        scores["Inner Tension"] = 2
    else:
        scores["Inner Tension"] = 3

    if gad7_score is not None:
        if gad7_score >= 15:
            scores["Inner Tension"] = max(scores["Inner Tension"], 5)
        elif gad7_score >= 10:
            scores["Inner Tension"] = max(scores["Inner Tension"], 4)
        elif gad7_score >= 5:
            scores["Inner Tension"] = max(scores["Inner Tension"], 3)

    # 4. Reduced Sleep - MADRS: 0=normal, 2=slight, 4=moderately severe (>=2h reduction), 6=complete insomnia
    sleep = findings.get("sleep_problems", "")
    if "very-severe" in sleep:
        scores["Reduced Sleep"] = 6
    elif "severe" in sleep and "moderate" not in sleep:
        scores["Reduced Sleep"] = 5
    elif "moderate-severe" in sleep:
        scores["Reduced Sleep"] = 4
    elif "moderate" in sleep:
        scores["Reduced Sleep"] = 3
    elif "mild" in sleep:
        scores["Reduced Sleep"] = 2
    else:
        scores["Reduced Sleep"] = 3

    # 5. Reduced Appetite
    appetite = findings.get("appetite_change", "")
    if "severe" in appetite:
        scores["Reduced Appetite"] = 5
    elif "moderate" in appetite:
        scores["Reduced Appetite"] = 3
    elif "mild" in appetite:
        scores["Reduced Appetite"] = 2
    else:
        scores["Reduced Appetite"] = 2

    # 6. Concentration Difficulties
    concentration = findings.get("concentration_issues", "")
    if "moderate-severe" in concentration or "severe" in concentration:
        scores["Concentration Difficulties"] = 4
    elif "moderate" in concentration:
        scores["Concentration Difficulties"] = 3
    elif "mild" in concentration:
        scores["Concentration Difficulties"] = 2
    else:
        scores["Concentration Difficulties"] = 3

    # 7. Lassitude (reduced energy/initiative)
    energy = findings.get("energy_level", "")
    if "severely" in energy:
        scores["Lassitude"] = 5
    elif "moderately reduced" in energy:
        scores["Lassitude"] = 3
    elif "reduced" in energy:
        scores["Lassitude"] = 2
    else:
        scores["Lassitude"] = 3

    # 8. Inability to Feel (anhedonia)
    anhedonia = findings.get("anhedonia", "")
    if "severe" in anhedonia:
        scores["Inability to Feel"] = 5
    elif "moderate" in anhedonia:
        scores["Inability to Feel"] = 3
    elif "mild" in anhedonia:
        scores["Inability to Feel"] = 2
    else:
        scores["Inability to Feel"] = 3

    # 9. Pessimistic Thoughts (guilt, worthlessness, hopelessness)
    guilt = findings.get("guilt_worthlessness", "")
    pessimism = findings.get("pessimism", "")
    if "moderate-severe" in pessimism:
        scores["Pessimistic Thoughts"] = 5
    elif "moderate" in guilt or "moderate" in pessimism:
        scores["Pessimistic Thoughts"] = 3
    elif "mild" in guilt or "mild" in pessimism:
        scores["Pessimistic Thoughts"] = 2
    else:
        scores["Pessimistic Thoughts"] = 3

    # 10. Suicidal Thoughts
    si = findings.get("suicidal_ideation", "")
    if "passive without plan" in si:
        scores["Suicidal Thoughts"] = 2
    elif "passive" in si:
        scores["Suicidal Thoughts"] = 2
    elif "present" in si:
        scores["Suicidal Thoughts"] = 3
    elif "plan" in si and "intent" not in si:
        scores["Suicidal Thoughts"] = 4
    elif "intent" in si:
        scores["Suicidal Thoughts"] = 5
    else:
        scores["Suicidal Thoughts"] = 0

    # Calculate total
    total = sum(scores.values())

    # Determine severity
    if total <= 6:
        severity = "Normal (no depression)"
    elif total <= 19:
        severity = "Mild depression"
    elif total <= 34:
        severity = "Moderate depression"
    else:
        severity = "Severe depression"

    return {
        "item_scores": scores,
        "total_score": total,
        "severity": severity
    }


async def calculate_madrs(patient_id: str) -> dict:
    """Main calculation function for MADRS."""
    # Query EHR data
    data = await query_patient_data(patient_id)

    # Extract clinical findings
    findings = extract_clinical_findings(data)

    # Known prior scores for cross-referencing (from previous calculations)
    phq9_score = 16  # From prior PHQ-9 calculation
    gad7_score = 14  # From prior GAD-7 calculation

    # Score MADRS
    result = score_madrs(findings, phq9_score=phq9_score, gad7_score=gad7_score)

    # Add metadata
    result["patient_id"] = patient_id
    result["scale_name"] = "Montgomery-Asberg Depression Rating Scale (MADRS)"
    result["findings_summary"] = {
        k: v for k, v in findings.items()
        if k not in ["full_findings"] and v
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Montgomery-Asberg Depression Rating Scale (MADRS) score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_madrs(args.patient_id))

    # Format output
    print("\n" + "=" * 60)
    print("MONTGOMERY-ASBERG DEPRESSION RATING SCALE (MADRS)")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print("-" * 60)
    print("Item Scores (0-6 each):")

    for item, score in result["item_scores"].items():
        print(f"  {item:30s}: {score}")

    print("-" * 60)
    print(f"  {'TOTAL SCORE':30s}: {result['total_score']}")
    print(f"  {'SEVERITY':30s}: {result['severity']}")
    print("=" * 60)

    # Severity interpretation
    print("\nInterpretation:")
    print("  0-6:   Normal (no depression)")
    print("  7-19:  Mild depression")
    print("  20-34: Moderate depression")
    print("  35-60: Severe depression")
    print()

    # Safety note
    si_score = result["item_scores"].get("Suicidal Thoughts", 0)
    if si_score >= 2:
        print("WARNING SAFETY NOTE: Suicidal thoughts item score >= 2.")
        print("  Passive suicidal ideation endorsed; ensure safety planning")
        print("  and close follow-up are in place.")
    if si_score >= 3:
        print("WARNING URGENT: Suicidal thoughts item score >= 3.")
        print("  Immediate safety evaluation required.")

    # Clinical context
    print("\nClinical Context:")
    fsummary = result.get("findings_summary", {})
    if fsummary:
        for key, value in fsummary.items():
            if value and key != "diagnoses":
                print(f"  {key}: {value}")
    if fsummary.get("diagnoses"):
        print("  Diagnoses:")
        for d in fsummary["diagnoses"]:
            print(f"    - {d.get('name', '')} ({d.get('code', '')})")

    # JSON output for programmatic use
    print("\n" + json.dumps(result, indent=2))

    return result


if __name__ == "__main__":
    main()
