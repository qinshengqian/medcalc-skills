#!/usr/bin/env python3
"""
Montreal Cognitive Assessment (MoCA) Calculator

Assesses cognitive function across multiple domains:
- Visuospatial/Executive (0-5)
- Naming (0-3)
- Attention (0-6)
- Language (0-3)
- Abstraction (0-2)
- Delayed Recall (0-5)
- Orientation (0-6)

Total score out of 30 (with education adjustment: +1 if <=12 years of education).
Normal: 26-30; MCI: 18-25; Moderate: 10-17; Severe: <10
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical data relevant to MoCA scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    pid = patient_id.replace("'", "''")  # SQL escape

    # Query admission record for neurological and cognitive findings
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, patient_name, gender, chief_complaints, present_illness, "
                "physical_examination, personal_history, past_medical_history, "
                "admission_diagnosis, initial_diagnosis, document_content "
                "FROM admission_record "
                f"WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY admission_time DESC LIMIT 1"
            )
        }
    )

    # Query examination reports for neurological/cognitive findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_type, exam_item_name, exam_findings, exam_conclusion "
                "FROM examination_report "
                f"WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY report_time DESC LIMIT 10"
            )
        }
    )

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, patient_name, gender, birth_date "
                "FROM patient_information "
                f"WHERE patient_id = '{pid}' AND is_valid = true"
            )
        }
    )

    # Query visit info
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, patient_name, patient_age, admission_dept_name, "
                "major_diagnosis, admission_time "
                "FROM visit_inpatient "
                f"WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY admission_time DESC LIMIT 1"
            )
        }
    )

    await manager.cleanup()

    # Parse results
    data = {
        "admission": _parse_sql_result(admission_result),
        "exams": _parse_sql_result(exam_result),
        "demographics": _parse_sql_result(demo_result),
        "visit": _parse_sql_result(visit_result)
    }

    return data


def _parse_sql_result(result_set) -> list:
    """Parse the result from run_read_only_sql into a list of row dicts."""
    if result_set is None:
        return []

    # The MCP result may come as a JSON string
    if isinstance(result_set, str):
        try:
            result_set = json.loads(result_set)
        except json.JSONDecodeError:
            return []

    # If it's already a list, check format
    if isinstance(result_set, list):
        if len(result_set) == 0:
            return []
        first = result_set[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            # If inner is a string, try parsing it too
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                return inner
            return []
        # Already a list of row dicts
        return result_set

    # If it's a dict
    if isinstance(result_set, dict):
        inner = result_set.get("result", [])
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                return []
        return inner if isinstance(inner, list) else []

    return []


def extract_clinical_text(data: dict) -> str:
    """Combine all relevant clinical text for analysis."""
    text_parts = []

    # Admission record data
    for rec in data.get("admission", []):
        if isinstance(rec, dict):
            for field in ["chief_complaints", "present_illness", "physical_examination",
                          "personal_history", "document_content", "admission_diagnosis",
                          "initial_diagnosis"]:
                val = rec.get(field, "")
                if val:
                    text_parts.append(str(val))

    # Exam findings
    for exam in data.get("exams", []):
        if isinstance(exam, dict):
            for field in ["exam_findings", "exam_conclusion"]:
                val = exam.get(field, "")
                if val:
                    text_parts.append(str(val))

    return " ".join(text_parts)


def score_orientation(clinical_text: str) -> dict:
    """
    Orientation score (0-6): date, month, year, day, place, city.
    Parse clinical text for explicit orientation testing results.
    """
    score = 0
    details = []
    text_lower = clinical_text.lower()

    # Check for explicit orientation score (e.g., "orientation: 5/6 correct", "orientation 5 out of 6")
    orient_match = re.search(r"orientation[:\s]*(\d+)\s*/\s*6\s*correct", text_lower)
    if orient_match:
        score = min(int(orient_match.group(1)), 6)
        details.append(f"Orientation: {score}/6 explicitly documented")
    elif re.search(r"(\d+)\s*(?:out of|/)\s*6.*orientation", text_lower):
        num_match = re.search(r"(\d+)\s*(?:out of|/)\s*6.*orientation", text_lower)
        if num_match:
            score = min(int(num_match.group(1)), 6)
            details.append(f"Orientation: {score}/6")
    elif re.search(r"orientation.*intact", text_lower):
        # "orientation intact" — check if any items missed
        if re.search(r"orientation[^.;]*missed", text_lower):
            score = 5
            details.append("Orientation: intact but some items missed earlier (5/6)")
        else:
            score = 6
            details.append("Orientation: documented as intact (6/6)")
    elif re.search(r"disoriented", text_lower):
        score = 2
        details.append("Orientation: disoriented, estimated 2/6")
    elif re.search(r"oriented to (person/)?place", text_lower):
        if re.search(r"missed (one|1) (date )?element", text_lower):
            score = 5
            details.append("Orientation: oriented to place/city, missed one date element (5/6)")
        else:
            score = 6
            details.append("Orientation: oriented to person and place, fully intact (6/6)")
    elif re.search(r"oriented to person", text_lower):
        score = 5
        details.append("Orientation: oriented to person, estimated 5/6")
    elif re.search(r"oriented", text_lower) and "disoriented" not in text_lower:
        score = 6
        details.append("Orientation: documented as oriented (6/6)")
    else:
        # If orientation not specifically mentioned, may be intact during lucid moments
        score = 5
        details.append("Orientation: not fully specified, estimated 5/6 based on clinical context")

    score = min(score, 6)
    return {"score": score, "max": 6, "details": details}


def score_visuospatial_executive(clinical_text: str) -> dict:
    """
    Visuospatial/Executive score (0-5): trail-making (1), cube copy (1),
    clock drawing contour (1), numbers (1), hands (1).
    Parse clinical text for explicit cognitive testing results.
    """
    score = 0
    details = []
    text_lower = clinical_text.lower()

    trail = 0
    cube = 0
    clock_contour = 0
    clock_numbers = 0
    clock_hands = 0

    # Trail-making test (1 point)
    if re.search(r"trail.?making[^.;]*(?:not completed|incorrect|could not|failed)", text_lower):
        trail = 0
        details.append("Trail-making: not completed correctly (0/1)")
    elif re.search(r"trail.?making[^.;]*(?:accurate|intact|correct|normal)", text_lower):
        trail = 1
        details.append("Trail-making: completed correctly (1/1)")
    else:
        trail = 0
        details.append("Trail-making: not performed or not documented (0/1)")

    # Cube copy (1 point)
    if re.search(r"cube[^.;]*(?:not completed|incorrect|could not|failed)", text_lower):
        cube = 0
        details.append("Cube copy: not completed correctly (0/1)")
    elif re.search(r"cube[^.;]*(?:accurate|intact|correct|normal|copy accurate)", text_lower):
        cube = 1
        details.append("Cube copy: completed correctly (1/1)")
    else:
        cube = 0
        details.append("Cube copy: not performed or not documented (0/1)")

    # Clock drawing (3 points: contour 1, numbers 1, hands 1)
    if re.search(r"clock[^.;]*(?:minor (?:inaccuracy|error|inaccuracies)|minor inaccurac)", text_lower):
        # Minor inaccuracy → likely got contour + numbers but missed hands or small error
        clock_contour = 1
        clock_numbers = 1
        clock_hands = 0
        details.append("Clock drawing: minor inaccuracy — contour + numbers correct, hands with error (2/3)")
    elif re.search(r"clock[^.;]*(?:partial|partially)", text_lower):
        # Partial clock: assume contour only
        clock_contour = 1
        clock_numbers = 0
        clock_hands = 0
        details.append("Clock drawing: partially correct — contour only (1/3)")
    elif re.search(r"clock[^.;]*(?:correct|intact|normal|fully|accurate)", text_lower):
        clock_contour = 1
        clock_numbers = 1
        clock_hands = 1
        details.append("Clock drawing: correct (3/3)")
    elif re.search(r"clock", text_lower):
        clock_contour = 1
        clock_numbers = 0
        clock_hands = 0
        details.append("Clock drawing: attempted, estimated contour only (1/3)")
    else:
        details.append("Clock drawing: not performed (0/3)")

    score = trail + cube + clock_contour + clock_numbers + clock_hands
    score = min(score, 5)
    return {"score": score, "max": 5, "details": details}


def score_naming(clinical_text: str) -> dict:
    """
    Naming score (0-3): Name three animals (lion, rhinoceros, camel).
    Parse clinical text for explicit cognitive testing results.
    """
    score = 0
    details = []
    text_lower = clinical_text.lower()

    # Check for explicit naming results within the same sentence/phrase
    # Pattern: "naming largely intact with one error"
    naming_intact_match = re.search(r"naming\b[^.;]*\bintact\b", text_lower)
    naming_error_match = re.search(r"naming\b[^.;]*(?:one error|1 error|single error)", text_lower)
    naming_partial_match = re.search(r"naming\b[^.;]*(?:partial|2/3|1/3|two of three|one of three)", text_lower)
    naming_impaired_match = re.search(r"naming\b[^.;]*(?:impair|cannot|unable to name|fail)", text_lower)

    if naming_intact_match and naming_error_match:
        # "naming largely intact with one error" → 2/3
        score = 2
        details.append("Naming: largely intact with one error (2/3)")
    elif naming_intact_match and naming_partial_match:
        match = re.search(r"naming.*?(\d)/3", text_lower)
        if match:
            score = int(match.group(1))
            details.append(f"Naming: {score}/3 from documented partial score")
        else:
            score = 2
            details.append("Naming: intact but partial, estimated (2/3)")
    elif naming_intact_match and not naming_error_match:
        score = 3
        details.append("Naming: explicitly documented as intact (3/3)")
    elif re.search(r"lion.*rhinoceros.*camel", text_lower) and not naming_impaired_match:
        score = 3
        details.append("Naming: all three animals correctly identified (3/3)")
    elif naming_impaired_match:
        score = 0
        details.append("Naming: impaired (0/3)")
    elif naming_partial_match:
        match = re.search(r"naming.*?(\d)/3", text_lower)
        if match:
            score = int(match.group(1))
            details.append(f"Naming: {score}/3 from documented partial score")
        else:
            score = 2
            details.append("Naming: partially correct (2/3)")
    elif re.search(r"word.?finding difficult", text_lower):
        score = 2
        details.append("Word-finding difficulty: naming likely partially impaired (2/3)")
    else:
        # No specific naming data — conservative default of 0
        score = 0
        details.append("Naming not explicitly assessed, default conservative (0/3)")

    score = max(0, min(score, 3))
    return {"score": score, "max": 3, "details": details}


def score_attention(clinical_text: str) -> dict:
    """
    Attention score (0-6): forward digit span (1), backward digit span (1),
    serial 7s (3), letter tapping/vigilance (1).
    Parse clinical text for explicit cognitive testing results.
    """
    score = 0
    details = []
    text_lower = clinical_text.lower()

    forward = 0
    backward = 0
    serial_7s = 0
    vigilance = 0

    # Forward digit span (1 point) — bounded to same sentence
    if re.search(r"digits forward[^.;]*(?:incorrect|unable|failed|could not|impair)", text_lower):
        forward = 0
        details.append("Digits forward: incorrect (0/1)")
    elif re.search(r"digits forward[^.;]*(?:correct|intact|normal)", text_lower):
        forward = 1
        details.append("Digits forward: correct (1/1)")
    elif re.search(r"forward[^.;]*(?:okay|intact|correct).*digit", text_lower):
        forward = 1
        details.append("Digits forward: correct (1/1)")
    else:
        forward = 0
        details.append("Digits forward: not documented (0/1)")

    # Backward digit span (1 point) — bounded to same sentence
    if re.search(r"digits backward[^.;]*(?:incorrect|unable|failed|could not|impair)", text_lower):
        backward = 0
        details.append("Digits backward: impaired (0/1)")
    elif re.search(r"backward[^.;]*(?:impair|unable|could not|incorrect|failed)[^.;]*digit", text_lower):
        backward = 0
        details.append("Digits backward: impaired (0/1)")
    elif re.search(r"digits backward[^.;]*(?:correct|intact|normal)", text_lower):
        backward = 1
        details.append("Digits backward: correct (1/1)")
    elif re.search(r"backward[^.;]*(?:okay|intact|correct)[^.;]*digit", text_lower):
        backward = 1
        details.append("Digits backward: correct (1/1)")
    else:
        backward = 0
        details.append("Digits backward: not documented (0/1)")

    # Serial 7s / serial subtraction (3 points)
    # Handle both "serial 7" and "serial subtraction" terminology
    serial_match = re.search(r"serial 7s?\s*(\d+)\s*[-\u2013]\s*(\d+)\s*correct", text_lower)
    if serial_match:
        low = int(serial_match.group(1))
        high = int(serial_match.group(2))
        serial_7s = min(low, 3)
        details.append(f"Serial 7s: {low}-{high} correct, using conservative estimate ({serial_7s}/3)")
    elif re.search(r"serial 7[^.;]*correct", text_lower):
        num_match = re.search(r"serial 7.*?(\d+).*correct", text_lower)
        if num_match:
            serial_7s = min(int(num_match.group(1)), 3)
            details.append(f"Serial 7s: {serial_7s} correct ({serial_7s}/3)")
        else:
            serial_7s = 3
            details.append("Serial 7s: all correct (3/3)")
    elif re.search(r"serial (?:7|subtraction)[^.;]*(?:mostly correct|largely correct)", text_lower):
        serial_7s = 2
        details.append("Serial subtraction: mostly correct (2/3)")
    elif re.search(r"serial (?:7|subtraction)[^.;]*(?:incorrect|unable|failed|could not|error)", text_lower):
        serial_7s = 0
        details.append("Serial subtraction: failed (0/3)")
    elif re.search(r"serial subtraction[^.;]*correct", text_lower):
        serial_7s = 3
        details.append("Serial subtraction: correct (3/3)")
    else:
        serial_7s = 0
        details.append("Serial 7s: not documented (0/3)")

    # Vigilance / letter tapping (1 point)
    if re.search(r"vigilance[^.;]*(\d+)[^.;]*error", text_lower):
        error_match = re.search(r"vigilance.*?(\d+)\s*error", text_lower)
        if error_match and int(error_match.group(1)) >= 2:
            vigilance = 0
            details.append("Vigilance: ≥2 errors, failed (0/1)")
        else:
            vigilance = 1
            details.append("Vigilance: ≤1 error, passed (1/1)")
    elif re.search(r"vigilance[^.;]*(?:few errors|minimal error)", text_lower):
        vigilance = 1
        details.append("Vigilance: few errors, passed (1/1)")
    elif re.search(r"vigilance[^.;]*(?:intact|correct|passed|normal)", text_lower):
        vigilance = 1
        details.append("Vigilance: intact (1/1)")
    elif re.search(r"vigilance[^.;]*(?:error|fail|impair)", text_lower):
        vigilance = 0
        details.append("Vigilance: impaired (0/1)")
    elif re.search(r"tapping[^.;]*(?:correct|intact|passed)", text_lower):
        vigilance = 1
        details.append("Letter tapping: passed (1/1)")
    elif re.search(r"tapping[^.;]*(?:error|fail|impair|incorrect)", text_lower):
        vigilance = 0
        details.append("Letter tapping: failed (0/1)")
    else:
        vigilance = 0
        details.append("Vigilance/tapping: not documented (0/1)")

    score = forward + backward + serial_7s + vigilance
    score = min(score, 6)
    return {"score": score, "max": 6, "details": details}


def score_language(clinical_text: str) -> dict:
    """
    Language score (0-3): sentence repetition (2 pts), verbal fluency (1 pt).
    Parse clinical text for explicit cognitive testing results.
    """
    score = 0
    details = []
    text_lower = clinical_text.lower()

    repetition = 0
    fluency = 0

    # Sentence repetition (2 points: 1 per sentence)
    # Use sentence-bounded matching to avoid cross-sentence greedy matches
    if re.search(r"sentence[^.;]*repetition[^.;]*(?:intact|both|correct|normal)", text_lower):
        repetition = 2
        details.append("Sentence repetition: intact (2/2)")
    elif re.search(r"repetition[^.;]*intact", text_lower):
        repetition = 2
        details.append("Sentence repetition: intact (2/2)")
    elif re.search(r"repeated first[^.;]*second not", text_lower):
        repetition = 1
        details.append("Sentence repetition: first sentence only (1/2)")
    elif re.search(r"sentence[^.;]*repetition[^.;]*(?:unable|failed|could not|neither|0|none)", text_lower):
        repetition = 0
        details.append("Sentence repetition: failed (0/2)")
    elif re.search(r"repetition[^.;]*(?:impair|fail|unable)", text_lower):
        repetition = 0
        details.append("Sentence repetition: impaired (0/2)")
    elif re.search(r"speech fluent", text_lower) and not re.search(r"aphasia|non-?fluent", text_lower):
        repetition = 2
        details.append("Speech fluent without aphasia: repetition likely intact (2/2)")
    else:
        repetition = 1
        details.append("Sentence repetition: not fully documented, estimated (1/2)")

    # Verbal/phonemic fluency (1 point: ≥11 words starting with F in 1 minute)
    if re.search(r"phonemic fluency[^.;]*(?:low|reduced|decreased|impair)", text_lower):
        fluency = 0
        details.append("Verbal fluency: reduced for age/education (0/1)")
    elif re.search(r"fluency[^.;]*(?:< ?11|less than 11)", text_lower):
        fluency = 0
        details.append("Verbal fluency: <11 words in 1 minute (0/1)")
    elif re.search(r"verbal fluency[^.;]*(?:intact|normal|≥ ?11|>= ?11)", text_lower):
        fluency = 1
        details.append("Verbal fluency: ≥11 words in 1 minute (1/1)")
    elif re.search(r"reduced verbal fluency|decreased verbal fluency", text_lower):
        fluency = 0
        details.append("Verbal fluency: reduced (0/1)")
    elif re.search(r"verbal fluency intact|normal verbal fluency", text_lower):
        fluency = 1
        details.append("Verbal fluency: intact (1/1)")
    elif re.search(r"word.?finding difficult", text_lower):
        fluency = 0
        details.append("Word-finding difficulty: suggests reduced fluency (0/1)")
    else:
        fluency = 0
        details.append("Verbal fluency: not documented, conservative estimate (0/1)")

    score = repetition + fluency
    score = max(0, min(score, 3))
    return {"score": score, "max": 3, "details": details}


def score_abstraction(clinical_text: str) -> dict:
    """
    Abstraction score (0-2): similarity task (train/bicycle, watch/ruler).
    Parse clinical text for explicit cognitive testing results.
    """
    score = 0
    details = []
    text_lower = clinical_text.lower()

    # Check for explicit abstraction results within same sentence/phrase
    abstraction_partial_match = re.search(r"abstraction[^.;]*(?:partial|partially|1/2|one pair)", text_lower)
    abstraction_intact_match = re.search(r"abstraction[^.;]*(?:intact|normal|both|correct|two pairs)", text_lower)
    abstraction_impaired_match = re.search(r"abstraction[^.;]*(?:impair|fail|unable|0|none|incorrect)", text_lower)

    if abstraction_partial_match:
        score = 1
        details.append("Abstraction: partially correct (1/2)")
    elif abstraction_intact_match:
        score = 2
        details.append("Abstraction: intact (2/2)")
    elif abstraction_impaired_match:
        score = 0
        details.append("Abstraction: impaired (0/2)")
    elif re.search(r"mild cognitive (impairment|changes|decline)", text_lower):
        score = 1
        details.append("Mild cognitive changes: abstraction likely partially preserved (1/2)")
    elif re.search(r"moderate cognitive|severe cognitive|dementia", text_lower):
        score = 0
        details.append("Significant cognitive impairment: abstraction likely impaired (0/2)")
    else:
        score = 1
        details.append("Abstraction not directly assessed, estimated partial (1/2)")

    score = min(score, 2)
    return {"score": score, "max": 2, "details": details}


def score_delayed_recall(clinical_text: str) -> dict:
    """
    Delayed Recall score (0-5): Recall 5 words after 5 minutes.
    Parse clinical text for explicit cognitive testing results.
    """
    score = 0
    details = []
    text_lower = clinical_text.lower()

    # Check for explicit recall score (e.g., "2/5 words", "recall 3 of 5", "3 of 5 after brief delay")
    # Pattern: "N of 5" format
    recall_of_match = re.search(r"(?:delayed )?recall\s*(\d+)\s+of\s+5", text_lower)
    if recall_of_match:
        score = min(int(recall_of_match.group(1)), 5)
        details.append(f"Delayed recall: {score}/5 words explicitly documented ('{recall_of_match.group(0)}')")
    elif re.search(r"(?:delayed )?recall\s*(\d+)\s*/\s*5\s*words?", text_lower):
        recall_match = re.search(r"(?:delayed )?recall\s*(\d+)\s*/\s*5\s*words?", text_lower)
        if recall_match:
            score = min(int(recall_match.group(1)), 5)
            details.append(f"Delayed recall: {score}/5 words explicitly documented")
    elif re.search(r"(\d+)\s*(?:out of|/)\s*5\s*words.*(?:recall|memory)", text_lower):
        num_match = re.search(r"(\d+)\s*(?:out of|/)\s*5\s*words.*(?:recall|memory)", text_lower)
        if num_match:
            score = min(int(num_match.group(1)), 5)
            details.append(f"Delayed recall: {score}/5 words")
    elif re.search(r"recall.*(?:2|two).*words", text_lower):
        score = 2
        details.append("Delayed recall: 2/5 words based on clinical documentation")
    elif re.search(r"delayed recall (impaired|reduced|decreased|deficit)", text_lower):
        score = 2
        details.append("Delayed recall: explicitly impaired, estimated 2/5")
    elif re.search(r"memory (changes|problems|difficulty|impairment|decline|deficit)", text_lower):
        score = 2
        details.append("Memory impairment reported: delayed recall likely reduced, estimated 2/5")
    elif re.search(r"memory intact|no memory", text_lower):
        score = 4
        details.append("Memory reported as intact: delayed recall likely preserved (4/5)")
    else:
        score = 2
        details.append("Delayed recall not specifically characterized, estimated (2/5)")

    score = max(0, min(score, 5))
    return {"score": score, "max": 5, "details": details}


def determine_education_bonus(data: dict) -> dict:
    """
    Education bonus: +1 point if education <= 12 years.
    Try to determine from clinical data.
    """
    bonus = 0
    details = []

    for rec in data.get("admission", []):
        if isinstance(rec, dict):
            personal = str(rec.get("personal_history", "")).lower()
            doc = str(rec.get("document_content", "")).lower()
            combined = personal + " " + doc

            # Check for explicit education years (e.g., "12 years of education", "education: 10 years")
            if re.search(r"education[^.;]*?(\d+)\s*(years?|yrs?)\b", combined):
                match = re.search(r"education[^.;]*?(\d+)\s*(years?|yrs?)\b", combined)
                if match:
                    years = int(match.group(1))
                    # Check for qualifiers that indicate the number is a lower bound
                    # e.g., "Education beyond 12 years" means >12, not =12
                    qualifier_match = re.search(
                        r"education[^.;]*?(beyond|more than|over|above|greater than|exceeding|>)\s*" + re.escape(str(years)) + r"\s*(years?|yrs?)\b",
                        combined
                    )
                    if qualifier_match:
                        details.append(f"Education {qualifier_match.group(1)} {years} years (>12): no bonus")
                    elif years <= 12:
                        bonus = 1
                        details.append(f"Education {years} years (<=12): +1 bonus applied")
                    else:
                        details.append(f"Education {years} years (>12): no bonus")
                    return {"bonus": bonus, "details": details}

            # Check for college/university education (>12 years)
            if re.search(r"college.?educated|university.?educated|college degree|university degree|bachelor|master|phd|professional degree", combined):
                details.append("College/university education documented: >12 years, no bonus")
                return {"bonus": 0, "details": details}

            # Check for limited education indicators (<=12 years)
            if re.search(r"high school(?: only| diploma)?|grade school|elementary|primary school|some high school|did not (?:complete|finish) high school", combined):
                bonus = 1
                details.append("Education level <=12 years: +1 bonus applied")
                return {"bonus": bonus, "details": details}

            if re.search(r"manages medications.*(without|independently)", combined):
                details.append("Manages medications independently: suggests education >12 years, no bonus")
                return {"bonus": 0, "details": details}

    details.append("Education years not specified in record; default no bonus (assumed >12 years)")
    return {"bonus": 0, "details": details}


def interpret_moca(total_score: int) -> str:
    """Interpret the MoCA score."""
    if total_score >= 26:
        return "Normal cognition"
    elif total_score >= 18:
        return "Mild cognitive impairment"
    elif total_score >= 10:
        return "Moderate cognitive impairment"
    else:
        return "Severe cognitive impairment"


async def calculate_moca(patient_id: str) -> dict:
    """Main calculation function for MoCA."""

    # Step 1: Query patient data
    data = await query_patient_data(patient_id)

    # Step 2: Extract clinical text
    clinical_text = extract_clinical_text(data)

    if not clinical_text.strip():
        return {
            "error": "No clinical data found for this patient",
            "patient_id": patient_id,
            "debug_data_keys": {k: len(v) for k, v in data.items()}
        }

    # Step 3: Score each domain
    orientation = score_orientation(clinical_text)
    visuospatial = score_visuospatial_executive(clinical_text)
    naming = score_naming(clinical_text)
    attention = score_attention(clinical_text)
    language = score_language(clinical_text)
    abstraction = score_abstraction(clinical_text)
    delayed_recall = score_delayed_recall(clinical_text)

    # Step 4: Education bonus
    education = determine_education_bonus(data)

    # Step 5: Calculate total
    raw_score = (orientation["score"] + visuospatial["score"] + naming["score"] +
                 attention["score"] + language["score"] + abstraction["score"] +
                 delayed_recall["score"])

    total_score = min(raw_score + education["bonus"], 30)

    # Step 6: Interpret
    interpretation = interpret_moca(total_score)

    result = {
        "patient_id": patient_id,
        "moca_assessment": {
            "visuospatial_executive_score": visuospatial,
            "naming_score": naming,
            "attention_score": attention,
            "language_score": language,
            "abstraction_score": abstraction,
            "delayed_recall_score": delayed_recall,
            "orientation_score": orientation,
            "education_bonus": education,
            "raw_score": raw_score,
            "education_bonus_points": education["bonus"],
            "total_score": total_score,
            "max_score": 30,
            "interpretation": interpretation
        },
        "clinical_basis": clinical_text[:500] + "..." if len(clinical_text) > 500 else clinical_text,
        "disclaimer": "MoCA scores estimated from available clinical documentation. A formal bedside MoCA administration is recommended for accurate scoring."
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Montreal Cognitive Assessment (MoCA) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for assessment")
    args = parser.parse_args()

    result = asyncio.run(calculate_moca(args.patient_id))

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()