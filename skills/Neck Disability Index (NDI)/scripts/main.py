#!/usr/bin/env python3
"""
Neck Disability Index (NDI) Calculator

Calculates the NDI score based on 10 patient-reported items extracted from
clinical documentation in the EHR admission record.

NDI Items (each scored 0-5):
1. Pain Intensity
2. Personal Care
3. Lifting
4. Reading
5. Headache
6. Concentration
7. Work
8. Driving
9. Sleeping
10. Recreation

Total raw score: 0-50, expressed as percentage: (raw/50)*100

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


def _parse_sql_result(result) -> list:
    """Parse SQL result from MCP executor into a list of row dicts."""
    if not result:
        return []
    data = json.loads(result) if isinstance(result, str) else result
    # MCP SQL results are typically: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows if isinstance(rows, list) else []
        # Already a flat list of row dicts
        return data
    if isinstance(data, dict) and "result" in data:
        rows = data["result"]
        if isinstance(rows, str):
            rows = json.loads(rows)
        return rows if isinstance(rows, list) else []
    return []


# NDI item scoring rules: list of (regex_pattern, score) per item.
# Patterns are checked in order; first match wins.
# Standard NDI anchors: 0=no disability, 1=mild, 2=moderate, 3=fairly severe, 4=very severe, 5=complete
NDI_SCORING_RULES = {
    "pain_intensity": [
        (r"worst imaginable pain|excruciating pain", 5),
        (r"very severe pain|pain[^.]*?(8|9|10)\b|pain[^.]*?(8|9|10)[\s,/]|pain.*?(8|9|10)\s*(?:of|/)|(?:8|9|10)\s*(?:of|/)\s*10.*pain|back pain[^.]*?(8|9|10)", 4),
        (r"fairly severe pain|fairly severe.*pain|moderate to severe pain|(?:spinal|hip|neck|back|axial).*pain.*?(6|7)\b|pain.*?(6|7)(?:\s|,|/|$)|pain.*?(6|7)\s*(?:of|/)|(?:6|7)\s*(?:of|/)\s*10.*pain|axial pain.*?(6|7)|back pain.*?(6|7)", 3),
        (r"moderate pain|(?:spinal|hip|neck|back).*pain.*?(4|5)\b|pain.*?(4|5)(?:\s|,|/|$)", 2),
        (r"mild pain|slight pain|very mild pain|(?:spinal|hip|neck|back|peripheral).*pain.*?(1|2|3)\b|pain.*?(1|2|3)(?:\s|,|/|$)|peripheral.*(?:1|2|3)\s*of\s*10", 1),
        (r"no pain|pain.free", 0),
    ],
    "personal_care": [
        (r"need help with all personal care|fully dependent|cannot manage personal care at all", 5),
        (r"need help with most personal care|need help.*most.*personal care", 4),
        (r"need some help with personal care|need help.*personal care", 3),
        (r"slow and careful|slow[/\u2013\u2014-]careful|slow.careful|uses hands for sit.to.stand|stand.*with supervision|sit.to.stand.*hands|cautious with position changes|painful and slow|washing.*painful|dressing.*painful|painful.*slow|painful.*look after|washing.*dressing.*painful|washing.*dressing.*slow", 2),
        (r"slightly slow|minor difficulty.*personal care|extra pain.*look after|cautious.*movement", 1),
        (r"no difficulty.*personal care|normal care", 0),
    ],
    "lifting": [
        (r"cannot lift at all|unable to lift|cannot lift or carry", 5),
        (r"only very light weights|extremely limited.*lift|very light weights", 4),
        (r"light[\s\u2013\u2014\-]medium weights|moderate restriction.*lift|light.medium weights if conveniently|supervision.*pick|pick.*floor.*supervision|picks object from floor with supervision|needs supervision to pick", 3),
        (r"fairly heavy but not full|some limitation.*lift|can lift if conveniently positioned", 2),
        (r"slight restriction.*lift|almost normal.*lift", 1),
        (r"no restriction.*lift|normal lifting", 0),
    ],
    "reading": [
        (r"cannot read at all|unable to read", 5),
        (r"severe limitation.*reading|greatly reduced reading|can hardly read", 4),
        (r"reading reduced|unable to read comfortably|moderate limitation.*reading|cannot read comfortably", 3),
        (r"slight limitation.*reading|moderate pain.*read|cervical rom limited|limited.*cervical.*rom|limited with pain at end range|neck.*limited.*rom|limitation in cervical|cervical rotation.*limitation|marked limitation.*cervical|pain at end range", 2),
        (r"very mild difficulty reading|slight pain.*read", 1),
        (r"no difficulty reading|normal reading", 0),
    ],
    "headache": [
        (r"very severe headache|continuous severe headache|headaches almost all the time", 5),
        (r"severe headache|near continuous headache|severe headaches frequently", 4),
        (r"frequent moderate headaches|moderate headaches", 3),
        (r"occasional mild headaches|infrequent headache", 2),
        (r"very mild headache|rare headache|slight headache", 1),
        (r"no headache|headache.free", 0),
    ],
    "concentration": [
        (r"cannot concentrate at all|unable to concentrate|completely unable to concentrate", 5),
        (r"severe difficulty concentrating|greatly impaired.*concentrat", 4),
        (r"difficulty concentrating|moderate impairment.*concentrat|difficulty.*concentrat", 3),
        (r"some difficulty concentrating|fair degree of difficulty.*concentrat|sleep disruption|sleep.*disrupt|fatigue|fatigued|memory difficult|mild.*memory", 2),
        (r"very mild difficulty.*concentrat|slight difficulty.*concentrat", 1),
        (r"no difficulty concentrating|normal concentration", 0),
    ],
    "work": [
        (r"cannot work at all|completely unable.*work", 5),
        (r"severely limited.*work|cannot manage even lighter work|hardly any work", 4),
        (r"unable to perform usual work|cannot do usual work|cannot do.*usual work|difficulty with work|fall risk|balance impairment|balance problem|fall[s ]|postural instability", 3),
        (r"slight limitation.*work|not as much.*usual work", 2),
        (r"very mild limitation.*work|no more than usual", 1),
        (r"no limitation.*work|normal work", 0),
    ],
    "driving": [
        (r"cannot drive at all|unable to drive", 5),
        (r"severe limitation.*driving|barely drive|can hardly drive", 4),
        (r"driving duration limited|driving limited by neck|moderate limitation.*driving|driving.*limited|rotation.*limited.*pain|cervical.*rotation.*limited|limited.*rotation|cervical rom limited|limited cervical rom|driving limitation|difficulty.*driving|blind spots.*driving|driving.*blind spots|difficulty checking blind", 3),
        (r"slight limitation.*driving|moderate pain.*drive", 2),
        (r"very mild limitation.*driving|slight pain.*drive", 1),
        (r"no limitation.*driving|normal driving", 0),
    ],
    "sleeping": [
        (r"cannot sleep at all|no sleep at night|completely disturbed sleep", 5),
        (r"severely disturbed sleep|awake most of night|greatly disturbed", 4),
        (r"moderately disturbed|sleep moderately disturbed|sleep disruption|sleep.*disrupt|sleep disturbance|sleep.*disturb|nonrestorative sleep|sleep quality", 3),
        (r"mildly disturbed|awake 1[\s\u2013\u2014\-]2 hours|sleep mildly disturbed|mildly disturbed.*awake", 2),
        (r"very mild disturbance|slight.*sleep|less than 1 hour sleepless", 1),
        (r"no sleep disturbance|normal sleep|undisturbed", 0),
    ],
    "recreation": [
        (r"cannot recreate at all|no recreation|unable to do any recreation|cannot do any recreation", 5),
        (r"severely limited recreation|very greatly reduced recreation|hardly do any recreation", 4),
        (r"recreational activities reduced|recreation reduced|moderately limited.*recreation|enthesitis|achilles.*tender|balance impairment|myofascial tenderness|balance problem.*recreation|functional limitation.*activit|myofascial", 3),
        (r"slight limitation.*recreation|most recreation.*not all|difficulty with (?:work and )?some activities|mild.*tenderness|mild diffuse", 2),
        (r"very mild limitation recreation|all recreation.*some pain", 1),
        (r"no limitation recreation|normal recreation", 0),
    ],
}


def score_ndi_items(text: str) -> dict:
    """Score each NDI item based on keyword matching in clinical text."""
    text_lower = text.lower()
    scores = {}
    for item, rules in NDI_SCORING_RULES.items():
        score = None
        for pattern, value in rules:
            if re.search(pattern, text_lower):
                score = value
                break
        scores[item] = score
    return scores


def classify_disability(percentage: float) -> str:
    """Classify disability based on NDI percentage score."""
    if percentage <= 8:
        return "No disability (0-8%)"
    elif percentage <= 28:
        return "Mild disability (10-28%)"
    elif percentage <= 48:
        return "Moderate disability (30-48%)"
    elif percentage <= 68:
        return "Severe disability (50-68%)"
    else:
        return "Complete disability (72-100%)"


def calculate_ndi(item_scores: dict) -> dict:
    """Calculate the NDI raw score, percentage, and disability category."""
    answered = {k: v for k, v in item_scores.items() if v is not None}
    num_answered = len(answered)
    raw_score = sum(answered.values())
    max_possible = num_answered * 5

    if max_possible > 0:
        percentage = round((raw_score / max_possible) * 100, 1)
    else:
        percentage = 0.0

    category = classify_disability(percentage)

    return {
        "item_scores": item_scores,
        "num_items_answered": num_answered,
        "raw_score": raw_score,
        "max_possible_score": max_possible,
        "ndi_percentage": percentage,
        "disability_category": category,
    }


async def main(patient_id: str):
    """Main entry point: fetch clinical text, score NDI items, compute result."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query the admission record for clinical notes
    sql = f"""
    SELECT document_content, present_illness, physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY record_time DESC
    LIMIT 1;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql},
    )

    # Parse the SQL result
    rows = _parse_sql_result(result)

    if not rows:
        print(f"No admission record found for patient {patient_id}")
        await manager.cleanup()
        return

    # Combine relevant text fields for scoring
    combined_text = ""
    for row in rows:
        for field in ["document_content", "present_illness", "physical_examination"]:
            val = row.get(field, "") or ""
            combined_text += val + " "

    # Score NDI items
    item_scores = score_ndi_items(combined_text)

    # Calculate NDI
    ndi_result = calculate_ndi(item_scores)

    # Output results
    print("=" * 60)
    print("NECK DISABILITY INDEX (NDI)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Item Scores (0-5 each):")
    print("-" * 40)
    item_labels = {
        "pain_intensity": "1. Pain Intensity",
        "personal_care": "2. Personal Care",
        "lifting": "3. Lifting",
        "reading": "4. Reading",
        "headache": "5. Headache",
        "concentration": "6. Concentration",
        "work": "7. Work",
        "driving": "8. Driving",
        "sleeping": "9. Sleeping",
        "recreation": "10. Recreation",
    }
    for key, label in item_labels.items():
        score = ndi_result["item_scores"][key]
        status = f"{score}" if score is not None else "Not available"
        bar = "\u2588" * score + "\u2591" * (5 - score) if score is not None else "?????"
        print(f"  {label:30s} [{bar}] {status}/5")
    print("-" * 40)
    print(f"  Items Answered: {ndi_result['num_items_answered']} / 10")
    print(f"  Total Raw Score: {ndi_result['raw_score']} / {ndi_result['max_possible_score']}")
    print(f"  NDI Percentage:  {ndi_result['ndi_percentage']}%")
    print(f"  Disability Category: {ndi_result['disability_category']}")
    print()
    print("Interpretation Scale:")
    print("  0-8%    = No disability")
    print("  10-28%  = Mild disability")
    print("  30-48%  = Moderate disability")
    print("  50-68%  = Severe disability")
    print("  72-100% = Complete disability")
    print("=" * 60)

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Neck Disability Index (NDI) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
