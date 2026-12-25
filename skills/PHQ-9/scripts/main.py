#!/usr/bin/env python3
"""
PHQ-9 (Patient Health Questionnaire-9) Calculator

Scores each of 9 DSM-criterion depression items (0-3) based on clinical text,
sums to a total (0-27), and classifies severity.
Queries diagnostic_record and examination_report for clinical data.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP tool result into a list of record dicts."""
    data = raw_result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner
        elif "content" in data:
            inner = data["content"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner
        if isinstance(data, dict):
            if "result" in data:
                inner2 = data["result"]
                if isinstance(inner2, str):
                    try:
                        inner2 = json.loads(inner2)
                    except json.JSONDecodeError:
                        return []
                if isinstance(inner2, list):
                    return inner2
                return [inner2]
            return [data]
    if isinstance(data, list):
        records = []
        for item in data:
            if isinstance(item, dict):
                if "result" in item:
                    inner = item["result"]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except json.JSONDecodeError:
                            continue
                    if isinstance(inner, list):
                        records.extend(inner)
                    elif isinstance(inner, dict):
                        records.append(inner)
                else:
                    records.append(item)
            elif isinstance(item, str):
                try:
                    parsed = json.loads(item)
                    if isinstance(parsed, list):
                        records.extend(parsed)
                    elif isinstance(parsed, dict):
                        records.append(parsed)
                except json.JSONDecodeError:
                    continue
        return records
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for patient clinical data relevant to PHQ-9 scoring."""
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, chief_complaints, present_illness,
                   past_medical_history, personal_history, admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC LIMIT 5
            """
        }
    )
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC LIMIT 10
            """
        }
    )
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, clinic_diag_name, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC LIMIT 5
            """
        }
    )

    admission_records = parse_mcp_result(admission_result)
    diag_records = parse_mcp_result(diag_result)
    exam_records = parse_mcp_result(exam_result)

    print(f"DEBUG: parsed admission_records count = {len(admission_records)}", file=sys.stderr)
    print(f"DEBUG: parsed diag_records count = {len(diag_records)}", file=sys.stderr)
    print(f"DEBUG: parsed exam_records count = {len(exam_records)}", file=sys.stderr)

    clinical_text = ""
    for rec in admission_records:
        for field in ["chief_complaints", "present_illness", "past_medical_history",
                      "personal_history", "admission_diagnosis", "initial_diagnosis"]:
            val = rec.get(field, "")
            if val:
                clinical_text += " " + str(val)

    diagnosis_names = []
    for rec in diag_records:
        dn = rec.get("diagnosis_name", "")
        if dn:
            diagnosis_names.append(dn)
            clinical_text += " " + str(dn)

    for rec in exam_records:
        for field in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = rec.get(field, "")
            if val:
                clinical_text += " " + str(val)

    clinical_text = clinical_text.lower()
    print(f"DEBUG: clinical_text = {clinical_text[:500]}", file=sys.stderr)

    return {
        "clinical_text": clinical_text,
        "diagnosis_names": diagnosis_names,
    }


# ---------- Frequency detection ----------

FREQ_NEARLY_DAILY = [
    "nearly every day", "nearly daily", "nearly every night",
    "almost every day", "almost daily", "every day", "every night",
]
FREQ_MORE_THAN_HALF = [
    "more than half the days", "more than half the nights",
    "more than half of the days",
]
FREQ_SEVERAL_DAYS = [
    "several days", "some days", "a few days",
    "occasional", "intermittent",
]


def split_clauses(text):
    """Split clinical text into clauses using semicolons, periods, and commas."""
    clauses = re.split(r'[.;,]\s+', text)
    return [c.strip() for c in clauses if c.strip()]


def find_frequency_in_context(context: str) -> int:
    """Find the highest frequency score in a text context."""
    for kw in FREQ_NEARLY_DAILY:
        if kw in context:
            return 3
    for kw in FREQ_MORE_THAN_HALF:
        if kw in context:
            return 2
    for kw in FREQ_SEVERAL_DAYS:
        if kw in context:
            return 1
    return 0


