#!/usr/bin/env python3
"""
PHQ-9 (Patient Health Questionnaire-9) Calculator

Scores the 9-item PHQ-9 depression severity measure based on clinical
data extracted from the EHR. Each item is scored 0-3 based on symptom
frequency documented in admission records and examination reports.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ── PHQ-9 item definitions ──────────────────────────────────────────
# Keywords are organized by score level (3=nearly every day, 2=more than
# half the days, 1=several days).  Matching proceeds from level 3 down to
# level 1; the first match wins.  Exclusion keywords override everything.
# More specific phrases (including frequency qualifiers) should be listed
# before generic ones to ensure correct matching.

PHQ9_ITEMS = [
    {
        "id": 1,
        "name": "Anhedonia",
        "description": "Little interest or pleasure in doing things",
        "keywords": {
            "3": ["no interest", "no pleasure", "complete loss of interest",
                    "unable to enjoy", "total anhedonia", "no enjoyment",
                    "cannot enjoy", "lost all interest",
                    "interest nearly every day", "interest nearly every",
                    "little interest nearly every"],
            "2": ["reduced interest most days",
                    "diminished interest most days",
                    "little interest most days",
                    "markedly reduced interest", "significantly reduced interest",
                    "reduced interest", "decreased interest", "less interest",
                    "loss of interest", "little interest", "anhedonia",
                    "diminished interest"],
            "1": ["some loss of interest", "mildly reduced interest",
                    "slight decrease in interest", "occasional anhedonia",
                    "somewhat less interested",
                    "reduced interest several days",
                    "interest several days"],
        },
        "exclude_keywords": ["denies loss of interest", "denies anhedonia",
                              "interest intact", "normal interest"],
    },
    {
        "id": 2,
        "name": "Depressed mood",
        "description": "Feeling down, depressed, or hopeless",
        "keywords": {
            "3": ["depressed most of the day", "constantly down",
                    "deeply depressed", "severely depressed", "pervasive low mood",
                    "depressed nearly every day", "depressed mood nearly every",
                    "hopeless"],
            "2": ["depressed mood more than half",
                    "depressed mood most days",
                    "low mood most days",
                    "depressed mood", "low mood", "feeling down",
                    "feeling depressed", "down most days"],
            "1": ["mildly depressed", "occasionally down", "somewhat down",
                    "low mood at times", "intermittent low mood",
                    "depressed mood several days",
                    "low mood several days"],
        },
        "exclude_keywords": ["denies depression", "denies low mood",
                              "mood normal", "euthymic"],
    },
    {
        "id": 3,
        "name": "Sleep disturbance",
        "description": "Trouble falling or staying asleep, or sleeping too much",
        "keywords": {
            "3": ["insomnia nearly every night", "insomnia nearly daily",
                    "nearly every night", "nightly awakenings", "every night",
                    "severe insomnia", "sleep severely disrupted",
                    "nightly difficulty", "daily sleep difficulty",
                    "wakes every night", "insomnia nearly every"],
            "2": ["insomnia more than half",
                    "difficulty initiating sleep", "difficulty falling asleep",
                    "fragmented sleep", "trouble staying asleep",
                    "poor sleep", "sleep disturbance", "insomnia",
                    "wakes at least once nightly", "nocturnal awakenings",
                    "sleep onset difficulty", "sleep maintenance difficulty"],
            "1": ["occasional insomnia", "mild sleep difficulty",
                    "trouble sleeping sometimes", "occasionally poor sleep",
                    "insomnia several days"],
        },
        "exclude_keywords": ["denies sleep problems", "sleep normal",
                              "sleep intact", "no sleep disturbance"],
    },
    {
        "id": 4,
        "name": "Fatigue",
        "description": "Feeling tired or having little energy",
        "keywords": {
            "3": ["exhausted", "no energy", "completely fatigued",
                    "severe fatigue", "profound fatigue", "extreme tiredness",
                    "debilitating fatigue",
                    "fatigue nearly every day", "fatigue nearly every",
                    "fatigued nearly every"],
            "2": ["fatigue more than half",
                    "low energy more than half",
                    "low energy", "fatigue", "tired", "tiredness",
                    "lethargic", "decreased energy", "lack of energy",
                    "fatigued", "persistent fatigue"],
            "1": ["mildly tired", "somewhat fatigued", "occasional tiredness",
                    "slightly low energy",
                    "fatigue several days", "fatigued several days"],
        },
        "exclude_keywords": ["denies fatigue", "energy normal", "no fatigue",
                              "energy intact"],
    },
    {
        "id": 5,
        "name": "Appetite change",
        "description": "Poor appetite or overeating",
        "keywords": {
            "3": ["severely decreased appetite", "no appetite", "minimal intake",
                    "markedly reduced appetite", "significant weight loss",
                    "substantial weight loss", "large weight loss",
                    "barely eating", "severe appetite loss",
                    "appetite nearly every day"],
            "2": ["decreased appetite with weight loss",
                    "appetite more than half",
                    "decreased appetite", "reduced appetite", "poor appetite",
                    "loss of appetite", "slight weight loss",
                    "appetite decreased", "appetite loss"],
            "1": ["mildly decreased appetite", "slightly reduced appetite",
                    "occasional poor appetite", "minor appetite change",
                    "decreased appetite several days",
                    "appetite several days",
                    "decreased appetite on several days"],
        },
        "exclude_keywords": ["denies appetite change", "appetite normal",
                              "appetite intact", "no appetite change"],
    },
    {
        "id": 6,
        "name": "Guilt/Worthlessness",
        "description": "Feeling bad about yourself or that you are a failure",
        "keywords": {
            "3": ["complete failure", "intense guilt",
                    "overwhelming guilt", "deeply ashamed",
                    "profound worthlessness", "severe self-blame",
                    "pervasive guilt", "worthless nearly every",
                    "completely worthless",
                    "worthlessness nearly every"],
            "2": ["worthlessness", "worthless", "self-blame", "low self-worth",
                    "guilty", "failure", "feeling bad about self",
                    "frequent self-blame", "self-critical",
                    "feeling like a burden", "feelings of worthlessness",
                    "self-criticism", "excessive self-criticism"],
            "1": ["mild guilt", "some self-doubt", "occasional self-blame",
                    "slightly guilty", "mildly self-critical",
                    "self-criticism several days"],
        },
        "exclude_keywords": ["denies guilt", "denies worthlessness",
                              "self-worth intact", "no guilt"],
    },
    {
        "id": 7,
        "name": "Concentration",
        "description": "Trouble concentrating on things",
        "keywords": {
            "3": ["unable to concentrate", "severe difficulty concentrating",
                    "cannot focus", "unable to focus",
                    "severely impaired concentration", "cannot concentrate",
                    "profoundly impaired attention",
                    "concentration nearly every day"],
            "2": ["difficulty concentrating", "impaired concentration",
                    "trouble concentrating", "difficulty focusing",
                    "attention impaired", "mildly impaired concentration",
                    "attention mildly impaired", "reduced concentration",
                    "poor concentration"],
            "1": ["mild difficulty concentrating", "occasional trouble focusing",
                    "slightly impaired concentration",
                    "concentration several days"],
        },
        "exclude_keywords": ["denies concentration problems",
                              "concentration normal", "attention intact",
                              "no concentration difficulty"],
    },
    {
        "id": 8,
        "name": "Psychomotor change",
        "description": "Moving slowly or being fidgety/restless",
        "keywords": {
            "3": ["severely slowed", "markedly restless", "cannot sit still",
                    "grossly psychomotor retarded", "extreme restlessness",
                    "severe psychomotor agitation", "continuously fidgeting",
                    "profoundly restless",
                    "restlessness nearly every day"],
            "2": ["psychomotor restlessness",
                    "psychomotor agitation", "psychomotor change",
                    "mild restlessness/fidgeting",
                    "restlessness", "fidgeting", "fidgety",
                    "restless", "mildly restless",
                    "mild restlessness"],
            "1": ["slightly restless", "mildly fidgety",
                    "occasional restlessness", "subtle psychomotor change",
                    "intermittent restlessness",
                    "restlessness several days",
                    "mild psychomotor restlessness"],
        },
        "exclude_keywords": ["denies restlessness", "no psychomotor change",
                              "psychomotor normal", "no slowing or agitation"],
    },
    {
        "id": 9,
        "name": "Suicidal ideation",
        "description": "Thoughts of being better off dead or hurting yourself",
        "keywords": {
            "3": ["active suicidal ideation", "suicidal plan",
                    "suicidal intent", "wants to die",
                    "suicide plan", "specific plan to die",
                    "intent to die", "planned suicide"],
            "2": ["suicidal thoughts", "thoughts of death",
                    "thoughts of dying", "passive suicidal ideation",
                    "wishes to be dead", "better off dead",
                    "thoughts of self-harm",
                    "suicidal ideation without plan"],
            "1": ["passive thoughts of death",
                    "passive thought of death",
                    "thoughts of death without plan",
                    "thoughts of death without intent",
                    "fleeting thoughts of death",
                    "occasional thought of dying",
                    "brief suicidal thoughts", "transient death wishes",
                    "suicidal ideation on some days",
                    "suicidal ideation some days"],
        },
        "exclude_keywords": ["denies suicidal", "denies thoughts of death",
                              "denies self-harm", "denies si", "denies hi",
                              "no suicidal ideation",
                              "no thoughts of self-harm",
                              "denies thoughts of death or self-harm"],
    },
]


# ── Severity classification ──────────────────────────────────────────
def classify_severity(total_score: int) -> str:
    """Return the PHQ-9 severity category for a given total score."""
    if total_score <= 4:
        return "Minimal"
    elif total_score <= 9:
        return "Mild"
    elif total_score <= 14:
        return "Moderate"
    elif total_score <= 19:
        return "Moderately Severe"
    else:
        return "Severe"


# ── Segment-based context detection ─────────────────────────────────
FREQUENCY_PATTERNS = {
    3: [r'nearly every day', r'nearly every night', r'every night',
        r'\bevery day\b', r'\bdaily\b', r'\bnearly daily\b',
        r'constantly', r'continuously'],
    2: [r'more than half', r'most days', r'majority of days',
        r'frequently'],
    1: [r'several days', r'some days', r'\boccasional\b',
        r'\bintermittent\b', r'\bfleeting\b', r'\btransient\b',
        r'\bbrief\b', r'at times', r'on some days',
        r'\bsome\b'],
}

INTENSITY_DOWNGRADE = [r'\bmild\b', r'\bslight\b', r'\bmildly\b',
                       r'\bslightly\b', r'\bsubtle\b']


def _split_segments(text: str) -> list:
    """Split text into segments by semicolons, periods, or newlines."""
    segments = re.split(r'[;\n]', text)
    return [s.strip() for s in segments if s.strip()]


def _find_keyword_segment(text: str, keyword: str) -> str:
    """
    Find the segment containing the keyword and return it
    with the next segment for context.
    """
    segments = _split_segments(text)
    for i, seg in enumerate(segments):
        if keyword.lower() in seg.lower():
            combined = seg
            if i + 1 < len(segments):
                combined += "; " + segments[i + 1]
            return combined
    return ""


def _detect_frequency(segment: str) -> int:
    """Detect frequency qualifier within a segment. Returns 1, 2, or 3."""
    for level in [3, 2, 1]:
        for pattern in FREQUENCY_PATTERNS[level]:
            if re.search(pattern, segment, re.IGNORECASE):
                return level
    return 0


def _detect_mild_modifier(segment: str) -> bool:
    """Check if mild/slight intensity modifier is in the segment."""
    for pattern in INTENSITY_DOWNGRADE:
        if re.search(pattern, segment, re.IGNORECASE):
            return True
    return False


# ── Keyword-based scoring for a single item ─────────────────────────
def score_item(item: dict, text: str) -> dict:
    """
    Score a single PHQ-9 item based on keyword matching against clinical text.

    Uses segment-based frequency context detection to avoid cross-symptom
    frequency matching. Keywords are matched from highest level (3) down to
    lowest (1); the first match wins. Exclusion keywords override everything.

    Returns a dict with item id, name, score (0-3), and justification.
    """
    text_lower = text.lower()

    # Check exclusion keywords first — if present, score = 0
    for excl in item["exclude_keywords"]:
        if excl.lower() in text_lower:
            return {
                "item": item["id"],
                "name": item["name"],
                "score": 0,
                "justification": f"Exclusion keyword matched: '{excl}'"
            }

    # Try scoring from highest (3) down to lowest (1)
    for score_level in ["3", "2", "1"]:
        for kw in item["keywords"][score_level]:
            kw_lower = kw.lower()
            if kw_lower in text_lower:
                base_score = int(score_level)
                justification = f"Keyword matched: '{kw}' (level {score_level})"

                # Find the segment containing this keyword
                segment = _find_keyword_segment(text, kw)
                if segment:
                    # Check frequency context within the segment
                    freq_level = _detect_frequency(segment)
                    if freq_level > 0 and freq_level != base_score:
                        justification += f"; frequency context adjusted to {freq_level}"
                        base_score = freq_level

                    # Check for intensity downgrade modifiers
                    if base_score > 1 and _detect_mild_modifier(segment):
                        base_score = max(1, base_score - 1)
                        justification += f"; intensity modifier downgraded to {base_score}"

                return {
                    "item": item["id"],
                    "name": item["name"],
                    "score": base_score,
                    "justification": justification
                }

    # No keywords matched — default to 0
    return {
        "item": item["id"],
        "name": item["name"],
        "score": 0,
        "justification": "No relevant keywords found; defaulting to 0"
    }


def extract_rows_from_mcp(result):
    """
    Robustly extract row dicts from MCP query result.

    Expected format: [{"sql_id": 0, "result": [{<row>}, ...]}]
    """
    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            cleaned = re.sub(r'^\s*|\s*$', '', result.strip())
            try:
                result = json.loads(cleaned)
            except json.JSONDecodeError:
                return []

    # If it's a list, it may be the wrapper format
    if isinstance(result, list):
        all_rows = []
        for element in result:
            if isinstance(element, dict) and "result" in element:
                inner = element["result"]
                if isinstance(inner, list):
                    all_rows.extend(inner)
                elif isinstance(inner, dict):
                    all_rows.append(inner)
                elif isinstance(inner, str):
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            all_rows.extend(parsed)
                        elif isinstance(parsed, dict):
                            all_rows.append(parsed)
                    except json.JSONDecodeError:
                        pass
            elif isinstance(element, dict):
                all_rows.append(element)
        return all_rows

    # If it's a dict, try various nesting patterns
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        return parsed
                except json.JSONDecodeError:
                    pass
        for key in ["content", "text", "data"]:
            if key in result:
                val = result[key]
                if isinstance(val, list):
                    return val
                if isinstance(val, str):
                    try:
                        parsed = json.loads(val)
                        if isinstance(parsed, list):
                            return parsed
                    except json.JSONDecodeError:
                        pass

    return []


# ── Main async logic ────────────────────────────────────────────────
async def calculate_phq9(patient_id: str) -> dict:
    """Query the EHR and compute the PHQ-9 score."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ── 1. Fetch clinical text from admission_record ──────────────
    sql_admission = """
        SELECT chief_complaints, present_illness, past_medical_history,
               personal_history, document_content
        FROM admission_record
        WHERE patient_id = '{pid}' AND is_valid = true
        ORDER BY create_time DESC LIMIT 1
    """.format(pid=patient_id)

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    # ── 2. Fetch clinical text from examination_report ────────────
    sql_exam = """
        SELECT exam_findings, medical_history, exam_conclusion,
               clinic_diag_name, intact_exam_report
        FROM examination_report
        WHERE patient_id = '{pid}' AND is_valid = true
        ORDER BY report_time DESC LIMIT 1
    """.format(pid=patient_id)

    result_exam = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_exam}
    )

    await manager.cleanup()

    # ── 3. Concatenate all relevant text for keyword search ───────
    clinical_text = ""

    admission_rows = extract_rows_from_mcp(result_admission)
    for row in admission_rows:
        for field in ["chief_complaints", "present_illness",
                      "past_medical_history", "personal_history",
                      "document_content"]:
            val = row.get(field, "") or ""
            clinical_text += " " + val

    exam_rows = extract_rows_from_mcp(result_exam)
    for row in exam_rows:
        for field in ["exam_findings", "medical_history",
                      "exam_conclusion", "clinic_diag_name",
                      "intact_exam_report"]:
            val = row.get(field, "") or ""
            clinical_text += " " + val

    # ── 4. Score each PHQ-9 item ──────────────────────────────────
    item_results = []
    for item_def in PHQ9_ITEMS:
        scored = score_item(item_def, clinical_text)
        item_results.append(scored)

    total_score = sum(r["score"] for r in item_results)
    severity = classify_severity(total_score)

    # ── 5. Count items with score >= 2 for provisional MDD Dx ────
    items_above_2 = [r for r in item_results if r["score"] >= 2]
    core_items_above_2 = [r for r in item_results
                          if r["score"] >= 2 and r["item"] in (1, 2)]
    provisional_mdd = len(items_above_2) >= 5 and len(core_items_above_2) >= 1

    # ── 6. Build output ───────────────────────────────────────────
    output = {
        "patient_id": patient_id,
        "questionnaire": "PHQ-9 (Patient Health Questionnaire-9)",
        "scoring_method": "Keyword-based extraction from EHR clinical notes",
        "items": item_results,
        "total_score": total_score,
        "max_score": 27,
        "severity": severity,
        "provisional_mdd_criteria_met": provisional_mdd,
        "item9_safety_flag": any(
            r["score"] > 0 for r in item_results if r["item"] == 9
        ),
        "interpretation": {
            "Minimal": "Score 0-4: May not require active treatment; "
                       "monitoring recommended",
            "Mild": "Score 5-9: Watchful waiting; consider re-evaluation; "
                    "may benefit from brief intervention",
            "Moderate": "Score 10-14: Active treatment recommended "
                       "(pharmacotherapy and/or psychotherapy)",
            "Moderately Severe": "Score 15-19: Pharmacotherapy and/or "
                                "psychotherapy strongly recommended",
            "Severe": "Score 20-27: Pharmacotherapy + psychotherapy "
                     "recommended; consider psychiatric referral; "
                     "assess safety"
        }
    }

    return output


# ── CLI entry point ──────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Calculate PHQ-9 score from EHR clinical notes"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient identifier"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_phq9(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
