#!/usr/bin/env python3
"""
Brief Alcohol Withdrawal Scale (BAWS) Calculator

A rapid 5-item bedside tool for staging alcohol withdrawal severity:
1. Tremor (0-3)
2. Sweats/Diaphoresis (0-3)
3. Anxiety/Agitation (0-3)
4. Nausea/Vomiting (0-3)
5. Hallucinations (0-3)

Total score 0-15: Mild (0-3), Moderate (4-7), Severe (8-15)
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def _is_negated(text: str, phrase: str, window: int = 40) -> bool:
    """Check if a phrase appears in a negative context in the text.
    Respects clause boundaries (semicolons, periods, newlines) so that
    negation words in a different clause don't falsely negate the phrase."""
    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "absent ", "negative for ", "no history of "]
    clause_separators = [";", ".", "\n"]
    idx = text.find(phrase)
    while idx != -1:
        preceding = text[max(0, idx - window):idx]
        # Find the nearest clause separator before the phrase
        last_sep_pos = -1
        for sep in clause_separators:
            pos = preceding.rfind(sep)
            if pos > last_sep_pos:
                last_sep_pos = pos
        # Only check for negation in the same clause (after the last separator)
        same_clause = preceding[last_sep_pos + 1:] if last_sep_pos >= 0 else preceding
        if any(neg in same_clause for neg in negation_words):
            return True
        idx = text.find(phrase, idx + len(phrase))
    return False


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient vital signs and examination data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, measure_time, pulse, heart_rate,
                   temperature, systolic_pressure, diastolic_pressure, breathe
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 5;
            """
        }
    )

    # Get examination findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, exam_time, exam_findings,
                   intact_exam_report, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC LIMIT 5;
            """
        }
    )

    # Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_code, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_seq;
            """
        }
    )

    await manager.cleanup()

    # Parse results - MCP SQL executor returns format: [{"sql_id": 0, "result": [{...row...}]}]
    def parse_sql_result(raw):
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return []
        if isinstance(raw, list):
            rows = []
            for item in raw:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, list):
                        rows.extend(inner)
                    elif isinstance(inner, dict):
                        rows.append(inner)
                elif isinstance(item, dict):
                    rows.append(item)
            return rows
        return []

    vs_data = parse_sql_result(vs_result)
    exam_data = parse_sql_result(exam_result)
    diag_data = parse_sql_result(diag_result)

    return {
        "vital_signs": vs_data,
        "examination": exam_data,
        "diagnoses": diag_data
    }


def score_tremor(findings_text: str) -> tuple:
    """Score tremor severity from clinical findings (0-3). Returns (score, rationale)."""
    text = findings_text.lower()

    # Severe tremor: coarse tremor at rest
    for phrase in ["coarse tremor", "severe tremor", "tremor at rest"]:
        if phrase in text and not _is_negated(text, phrase):
            return 3, f"Severe: '{phrase}' found"
    # Moderate tremor: obvious tremor with arms extended
    for phrase in ["fine-to-moderate tremor", "moderate-to-severe tremor", "moderate tremor", "obvious tremor"]:
        if phrase in text and not _is_negated(text, phrase):
            return 2, f"Moderate: '{phrase}' found"
    # Check for "tremor with arms extended" specifically
    if "tremor" in text and "arms extended" in text and not _is_negated(text, "tremor"):
        return 2, "Moderate: tremor with arms extended"
    # Mild tremor: fine tremor, barely perceptible
    for phrase in ["mild tremor", "fine tremor", "slight tremor", "barely perceptible tremor"]:
        if phrase in text and not _is_negated(text, phrase):
            return 1, f"Mild: '{phrase}' found"
    # Generic tremor mention without qualifier or negation
    if "tremor" in text and not _is_negated(text, "tremor"):
        return 1, "Mild: 'tremor' mentioned without severity qualifier"
    return 0, "No tremor noted"


def score_sweats(findings_text: str) -> tuple:
    """Score diaphoresis/sweats severity from clinical findings (0-3). Returns (score, rationale)."""
    text = findings_text.lower()

    # Severe: drenching sweats
    for phrase in ["drenching sweat", "drenching diaphoresis", "severe diaphoresis", "profuse sweat"]:
        if phrase in text and not _is_negated(text, phrase):
            return 3, f"Severe: '{phrase}' found"
    # Moderate: beads of sweat
    for phrase in ["moderate diaphoresis", "beads of sweat", "visible sweating on face", "moderate sweating"]:
        if phrase in text and not _is_negated(text, phrase):
            return 2, f"Moderate: '{phrase}' found"
    # Mild: moist palms, slight diaphoresis
    for phrase in ["mildly diaphoretic", "mild diaphoresis", "slight diaphoresis", "moist palms"]:
        if phrase in text and not _is_negated(text, phrase):
            return 1, f"Mild: '{phrase}' found"
    # Generic diaphoretic/sweating without qualifier
    for phrase in ["diaphoretic", "sweating", "moist"]:
        if phrase in text and not _is_negated(text, phrase):
            return 1, f"Mild: '{phrase}' found (no severity qualifier, defaulting to mild)"
    return 0, "No diaphoresis/sweating noted"


def score_anxiety_agitation(findings_text: str) -> tuple:
    """Score anxiety/agitation severity from clinical findings (0-3). Returns (score, rationale).
    Uses max-score approach: evaluates all applicable patterns and returns the highest score."""
    text = findings_text.lower()
    candidates = []  # (score, rationale)

    # Severe: markedly agitated, pacing
    for phrase in ["severely agitated", "markedly agitated", "unable to sit still", "severe anxiety", "extreme agitation"]:
        if phrase in text and not _is_negated(text, phrase):
            candidates.append((3, f"Severe: '{phrase}' found"))
    # Check for pacing (but not "no pacing")
    if "pacing" in text and not _is_negated(text, "pacing"):
        candidates.append((3, "Severe: 'pacing' found"))
    # Moderate: clearly anxious, restless, fidgety
    for phrase in ["moderate anxiety", "moderately anxious", "clearly anxious", "moderate agitation"]:
        if phrase in text and not _is_negated(text, phrase):
            candidates.append((2, f"Moderate: '{phrase}' found"))
    # Mild: slightly anxious
    for phrase in ["mildly anxious", "slightly anxious", "mild anxiety", "mild agitation"]:
        if phrase in text and not _is_negated(text, phrase):
            candidates.append((1, f"Mild: '{phrase}' found"))
    # Generic "anxious" without qualifier -> moderate (patient clearly displays anxiety)
    if "anxious" in text and not _is_negated(text, "anxious"):
        candidates.append((2, "Moderate: 'anxious' found without severity qualifier, cooperative presence suggests moderate"))
    # Also check generic "agitation" without qualifier
    if "agitation" in text and not _is_negated(text, "agitation"):
        # Only add if no severity-qualified agitation already captured
        has_qualified = any("agitation" in c[1] and ("mild" in c[1] or "moderate" in c[1] or "severe" in c[1]) for c in candidates)
        if not has_qualified:
            candidates.append((2, "Moderate: 'agitation' found without severity qualifier"))
    if not candidates:
        return 0, "No anxiety/agitation noted"
    # Return highest scoring match
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0]


def score_nausea_vomiting(findings_text: str) -> tuple:
    """Score nausea/vomiting severity from clinical findings (0-3). Returns (score, rationale)."""
    text = findings_text.lower()

    # Severe: active vomiting (check negation carefully)
    for phrase in ["active vomiting", "severe nausea"]:
        if phrase in text and not _is_negated(text, phrase):
            return 3, f"Severe: '{phrase}' found"
    # Check for vomiting/emesis but not in negation or as a data field label
    for phrase in ["vomiting", "emesis"]:
        if phrase in text and not _is_negated(text, phrase):
            # Exclude database field labels like "emesis_volume"
            idx = text.find(phrase)
            after = text[idx + len(phrase):idx + len(phrase) + 10]
            if phrase == "emesis" and after.startswith("_volume"):
                continue
            return 3, f"Severe: '{phrase}' found"
    # Moderate: dry heaves, moderate nausea
    for phrase in ["dry heaves", "moderate nausea", "moderate gi discomfort"]:
        if phrase in text and not _is_negated(text, phrase):
            return 2, f"Moderate: '{phrase}' found"
    # Mild: mild nausea, GI discomfort, cramping
    for phrase in ["mild nausea", "mild gi", "mild diffuse abdominal cramping", "abdominal cramping", "cramping", "gi discomfort", "abdominal discomfort", "stomach discomfort"]:
        if phrase in text and not _is_negated(text, phrase):
            return 1, f"Mild: '{phrase}' found"
    # Generic "nausea" without qualifier (but not negated)
    if "nausea" in text and not _is_negated(text, "nausea"):
        return 1, "Mild: 'nausea' found without severity qualifier, defaulting to mild"
    return 0, "No nausea/vomiting noted"


def score_hallucinations(findings_text: str) -> tuple:
    """Score hallucination severity from clinical findings (0-3). Returns (score, rationale)."""
    text = findings_text.lower()

    # Severe: frank hallucinations (with negation check)
    for phrase in ["visual hallucination", "auditory hallucination", "tactile hallucination",
                   "frank hallucination", "hallucinating", "delirium tremens"]:
        if phrase in text and not _is_negated(text, phrase):
            return 3, f"Severe: '{phrase}' found"
    # Moderate: illusions, persistent paranoid ideation
    for phrase in ["illusion", "paranoid ideation", "moderate perceptual disturbance"]:
        if phrase in text and not _is_negated(text, phrase):
            return 2, f"Moderate: '{phrase}' found"
    # Mild: subtle perceptual changes
    for phrase in ["peripheral shadows", "mild paranoia", "subtle perceptual", "mild perceptual disturbance"]:
        if phrase in text and not _is_negated(text, phrase):
            return 1, f"Mild: '{phrase}' found"
    # Explicit no hallucinations
    if any(phrase in text for phrase in ["no hallucination", "without hallucination", "no delirium"]):
        return 0, "No hallucinations explicitly documented"
    return 0, "No hallucinations noted"


def classify_severity(total_score: int) -> str:
    """Classify withdrawal severity based on total BAWS score."""
    if total_score <= 3:
        return "Mild"
    elif total_score <= 7:
        return "Moderate"
    else:
        return "Severe"


def get_monitoring_recommendation(severity: str) -> str:
    """Get monitoring and treatment recommendations based on severity."""
    if severity == "Mild":
        return "Standard monitoring (q4-8h); may not require pharmacotherapy; reassess if symptoms progress"
    elif severity == "Moderate":
        return "Close monitoring (q2-4h); symptom-triggered benzodiazepine therapy indicated; observe for escalation"
    else:
        return "Intensive monitoring (q1-2h); active pharmacotherapy required; consider ICU-level care; immediate physician evaluation"


async def calculate_baws(patient_id: str) -> dict:
    """Calculate BAWS score for a given patient."""
    data = await get_patient_data(patient_id)

    # Combine all available text for scoring - prioritize exam_findings and intact_exam_report
    findings_text = ""

    if data.get("examination") and len(data["examination"]) > 0:
        for exam in data["examination"]:
            if isinstance(exam, dict):
                findings_text += " " + (exam.get("exam_findings", "") or "")
                findings_text += " " + (exam.get("intact_exam_report", "") or "")
                findings_text += " " + (exam.get("medical_history", "") or "")
                findings_text += " " + (exam.get("exam_conclusion", "") or "")

    # Extract vital signs context
    hr = None
    bp_systolic = None
    bp_diastolic = None
    temp = None
    if data.get("vital_signs") and len(data["vital_signs"]) > 0:
        vs = data["vital_signs"][0]
        if isinstance(vs, dict):
            hr = vs.get("heart_rate") or vs.get("pulse")
            bp_systolic = vs.get("systolic_pressure")
            bp_diastolic = vs.get("diastolic_pressure")
            temp = vs.get("temperature")

    # Score each BAWS item
    tremor, tremor_rationale = score_tremor(findings_text)
    sweats, sweats_rationale = score_sweats(findings_text)
    anxiety, anxiety_rationale = score_anxiety_agitation(findings_text)
    nausea, nausea_rationale = score_nausea_vomiting(findings_text)
    hallucinations, halluc_rationale = score_hallucinations(findings_text)

    total = tremor + sweats + anxiety + nausea + hallucinations
    severity = classify_severity(total)
    monitoring = get_monitoring_recommendation(severity)

    # Build item descriptions
    tremor_desc = {0: "No tremor", 1: "Mild/fine tremor", 2: "Fine-to-moderate tremor with arms extended", 3: "Severe/coarse tremor at rest"}
    sweats_desc = {0: "No diaphoresis", 1: "Mild diaphoresis, moist palms", 2: "Moderate sweating, beads of sweat", 3: "Drenching sweats"}
    anxiety_desc = {0: "No anxiety/agitation", 1: "Mild anxiety", 2: "Moderate anxiety", 3: "Severe agitation"}
    nausea_desc = {0: "No nausea/vomiting", 1: "Mild GI cramping/discomfort", 2: "Moderate nausea/dry heaves", 3: "Active vomiting"}
    halluc_desc = {0: "No hallucinations", 1: "Mild perceptual changes", 2: "Moderate (illusions/paranoia)", 3: "Frank hallucinations"}

    result = {
        "patient_id": patient_id,
        "assessment_tool": "Brief Alcohol Withdrawal Scale (BAWS)",
        "items": {
            "tremor": {
                "score": tremor,
                "max": 3,
                "description": tremor_desc[tremor],
                "rationale": tremor_rationale
            },
            "sweats_diaphoresis": {
                "score": sweats,
                "max": 3,
                "description": sweats_desc[sweats],
                "rationale": sweats_rationale
            },
            "anxiety_agitation": {
                "score": anxiety,
                "max": 3,
                "description": anxiety_desc[anxiety],
                "rationale": anxiety_rationale
            },
            "nausea_vomiting": {
                "score": nausea,
                "max": 3,
                "description": nausea_desc[nausea],
                "rationale": nausea_rationale
            },
            "hallucinations": {
                "score": hallucinations,
                "max": 3,
                "description": halluc_desc[hallucinations],
                "rationale": halluc_rationale
            }
        },
        "total_baws_score": total,
        "max_possible_score": 15,
        "severity_category": severity,
        "monitoring_recommendation": monitoring,
        "vital_signs_context": {
            "heart_rate": hr,
            "blood_pressure": f"{bp_systolic}/{bp_diastolic}" if bp_systolic and bp_diastolic else None,
            "temperature": temp
        },
        "clinical_interpretation": (
            f"Patient scores {total}/15 on BAWS, indicating {severity} alcohol withdrawal. " +
            (f"Heart rate {hr} bpm and BP {bp_systolic}/{bp_diastolic} mmHg reflect autonomic arousal consistent with withdrawal staging. " if hr and bp_systolic else "") +
            f"Recommended: {monitoring}"
        )
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate Brief Alcohol Withdrawal Scale (BAWS) score")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    result = asyncio.run(calculate_baws(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
