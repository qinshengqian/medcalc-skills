#!/usr/bin/env python3
"""
4 A's Test (4AT) for Delirium Screening

Calculates the 4AT score for a given patient based on EHR data.
The 4AT assesses: Alertness, AMT-4 (cognition), Attention, and Acute change.
A total score >= 4 suggests delirium is likely.

Usage:
    python "4 A's Test for Delirium Screening/scripts/main.py" --patient_id <PATIENT_ID>
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


def parse_args():
    parser = argparse.ArgumentParser(description="4 A's Test for Delirium Screening")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    return parser.parse_args()


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch clinical data from EHR tables needed for 4AT scoring."""

    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    LIMIT 5;
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    admit_query = f"""
    SELECT present_illness, physical_examination, document_content, modified_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY record_time DESC
    LIMIT 1;
    """

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )

    def parse_mcp_result(raw_result, all_rows=False):
        if isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        elif isinstance(raw_result, dict):
            parsed = [raw_result]
        else:
            parsed = raw_result
        if isinstance(parsed, list) and len(parsed) > 0:
            inner = parsed[0]
            if isinstance(inner, dict) and "result" in inner:
                rows = inner["result"]
                if isinstance(rows, list) and len(rows) > 0:
                    if all_rows:
                        return rows
                    else:
                        return rows[0]
        return [] if all_rows else {}

    exam_rows = parse_mcp_result(exam_result, all_rows=True)
    admit_data = parse_mcp_result(admit_result, all_rows=False)

    combined_exam = {
        "exam_findings": " ".join(row.get("exam_findings", "") for row in exam_rows if row.get("exam_findings")),
        "exam_conclusion": " ".join(row.get("exam_conclusion", "") for row in exam_rows if row.get("exam_conclusion")),
        "medical_history": " ".join(row.get("medical_history", "") for row in exam_rows if row.get("medical_history")),
        "clinic_diag_name": " ".join(row.get("clinic_diag_name", "") for row in exam_rows if row.get("clinic_diag_name"))
    }

    return {
        "exam": combined_exam,
        "admission": admit_data
    }


