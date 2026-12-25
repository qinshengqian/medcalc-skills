#!/usr/bin/env python3
"""
Patient Health Questionnaire-4 (PHQ-4) Calculator

Ultra-brief screening tool for depression and anxiety combining PHQ-2 and GAD-2.

Items (scored 0-3: Not at all, Several days, More than half the days, Nearly every day):
1. Little interest or pleasure in doing things? (Depression - PHQ-2)
2. Feeling down, depressed, or hopeless? (Depression - PHQ-2)
3. Feeling nervous, anxious, or on edge? (Anxiety - GAD-2)
4. Not being able to stop or control worrying? (Anxiety - GAD-2)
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
    """Query EHR database for patient clinical data relevant to PHQ-4 scoring."""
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
            ORDER BY diagnosis_time DESC LIMIT 10
            """
        }
    )
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, clinic_diag_name, medical_history,
                   intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 5
            """
        }
    )

    admission_records = parse_mcp_result(admission_result)
    diag_records = parse_mcp_result(diag_result)
    exam_records = parse_mcp_result(exam_result)

    print(f"  Loaded {len(admission_records)} admission, {len(diag_records)} diagnostic, {len(exam_records)} exam records", file=sys.stderr)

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
        for field in ["exam_findings", "exam_conclusion", "medical_history",
                      "intact_exam_report", "clinic_diag_name"]:
            val = rec.get(field, "")
            if val:
                clinical_text += " " + str(val)

    clinical_text = clinical_text.lower()

    return {
        "clinical_text": clinical_text,
        "diagnosis_names": diagnosis_names,
    }


# ---------- Frequency detection ----------

FREQ_NEARLY_DAILY = [
    "nearly every day", "nearly daily", "nearly every night",
    "almost every day", "almost daily", "every day", "every night",
    "most days", "most nights", "most of the time",
    "persistent", "constantly", "constant", "ongoing", "chronic",
]
FREQ_MORE_THAN_HALF = [
    "more than half the days", "more than half the nights",
    "more than half of the days",
    "frequent", "regularly", "often",
]
FREQ_SEVERAL_DAYS = [
    "several days", "some days", "a few days",
    "occasional", "intermittent", "sometimes",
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

    Returns: (score, matched_keyword, frequency_label)
             score = -1 if symptom not found at all
    """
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


# ---------- PHQ-4 item definitions ----------