def find_frequency_for_symptom(clinical_text: str, symptom_keywords: list) -> tuple:
    """Find the best frequency score for a symptom using clause-level matching.

    Splits text into clauses (by ; . ,) and only checks the clause containing
    the symptom keyword. No cross-clause fallback to avoid contamination.

    Returns: (score, matched_keyword, frequency_label)
             score = -1 if symptom not found at all
    """
    # Collect all positions of symptom keywords
    symptom_hits = []
    for kw in symptom_keywords:
        for m in re.finditer(re.escape(kw), clinical_text):
            symptom_hits.append((m.start(), m.end(), kw))

    if not symptom_hits:
        return (-1, "", "")

    clauses = split_clauses(clinical_text)

    best_score = 0
    best_keyword = ""
    best_freq_label = ""
    found_in_clause = False

    for start, end, kw in symptom_hits:
        for clause in clauses:
            if kw in clause:
                found_in_clause = True
                freq = find_frequency_in_context(clause)
                if freq > best_score:
                    best_score = freq
                    best_keyword = kw
                    best_freq_label = {
                        3: "Nearly every day",
                        2: "More than half the days",
                        1: "Several days",
                    }.get(freq, "")
                break

    # If symptom found in a clause but no frequency modifier, default to 1
    if best_score == 0 and found_in_clause:
        best_score = 1
        best_keyword = symptom_hits[0][2]
        best_freq_label = "Several days (default - no frequency modifier in clause)"

    return (best_score, best_keyword, best_freq_label)


# ---------- PHQ-9 item definitions ----------

PHQ9_ITEMS = {
    1: {
        "name": "Anhedonia (Little interest or pleasure in doing things)",
        "keywords": [
            "little interest or pleasure", "little interest", "no interest",
            "lost interest", "anhedonia", "no pleasure", "lost pleasure",
            "cannot enjoy", "decreased interest", "less interest",
            "reduced pleasure", "loss of interest", "little pleasure",
        ],
        "negation": ["no anhedonia", "denies anhedonia", "interest intact",
                     "enjoys activities", "interest preserved"],
    },
    2: {
        "name": "Depressed mood (Feeling down, depressed, or hopeless)",
        "keywords": [
            "depressed mood", "low mood", "feeling down",
            "hopeless", "down mood", "persistent depressive",
            "persistently down", "mood depressed",
        ],
        "negation": ["denies depression", "no depressed mood", "mood intact",
                     "mood normal", "euthymic"],
    },
    3: {
        "name": "Sleep disturbance (Trouble falling/staying asleep, or sleeping too much)",
        "keywords": [
            "insomnia", "trouble falling asleep", "difficulty sleeping",
            "poor sleep", "sleep disturbance", "sleep difficulty",
            "waking up during the night", "sleep onset", "sleep maintenance",
            "difficulty initiating and maintaining sleep", "early morning awakening",
            "trouble sleeping", "sleep problems", "fragmented sleep",
        ],
        "negation": ["no sleep problems", "sleep intact", "denies insomnia",
                     "sleep normal", "sleep well"],
    },
    4: {
        "name": "Fatigue (Feeling tired or having little energy)",
        "keywords": [
            "energy low", "little energy", "exhausted", "low energy",
            "no energy", "decreased energy", "lethargic", "tiring easily",
            "energy decreased", "fatigability", "fatigue", "tired",
        ],
        "negation": ["denies fatigue", "energy normal", "no fatigue",
                     "energy intact"],
    },
    5: {
        "name": "Appetite changes (Poor appetite or overeating)",
        "keywords": [
            "poor appetite", "appetite loss", "loss of appetite",
            "overeating", "appetite changes", "decreased appetite",
            "increased appetite", "reduced appetite", "appetite decreased",
            "no appetite",
        ],
        "negation": ["appetite normal", "denies appetite changes",
                     "no appetite change", "appetite intact"],
    },
    6: {
        "name": "Guilt/Worthlessness (Feeling bad about yourself, or that you are a failure)",
        "keywords": [
            "worthless", "worthlessness", "failure", "guilt", "guilty",
            "feeling bad about yourself", "let yourself down", "let family down",
            "self-blame", "self-criticism", "feeling of worthlessness",
            "feelings of worthlessness", "feeling inadequate", "low self-esteem",
        ],
        "negation": ["denies guilt", "no worthlessness", "self-worth intact",
                     "no self-blame"],
    },
    7: {
        "name": "Concentration problems (Trouble concentrating on things)",
        "keywords": [
            "trouble concentrating", "poor concentration",
            "difficulty concentrating", "cannot concentrate",
            "concentration problems", "unable to focus",
            "impaired concentration", "concentration difficulty",
            "concentration reduced", "reduced concentration",
            "difficulty focusing",
        ],
        "negation": ["denies concentration problems",
                     "no concentration difficulty", "concentration intact"],
    },
    8: {
        "name": "Psychomotor changes (Moving/speaking slowly or being fidgety/restless)",
        "keywords": [
            "psychomotor agitation", "psychomotor retardation",
            "moving slowly", "speaking slowly",
            "restless", "fidgety", "restlessness", "agitated",
        ],
        "negation": ["denies restlessness", "no psychomotor changes",
                     "psychomotor normal"],
    },
    9: {
        "name": "Suicidal ideation (Thoughts of being better off dead or hurting yourself)",
        "keywords": [
            "suicidal ideation", "suicidal thoughts", "thoughts of death",
            "want to die", "better off dead", "self-harm thoughts",
            "passive suicidal", "thoughts of dying",
            "thoughts of being better off dead",
        ],
        "negation": ["denies suicidal", "denies self-harm", "no suicidal",
                     "denies thoughts of self-harm", "no thoughts of self-harm",
                     "denies thoughts of death", "no suicidal ideation"],
    },
}