def score_alertness(exam_findings: str, physical_exam: str, document_content: str = "") -> dict:
    """
    Score Alertness component of the 4AT.
    - 0: Normal OR mild sleepiness for <10 seconds after waking, then normal
    - 4: Clearly abnormal (drowsy, lethargic, stuporous, difficult to arouse)
    """
    combined = (exam_findings + " " + physical_exam + " " + document_content).lower()

    mild_patterns = [
        "mild sleepiness", "briefly awaken then normal", "briefly sleepy then normal",
        "sleepy on waking then normal", "light sedation",
        "drowsiness then sustained wakefulness", "drowsiness then sustained alertness",
        "drowsiness, then sustained", "post-awakening drowsiness then",
        "brief drowsiness then", "(<10 s) post-awakening drowsiness",
        "(<10 s) drowsiness", "brief (<10 s)",
        "post-awakening drowsiness then sustained",
        "briefly sleepy after arousal, then engages",
        "briefly sleepy after arousal then engages",
        "briefly sleepy then engages",
        "sleepy after arousal, then engages",
        "sleepy after arousal then engages",
        "drowsy but arousable, then engages",
        "drowsy but arousable then engages",
        "after arousal, then engages", "after arousal then engages",
        "engages after arousal",
        "briefly drowsy on arousal",
        "drowsy on arousal (<10",
        "drowsy on arousal (< 10",
        "briefly drowsy on arousal (<",
        "drowsiness on arousal (<10",
        "drowsiness on arousal (< 10",
        "briefly drowsy, then alert",
        "briefly drowsy, then awake",
        "briefly drowsy then alert",
        "briefly drowsy then awake",
        "alert and calm; briefly drowsy",
        "alert and calm, briefly drowsy"
    ]
    mild_regex_patterns = [
        r"brief\s*\(\s*<?\s*10\s*s\s*\)\s+post-awakening\s+drowsiness",
        r"drowsiness\s+then\s+(sustained|normal|full|awake|alert|engages)",
        r"brief\s+drowsiness\s+then\s+(sustained|normal|full|awake|alert|engages)",
        r"mild\s+(sleepiness|drowsiness)\s+(for|<|less than)\s*10\s*s",
        r"briefly\s+(sleepy|drowsy)\s+after\s+arousal.{0,10}then\s+engages",
        r"sleepy\s+after\s+arousal.{0,10}then\s+engages",
        r"drowsy\s+but\s+arousable.{0,20}then\s+engages",
        r"engages\s+after\s+arousal",
        r"briefly\s+(sleepy|drowsy).{0,15}then\s+engages",
        r"(sleepy|drowsy)\s+but\s+arousable.{0,5}(then|and)\s+engages",
        r"briefly\s+drowsy\s+on\s+arousal\s*\(\s*<?\s*10\s*s\s*\)",
        r"drowsy\s+on\s+arousal\s*\(\s*<?\s*10\s*s\s*\)",
        r"briefly\s+drowsy\s+on\s+arousal",
        r"alert\s+and\s+calm.{0,5}briefly\s+drowsy",
        r"briefly\s+drowsy.{0,10}(then|before)\s+(alert|awake|normal|engages|engaging)",
    ]
    for kw in mild_patterns:
        if kw in combined:
            return {"score": 0, "reason": "Mild sleepiness/drowsiness <10 seconds after waking, then sustained wakefulness (score 0 per 4AT criteria)"}
    for pattern in mild_regex_patterns:
        if re.search(pattern, combined):
            return {"score": 0, "reason": "Mild sleepiness/drowsiness <10 seconds after waking, then sustained wakefulness (score 0 per 4AT criteria)"}

    abnormal_keywords = ["lethargic", "stupor", "obtunded", "comatose", "unresponsive",
                        "difficult to arouse", "cannot arouse", "minimally responsive",
                        "somnolent", "decreased level of consciousness",
                        "depressed level of consciousness"]
    for kw in abnormal_keywords:
        if kw in combined:
            return {"score": 4, "reason": f"Clearly abnormal alertness: '{kw}' documented"}

    if "drowsy" in combined or "drowsiness" in combined:
        return {"score": 4, "reason": "Clearly abnormal alertness: drowsy/drowsiness documented without evidence of rapid recovery to sustained wakefulness"}

    abnormal_arousal_keywords = [
        "arouses briefly to voice", "briefly arouses to voice",
        "arouses briefly", "briefly arouse",
        "eye contact under 10 seconds", "eye contact less than 10 seconds",
        "arousal under 10 seconds", "cannot sustain arousal",
        "unable to sustain arousal", "unable to maintain alertness",
        "cannot maintain alertness", "fades quickly", "loses focus quickly"
    ]
    for kw in abnormal_arousal_keywords:
        if kw in combined:
            return {"score": 4, "reason": f"Clearly abnormal alertness: patient briefly arouses but cannot sustain arousal ('{kw}' documented)"}

    if "fluctuating alertness" in combined or "fluctuating arousal" in combined:
        if any(kw in combined for kw in ["easily arousable", "easily redirected",
                                           "awake, restless", "awake and alert",
                                           "awake, alert"]):
            return {"score": 0, "reason": "Fluctuating alertness but patient is awake and easily arousable; not clearly abnormal per 4AT criteria"}
        else:
            return {"score": 4, "reason": "Fluctuating alertness documented without evidence of easy arousability; considered clearly abnormal"}

    return {"score": 0, "reason": "No abnormal alertness documented; assumed normal"}


