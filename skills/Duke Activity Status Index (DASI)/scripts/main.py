#!/usr/bin/env python3
"""
Duke Activity Status Index (DASI) Calculator

Calculates the DASI score for a patient based on their reported functional
capacity extracted from the EHR admission record narrative.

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


# DASI activity items and their corresponding point values
DASI_ITEMS = {
    "Take care of self": 2.75,
    "Walk indoors": 1.75,
    "Walk 1-2 blocks on level ground": 2.75,
    "Climb a flight of stairs or walk up a hill": 5.5,
    "Run a short distance": 8.0,
    "Do light work around the house": 2.7,
    "Do moderate work around the house": 3.5,
    "Do heavy work around the house": 8.0,
    "Do yardwork": 4.5,
    "Have sexual relations": 5.25,
    "Participate in moderate recreational activities": 6.0,
    "Participate in strenuous sports": 7.5,
}

# Keywords/patterns for each DASI item to detect in clinical narrative
DASI_KEYWORDS = {
    "Take care of self": [
        r"independent.{0,20}ADL",
        r"ADL.{0,20}independent",
        r"take care of (?:him|her|them)?self",
        r"activities of daily living",
        r"self.care",
    ],
    "Walk indoors": [
        r"walks? indoors",
        r"ambulat.{0,10} indoors",
        r"walk.{0,10}inside",
        r"independent.{0,20}ambulation",
        r"ambulat.{0,20}independent",
        r"independent.{0,10}ADL",
        r"ambulat.{0,30}without.{0,15}assist",
        r"lives independently",
    ],
    "Walk 1-2 blocks on level ground": [
        r"walk.{0,20}(?:1|one|2|two|a)\s?[–\-]?\s?(?:2|two)?\s?block",
        r"(?:1|one|2|two|a)\s?[–\-]?\s?(?:2|two)?\s?block",
        r"block.{0,10}on level ground",
        r"walk.{0,15}on level ground",
        r"walk.{0,15}flat ground",
        r"independent.{0,20}(?:ADL|activit|daily)",
        r"all.{0,10}daily activit",
        r"ambulat.{0,20}independent",
        r"community.{0,10}ambulat",
    ],
    "Climb a flight of stairs or walk up a hill": [
        r"climb.{0,10}(?:a |one )?flight.{0,10}stair",
        r"walk.{0,10}up.{0,10}hill",
        r"climb.{0,10}stair",
        r"stairs?",
        r"independent.{0,20}(?:ADL|activit|daily)",
        r"all.{0,10}daily activit",
    ],
    "Run a short distance": [
        r"\b(?:can|able to|does) run\b",
        r"running\b",
    ],
    "Do light work around the house": [
        r"light.{0,20}(?:house|work|chore)",
        r"(?:dusting|washing dishes)",
        r"light.{0,20}housework",
        r"lives independently",
        r"independent.{0,20}(?:ADL|activit|daily)",
        r"all.{0,10}daily activit",
        r"unable to.{0,30}(?:moderate|heavy).{0,20}(?:household|house|chore|task)",
    ],
    "Do moderate work around the house": [
        r"moderate.{0,20}(?:house|work|chore)",
        r"(?:vacuuming|sweeping|carrying.{0,10}grocer)",
        r"moderate.{0,20}housework",
        r"all.{0,10}daily activit",
    ],
    "Do heavy work around the house": [
        r"heavy.{0,20}(?:house|work|chore)",
        r"(?:scrubbing floors|moving.{0,10}furniture)",
        r"heavy.{0,20}housework",
    ],
    "Do yardwork": [
        r"yardwork",
        r"yard.{0,10}work",
        r"(?:raking|weeding|mowing)",
    ],
    "Have sexual relations": [
        r"sexual.{0,10}(?:relation|activ|intercourse)",
    ],
    "Participate in moderate recreational activities": [
        r"moderate.{0,20}(?:recreat|exercis|functional)",
        r"(?:golf|bowling|dancing|doubles tennis)",
        r"recreat.{0,20}(?:activ|moderate)",
        r"treadmill.{0,30}(?:without|no).{0,15}symptom",
        r"exercis.{0,30}(?:treadmill|without|no).{0,15}symptom",
        r"exercise.{0,10}treadmill",
    ],
    "Participate in strenuous sports": [
        r"strenuous.{0,20}(?:sport|activ|exercis)",
        r"(?:swimming|singles tennis|basketball|skiing)",
    ],
}

# Negative patterns - if these appear near a keyword, the activity is NOT performed
NEGATIVE_PATTERNS = [
    r"(?:does not|doesn't|cannot|can't|unable to|no)\s",
    r"not\s+(?:able to|doing|performing|participat)",
    r"(?:requires|needs)\s+(?:help|assistance)\s+(?:with|to)",
    r"assistance\s+(?:with|for)",
    r"dependent\s+(?:on|upon|for)",
    r"(?:cannot|can't|unable to)\s+(?:do|perform|complete|manage)",
    r"avoids?\s",
    r"unable\s",
    r"denies\s+(?:being able to|ability to|doing|performing)",
]


def _get_clause_start(text: str, pos: int) -> int:
    """Find the start of the clause containing position pos.

    Clauses are delimited by semicolons, periods, exclamation marks,
    and question marks. Returns the index of the first character
    after the last delimiter before pos.
    """
    delimiters = {'.', ';', '!', '?'}
    idx = pos - 1
    while idx >= 0:
        if text[idx] in delimiters:
            return idx + 1
        idx -= 1
    return 0


def parse_dasi_responses(clinical_text: str) -> dict:
    """
    Parse the clinical narrative text to determine which DASI activities
    the patient can perform.

    Args:
        clinical_text: Combined text from admission record fields
            (present_illness, document_content, personal_history)

    Returns:
        Dictionary mapping each DASI item to True (can do) or False (cannot do)
    """
    text = clinical_text.lower()
    responses = {}

    for item, keyword_patterns in DASI_KEYWORDS.items():
        found = False
        for pattern in keyword_patterns:
            matches = list(re.finditer(pattern, text, re.IGNORECASE))
            if matches:
                # Check for negation only within the same clause
                for match in matches:
                    clause_start = _get_clause_start(text, match.start())
                    context_before = text[clause_start:match.start()]
                    is_negated = any(
                        re.search(neg, context_before, re.IGNORECASE)
                        for neg in NEGATIVE_PATTERNS
                    )
                    if not is_negated:
                        found = True
                        break
                if found:
                    break
        responses[item] = found

    return responses


def calculate_dasi(responses: dict) -> dict:
    """
    Calculate the DASI score and derived values.

    Args:
        responses: Dictionary mapping DASI items to True/False

    Returns:
        Dictionary with DASI score, VO2 peak, METs, risk level, and item details
    """
    item_details = []
    total_score = 0.0

    for item, points in DASI_ITEMS.items():
        performed = responses.get(item, False)
        earned = points if performed else 0.0
        total_score += earned
        item_details.append({
            "activity": item,
            "performed": performed,
            "points": points,
            "earned": earned,
        })

    # Calculate VO2 peak using the DASI formula
    vo2_peak = 0.43 * total_score + 9.6

    # Calculate METs
    mets = vo2_peak / 3.5

    # Determine risk level
    risk_level = (
        "Lower perioperative risk"
        if total_score >= 34
        else "Increased perioperative risk"
    )

    return {
        "dasi_score": round(total_score, 1),
        "vo2_peak": round(vo2_peak, 2),
        "mets_estimate": round(mets, 2),
        "risk_level": risk_level,
        "item_details": item_details,
    }


async def main(patient_id: str):
    """
    Main function to calculate DASI score for a given patient.

    Args:
        patient_id: The patient's unique identifier
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission record for functional status information
        sql_query = f"""
        SELECT patient_id, present_illness, document_content, personal_history
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        ORDER BY create_time DESC
        LIMIT 1
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_query},
        )

        # Parse the SQL result
        if not result:
            print(f"ERROR: No admission record found for patient {patient_id}")
            sys.exit(1)

        # Handle different result formats
        rows = result
        if isinstance(result, str):
            try:
                parsed = json.loads(result)
                rows = parsed if isinstance(parsed, list) else [parsed]
            except json.JSONDecodeError:
                rows = [{"result": result}]

        if not rows or len(rows) == 0:
            print(f"ERROR: No data returned for patient {patient_id}")
            sys.exit(1)

        row = rows[0]
        if isinstance(row, dict) and "result" in row and isinstance(row["result"], list):
            row = row["result"][0] if row["result"] else None
        if row is None:
            print(f"ERROR: No admission record found for patient {patient_id}")
            sys.exit(1)

        # Combine relevant text fields for parsing
        text_parts = []
        for field in ["present_illness", "document_content", "personal_history"]:
            value = row.get(field, "")
            if value:
                text_parts.append(str(value))

        clinical_text = "\n".join(text_parts)

        if not clinical_text.strip():
            print(f"ERROR: No functional status information found for patient {patient_id}")
            sys.exit(1)

        # Parse DASI responses from clinical text
        responses = parse_dasi_responses(clinical_text)

        # Calculate DASI score and derived values
        results = calculate_dasi(responses)

        # Output results
        print("=" * 60)
        print("DUKE ACTIVITY STATUS INDEX (DASI)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Activity Assessment:")
        print("-" * 60)
        for item in results["item_details"]:
            status = "YES" if item["performed"] else "NO"
            print(
                f"  {item['activity']:<50s} {status:>3s} "
                f"({item['earned']:5.2f}/{item['points']:5.2f})"
            )
        print("-" * 60)
        print(f"DASI Score:        {results['dasi_score']:.1f} / 58.2")
        print(f"Estimated VO2peak: {results['vo2_peak']:.2f} mL/kg/min")
        print(f"Estimated METs:    {results['mets_estimate']:.2f}")
        print(f"Risk Level:        {results['risk_level']}")
        print("=" * 60)

        # Interpretation guidance
        if results["dasi_score"] < 34:
            print()
            print("CLINICAL INTERPRETATION:")
            print(
                "  DASI score <34 suggests diminished functional capacity.\n"
                "  Consider further cardiac evaluation (e.g., pharmacologic\n"
                "  stress testing) before major surgery."
            )
        else:
            print()
            print("CLINICAL INTERPRETATION:")
            print(
                "  DASI score >=34 suggests adequate functional capacity\n"
                "  for major surgery. Additional cardiac testing may not\n"
                "  be required based on functional capacity alone."
            )

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Duke Activity Status Index (DASI) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