def is_negated_in_context(text: str, keyword: str) -> bool:
    """Check if a keyword is preceded by a negation word in the same clause."""
    if keyword not in text:
        return False
    idx = text.index(keyword)
    prefix_start = max(0, idx - 25)
    prefix = text[prefix_start:idx]
    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "absent "]
    for neg in negation_words:
        if neg in prefix:
            last_neg_idx = prefix.rfind(neg)
            between = prefix[last_neg_idx + len(neg):]
            if not between.strip():
                return True
    return False


def score_phq9_item(item_num: int, clinical_text: str) -> dict:
    """Score a single PHQ-9 item using clause-level frequency-aware matching."""
    item_info = PHQ9_ITEMS.get(item_num, {})
    if not item_info:
        return {"item": item_num, "name": "Unknown", "score": 0, "reasoning": "Item not found"}

    # 1. Find symptom matches with frequency (clause-level)
    freq_score, matched_kw, freq_label = find_frequency_for_symptom(
        clinical_text, item_info["keywords"]
    )

    # 2. Filter out negated keywords
    # If the matched keyword is negated in context, skip it
    if matched_kw and is_negated_in_context(clinical_text, matched_kw):
        freq_score = -1  # Treat as not found
        matched_kw = ""
        freq_label = ""

    # 3. Special handling for Item 9 (suicidal ideation)
    if item_num == 9 and freq_score <= 0:
        # Check for any suicidal ideation keywords (even negated context)
        for kw in item_info["keywords"]:
            if kw in clinical_text and not is_negated_in_context(clinical_text, kw):
                if "passive suicidal" in clinical_text:
                    if "without plan" in clinical_text or "no plan" in clinical_text:
                        return {
                            "item": item_num,
                            "name": item_info["name"],
                            "score": 1,
                            "reasoning": "Passive suicidal ideation without plan/intent → score 1",
                        }
                    else:
                        return {
                            "item": item_num,
                            "name": item_info["name"],
                            "score": 2,
                            "reasoning": "Passive suicidal ideation present → score 2",
                        }
                else:
                    return {
                        "item": item_num,
                        "name": item_info["name"],
                        "score": 1,
                        "reasoning": f"Suicidal ideation keyword '{kw}' present → score 1 (minimum for endorsement)",
                    }

    # 4. Check explicit negation phrases
    negation_found = None
    for kw in item_info.get("negation", []):
        if kw in clinical_text:
            negation_found = kw
            break

    # 5. If positive frequency found, it overrides general negation
    if freq_score > 0:
        return {
            "item": item_num,
            "name": item_info["name"],
            "score": freq_score,
            "reasoning": f"Symptom '{matched_kw}' with frequency: {freq_label} → Score {freq_score}"
            + (f" (negation '{negation_found}' present but overridden by specific positive finding)" if negation_found else ""),
        }

    # 6. If negation found and no positive symptom
    if negation_found:
        return {
            "item": item_num,
            "name": item_info["name"],
            "score": 0,
            "reasoning": f"Negation keyword found: '{negation_found}'",
        }

    # 7. No symptom mentioned
    return {
        "item": item_num,
        "name": item_info["name"],
        "score": 0,
        "reasoning": "No relevant clinical mention found; defaulting to 0",
    }