def score_amt4(exam_findings: str, physical_exam: str, document_content: str = "") -> dict:
    """
    Score AMT-4 component of the 4AT.
    Ask: age, date of birth, place (hospital), current year.
    - 0: No mistakes
    - 1: 1 mistake
    - 2: ≥2 mistakes or untestable
    """
    combined = (exam_findings + " " + physical_exam + " " + document_content).lower()
    mistakes = 0
    mistake_details = []

    # Check for partial orientation patterns FIRST (e.g., 'oriented to person only' = x1)
    # These override individual item checks since they describe overall orientation
    partial_orientation_mistakes = 0

    # 'oriented to person only' = disoriented to place AND time/year (2 mistakes)
    if re.search(r"oriented\s+to\s+person\s+only", combined):
        partial_orientation_mistakes = 2
        mistake_details.append("place/hospital incorrect (from 'oriented to person only')")
        mistake_details.append("year incorrect (from 'oriented to person only')")
    # 'oriented x0' or 'oriented 0' = disoriented to all
    elif re.search(r"oriented\s+x?0\b", combined) or re.search(r"orientation\s+x?0\b", combined):
        partial_orientation_mistakes = 2
        mistake_details.append("place/hospital incorrect (from 'oriented x0')")
        mistake_details.append("year incorrect (from 'oriented x0')")
    # 'oriented x1' = person only, disoriented to place and time
    elif re.search(r"oriented\s+x1\b", combined) or re.search(r"orientation\s+x1\b", combined):
        partial_orientation_mistakes = 2
        mistake_details.append("place/hospital incorrect (from 'oriented x1')")
        mistake_details.append("year incorrect (from 'oriented x1')")
    # 'oriented x2' typically = person + place OR person + time
    elif re.search(r"oriented\s+x2\b", combined) or re.search(r"orientation\s+x2\b", combined):
        partial_orientation_mistakes = 1
        mistake_details.append("place or year incorrect (from 'oriented x2')")

    # Check for combined statements indicating multiple AMT4 errors
    # e.g. "at least two errors among age, date of birth, location, and current year"
    combined_amt4_error_patterns = [
        r"at least (two|2|three|3|four|4) errors? among (age|date of birth|dob|location|place|hospital|year|current year)",
        r"(two|2|three|3|four|4)\+ errors? (among|in|on) (age|date of birth|dob|location|place|hospital|year|current year|amt[- ]?4|orientation)",
        r"(\d+) errors? (among|in|on) (amt|age|date of birth|dob|location|place|hospital|year)",
        r"at least (two|2|three|3|four|4) (of the )?(four|4) (amt|orientation|cognitive) items? (incorrect|wrong|errors|mistakes)",
        r"made (two|2|three|3|four|4) or more (mistakes|errors) on (amt|the 4|four)"
    ]
    for pattern in combined_amt4_error_patterns:
        match = re.search(pattern, combined)
        if match:
            num_word = match.group(1)
            num_map = {"two": 2, "2": 2, "three": 3, "3": 3, "four": 4, "4": 4}
            num_errors = num_map.get(num_word, 2)
            score = 2 if num_errors >= 2 else 1
            return {"score": score, "reason": f"{num_errors} mistake(s) on AMT-4 per combined documentation: '{match.group(0)}'", "mistakes": num_errors}

    # If no partial orientation pattern found, check individual items
    if partial_orientation_mistakes == 0:
        # Age
        if any(kw in combined for kw in ["disoriented to age", "incorrect age", "does not know age",
                                           "doesn't know age", "unable to state age"]):
            mistakes += 1
            mistake_details.append("age incorrect")
        elif any(kw in combined for kw in ["knows age", "correct age", "oriented to age"]):
            pass

        # Date of birth
        dob_keyword_match = any(kw in combined for kw in ["disoriented to dob", "incorrect dob", "does not know date of birth",
                                           "doesn't know date of birth", "doesn't know dob",
                                           "unable to state date of birth"])
        dob_regex_match = bool(re.search(r"disoriented\s+to.{0,40}(date of birth|dob)", combined))
        if dob_keyword_match or dob_regex_match:
            mistakes += 1
            mistake_details.append("DOB incorrect")
        elif any(kw in combined for kw in ["knows date of birth", "knows dob", "correct dob"]):
            pass

        # Place (hospital)
        place_found = False
        place_keywords = ["disoriented to place", "disoriented to hospital",
                          "disorientation to place", "disorientation to hospital",
                          "doesn't know hospital", "does not know hospital",
                          "doesn't know where", "does not know where",
                          "don't know hospital", "don't know where",
                          "misidentified city", "misidentified place",
                          "misidentified location", "misidentified hospital",
                          "incorrect city", "incorrect place",
                          "couldn't identify city", "could not identify city",
                          "couldn't identify place", "could not identify place",
                          "not oriented to place", "not oriented to city",
                          "not oriented to location",
                          "not fully to location", "not fully oriented to location",
                          "uncertain of hospital", "uncertain of floor",
                          "uncertain of location", "uncertain of place",
                          "inconsistent place orientation",
                          "inconsistent to place",
                          "orientation inconsistent to place",
                          "unable to identify place", "unable to identify city",
                          "unable to identify hospital"]
        for kw in place_keywords:
            if kw in combined:
                place_found = True
                break
        if not place_found:
            if re.search(r"disorient(e|ation)\s+to.{0,30}(hospital|place|building|location|ward|city)", combined):
                place_found = True
            elif re.search(r"not fully.{0,20}(oriented\s+)?to.{0,20}(location|place|hospital|city|ward)", combined):
                place_found = True
            elif re.search(r"uncertain.{0,20}(hospital|floor|place|location|ward|city|building)", combined):
                place_found = True
            elif re.search(r"orientation.{0,40}(misidentif|incorrect|wrong|error|cannot|couldn't|not oriented|missed)", combined):
                place_found = True
            elif re.search(r"missed.{0,20}(hospital|floor|place|building|location|ward|city)", combined):
                place_found = True
            elif re.search(r"(misidentif|incorrect|wrong).{0,20}(city|place|location|hospital|building)", combined):
                place_found = True
            elif re.search(r"not oriented.{0,20}(city|place|location|hospital|building)", combined):
                place_found = True
            elif re.search(r"(couldn't|could not|unable to).{0,20}(identify|name|state).{0,20}(city|place|location|hospital|building)", combined):
                place_found = True
        if place_found:
            mistakes += 1
            mistake_details.append("place/hospital incorrect")

        # Year
        year_found = False
        year_keywords = ["incorrect year", "doesn't know year", "does not know year",
                         "incorrect time to the nearest hour", "disoriented to year",
                         "not oriented to year", "unable to state year",
                         "doesn't know the year", "does not know the year",
                         "missed current year", "missed the year",
                         "wrong year", "unable to give year",
                         "inconsistently oriented to time",
                         "fluctuating orientation to time"]
        for kw in year_keywords:
            if kw in combined:
                year_found = True
                break
        if not year_found:
            if re.search(r"disoriented\s+to.{0,20}(year|time)", combined):
                year_found = True
            elif re.search(r"not oriented.{0,20}(year|time|date)", combined):
                year_found = True
            elif re.search(r"missed.{0,20}(year|date of week|day of week)", combined):
                year_found = True
            elif re.search(r"(fluctuating|inconsistent).{0,30}orientation.{0,20}(time|year|date)", combined):
                year_found = True
        if year_found:
            mistakes += 1
            mistake_details.append("year incorrect")

    # Use partial_orientation_mistakes if available, otherwise use individual mistakes
    total_mistakes = partial_orientation_mistakes if partial_orientation_mistakes > 0 else mistakes

    # Check if untestable due to severely altered arousal
    orientation_intact_patterns = [
        r"orientation.{0,20}intact",
        r"oriented.{0,20}(correctly|intact|appropriately)",
        r"intact.{0,30}orientation",
        r"orientation.{0,20}(to date|to place|to time|to year|to city)",
        r"(knows|correct|intact).{0,20}(age|date of birth|dob|place|year|hospital)",
        r"oriented to (date|day|place|city|time|year)",
        r"sufficiently arousable to participate",
        r"able to participate.{0,20}testing"
    ]
    # Also check for documented orientation testing (even with errors) which proves testability
    orientation_tested_patterns = [
        r"disoriented.{0,30}(hospital|place|location|city|ward|building)",
        r"disoriented.{0,30}(year|time|date)",
        r"oriented.{0,5}x[0-3]",
        r"cooperative with.{0,20}(prompt|command|question)",
        r"answers.{0,20}(question|prompt)",
        r"mistake.{0,10}(age|dob|place|year|hospital)",
        r"(incorrect|wrong).{0,20}(age|dob|place|year|hospital)",
        r"unable to (identify|state|name).{0,20}(hospital|place|location|city|year)"
    ]
    has_documented_orientation = any(re.search(p, combined) for p in orientation_intact_patterns)
    has_documented_testing = any(re.search(p, combined) for p in orientation_tested_patterns)

    if has_documented_orientation or has_documented_testing:
        pass  # Test was performed; score based on mistakes, not untestable
    elif any(kw in combined for kw in ["drowsy", "somnolent", "obtunded", "stupor",
                                       "cannot speak", "unable to speak",
                                       "no verbal response", "unresponsive"]):
        return {"score": 2, "reason": "AMT-4 untestable (score 2): severely altered arousal prevents meaningful response", "mistakes": total_mistakes}

    if "untestable" in combined and "amt" in combined:
        return {"score": 2, "reason": "AMT-4 untestable", "mistakes": None}

    if total_mistakes == 0:
        score = 0
    elif total_mistakes == 1:
        score = 1
    else:
        score = 2

    return {"score": score, "reason": f"{total_mistakes} mistake(s) on AMT-4: {', '.join(mistake_details) if mistake_details else 'none'}", "mistakes": total_mistakes}


