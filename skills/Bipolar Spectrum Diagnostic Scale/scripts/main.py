#!/usr/bin/env python3
"""
Bipolar Spectrum Diagnostic Scale (BSDS) Calculator

A self-report screening instrument for bipolar spectrum disorders.
Consists of a 19-item descriptive narrative + 1 global fit-rating question.

Scoring:
- Each endorsed narrative item: 1 point (0-19)
- Global fit question (item 20):
    "This story fits me very well, or almost perfectly" = 7 points
    "This story fits me fairly well" = 5 points
    "This story fits me somewhat, or in some ways" = 3 points
    "This story doesn't describe me at all" = 0 points
- Total score = endorsed items + global fit score (range 0-26)

Interpretation:
    >= 19: Highly likely bipolar spectrum
    11-18: Moderate probability
    6-10: Low probability
    <= 5: Unlikely
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager

# BSDS narrative items with keywords for EHR text matching
BSDS_NARRATIVE_ITEMS = [
    {
        "id": 1,
        "text": "Some individuals noticed that their mood and/or energy levels shift drastically from time to time",
        "combo_keywords": [["mood", "shift"], ["energy", "shift"], ["mood", "swing"], ["elevated", "depress"], ["mania", "depress"], ["escalat"]],
    },
    {
        "id": 2,
        "text": "These individuals notice that, at times, they are moody and/or energy level is very low, and at other times, very high",
        "combo_keywords": [["depress", "mania"], ["depress", "manic"], ["low", "high"], ["euphor", "depress"]],
    },
    {
        "id": 3,
        "text": "During their 'low' phases, these individuals often feel a lack of energy, a need to stay in bed or get extra sleep, and little or no motivation to do things they need to do",
        "combo_keywords": [["depress", "energy"], ["depress", "sleep"], ["depress", "motivation"], ["depress", "fatigue"], ["depress", "bed"]],
    },
    {
        "id": 4,
        "text": "They often put on weight during these periods",
        "combo_keywords": [["weight", "gain"], ["put on weight"], ["gained weight"]],
    },
    {
        "id": 5,
        "text": "During their low phases, these individuals often feel 'blue,' sad all the time, or depressed",
        "combo_keywords": [["depress"], ["blue", "mood"], ["sad"]],
    },
    {
        "id": 6,
        "text": "Sometimes, during the low phases, they feel helpless or even suicidal",
        "combo_keywords": [["helpless"], ["suicidal"], ["suicidality"], ["suicide"]],
        "denial_sensitive": True,
    },
    {
        "id": 7,
        "text": "Their ability to function at work or socially is impaired",
        "combo_keywords": [["impair"], ["function", "impaired"], ["unable to function"]],
    },
    {
        "id": 8,
        "text": "Typically, the low phases last for a few weeks, but sometimes they last only a few days",
        "combo_keywords": [["depress", "week"], ["episode", "week"], ["depressive episode"]],
    },
    {
        "id": 9,
        "text": "Individuals with this type of pattern may experience a period of 'normal' mood in between mood swings, during which their mood and energy level feels 'right' and their ability to function is not disturbed",
        "combo_keywords": [["normal", "between"], ["euthym"], ["baseline", "mood"], ["between", "episode"]],
    },
    {
        "id": 10,
        "text": "They may then notice a marked shift or 'switch' in the way they feel",
        "combo_keywords": [["shift"], ["switch"], ["abrupt", "change"], ["escalat"], ["sudden", "change"]],
    },
    {
        "id": 11,
        "text": "Their energy increases above what is normal for them, and they often get many things done they would not ordinarily be able to do",
        "combo_keywords": [["energy", "increas"], ["increas", "activity"], ["goal-directed"], ["productiv"]],
    },
    {
        "id": 12,
        "text": "Sometimes during those 'high' periods, these individuals feel as if they had too much energy or feel 'hyper'",
        "combo_keywords": [["increas", "energy"], ["energy", "high"], ["hyperactiv"], ["excess", "energy"], ["reduced need for sleep"], ["without fatigue"]],
    },
    {
        "id": 13,
        "text": "Some individuals, during these high periods, may feel irritable, 'on edge,' or aggressive",
        "combo_keywords": [["irritab"], ["aggress"], ["on edge"], ["agitat"]],
    },
    {
        "id": 14,
        "text": "Some individuals, during the high periods, take on too many activities at once",
        "combo_keywords": [["increas", "activity"], ["increas", "sociab"], ["goal-directed", "activity"], ["multiple", "project"]],
    },
    {
        "id": 15,
        "text": "During the high periods, some individuals may spend money in ways that cause them trouble",
        "combo_keywords": [["spend"], ["money", "trouble"], ["risky", "spend"], ["spending"]],
    },
    {
        "id": 16,
        "text": "They may be more talkative, outgoing or sexual during these periods",
        "combo_keywords": [["pressured speech"], ["talkat"], ["sociab"], ["outgoing"], ["sexual", "increas"]],
    },
    {
        "id": 17,
        "text": "Sometimes, their behavior during the high periods seems strange or annoying to others",
        "combo_keywords": [["intrus"], ["strange"], ["annoying"], ["others", "noticed"], ["grandios"], ["disheveled"]],
    },
    {
        "id": 18,
        "text": "Sometimes, these individuals get into difficulty with co-workers or police during these high periods",
        "combo_keywords": [["police"], ["arrest"], ["legal"], ["co-workers", "difficult"], ["work", "conflict"]],
    },
    {
        "id": 19,
        "text": "Sometimes, they increase their alcohol or nonprescription drug use during the high periods",
        "combo_keywords": [["alcohol", "increas"], ["drug", "increas"], ["nonprescription"]],
        "denial_sensitive": True,
    },
]

# Global fit question options and their scores
GLOBAL_FIT_OPTIONS = {
    "very_well": {"text": "This story fits me very well, or almost perfectly", "score": 7},
    "fairly_well": {"text": "This story fits me fairly well", "score": 5},
    "somewhat": {"text": "This story fits me somewhat, or in some ways", "score": 3},
    "not_at_all": {"text": "This story doesn't describe me at all", "score": 0},
}


def interpret_bsds(score):
    """Interpret the BSDS total score."""
    if score is None:
        return "Cannot interpret - score unavailable"
    if score >= 19:
        return "Highly likely bipolar spectrum disorder"
    elif score >= 11:
        return "Moderate probability of bipolar spectrum disorder"
    elif score >= 6:
        return "Low probability of bipolar spectrum disorder"
    else:
        return "Bipolar spectrum disorder unlikely"


def calculate_bsds(endorsed_items, global_fit_response):
    """Calculate the BSDS total score."""
    valid_endorsed = [i for i in endorsed_items if 1 <= i <= 19]
    narrative_score = len(valid_endorsed)
    global_fit_score = GLOBAL_FIT_OPTIONS.get(global_fit_response, {}).get("score", 0)
    total_score = narrative_score + global_fit_score
    return {
        "narrative_endorsed_items": sorted(valid_endorsed),
        "narrative_score": narrative_score,
        "global_fit_response": global_fit_response,
        "global_fit_score": global_fit_score,
        "total_score": total_score,
        "interpretation": interpret_bsds(total_score),
    }


def extract_mcp_data(raw_result):
    """
    Extract data rows from MCP SQL query result.
    Handles the wrapper format: [{"sql_id": 0, "result": [...rows...]}]
    or just [...rows...] or JSON string thereof.
    """
    if raw_result is None:
        return []

    # Parse string to Python object
    data = raw_result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return []

    # Unwrap SQL result wrapper: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            # inner might be a string like "Query executed successfully. No results returned."
            return []

    # Direct list of rows
    if isinstance(data, list):
        return data

    # Dict with 'result' key
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, list):
            return inner
        return []

    return []


def check_denial(keyword, text_lower):
    """
    Check if a keyword appears in a denial context.
    Returns True if the keyword is explicitly denied.
    Handles phrases like 'denies current alcohol or illicit drug use'.
    """
    esc_kw = re.escape(keyword)
    denial_patterns = [
        # "denies" followed by optional qualifiers, then keyword (possibly with intervening words)
        rf'denies\s+(?:\w+\s+){{0,6}}' + esc_kw,
        # "no" followed by keyword
        rf'no\s+(?:current\s+|recent\s+|any\s+)?' + esc_kw,
        # "negative" followed by keyword
        rf'negative\s+' + esc_kw,
        # Negative drug/alcohol screen
        rf'negative\s+(?:drug|toxicology|substance|alcohol)\s+screen',
        rf'(?:drug|alcohol|toxicology)\s+screen\s+(?:was\s+)?negative',
        # "clean" drug screen
        rf'clean\s+(?:drug\s+|alcohol\s+)?screen',
    ]
    for pattern in denial_patterns:
        if re.search(pattern, text_lower):
            return True
    return False


def match_item_to_clinical_text(item, text_pool):
    """
    Match a BSDS narrative item against pooled clinical text.
    Returns True if the item should be endorsed based on clinical documentation.
    """
    text_lower = text_pool.lower()
    is_denial_sensitive = item.get("denial_sensitive", False)

    for combo in item.get("combo_keywords", []):
        # All keywords in the combo must be present
        if all(kw.lower() in text_lower for kw in combo):
            # For denial-sensitive items, check if any keyword is denied
            if is_denial_sensitive:
                if any(check_denial(kw, text_lower) for kw in combo):
                    continue
            return True

    return False


def derive_clinical_endorsements(text_pool):
    """
    Derive BSDS item endorsements from clinical documentation.
    """
    endorsed = []
    item_details = []
    for item in BSDS_NARRATIVE_ITEMS:
        is_endorsed = match_item_to_clinical_text(item, text_pool)
        if is_endorsed:
            endorsed.append(item["id"])
        item_details.append({
            "id": item["id"],
            "text": item["text"],
            "endorsed": is_endorsed,
        })
    return endorsed, item_details


async def query_patient_data(patient_id):
    """Query the EHR database for BSDS-related patient data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT report_id, exam_type, exam_item_name, exam_findings,
                       exam_conclusion, medical_history, intact_exam_report,
                       clinic_diag_name, summary_note
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                """
            },
        )

        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT present_illness, past_medical_history, personal_history,
                       admission_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                """
            },
        )

        exam_reports = extract_mcp_data(result)
        admission_records = extract_mcp_data(admission_result)

        return {
            "examination_reports": exam_reports,
            "admission_records": admission_records,
        }

    finally:
        await manager.cleanup()