def classify_severity(total_score: int) -> str:
    if total_score <= 4:
        return "Minimal depression"
    elif total_score <= 9:
        return "Mild depression"
    elif total_score <= 14:
        return "Moderate depression"
    elif total_score <= 19:
        return "Moderately severe depression"
    else:
        return "Severe depression"


def assess_functional_impairment(total_score: int) -> str:
    if total_score <= 4:
        return "Symptoms unlikely to cause significant functional impairment."
    elif total_score <= 9:
        return "Mild functional impairment possible; may affect some daily activities."
    elif total_score <= 14:
        return "Moderate functional impairment likely; clinically significant interference with daily functioning."
    elif total_score <= 19:
        return "Significant functional impairment; substantial difficulty in work, social, and daily activities."
    else:
        return "Severe functional impairment; major disruption across most life domains."


def treatment_recommendation(total_score: int, item9_score: int) -> str:
    recommendations = []
    if item9_score > 0:
        recommendations.append("CRITICAL: Item 9 (suicidal ideation) is positive - immediate safety assessment required.")
    if total_score <= 4:
        recommendations.append("Treatment: Monitor and reassess; may not require active treatment.")
    elif total_score <= 9:
        recommendations.append("Treatment: Watchful waiting with psychoeducation; consider counseling.")
    elif total_score <= 14:
        recommendations.append("Treatment: Active treatment indicated - psychotherapy and/or pharmacotherapy.")
    elif total_score <= 19:
        recommendations.append("Treatment: Pharmacotherapy and/or psychotherapy strongly recommended.")
    else:
        recommendations.append("Treatment: Pharmacotherapy plus psychotherapy; psychiatric referral recommended.")
    return " ".join(recommendations)


async def calculate_phq9(patient_id: str) -> dict:
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        patient_data = await query_patient_data(patient_id, manager)
        clinical_text = patient_data["clinical_text"]

        if not clinical_text.strip():
            return {
                "error": f"No clinical data found for patient {patient_id}",
                "phq9_total_score": None,
                "severity": None,
            }

        item_scores = []
        for i in range(1, 10):
            result = score_phq9_item(i, clinical_text)
            item_scores.append(result)

        total_score = sum(item["score"] for item in item_scores)
        severity = classify_severity(total_score)
        functional_impact = assess_functional_impairment(total_score)
        item9_score = item_scores[8]["score"]
        treatment = treatment_recommendation(total_score, item9_score)

        return {
            "patient_id": patient_id,
            "instrument": "PHQ-9 (Patient Health Questionnaire-9)",
            "item_scores": item_scores,
            "phq9_total_score": total_score,
            "severity": severity,
            "functional_impact": functional_impact,
            "item_9_critical": item9_score > 0,
            "treatment_recommendation": treatment,
            "clinical_text_source": clinical_text[:500] + "..." if len(clinical_text) > 500 else clinical_text,
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="PHQ-9 Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID to calculate PHQ-9 for")
    args = parser.parse_args()
    result = asyncio.run(calculate_phq9(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