def score_attention(exam_findings: str, physical_exam: str, document_content: str = "") -> dict:
    """
    Score Attention component of the 4AT.
    Instruct patient to list months backward from December.
    - 0: Lists ≥7 months correctly
    - 1: Starts but lists <7 months, or refuses to start
    - 2: Untestable (cannot start because unwell, drowsy, inattentive)
    """
    combined = (exam_findings + " " + physical_exam + " " + document_content).lower()

    started_but_incomplete_keywords = [
        "unable to complete months in reverse",
        "began months in reverse but", "begins months in reverse but",
        "months in reverse but stopped", "months in reverse but unable",
        "months in reverse but couldn't", "months in reverse but could not",
        "could not complete months backward", "couldn't complete months backward",
        "unable to complete months backward",
        "got stuck on months", "got stuck counting",
        "unable to finish months", "could not finish months backward",
        "couldn't finish months backward",
        "started months backward", "started months in reverse",
        "began counting backward",
        "months backward but", "months in reverse but",
        "months backward truncated", "months in reverse truncated",
        "truncated months backward", "truncated months in reverse"
    ]
    for kw in started_but_incomplete_keywords:
        if kw in combined:
            return {"score": 1, "reason": f"Started months backward but listed <7 months or could not complete: '{kw}' documented"}

    attention_impaired_keywords = [
        "attention impaired", "impaired attention",
        "struggled counting", "stopped early", "stopped after",
        "months backward incorrectly", "months in reverse incorrectly",
        "poor attention", "decreased attention",
        "inattention", "mild inattention", "inattentive", "mildly inattentive",
        "difficulty with reverse sequencing", "difficulty on reverse sequencing",
        "inattention on reverse", "inattention on months"
    ]
    for kw in attention_impaired_keywords:
        if kw in combined:
            return {"score": 1, "reason": f"Started months backward but listed <7 months or could not complete: '{kw}' documented"}

    attention_normal_keywords = [
        "months correctly", "attention intact", "attention normal",
        "recited months backward correctly", "months backward correctly",
        "7 months correctly", "seven months correctly"
    ]
    for kw in attention_normal_keywords:
        if kw in combined:
            return {"score": 0, "reason": "Listed ≥7 months backward correctly"}

    untestable_indicators = [
        "untestable", "cannot start months", "unable to start months",
        "couldn't recite months backward", "could not recite months backward",
        "cannot do months backward", "couldn't do months backward",
        "unable to do months backward",
        "could not count backward", "cannot count backward",
        "unable to count backward",
        "refused months backward", "refuses to start",
        "too drowsy to test", "too inattentive to start"
    ]
    for kw in untestable_indicators:
        if kw in combined:
            return {"score": 2, "reason": f"Attention untestable: cannot start months backward due to drowsiness/inattention ('{kw}' documented)"}

    if any(kw in combined for kw in ["impaired", "disoriented", "confusion", "confusional"]):
        return {"score": 1, "reason": "Attention likely impaired based on cognitive findings"}

    return {"score": 0, "reason": "No attention impairment documented; assumed normal"}


