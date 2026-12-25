#!/usr/bin/env python3
"""
Shortened Modified Fatigue Impact Scale (MFIS) Calculator

Calculates the 5-item Shortened MFIS score from patient-reported
fatigue responses stored in the EHR examination_report and admission_record tables.

Items (from the full 21-item MFIS, questions 1, 9, 10, 17, 19):
  1. I have been less alert.
  2. I have been limited in my ability to do things away from home.
  3. I have had trouble maintaining physical effort for long periods.
  4. I have been less able to complete tasks that require physical effort.
  5. I have had trouble concentrating.

Each item is scored 0 (Never) to 4 (Almost Always).
Total score range: 0-20. Higher = more severe fatigue impact.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# Scoring map for response text → numeric value
SCORING_MAP = {
    "never": 0,
    "rarely": 1,
    "sometimes": 2,
    "often": 3,
    "almost always": 4,
}

# Item keywords to search for in the report text
MFIS_ITEMS = [
    {
        "keyword": "less alert",
        "label": "I have been less alert.",
        "alt_keywords": ["feeling less alert", "less alert", "less alert.*fatigue",
                         "mentally sluggish", "mental fog", "brain fog",
                         "difficulty.*staying alert", "trouble staying alert"],
    },
    {
        "keyword": "limited doing things away from home",
        "label": "I have been limited in my ability to do things away from home.",
        "alt_keywords": ["limited.*away from home", "limited in activities away from home",
                         "difficulty.*away from home",
                         "outdoor chores.*difficult", "outdoor activities.*difficult",
                         "limiting.*activities outside", "activities outside.*home.*difficult",
                         "limiting.*outside.*home", "limited.*outside.*home",
                         "difficulty.*outdoor", "trouble.*outdoor",
                         "trouble.*climbing stairs", "trouble.*getting up from",
                         "difficulty.*climbing stairs", "difficulty.*getting up from"],
    },
    {
        "keyword": "trouble maintaining physical effort",
        "label": "I have had trouble maintaining physical effort for long periods.",
        "alt_keywords": ["trouble maintaining physical effort",
                         "trouble sustaining physical effort",
                         "difficulty maintaining physical effort",
                         "difficulty maintaining.*physical effort",
                         "trouble.*(maintaining|sustaining).*physical effort",
                         "difficulty with.*heavy", "heavy.*difficult",
                         "heavy lifting.*difficult", "difficulty.*sustained.*effort",
                         "fatigue.*limiting", "fatigue.*physical",
                         "difficulty.*prolonged.*activity",
                         "trouble.*prolonged.*physical"],
    },
    {
        "keyword": "less able to complete tasks",
        "label": "I have been less able to complete tasks that require physical effort.",
        "alt_keywords": ["less able to complete tasks",
                         "less able to complete physically demanding tasks",
                         "unable to complete.*physical",
                         "trouble.*physical task",
                         "difficulty.*physical task",
                         "trouble getting up from a chair",
                         "trouble climbing stairs",
                         "difficulty getting up from a chair",
                         "difficulty climbing stairs",
                         "difficulty with dressing", "difficulty opening",
                         "difficulty with.*lifting", "difficulty with.*chores",
                         "difficulty.*grip", "difficulty.*reaching",
                         "difficulty.*standing from a chair",
                         "difficulty.*stairs",
                         "functional difficulty.*gripping",
                         "difficulty.*heavy tasks",
                         "difficulty.*heavy.*task"],
    },
    {
        "keyword": "trouble concentrating",
        "label": "I have had trouble concentrating.",
        "alt_keywords": ["trouble concentrating", "difficulty concentrating",
                         "difficulty.*concentration", "trouble.*concentrat",
                         "difficulty.*focusing", "trouble.*focusing",
                         "difficulty.*attention", "trouble.*attention",
                         "can't concentrate", "cannot concentrate",
                         "hard to focus", "hard to concentrate"],
    },
]

# Frequency qualifier patterns and their MFIS score equivalents
FREQUENCY_PATTERNS = [
    (r"almost always|constantly|continuously|unable to|cannot|can't", 4),
    (r"often|frequently|regularly|much of the time|much difficulty|very difficult|great difficulty", 3),
    (r"sometimes|at times|occasionally|periodically|on and off|some difficulty|somewhat difficult|moderate difficulty|difficult(?!y)", 2),
    (r"rarely|seldom|infrequently|once in a while|mild difficulty|slight difficulty|a little difficulty|minor difficulty", 1),
    (r"never|not at all|no (problem|difficulty|trouble)", 0),
]


def parse_structured_response(text: str, keyword: str) -> int:
    """Extract a structured MFIS response value for a given keyword from report text.
    Looks for pattern: keyword text [optional additional text] - response_value
    e.g. 'Less alert - often' or 'Less able to complete tasks needing physical effort - often'
    """
    pattern = rf"{re.escape(keyword)}[^\n]*?[-\u2013\u2014:]\s*(\w[^;\n]*)"
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        response_text = match.group(1).strip().lower()
        for key, value in SCORING_MAP.items():
            if key in response_text:
                return value
    return -1  # Sentinel: not found via structured parse


def _split_into_clauses(text: str) -> list:
    """Split text into clauses at sentence/clause delimiters.

    Delimiters: semicolons, periods, exclamation marks, question marks.
    Returns list of (clause_text, clause_start_offset) tuples.
    """
    clauses = []
    current_start = 0
    for i, ch in enumerate(text):
        if ch in '.;!?':
            clause = text[current_start:i].strip()
            if clause:
                clauses.append((clause, current_start))
            current_start = i + 1
    # Last clause (if any text remains after the last delimiter)
    remaining = text[current_start:].strip()
    if remaining:
        clauses.append((remaining, current_start))
    return clauses


def parse_narrative_response(text: str, alt_keywords: list) -> int:
    """Extract MFIS score from clinical narrative text using keyword and frequency detection.

    Strategy: Split text into clauses at sentence/clause boundaries (semicolons, periods).
    For each clause, search for keyword matches and frequency qualifiers within that
    clause only. This prevents cross-clause qualifier bleeding (e.g.,
    'difficulty with X; no difficulty with Y' should not let 'no difficulty' zero out
    the 'difficulty with X' finding).

    We prioritize qualifiers that precede the keyword within the same clause, and
    only fall back to post-keyword qualifiers if no preceding one is found.
    """
    best_before_score = -1
    best_before_distance = float('inf')
    best_after_score = -1
    best_after_distance = float('inf')
    any_keyword_found = False

    clauses = _split_into_clauses(text)

    for kw in alt_keywords:
        # Make keyword pattern clause-safe: replace .* with [^.;!?]* to prevent
        # matching across clause boundaries within a single regex
        safe_kw = kw.replace('.*', '[^.;!?]*')
        for clause_text, clause_offset in clauses:
            for match in re.finditer(safe_kw, clause_text, re.IGNORECASE):
                any_keyword_found = True
                context = clause_text.lower()

                for freq_pattern, score in FREQUENCY_PATTERNS:
                    for freq_match in re.finditer(freq_pattern, context):
                        freq_pos = clause_offset + freq_match.start()
                        match_start = clause_offset + match.start()
                        match_end = clause_offset + match.end()
                        if freq_pos < match_start:
                            # Qualifier is BEFORE the keyword – prioritize this
                            distance = match_start - freq_pos
                            if distance < best_before_distance:
                                best_before_distance = distance
                                best_before_score = score
                        else:
                            # Qualifier is AFTER the keyword – secondary priority
                            distance = freq_pos - match_end
                            if distance < best_after_distance:
                                best_after_distance = distance
                                best_after_score = score

    # Prefer qualifiers that appear before the keyword
    if best_before_score >= 0:
        return best_before_score
    if best_after_score >= 0:
        return best_after_score

    # Check if any keyword was found at all (without frequency qualifier)
    if any_keyword_found:
        return 2  # Default to "Sometimes" if symptom mentioned without qualifier

    return -1  # Sentinel: not found via narrative parse


def classify_fatigue(score: int) -> str:
    """Classify fatigue severity based on total MFIS score."""
    if score <= 8:
        return "Mild fatigue impact"
    elif score <= 13:
        return "Moderate fatigue impact"
    else:
        return "Severe fatigue impact"


def _parse_sql_result(raw) -> list:
    """Normalize the SQL executor output into a list of row dicts."""
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    if isinstance(parsed, list) and len(parsed) > 0 and "result" in parsed[0]:
        result = parsed[0]["result"]
        if isinstance(result, list):
            return result
        return []  # "result" is a string (e.g. "No results returned")
    if isinstance(parsed, dict) and "result" in parsed:
        result = parsed["result"]
        if isinstance(result, list):
            return result
        return []
    if isinstance(parsed, list):
        return parsed
    return []


async def compute_mfis(patient_id: str) -> dict:
    """Query EHR and compute the Shortened MFIS score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # --- Gather text from both examination_report and admission_record ---
        combined_text = ""
        sources = []

        # 1) Examination report
        sql_exam = f"""
        SELECT intact_exam_report
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND is_valid IS NOT FALSE
        ORDER BY report_time DESC NULLS LAST
        LIMIT 1;
        """
        res_exam = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_exam},
        )
        rows_exam = _parse_sql_result(res_exam)
        if rows_exam:
            txt = rows_exam[0].get("intact_exam_report", "") or ""
            if txt:
                combined_text += txt + "\n"
                sources.append("examination_report")

        # 2) Admission record (document_content, present_illness, chief_complaints)
        sql_adm = f"""
        SELECT document_content, present_illness, chief_complaints
        FROM admission_record
        WHERE patient_id = '{patient_id}'
          AND is_valid IS NOT FALSE
        ORDER BY admission_time DESC NULLS LAST
        LIMIT 1;
        """
        res_adm = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_adm},
        )
        rows_adm = _parse_sql_result(res_adm)
        if rows_adm:
            for field in ["document_content", "present_illness", "chief_complaints"]:
                txt = rows_adm[0].get(field, "") or ""
                if txt:
                    combined_text += txt + "\n"
                    if field not in sources:
                        sources.append(f"admission_record.{field}")

        if not combined_text.strip():
            return {"error": f"No relevant clinical text found for patient {patient_id}"}

        # --- Extract and score each MFIS item ---
        item_scores = []
        for item in MFIS_ITEMS:
            # Try structured parse first (exact keyword – dash – response)
            score = parse_structured_response(combined_text, item["keyword"])

            if score < 0:
                # Fall back to narrative keyword + frequency detection
                score = parse_narrative_response(combined_text, item["alt_keywords"])

            if score < 0:
                score = 0  # Default to 0 (Never) if no mention found

            item_scores.append(
                {
                    "item": item["label"],
                    "keyword_matched": item["keyword"],
                    "score": score,
                }
            )

        total_score = sum(entry["score"] for entry in item_scores)
        severity = classify_fatigue(total_score)

        return {
            "patient_id": patient_id,
            "data_sources": sources,
            "items": item_scores,
            "total_score": total_score,
            "max_score": 20,
            "severity": severity,
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Shortened Modified Fatigue Impact Scale (MFIS) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID for whom to calculate the Shortened MFIS",
    )
    args = parser.parse_args()

    result = asyncio.run(compute_mfis(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()