def check_for_structured_bsds_data(exam_reports):
    """Check if structured BSDS self-report data exists in the examination reports."""
    if not exam_reports:
        return None
    for report in exam_reports:
        findings = report.get("exam_findings", "") or ""
        item_name = report.get("exam_item_name", "") or ""
        if "BSDS" in item_name.upper():
            return report
        if "BSDS" in findings.upper() and ("endorsed" in findings.lower() or "score" in findings.lower()):
            return report
    return None


def build_text_pool(exam_reports, admission_records):
    """Build a combined text pool from all clinical documentation."""
    text_parts = []
    for report in exam_reports:
        for field in ["exam_findings", "medical_history", "exam_conclusion",
                      "summary_note", "intact_exam_report", "clinic_diag_name"]:
            val = report.get(field, "") or ""
            if val:
                text_parts.append(val)
    for adm in admission_records:
        for field in ["present_illness", "past_medical_history", "personal_history",
                      "admission_diagnosis"]:
            val = adm.get(field, "") or ""
            if val:
                text_parts.append(val)
    return " ".join(text_parts)


async def main_async(patient_id):
    """Main async function to calculate BSDS for a given patient."""
    print("=" * 60)
    print("BIPOLAR SPECTRUM DIAGNOSTIC SCALE (BSDS)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Query patient data from EHR
    patient_data = await query_patient_data(patient_id)
    exam_reports = patient_data.get("examination_reports", [])
    admission_records = patient_data.get("admission_records", [])

    # Check for structured BSDS self-report data
    bsds_report = check_for_structured_bsds_data(exam_reports)

    if bsds_report is not None:
        # Structured BSDS data found - parse and calculate directly
        findings = bsds_report.get("exam_findings", "") or ""
        endorsed_items = []
        global_fit_response = "not_at_all"

        endorsed_match = re.search(r'endorsed[:\s]+([\d,\s]+)', findings, re.IGNORECASE)
        if endorsed_match:
            try:
                endorsed_items = [int(x.strip()) for x in endorsed_match.group(1).split(',') if x.strip()]
            except ValueError:
                endorsed_items = []

        fit_match = re.search(r'global fit[:\s]+(very_well|fairly_well|somewhat|not_at_all)', findings, re.IGNORECASE)
        if fit_match:
            global_fit_response = fit_match.group(1).lower()

        result = calculate_bsds(endorsed_items, global_fit_response)
        result["patient_id"] = patient_id
        result["data_source"] = "structured_self_report"

        print("BSDS CALCULATION (from structured self-report data):")
        print(f"  Narrative items endorsed: {result['narrative_endorsed_items']}")
        print(f"  Narrative score: {result['narrative_score']}/19")
        print(f"  Global fit response: {result['global_fit_response']} ({result['global_fit_score']} points)")
        print(f"  Total BSDS Score: {result['total_score']}/26")
        print(f"  Interpretation: {result['interpretation']}")
        print()
        print("STRUCTURED OUTPUT:")
        print(json.dumps(result, indent=2))
        return result

    # No structured BSDS data - derive from clinical documentation
    print("No structured BSDS self-report data found in the EHR.")
    print("Deriving BSDS item endorsements from clinical documentation.")
    print()

    # Build text pool
    text_pool = build_text_pool(exam_reports, admission_records)

    if not text_pool.strip():
        print("No clinical text available for inference.")
        result = {
            "patient_id": patient_id,
            "bsds_score": None,
            "interpretation": "Cannot be calculated - no clinical data available",
            "note": "BSDS requires clinical documentation or self-report data",
        }
        print("STRUCTURED OUTPUT:")
        print(json.dumps(result, indent=2))
        return result

    # Derive endorsements
    endorsed_items, item_details = derive_clinical_endorsements(text_pool)
    narrative_score = len(endorsed_items)

    # Display item-by-item mapping
    print("CLINICIAN-DERIVED ITEM MAPPING (from documented clinical findings)")
    print("-" * 60)
    print("Based on documented clinical findings, the following BSDS")
    print("narrative items are endorsed:")
    print()
    for item in item_details:
        marker = "[X]" if item["endorsed"] else "[ ]"
        print(f"  Item {item['id']:2d}: {marker} {item['text'][:85]}")
    print()
    print(f"Narrative items endorsed (clinician-derived): {narrative_score}/19")
    print()

    # Global fit rating
    print("GLOBAL FIT RATING (requires patient self-report)")
    print("-" * 60)
    print("The patient must select one of the following:")
    for key, opt in GLOBAL_FIT_OPTIONS.items():
        print(f"  {opt['score']} points: {opt['text']}")
    print()

    # Estimate global fit based on clinical context
    has_psychotic = any(kw in text_pool.lower() for kw in ["severe", "psychotic", "grandios", "delusion", "hallucination"])
    if has_psychotic and narrative_score >= 12:
        estimated_global_fit = "very_well"
    elif narrative_score >= 10:
        estimated_global_fit = "fairly_well"
    elif narrative_score >= 6:
        estimated_global_fit = "somewhat"
    else:
        estimated_global_fit = "fairly_well"  # Conservative estimate for clinically apparent cases

    estimated_global_score = GLOBAL_FIT_OPTIONS[estimated_global_fit]["score"]
    estimated_total = narrative_score + estimated_global_score

    print("ESTIMATED GLOBAL FIT (clinical judgment, NOT patient self-report):")
    print(f"  Estimated response: '{GLOBAL_FIT_OPTIONS[estimated_global_fit]['text']}'")
    print(f"  Estimated score: {estimated_global_score} points")
    print(f"  Estimated total BSDS Score: {estimated_total}/26")
    print(f"  Estimated interpretation: {interpret_bsds(estimated_total)}")
    print()

    # Show score range
    print("SCORE RANGE BY GLOBAL FIT RESPONSE:")
    print("-" * 60)
    for key, opt in GLOBAL_FIT_OPTIONS.items():
        possible_total = narrative_score + opt["score"]
        print(f"  '{opt['text']}' ({opt['score']} pts): Total = {possible_total} -> {interpret_bsds(possible_total)}")
    print()

    # Scoring interpretation reference
    print("SCORING INTERPRETATION REFERENCE:")
    print("-" * 60)
    print("   0- 5: Bipolar spectrum disorder unlikely")
    print("   6-10: Low probability of bipolar spectrum disorder")
    print("  11-18: Moderate probability of bipolar spectrum disorder")
    print("  19-26: Highly likely bipolar spectrum disorder")
    print()
    print("IMPORTANT: The BSDS is a SCREENING tool, not a diagnostic instrument.")
    print("These clinician-derived endorsements should be confirmed by")
    print("administering the BSDS directly to the patient when feasible.")
    print()

    # Output structured result
    result = {
        "patient_id": patient_id,
        "bsds_score": estimated_total,
        "bsds_score_range": {"minimum": narrative_score, "maximum": narrative_score + 7},
        "narrative_endorsed_items": sorted(endorsed_items),
        "narrative_score": narrative_score,
        "global_fit_score": estimated_global_score,
        "global_fit_response_estimated": estimated_global_fit,
        "interpretation": interpret_bsds(estimated_total),
        "note": "BSDS score derived from clinical documentation; global fit estimated. "
                "Administer BSDS directly to patient for validated self-report score.",
    }
    print("STRUCTURED OUTPUT:")
    print(json.dumps(result, indent=2))

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Bipolar Spectrum Diagnostic Scale (BSDS) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
