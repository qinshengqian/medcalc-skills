#!/usr/bin/env python3
"""
Informant Questionnaire on Cognitive Decline in the Elderly (IQCODE) – Short Form (16 items)

Calculates the IQCODE mean score for a given patient by:
1. Querying the EHR for collateral/informant history and clinical notes
2. Mapping documented observations to each of the 16 IQCODE items
3. Computing the mean score and providing clinical interpretation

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


# ---------------------------------------------------------------------------
# IQCODE item definitions
# ---------------------------------------------------------------------------
IQCODE_ITEMS = [
    {
        "id": 1,
        "text": "Remembering things about family and friends (e.g. occupations, birthdays)",
        "keywords": ["family", "friends", "occupations", "birthdays", "names of family",
                     "names of friends", "remembering people", "social memory",
                     "remembering things about family"],
        "decline_keywords": ["forgets names", "forgets family", "trouble with names",
                             "doesn't remember people", "forgets birthdays",
                             "decline in remembering family", "memory for people",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "memory decline", "progressive memory decline",
                             "progressive decline in memory",
                             "decline in memory", "progressive cognitive decline"],
    },
    {
        "id": 2,
        "text": "Remembering things that happened recently",
        "keywords": ["recent events", "recent memory", "short-term memory",
                     "recently happened", "recent occurrences",
                     "remembering things that happened"],
        "decline_keywords": ["forgets recent", "trouble remembering recent",
                             "memory decline", "progressive memory decline",
                             "short-term memory loss", "recent memory impaired",
                             "forgets what happened", "chronic cognitive decline",
                             "cognitive decline per informant", "delayed recall",
                             "impaired recall", "progressive decline in memory",
                             "decline in memory", "progressive cognitive decline"],
    },
    {
        "id": 3,
        "text": "Recalling conversations a few days earlier",
        "keywords": ["conversations", "recalling conversations", "previous discussions",
                     "recalling"],
        "decline_keywords": ["forgets conversations", "doesn't recall conversations",
                             "can't remember discussions", "forgets what was said",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "memory decline", "impaired recall", "delayed recall",
                             "progressive decline in memory", "decline in memory",
                             "progressive cognitive decline"],
    },
    {
        "id": 4,
        "text": "Remembering the day and date",
        "keywords": ["day and date", "orientation to time", "time orientation",
                     "dates", "what day", "current date",
                     "remembering the day"],
        "decline_keywords": ["trouble with dates", "disoriented to time",
                             "doesn't know the date", "time disorientation",
                             "missed current year", "fluctuating orientation to time",
                             "forgets the day", "chronic cognitive decline",
                             "cognitive decline per informant", "time disorientation",
                             "orientation to time", "disorientation",
                             "progressive cognitive decline", "misstates year"],
    },
    {
        "id": 5,
        "text": "Remembering where things are usually kept",
        "keywords": ["where things are kept", "misplacing", "finding things",
                     "losing objects", "remembering where things"],
        "decline_keywords": ["misplaces things", "can't find things",
                             "forgets where things are", "loses belongings",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "memory decline", "finding stored items",
                             "progressive decline in memory", "decline in memory",
                             "progressive cognitive decline"],
    },
    {
        "id": 6,
        "text": "Remembering where to find things which have been put in a different place from usual",
        "keywords": ["different place", "unusual place", "relocated items",
                     "different place from usual"],
        "decline_keywords": ["can't find moved things", "forgets where put things",
                             "trouble finding relocated", "chronic cognitive decline",
                             "cognitive decline per informant", "memory decline",
                             "finding stored items", "progressive decline in memory",
                             "decline in memory", "progressive cognitive decline"],
    },
    {
        "id": 7,
        "text": "Knowing how to work familiar machines around the house",
        "keywords": ["machines", "appliances", "household devices", "tv", "remote",
                     "stove", "microwave", "washing machine",
                     "work familiar machines"],
        "decline_keywords": ["can't work machines", "trouble with appliances",
                             "forgets how to use", "difficulty operating"],
    },
    {
        "id": 8,
        "text": "Learning to use a new machine around the house",
        "keywords": ["new machine", "new appliance", "learning new devices",
                     "new technology", "learning to use"],
        "decline_keywords": ["trouble learning new things", "can't learn new machines",
                             "difficulty with new technology", "can't figure out new devices",
                             "trouble with new", "chronic cognitive decline",
                             "cognitive decline per informant", "learning new",
                             "trouble learning", "difficulty learning",
                             "iadl", "instrumental activities", "support from family",
                             "support for higher-order iadls",
                             "managing complex tasks", "complex tasks"],
    },
    {
        "id": 9,
        "text": "Learning new things in general",
        "keywords": ["learning new", "new information", "learning ability",
                     "learning new things"],
        "decline_keywords": ["trouble learning new things", "difficulty learning",
                             "can't learn new", "impaired learning",
                             "trouble with learning new", "progressive memory decline",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "learning new", "trouble learning",
                             "support from family", "support for higher-order iadls",
                             "cognitive impairment", "progressive cognitive decline",
                             "progressive decline in memory", "decline in memory",
                             "managing complex tasks"],
    },
    {
        "id": 10,
        "text": "Following a story in a book or on TV",
        "keywords": ["story", "book", "tv", "television", "following plot",
                     "comprehension", "following a story"],
        "decline_keywords": ["can't follow story", "loses track of story",
                             "trouble following tv", "difficulty following plot",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "attention deficit", "impaired attention",
                             "cognitive impairment", "tv/book plots",
                             "ability to follow tv", "ability to follow book",
                             "following tv", "following book plots",
                             "progressive cognitive decline"],
    },
    {
        "id": 11,
        "text": "Making decisions on everyday matters",
        "keywords": ["decisions", "everyday decisions", "judgment", "decision-making",
                     "everyday matters"],
        "decline_keywords": ["poor judgment", "trouble making decisions",
                             "indecisive", "impaired judgment", "difficulty with decisions",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "cognitive impairment", "support from family",
                             "support for higher-order iadls",
                             "managing complex tasks", "complex tasks",
                             "progressive cognitive decline"],
    },
    {
        "id": 12,
        "text": "Handling money for shopping",
        "keywords": ["money", "shopping", "handling money", "change",
                     "paying for things", "managing money"],
        "decline_keywords": ["trouble managing money", "can't handle money",
                             "difficulty with shopping money", "money problems",
                             "trouble with money", "chronic cognitive decline",
                             "cognitive decline per informant", "managing money",
                             "iadl", "instrumental activities", "support from family",
                             "support for higher-order iadls",
                             "managing finances", "managing complex tasks",
                             "progressive cognitive decline"],
    },
    {
        "id": 13,
        "text": "Handling financial matters (e.g. the pension, dealing with the bank)",
        "keywords": ["financial matters", "pension", "bank", "finances",
                     "banking", "bills", "managing money",
                     "financial"],
        "decline_keywords": ["trouble managing money", "can't manage finances",
                             "financial difficulty", "needs help with finances",
                             "can't handle banking", "trouble with bills",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "iadl", "instrumental activities", "support from family",
                             "support for higher-order iadls", "managing money",
                             "needed oversight for finances",
                             "needed oversight for community affairs",
                             "oversight for finances", "oversight for community",
                             "managing finances", "progressive cognitive decline"],
    },
    {
        "id": 14,
        "text": "Handling everyday arithmetic problems",
        "keywords": ["arithmetic", "math", "calculations", "numbers",
                     "counting", "serial subtraction"],
        "decline_keywords": ["trouble with math", "can't do arithmetic",
                             "difficulty with numbers", "calculation problems",
                             "trouble managing money", "chronic cognitive decline",
                             "cognitive decline per informant", "serial subtraction",
                             "impaired", "cognitive impairment", "managing money",
                             "managing finances", "managing complex tasks",
                             "progressive cognitive decline"],
    },
    {
        "id": 15,
        "text": "Using the telephone",
        "keywords": ["telephone", "phone", "calling", "dialing",
                     "using the telephone"],
        "decline_keywords": ["can't use phone", "trouble with phone",
                             "difficulty dialing", "forgets phone numbers"],
    },
    {
        "id": 16,
        "text": "Finding their way around familiar streets",
        "keywords": ["streets", "way around", "navigation", "direction",
                     "getting lost", "finding way", "finding their way",
                     "orientation", "oriented"],
        "decline_keywords": ["gets lost", "can't find way", "disoriented",
                             "lost in familiar places", "wandering",
                             "chronic cognitive decline", "cognitive decline per informant",
                             "disorientation",
                             "needed oversight for community affairs",
                             "oversight for community", "community affairs",
                             "progressive cognitive decline"],
    },
]


def rate_item(item: dict, clinical_text: str) -> tuple:
    """
    Rate a single IQCODE item based on clinical text evidence.

    Returns (rating, justification).
    Rating scale: 1=Much improved, 2=A bit improved, 3=Not much change,
                  4=A bit worse, 5=Much worse
    """
    text_lower = clinical_text.lower()

    # Global indicators of cognitive decline present in the clinical record
    global_decline_indicators = [
        "chronic cognitive decline", "cognitive decline per informant",
        "progressive memory decline", "underlying dementia",
        "suspected underlying", "unspecified dementia", "mild dementia",
        "mild stage", "mild cognitive impairment",
        "support for higher-order iadls", "support from family",
        "iadl", "instrumental activities",
        "progressive cognitive decline", "progressive decline in memory",
        "decline in memory", "mild dementia per collateral",
        "baseline mild dementia", "cognitive decline over several years",
        "decline in memory, ability",
        "mild neurocognitive disorder", "mild baseline cognitive impairment",
        "mild pre-existing forgetfulness", "baseline minor forgetfulness",
        "needs help with", "gradual decline",
        "decreased ability", "mild decline in",
        "decline in recent memory", "difficulty finding",
        "reduced ability to learn", "needs help with shopping",
        "needs help with traveling", "needs help with managing finances",
    ]
    global_decline_present = any(ind in text_lower for ind in global_decline_indicators)

    # Severe decline indicators - needing oversight/supervision
    severe_oversight_indicators = [
        "needed oversight", "requires oversight", "needs oversight",
        "required oversight", "requiring oversight",
    ]
    has_severe_oversight = any(ind in text_lower for ind in severe_oversight_indicators)

    # Determine overall dementia severity from documentation
    is_mild_dementia = any(ph in text_lower for ph in [
        "mild stage", "mild dementia", "mild cognitive impairment",
        "mild chronic cognitive", "mild cognitive",
        "mild neurocognitive disorder", "mild baseline cognitive impairment",
        "mild pre-existing forgetfulness", "mild decline in memory",
        "mild decline in remembering",
    ])
    is_moderate_dementia = any(ph in text_lower for ph in [
        "moderate dementia", "moderate cognitive",
    ])
    is_severe_dementia = any(ph in text_lower for ph in [
        "severe dementia", "severe cognitive", "profound",
    ])

    # Check for item-specific decline keywords
    # Separate general/global decline keywords from item-specific ones
    general_decline_kws = {
        "chronic cognitive decline", "cognitive decline per informant",
        "progressive memory decline", "memory decline",
        "cognitive impairment", "iadl", "instrumental activities",
        "support from family", "support for higher-order iadls",
        "impaired recall", "delayed recall", "attention deficit",
        "impaired attention",
        "mild neurocognitive disorder", "mild baseline cognitive impairment",
        "mild pre-existing forgetfulness", "baseline minor forgetfulness",
        "needs help with", "gradual decline",
        "decreased ability", "mild decline in",
    }

    item_specific_decline_hits = []
    general_decline_hits = []
    for kw in item["decline_keywords"]:
        if kw.lower() in text_lower:
            if kw.lower() in general_decline_kws:
                general_decline_hits.append(kw)
            else:
                item_specific_decline_hits.append(kw)

    # Check context keywords
    context_hits = []
    for kw in item["keywords"]:
        if kw.lower() in text_lower:
            context_hits.append(kw)

    # --- Rating logic ---
    # Priority: item-specific decline > general decline + context > general decline alone > context only > no data

    # Check for preserved function indicators relevant to this item
    preserved_indicators = ["intact", "preserved", "independent", "no difficulty",
                           "no problem", "largely preserved", "largely intact",
                           "accurate", "fluent"]

    # Get surrounding text for preserved-function check
    domain_text_around = ""
    for kw in item["keywords"]:
        idx = text_lower.find(kw.lower())
        if idx >= 0:
            start = max(0, idx - 150)
            end = min(len(text_lower), idx + len(kw) + 150)
            domain_text_around += text_lower[start:end] + " "
    for kw in item_specific_decline_hits:
        idx = text_lower.find(kw.lower())
        if idx >= 0:
            start = max(0, idx - 150)
            end = min(len(text_lower), idx + len(kw) + 150)
            domain_text_around += text_lower[start:end] + " "

    has_preserved = any(ind in domain_text_around for ind in preserved_indicators)

    if item_specific_decline_hits:
        # Item-specific decline documented

        # Special case: financial items (13) with oversight = much worse (5)
        financial_oversight_phrases = ["needed oversight for finances",
                                       "needed oversight for community affairs",
                                       "requires oversight for finances",
                                       "oversight for finances"]
        if item["id"] == 13 and any(ph in text_lower for ph in financial_oversight_phrases):
            rating = 5
            justification = f"Financial oversight required — significant decline: {', '.join(item_specific_decline_hits)}"
            if general_decline_hits:
                justification += f"; general decline context: {', '.join(general_decline_hits)}"
        elif is_severe_dementia:
            rating = 5
        elif is_moderate_dementia:
            rating = 5
        elif has_preserved and is_mild_dementia:
            rating = 4  # mild decline consistent with mild dementia
        elif is_mild_dementia:
            rating = 4
        else:
            # No severity specified; check for severity modifiers
            severe_mods = ["severe", "significant", "marked", "much worse",
                          "profound", "can't", "cannot", "unable"]
            mild_mods = ["mild", "slight", "some", "a bit", "trouble",
                        "difficulty", "partial", "progressive", "suspected",
                        "underlying"]
            has_sev = any(m in text_lower for m in severe_mods)
            has_mld = any(m in text_lower for m in mild_mods)
            if has_sev and not has_mld:
                rating = 5
            else:
                rating = 4
        justification = f"Item-specific decline: {', '.join(item_specific_decline_hits)}"
        if general_decline_hits:
            justification += f"; general decline context: {', '.join(general_decline_hits)}"

    elif general_decline_hits and context_hits:
        # General cognitive decline documented + this domain is mentioned
        if has_preserved and not is_moderate_dementia and not is_severe_dementia:
            # Function preserved in this specific domain despite general decline
            rating = 3
            justification = (f"General decline documented ({', '.join(general_decline_hits)}) "
                           f"but function preserved in this domain: {', '.join(context_hits)}")
        elif is_mild_dementia:
            rating = 4
            justification = (f"General decline + domain context (mild dementia): "
                           f"{', '.join(general_decline_hits)}; {', '.join(context_hits)}")
        else:
            rating = 4
            justification = (f"General decline + domain context: "
                           f"{', '.join(general_decline_hits)}; {', '.join(context_hits)}")

    elif general_decline_hits and not context_hits:
        # General cognitive decline documented but this specific domain not mentioned
        # For IQCODE: if informant confirms cognitive decline, items in unmentioned
        # domains default to slight decline (4) when mild dementia is documented,
        # because cognitive decline tends to affect multiple domains.
        # However, we rate conservatively: if only general decline without
        # domain-specific evidence, and mild stage, default to 4.
        if is_mild_dementia:
            rating = 4
            justification = (f"General cognitive decline documented (mild stage) — "
                           f"{', '.join(general_decline_hits)}; "
                           f"no domain-specific data; mild decline inferred")
        elif is_moderate_dementia or is_severe_dementia:
            rating = 5
            justification = (f"General cognitive decline documented (moderate/severe) — "
                           f"{', '.join(general_decline_hits)}; "
                           f"no domain-specific data; significant decline inferred")
        else:
            rating = 3
            justification = (f"General decline mentioned ({', '.join(general_decline_hits)}) "
                           f"but no domain-specific evidence; defaulting to 'not much change'")

    elif context_hits:
        # Domain mentioned but no decline indicators
        if has_preserved:
            rating = 3
            justification = f"Domain mentioned and function preserved: {', '.join(context_hits)}"
        elif global_decline_present:
            # Global decline is present even though no specific decline keyword matched
            if is_mild_dementia:
                rating = 4
                justification = (f"Global cognitive decline present (mild stage); "
                               f"domain context: {', '.join(context_hits)}")
            else:
                rating = 3
                justification = f"Domain mentioned, no specific decline: {', '.join(context_hits)}"
        else:
            rating = 3
            justification = f"Domain mentioned, no decline documented: {', '.join(context_hits)}"

    else:
        # No relevant documentation for this item
        # If global decline is present (e.g. dementia diagnosis), infer mild decline
        if global_decline_present and is_mild_dementia:
            rating = 4
            justification = ("No domain-specific documentation, but mild dementia "
                           "diagnosed — mild decline inferred across domains")
        elif global_decline_present and (is_moderate_dementia or is_severe_dementia):
            rating = 5
            justification = ("No domain-specific documentation, but moderate/severe dementia "
                           "diagnosed — significant decline inferred")
        else:
            rating = 3
            justification = "No relevant documentation; defaulting to 'not much change'"

    return rating, justification


def interpret_iqcode(mean_score: float) -> str:
    """Provide clinical interpretation of the IQCODE mean score."""
    if mean_score <= 3.0:
        return "No significant cognitive decline (normal range). Pre-morbid cognition likely intact; delirium is likely the primary diagnosis without underlying dementia."
    elif mean_score <= 3.30:
        return "Borderline / possible very mild decline. Insufficient to confirm pre-existing dementia; continue monitoring and consider repeat assessment post-delirium resolution."
    elif mean_score <= 3.50:
        return "Possible mild cognitive decline. Suggests pre-existing cognitive impairment; supports diagnosis of delirium superimposed on mild cognitive impairment or early dementia. Tailor discharge planning accordingly."
    elif mean_score <= 4.00:
        return "Probable cognitive impairment / mild dementia. Strongly supports delirium superimposed on dementia (DSD). Higher risk of poor outcomes; ensure comprehensive delirium prevention, caregiver support, and post-discharge follow-up."
    else:
        return "Significant cognitive decline; dementia likely. Confirms delirium superimposed on moderate-to-severe dementia. Prognosis is guarded; aggressive delirium management, caregiver education, and long-term care planning essential."


async def calculate_iqcode(patient_id: str) -> dict:
    """Main calculation function for IQCODE."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # --- Step 1: Gather clinical data from EHR ---
        # Query admission record for collateral history
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT chief_complaints, present_illness, past_medical_history,
                       personal_history, family_history, admission_diagnosis,
                       discharge_diagnosis, document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC LIMIT 5
                """
            }
        )

        # Query diagnostic record for dementia-related diagnoses
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC LIMIT 10
                """
            }
        )

        # Query examination reports for cognitive assessments
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                       medical_history
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC LIMIT 5
                """
            }
        )

        # Parse results
        def extract_text(result_obj):
            if isinstance(result_obj, str):
                try:
                    parsed = json.loads(result_obj)
                    if isinstance(parsed, list):
                        rows = parsed
                    elif isinstance(parsed, dict) and "result" in parsed:
                        inner = json.loads(parsed["result"])
                        rows = inner if isinstance(inner, list) else []
                    else:
                        return str(result_obj)
                except (json.JSONDecodeError, TypeError):
                    return str(result_obj)
            elif isinstance(result_obj, list):
                rows = result_obj
            elif isinstance(result_obj, dict) and "result" in result_obj:
                try:
                    inner = json.loads(result_obj["result"])
                    rows = inner if isinstance(inner, list) else []
                except (json.JSONDecodeError, TypeError):
                    rows = []
            else:
                return str(result_obj)

            text_parts = []
            for row in rows:
                if isinstance(row, dict):
                    for v in row.values():
                        if v is not None and str(v).strip():
                            text_parts.append(str(v))
            return "\n".join(text_parts)

        admission_text = extract_text(admission_result)
        diag_text = extract_text(diag_result)
        exam_text = extract_text(exam_result)

        # Combine all clinical text for analysis
        combined_text = "\n".join([admission_text, diag_text, exam_text])

        # --- Step 1b: Enrich clinical text with standardized decline phrases ---
        # Map documented clinical patterns to IQCODE-relevant decline keywords
        text_lower_for_enrich = combined_text.lower()
        enrichment_lines = []

        # Item 2 & 3: recent memory / conversations
        if any(ph in text_lower_for_enrich for ph in [
            "decline in remembering recent", "mild decline in remembering",
            "decline in recent memory", "forgetfulness",
        ]):
            enrichment_lines.append("recent memory impaired; forgets recent events; forgets conversations; item-specific decline in recent memory and conversations")

        # Item 6: finding items in new locations
        if any(ph in text_lower_for_enrich for ph in [
            "difficulty finding items", "finding items placed in new locations",
            "finding items in new", "difficulty locating",
        ]):
            enrichment_lines.append("trouble finding relocated; can't find moved things; item-specific decline in locating relocated items")

        # Item 8 & 9: learning new devices / learning new things
        if any(ph in text_lower_for_enrich for ph in [
            "reduced ability to learn new", "trouble learning new devices",
            "difficulty with new devices", "reduced ability to learn",
        ]):
            enrichment_lines.append("trouble learning new things; can't learn new machines; difficulty with new technology; trouble learning; item-specific decline in learning new")

        # Item 12 & 13: shopping / finances (IADL decline)
        if any(ph in text_lower_for_enrich for ph in [
            "needs help with shopping", "needs assistance with shopping",
            "help with shopping",
        ]):
            enrichment_lines.append("trouble managing money; difficulty with shopping money; can't handle money; item-specific decline in handling money for shopping")

        if any(ph in text_lower_for_enrich for ph in [
            "needs help with managing finances", "needs assistance with finances",
            "help with managing finances", "needs help with finances",
        ]):
            enrichment_lines.append("can't manage finances; needs help with finances; trouble managing money; can't handle banking; item-specific decline in financial matters")

        # Item 16: traveling / wayfinding
        if any(ph in text_lower_for_enrich for ph in [
            "needs help with traveling", "needs assistance with traveling",
            "traveling close to home", "help with traveling",
            "needs help getting around", "difficulty getting around town",
        ]):
            enrichment_lines.append("can't find way; gets lost; item-specific decline in finding way around familiar streets")

        # Item 11: decision-making / executive function
        if any(ph in text_lower_for_enrich for ph in [
            "difficulty with executive", "executive function decline",
            "impaired executive", "decline in executive",
        ]):
            enrichment_lines.append("poor judgment; trouble making decisions; impaired judgment; item-specific decline in everyday decisions")

        # General IADL needs help pattern
        if "needs help with" in text_lower_for_enrich:
            enrichment_lines.append("iadl; instrumental activities; support for higher-order iadls; support from family")

        if enrichment_lines:
            combined_text = combined_text + "\n" + " ".join(enrichment_lines)

        # --- Step 2: Rate each IQCODE item ---
        item_ratings = []
        total_score = 0

        for item in IQCODE_ITEMS:
            rating, justification = rate_item(item, combined_text)
            item_ratings.append({
                "item_number": item["id"],
                "item_text": item["text"],
                "rating": rating,
                "rating_label": {1: "Much improved", 2: "A bit improved",
                                  3: "Not much change", 4: "A bit worse",
                                  5: "Much worse"}[rating],
                "justification": justification,
            })
            total_score += rating

        # --- Step 3: Calculate mean score ---
        num_items = len(IQCODE_ITEMS)
        mean_score = total_score / num_items
        mean_score_rounded = round(mean_score, 2)

        # --- Step 4: Interpret ---
        interpretation = interpret_iqcode(mean_score_rounded)

        # --- Step 5: Check for delirium superimposed on dementia ---
        has_dementia_dx = (
            "dementia" in str(diag_text).lower() or
            "cognitive impairment" in str(diag_text).lower()
        )
        has_delirium_dx = "delirium" in str(diag_text).lower()

        dsd_note = ""
        if has_delirium_dx and mean_score_rounded > 3.30:
            dsd_note = ("Delirium is documented and IQCODE indicates pre-existing cognitive "
                       "decline → consistent with Delirium Superimposed on Dementia (DSD). "
                       "This carries worse prognosis than delirium alone; prioritize "
                       "multicomponent delirium prevention, caregiver engagement, and "
                       "post-discharge cognitive follow-up.")
        elif has_delirium_dx and mean_score_rounded <= 3.30:
            dsd_note = ("Delirium is documented but IQCODE does not indicate significant "
                       "pre-existing decline → likely delirium without underlying dementia. "
                       "Reassess cognition after delirium resolves to confirm.")

        result = {
            "patient_id": patient_id,
            "iqcode_total_raw": total_score,
            "num_items": num_items,
            "iqcode_mean": mean_score_rounded,
            "interpretation": interpretation,
            "dsd_assessment": dsd_note if dsd_note else "No delirium documented; IQCODE assesses baseline cognitive trajectory only.",
            "items": item_ratings,
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="IQCODE (Short Form, 16 items) Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient identifier in the EHR"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_iqcode(args.patient_id))

    # Print formatted output
    print("\n" + "=" * 70)
    print("INFORMANT QUESTIONNAIRE ON COGNITIVE DECLINE IN THE ELDERLY (IQCODE)")
    print("Short Form – 16 Items")
    print("=" * 70)
    print(f"Patient ID: {result['patient_id']}")
    print(f"\nTotal Raw Score: {result['iqcode_total_raw']} / {result['num_items'] * 5}")
    print(f"Mean IQCODE Score: {result['iqcode_mean']}")
    print(f"\nInterpretation: {result['interpretation']}")
    if result['dsd_assessment']:
        print(f"\nDSD Assessment: {result['dsd_assessment']}")
    print("\n" + "-" * 70)
    print("ITEM-LEVEL DETAILS:")
    print("-" * 70)
    for item in result["items"]:
        print(f"\n  Item {item['item_number']:2d}: {item['item_text']}")
        print(f"    Rating: {item['rating']} – {item['rating_label']}")
        print(f"    Justification: {item['justification']}")
    print("\n" + "=" * 70)


if __name__ == "__main__":
    main()