def _is_negated(text: str, keyword: str) -> bool:
    """Check if ALL occurrences of a keyword are negated in the surrounding text context.
    Returns True only if every occurrence is negated; if any occurrence is affirmative,
    the keyword is considered present (not negated)."""
    text_lower = text.lower()
    idx = text_lower.find(keyword)
    found_any = False
    while idx != -1:
        found_any = True
        prefix = text_lower[max(0, idx - 60):idx]
        negation_cues = [
            r"no\s+(reported\s+)?(current\s+)?(evidence\s+of\s+)?",
            r"without\s+(current\s+)?(evidence\s+of\s+)?",
            r"denies\s+",
            r"no\s+",
            r"not\s+",
            r"negative\s+for\s+",
            r"absence\s+of\s+",
            r"risk\s+for\s+",
            r"risk\s+of\s+",
            r"at\s+risk\s+(for|of)\s+",
            r"increased\s+risk\s+(for|of)\s+"
        ]
        this_occurrence_negated = False
        for cue in negation_cues:
            if re.search(cue + r".{0,20}$", prefix):
                this_occurrence_negated = True
                break
        suffix = text_lower[idx + len(keyword):idx + len(keyword) + 20]
        if re.match(r"\s+(is\s+)?(not|absent|negative|denied)", suffix):
            this_occurrence_negated = True
        # If this occurrence is NOT negated, the keyword is affirmed → not negated overall
        if not this_occurrence_negated:
            return False
        idx = text_lower.find(keyword, idx + 1)
    # If no occurrences found, or all occurrences are negated
    return found_any