PHQ4_ITEMS = {
    1: {
        "name": "Anhedonia (Little interest or pleasure in doing things)",
        "subscale": "depression",
        "keywords": [
            "little interest or pleasure", "little interest", "no interest",
            "lost interest", "anhedonia", "no pleasure", "lost pleasure",
            "cannot enjoy", "decreased interest", "less interest",
            "reduced pleasure", "loss of interest", "little pleasure",
            "reduced interest", "markedly reduced interest",
        ],
        "negation": ["no anhedonia", "denies anhedonia", "interest intact",
                     "enjoys activities", "interest preserved",
                     "denies loss of interest"],
    },
    2: {
        "name": "Depressed mood (Feeling down, depressed, or hopeless)",
        "subscale": "depression",
        "keywords": [
            "depressed mood", "low mood", "feeling down",
            "hopeless", "down mood", "persistent depressive",
            "persistently down", "mood depressed",
            "feeling down and anxious",
        ],
        "negation": ["denies depression", "no depressed mood", "mood intact",
                     "mood normal", "euthymic"],
    },
    3: {
        "name": "Anxiety (Feeling nervous, anxious, or on edge)",
        "subscale": "anxiety",
        "keywords": [
            "nervous", "anxious", "on edge", "anxiety",
            "feeling nervous", "feeling anxious", "tension",
            "fidgeting", "restlessness", "restless",
            "mildly anxious", "mildly restless",
        ],
        "negation": ["denies anxiety", "no anxiety", "not anxious",
                     "calm", "relaxed"],
    },
    4: {
        "name": "Worry (Not being able to stop or control worrying)",
        "subscale": "anxiety",
        "keywords": [
            "worry", "worrying", "cannot stop worrying",
            "unable to control worry", "uncontrollable worry",
            "excessive worry", "rumination", "ruminat",
            "trouble relaxing",
        ],
        "negation": ["denies worry", "no worry", "no excessive worry"],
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


def score_phq4_item(item_num: int, clinical_text: str) -> dict:
    """Score a single PHQ-4 item using clause-level frequency-aware matching."""
    item_info = PHQ4_ITEMS.get(item_num, {})
    if not item_info:
        return {"item": item_num, "name": "Unknown", "subscale": "unknown",
                "score": 0, "reasoning": "Item not found"}

    # 1. Find symptom matches with frequency (clause-level)
    freq_score, matched_kw, freq_label = find_frequency_for_symptom(
        clinical_text, item_info["keywords"]
    )

    # 2. Filter out negated keywords
    if matched_kw and is_negated_in_context(clinical_text, matched_kw):
        freq_score = -1
        matched_kw = ""
        freq_label = ""

    # 3. Check explicit negation phrases
    negation_found = None
    for kw in item_info.get("negation", []):
        if kw in clinical_text:
            negation_found = kw
            break

    # 4. If positive frequency found, it overrides general negation
    if freq_score > 0:
        return {
            "item": item_num,
            "name": item_info["name"],
            "subscale": item_info["subscale"],
            "score": freq_score,
            "reasoning": (
                f"Symptom '{matched_kw}' with frequency: {freq_label}"
                f" -> Score {freq_score}"
                + (f" (negation '{negation_found}' present but overridden"
                   f" by specific positive finding)" if negation_found else "")
            ),
        }

    # 5. If negation found and no positive symptom
    if negation_found:
        return {
            "item": item_num,
            "name": item_info["name"],
            "subscale": item_info["subscale"],
            "score": 0,
            "reasoning": f"Negation keyword found: '{negation_found}'",
        }

    # 6. No symptom mentioned
    return {
        "item": item_num,
        "name": item_info["name"],
        "subscale": item_info["subscale"],
        "score": 0,
        "reasoning": "No relevant clinical mention found; defaulting to 0",
    }


def classify_phq4_severity(total_score: int) -> str:
    """Classify overall PHQ-4 severity."""
    if total_score <= 2:
        return "Normal"
    elif total_score <= 5:
        return "Mild"
    elif total_score <= 8:
        return "Moderate"
    else:
        return "Severe"


def interpret_subscale(subscale_score: int, subscale_name: str) -> str:
    """Interpret PHQ-2 or GAD-2 subscale results."""
    if subscale_score >= 3:
        if subscale_name == "depression":
            return ("Positive screen for depression (PHQ-2 >= 3): "
                    "Recommend full assessment with PHQ-9")
        else:
            return ("Positive screen for anxiety (GAD-2 >= 3): "
                    "Recommend full assessment with GAD-7")
    else:
        return f"Negative screen for {subscale_name} (score < 3)"


async def calculate_phq4(patient_id: str) -> dict:
    """Main calculation function for PHQ-4."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        patient_data = await query_patient_data(patient_id, manager)
        clinical_text = patient_data["clinical_text"]

        if not clinical_text.strip():
            return {
                "error": f"No clinical data found for patient {patient_id}",
                "phq4_total_score": None,
                "severity": None,
            }

        # Score each item
        item_scores = []
        for i in range(1, 5):
            result = score_phq4_item(i, clinical_text)
            item_scores.append(result)

        # Calculate subscale and total scores
        phq2_score = item_scores[0]["score"] + item_scores[1]["score"]
        gad2_score = item_scores[2]["score"] + item_scores[3]["score"]
        total_score = phq2_score + gad2_score

        severity = classify_phq4_severity(total_score)
        depression_screen = "Positive" if phq2_score >= 3 else "Negative"
        anxiety_screen = "Positive" if gad2_score >= 3 else "Negative"
        depression_interpretation = interpret_subscale(phq2_score, "depression")
        anxiety_interpretation = interpret_subscale(gad2_score, "anxiety")

        return {
            "patient_id": patient_id,
            "instrument": "PHQ-4 (Patient Health Questionnaire-4)",
            "item_scores": item_scores,
            "phq2_depression_subscore": phq2_score,
            "gad2_anxiety_subscore": gad2_score,
            "phq4_total_score": total_score,
            "phq4_severity": severity,
            "depression_screen": depression_screen,
            "anxiety_screen": anxiety_screen,
            "depression_interpretation": depression_interpretation,
            "anxiety_interpretation": anxiety_interpretation,
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="PHQ-4 Calculator")
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID to calculate PHQ-4 for"
    )
    args = parser.parse_args()
    result = asyncio.run(calculate_phq4(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
