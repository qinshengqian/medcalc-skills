#!/usr/bin/env python3
"""
Barthel Index for Activities of Daily Living (ADL) Calculator

Assesses functional independence in 10 activities of daily living,
producing a score from 0 (fully dependent) to 100 (fully independent).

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


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for clinical details
    sql = f"""
    SELECT patient_id, visit_id, chief_complaints, present_illness,
           physical_examination, document_content, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()

    parsed = None
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return {}
    elif isinstance(result, list):
        parsed = result
    else:
        return {}

    if isinstance(parsed, list) and len(parsed) > 0:
        row = parsed[0]
        if isinstance(row, dict) and "result" in row:
            inner = row["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return {}
            if isinstance(inner, list) and len(inner) > 0:
                return inner[0]
            if isinstance(inner, dict):
                return inner
            return {}
        if isinstance(row, dict):
            return row
    return {}


def assess_barthel_index(patient_data: dict) -> dict:
    """
    Calculate the Barthel Index based on clinical data.

    Barthel Index domains and scoring:
    - Feeding: 0, 5, 10
    - Grooming: 0, 5
    - Bathing: 0, 5
    - Dressing: 0, 5, 10
    - Bowels: 0, 5, 10
    - Bladder: 0, 5, 10
    - Toilet Use: 0, 5, 10
    - Transfers: 0, 5, 10, 15
    - Mobility: 0, 5, 10, 15
    - Stairs: 0, 5, 10
    """
    # Combine available text fields for analysis
    text_fields = []
    for key in ["present_illness", "physical_examination", "document_content",
                "chief_complaints", "admission_diagnosis"]:
        val = patient_data.get(key, "")
        if val:
            text_fields.append(str(val))
    combined_text = " ".join(text_fields).lower()

    # Helper: check if any phrase matches
    def has_any(text, phrases):
        return any(p in text for p in phrases)

    # Determine if patient has "considerable assistance" / severe functional impairment
    # This is a global indicator of dependence level
    severe_impairment = has_any(combined_text, [
        "considerable assistance", "in bed more than half",
        "in bed more than half of the day", "essentially immobile",
        "bedbound", "severely impaired", "total dependence"])

    moderate_impairment = has_any(combined_text, [
        "limited walking", "needs help", "requires assistance",
        "assistance with", "help with", "home bound",
        "homebound", "decreased social activity",
        "needs help taking medications", "functional decline"])

    # --- FEEDING ---
    # 0 = dependent, 5 = needs help (e.g. cutting food), 10 = independent
    feeding = 10  # default independent
    if has_any(combined_text, [
        "unable to feed", "dependent for feeding", "requires feeding",
        "needs assistance with eating", "cannot feed", "feeding dependent",
        "needs help with feeding", "help with feeding", "requires assistance feeding",
        "assistance with feeding", "help feeding",
        "help with eating", "needs help eating"]):
        if has_any(combined_text, ["unable to feed", "dependent for feeding",
                                   "cannot feed", "feeding dependent",
                                   "requires feeding", "cannot eat"]):
            feeding = 0
        else:
            feeding = 5
    elif severe_impairment:
        feeding = 5  # severe impairment implies at least some help needed

    # --- GROOMING ---
    # 0 = needs help, 5 = independent
    grooming = 5  # default independent
    if has_any(combined_text, [
        "unable to groom", "needs help with grooming", "needs help grooming",
        "dependent for grooming", "assistance with grooming",
        "grooming needs help", "help with grooming", "cannot groom",
        "cannot manage grooming", "couldn't manage grooming",
        "unable to manage grooming", "unable to groom",
        "assistance grooming", "help grooming",
        "couldn't groom", "cannot groom independently"]):
        grooming = 0
    elif severe_impairment:
        grooming = 0  # severe impairment implies grooming dependence
    if re.search(r"grooming\s+independent", combined_text):
        grooming = 5

    # --- BATHING ---
    # 0 = dependent, 5 = independent
    bathing = 5  # default independent
    if has_any(combined_text, [
        "unable to bathe", "needs help bathing", "needs help with bathing",
        "dependent for bathing", "assistance with bathing",
        "bathing needs help", "help with bathing", "cannot bathe",
        "cannot manage bathing", "couldn't manage bathing",
        "unable to manage bathing", "assistance bathing",
        "help bathing", "cannot bathe independently",
        "couldn't bathe"]):
        bathing = 0
    elif severe_impairment:
        bathing = 0  # severe impairment implies bathing dependence
    if re.search(r"bathing\s+independent", combined_text):
        bathing = 5

    # --- DRESSING ---
    # 0 = dependent, 5 = needs help but can do half, 10 = independent
    dressing = 10  # default independent
    if has_any(combined_text, [
        "unable to dress", "dependent for dressing", "cannot dress",
        "needs full assistance with dressing", "dressing dependent",
        "needs help dressing", "help with dressing",
        "assistance with dressing", "partial assistance dressing",
        "dressing needs help", "help dressing", "assistance dressing",
        "needs help with dressing", "couldn't manage dressing",
        "cannot dress independently"]):
        if has_any(combined_text, ["unable to dress", "dependent for dressing",
                                   "cannot dress", "dressing dependent",
                                   "needs full assistance with dressing"]):
            dressing = 0
        else:
            dressing = 5
    elif severe_impairment:
        dressing = 5  # severe impairment implies at least some help needed

    # --- BOWELS ---
    # 0 = incontinent, 5 = occasional accident, 10 = continent
    bowels = 10  # default continent
    if has_any(combined_text, [
        "bowel incontinent", "fecal incontinence", "incontinent of bowel",
        "bowel accident", "bowel incontinence", "incontinence",
        "occasional incontinence", "incontinent", "occasional bowel",
        "occasional incontinence episodes"]):
        if has_any(combined_text, ["occasional incontinence", "occasional bowel accident",
                                   "rare bowel accident", "bowel occasional",
                                   "occasional bowel", "occasional accident",
                                   "occasional incontinence episodes"]):
            bowels = 5
        else:
            bowels = 0
    if re.search(r"bowel\s+continent", combined_text):
        bowels = 10

    # --- BLADDER ---
    # 0 = incontinent, 5 = occasional accident (<=1/week), 10 = continent
    bladder = 10  # default continent
    if has_any(combined_text, [
        "urinary incontinent", "incontinent of urine", "bladder incontinent",
        "incontinence", "bladder incontinence", "incontinent",
        "occasional incontinence", "occasional urinary", "urinary accident",
        "occasional incontinence episodes"]):
        if has_any(combined_text, ["occasional incontinence", "occasional urinary",
                                   "rare urinary", "bladder occasional",
                                   "occasional accident",
                                   "occasional incontinence episodes"]):
            bladder = 5
        else:
            bladder = 0
    if re.search(r"occasional\s+urinary", combined_text):
        bladder = 5
    if re.search(r"bladder\s+occasional", combined_text):
        bladder = 5
    if re.search(r"bladder\s+continent", combined_text):
        bladder = 10

    # --- TOILET USE ---
    # 0 = dependent, 5 = needs some help, 10 = independent
    toilet_use = 10  # default independent
    if has_any(combined_text, [
        "unable to use toilet", "dependent for toileting", "cannot use toilet",
        "toilet use dependent", "help with toileting", "assistance with toilet",
        "needs help toileting", "toilet use needs help", "help with toilet",
        "assistance with toileting", "needs help with toilet",
        "assistance toileting", "needs help dressing and toilet",
        "help dressing and toilet", "toilet use", "needs help with toilet use",
        "help with toilet use"]):
        if has_any(combined_text, ["unable to use toilet", "dependent for toileting",
                                   "cannot use toilet", "toilet use dependent"]):
            toilet_use = 0
        else:
            toilet_use = 5
    elif severe_impairment:
        toilet_use = 5  # severe impairment implies at least some help needed

    # --- TRANSFERS ---
    # 0 = dependent (no sitting balance), 5 = major help (1-2 people, physical),
    # 10 = minor help (verbal or physical), 15 = independent
    transfers = 15  # default independent
    if has_any(combined_text, [
        "dependent transfer", "unable to transfer", "cannot transfer",
        "maximum assistance transfer", "transfers dependent",
        "major help transfer", "major assistance with transfer",
        "substantial assistance transfer", "transfers with major assistance",
        "major help with transfer", "major assistance to transfer",
        "major assistance", "needs major assistance",
        "requires major assistance", "assistance to transfer",
        "help to transfer", "assistance with transfer", "help with transfer",
        "transfers with minor assistance", "transfers with assistance",
        "transfers with help", "minor assistance transfer",
        "minor help with transfer", "transfers with minor help"]):
        if has_any(combined_text, ["dependent transfer", "unable to transfer",
                                   "cannot transfer", "maximum assistance transfer",
                                   "transfers dependent"]):
            transfers = 0
        elif has_any(combined_text, ["major help transfer", "major assistance with transfer",
                                     "substantial assistance transfer",
                                     "transfers with major assistance",
                                     "major help with transfer", "major assistance to transfer",
                                     "major assistance", "needs major assistance",
                                     "requires major assistance"]):
            transfers = 5
        else:
            transfers = 10
    elif severe_impairment:
        transfers = 5  # severe impairment + considerable assistance → major help

    # --- MOBILITY ---
    # 0 = immobile, 5 = independent in wheelchair, 10 = walks with help, 15 = independent (50+ yards)
    mobility = 15  # default independent
    if has_any(combined_text, [
        "immobile", "bedbound", "unable to walk", "cannot walk",
        "essentially immobile", "limited walking", "limited mobility",
        "in bed more than half", "in bed more than half of the day",
        "bed more than half", "restricted mobility",
        "walks with help", "walks with assistance",
        "requires assistance walking", "ambulates with assistance",
        "ambulates with help", "one-person assist",
        "with one-person assist", "one person assist",
        "walks with assist", "walk with assist",
        "gait with one-person assist", "gait with assist"]):
        # First check for complete immobility
        if has_any(combined_text, ["immobile", "bedbound", "unable to walk",
                                   "cannot walk", "essentially immobile"]):
            mobility = 0
        # Patient in bed >50% of day with considerable assistance → essentially immobile
        elif has_any(combined_text, ["in bed more than half", "in bed more than half of the day",
                                     "bed more than half"]):
            mobility = 0  # >50% day in bed = immobile per Barthel criteria
        elif has_any(combined_text, ["wheelchair independent", "independent in wheelchair"]):
            mobility = 5
        elif has_any(combined_text, ["walks with help", "walks with assistance",
                                     "requires assistance walking",
                                     "ambulates with assistance", "ambulates with help",
                                     "limited walking",
                                     "one-person assist", "one person assist",
                                     "with assist", "walks with assist",
                                     "walk with assist", "gait with assist",
                                     "gait with one-person assist",
                                     "gait with assistance"]):
            mobility = 10
        else:
            mobility = 0
    elif severe_impairment:
        mobility = 0  # severe impairment with no specific mobility info
    # Independent walker override
    if has_any(combined_text, ["ambulates independently", "walks independently",
                               "independent walker", "gait independent"]):
        mobility = 15
    if re.search(r"ambulates\s+independently", combined_text):
        mobility = 15

    # --- STAIRS ---
    # 0 = unable, 5 = needs help (verbal/physical/carry), 10 = independent
    stairs = 10  # default independent
    if has_any(combined_text, [
        "unable to climb stairs", "cannot climb stairs",
        "unable to manage stairs", "cannot do stairs",
        "stairs unable", "stairs cannot",
        "handrail on stairs", "uses handrail",
        "assistance with stairs", "help with stairs",
        "needs minor assistance on stairs", "requires assistance on stairs",
        "stairs require help", "stairs require assistance",
        "stairs needs help", "stairs need help",
        "considerable assistance", "limited walking",
        "immobile", "essentially immobile", "bedbound",
        "in bed more than half",
        "help on stairs", "needs help on stairs",
        "help with stairs", "assistance on stairs",
        "stairs are a problem", "stairs problem",
        "difficulty with stairs", "difficulty on stairs"]):
        # If immobile/bedbound/considerable assistance, cannot do stairs
        if has_any(combined_text, ["unable to climb stairs", "cannot climb stairs",
                                   "unable to manage stairs", "cannot do stairs",
                                   "stairs unable", "stairs cannot",
                                   "immobile", "essentially immobile", "bedbound",
                                   "in bed more than half", "considerable assistance"]):
            stairs = 0
        else:
            stairs = 5
    elif severe_impairment:
        stairs = 0  # severe impairment → unable to manage stairs

    # Calculate total
    total = feeding + grooming + bathing + dressing + bowels + bladder + toilet_use + transfers + mobility + stairs

    # Interpret
    if total == 100:
        level = "Fully independent"
    elif total >= 91:
        level = "Slight dependence"
    elif total >= 61:
        level = "Moderate dependence"
    elif total >= 21:
        level = "Severe dependence"
    else:
        level = "Total dependence"

    domains = {
        "feeding": {"score": feeding, "max": 10},
        "grooming": {"score": grooming, "max": 5},
        "bathing": {"score": bathing, "max": 5},
        "dressing": {"score": dressing, "max": 10},
        "bowels": {"score": bowels, "max": 10},
        "bladder": {"score": bladder, "max": 10},
        "toilet_use": {"score": toilet_use, "max": 10},
        "transfers": {"score": transfers, "max": 15},
        "mobility": {"score": mobility, "max": 15},
        "stairs": {"score": stairs, "max": 10},
    }

    return {
        "barthel_score": total,
        "independence_level": level,
        "domains": domains
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Barthel Index for Activities of Daily Living (ADL) Calculator"
    )
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id
    print(f"=" * 60)
    print(f"Barthel Index for Activities of Daily Living (ADL)")
    print(f"=" * 60)
    print(f"Patient ID: {patient_id}")

    # Retrieve patient data
    patient_data = await get_patient_data(patient_id)
    if not patient_data:
        print(f"ERROR: No data found for patient {patient_id}")
        sys.exit(1)

    # Calculate Barthel Index
    result = assess_barthel_index(patient_data)

    # Display domain scores
    print(f"\n--- Domain Scores ---")
    for domain, info in result["domains"].items():
        domain_label = domain.replace("_", " ").title()
        print(f"  {domain_label:15s}: {info['score']:3d} / {info['max']:3d}")

    # Display total
    print(f"\n--- Result ---")
    print(f"  Barthel Index Score: {result['barthel_score']} / 100")
    print(f"  Independence Level:  {result['independence_level']}")
    print(f"=" * 60)

    # Output JSON for programmatic use
    output = {
        "patient_id": patient_id,
        "barthel_score": result["barthel_score"],
        "independence_level": result["independence_level"],
        "domains": result["domains"]
    }
    print(f"\nJSON Output:")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