def score_acute_change(exam_findings: str, physical_exam: str, present_illness: str, document_content: str, exam_conclusion: str = "", medical_history: str = "") -> dict:
    """
    Score Acute Change or Fluctuating Course component of the 4AT.
    Evidence of significant change or fluctuation in mental status within last 2 weeks
    AND still persisting in the last 24 hours.
    - 0: No
    - 4: Yes
    """
    combined = (exam_findings + " " + physical_exam + " " + present_illness + " " + document_content + " " + exam_conclusion + " " + medical_history).lower()

    broad_negation_patterns = [
        r"no\s+(reported\s+)?(acute\s+)?fluctuat",
        r"no\s+(reported\s+)?(acute\s+)?change\s+in\s+mental",
        r"no\s+(acute|significant|current)\s+(fluctuat|change|confusion|confusational)",
        r"no\s+(current\s+)?(evidence\s+of\s+)?(an?\s+)?(acute\s+)?confusational?\s+state",
        r"without\s+(current\s+)?(evidence\s+of\s+)?(an?\s+)?(acute\s+)?(fluctuat|change|confusion|confusational)",
        r"denies\s+(acute|any)\s+(fluctuat|change|confusion)",
        r"no\s+evidence\s+of\s+(acute|delirium|altered)",
        r"without\s+evidence\s+of\s+(acute|delirium|altered|confusational)"
    ]
    has_broad_negation = any(re.search(p, combined) for p in broad_negation_patterns)

    if has_broad_negation:
        positive_override_patterns = [
            r"new\s+onset\s+(confusion|delirium|altered\s+mental)",
            r"developed\s+(confusion|delirium|altered\s+mental)",
            r"acute\s+change\s+(in\s+mental\s+status\s+)?(noted|observed|documented|present)",
            r"currently\s+(confused|delirious|encephalopathic)",
            r"(fluctuating|fluctuation)\s+(mental\s+)?status\s+(noted|observed|present|persisting)"
        ]
        has_positive_override = any(re.search(p, combined) for p in positive_override_patterns)
        if not has_positive_override:
            return {"score": 0, "reason": "No acute change or fluctuating course; explicitly documented as absent"}

    acute_keywords = ["acute confusational state", "acute change",
                      "altered mental status", "acute confusational",
                      "delirium", "encephalopathy"]
    has_acute = False
    for kw in acute_keywords:
        if kw in combined and not _is_negated(combined, kw):
            has_acute = True
            break

    if "fluctuat" in combined and not _is_negated(combined, "fluctuat"):
        has_acute = True

    persisting_keywords = ["persisting", "still present", "still evident",
                          "continuing", "ongoing"]
    has_persisting = any(kw in combined for kw in persisting_keywords)

    if has_acute and has_persisting:
        return {"score": 4, "reason": "Acute change/fluctuation documented and persisting within last 24 hours"}
    elif has_acute:
        return {"score": 4, "reason": "Acute change/fluctuation documented (assumed persisting per clinical context)"}

    acute_illness_keywords = ["pneumonia", "sepsis", "infection", "uti", "urinary tract",
                             "fever", "dehydration", "hypoxia", "hypoxemia",
                             "electrolyte imbalance", "acute kidney injury"]
    new_cognitive_keywords = ["disoriented", "inattentive", "inattention", "confusion",
                              "unable to complete months", "begins months in reverse but",
                              "altered mental", "agitation", "delirious"]

    has_acute_illness = any(kw in combined for kw in acute_illness_keywords)
    has_new_cognitive = False
    for kw in new_cognitive_keywords:
        if kw in combined and not _is_negated(combined, kw):
            has_new_cognitive = True
            break

    baseline_attribution = any(kw in combined for kw in [
        "baseline consistent", "baseline cognitive", "baseline mild cognitive",
        "baseline dementia", "baseline confusion", "known dementia",
        "known cognitive impairment", "baseline cognitive vulnerability",
        "baseline cognitive function", "baseline mental status"
    ])

    # If clear evidence of acute change/fluctuation exists, it overrides baseline attribution
    # (e.g., 'baseline disability' refers to physical function, not cognitive baseline)
    if has_acute_illness and has_new_cognitive:
        return {"score": 4, "reason": "Acute change likely: acute illness with new cognitive symptoms suggesting delirium"}

    if baseline_attribution:
        return {"score": 0, "reason": "No acute change or fluctuating course documented; cognitive findings consistent with baseline"}

    return {"score": 0, "reason": "No acute change or fluctuating course documented"}


def interpret_4at(total_score: int) -> str:
    """Interpret the total 4AT score."""
    if total_score >= 4:
        return "Delirium likely (score ≥ 4). Initiate delirium management, identify and treat underlying cause, implement safety measures."
    elif total_score >= 1:
        return "Possible cognitive impairment (score 1–3). Consider further cognitive assessment. Delirium is still possible if acute change is questionable."
    else:
        return "Delirium or severe cognitive impairment unlikely (score 0). Note: delirium is still possible if 'acute change or fluctuating course' is questionable."


async def calculate_4at(patient_id: str) -> dict:
    """Main calculation function for the 4AT."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(manager, patient_id)

        exam = data.get("exam", {})
        admission = data.get("admission", {})

        exam_findings = exam.get("exam_findings", "") or ""
        exam_conclusion = exam.get("exam_conclusion", "") or ""
        physical_exam = admission.get("physical_examination", "") or ""
        present_illness = admission.get("present_illness", "") or ""
        document_content = admission.get("document_content", "") or ""

        alertness = score_alertness(exam_findings, physical_exam, document_content)
        amt4 = score_amt4(exam_findings, physical_exam, document_content)
        attention = score_attention(exam_findings, physical_exam, document_content)
        exam_conclusion = exam.get("exam_conclusion", "") or ""
        medical_history = exam.get("medical_history", "") or ""
        acute_change = score_acute_change(exam_findings, physical_exam, present_illness, document_content, exam_conclusion, medical_history)

        total_score = alertness["score"] + amt4["score"] + attention["score"] + acute_change["score"]
        interpretation = interpret_4at(total_score)

        result = {
            "patient_id": patient_id,
            "4at_components": {
                "alertness": alertness,
                "amt4": amt4,
                "attention": attention,
                "acute_change_or_fluctuating_course": acute_change
            },
            "total_4at_score": total_score,
            "interpretation": interpretation
        }

        return result

    finally:
        await manager.cleanup()


def main():
    args = parse_args()
    result = asyncio.run(calculate_4at(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()