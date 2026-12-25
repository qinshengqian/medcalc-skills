#!/usr/bin/env python3
"""
Patient Activity Scale II (PAS II) for RA Calculator

Calculates the PAS II score for a rheumatoid arthritis patient based on:
- HAQ-II (Health Assessment Questionnaire Disability Index II)
- Pain Visual Analog Scale (0-10)
- Patient Global Assessment of Disease Activity (0-10)

Formula: PAS II = (Pain VAS + PtGA + HAQ-II * 3.33) / 3
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for ALL patient data relevant to PAS II calculation."""
    data = {"examination_reports": [], "orders": [], "lab_results": [], "admission_records": []}

    # 1. Query examination reports
    sql = f"""
    SELECT
        e.report_id,
        e.intact_exam_report,
        e.exam_findings,
        e.medical_history
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
    AND e.is_valid IS NOT FALSE
    ORDER BY e.report_time DESC NULLS LAST;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    if result:
        rows = json.loads(result)
        if rows and rows[0].get("result") and isinstance(rows[0]["result"], list):
            data["examination_reports"] = rows[0]["result"]

    # 2. Query orders for HAQ/VAS/pain assessments
    sql2 = f"""
    SELECT order_name, order_class, order_type, procedure_name, order_advice
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    ORDER BY submit_time DESC NULLS LAST;
    """
    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql2}
    )
    if result2:
        rows2 = json.loads(result2)
        if rows2 and rows2[0].get("result") and isinstance(rows2[0]["result"], list):
            data["orders"] = rows2[0]["result"]

    # 3. Query lab results for inflammatory markers
    sql3 = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    ORDER BY report_time DESC NULLS LAST;
    """
    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql3}
    )
    if result3:
        rows3 = json.loads(result3)
        if rows3 and rows3[0].get("result") and isinstance(rows3[0]["result"], list):
            data["lab_results"] = rows3[0]["result"]

    # 4. Query admission records (rich source of patient-reported outcomes)
    sql4 = f"""
    SELECT
        a.report_id,
        a.chief_complaints,
        a.present_illness,
        a.physical_examination,
        a.document_content
    FROM admission_record a
    WHERE a.patient_id = '{patient_id}'
    AND a.is_valid IS NOT FALSE
    ORDER BY a.record_time DESC NULLS LAST;
    """
    result4 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql4}
    )
    if result4:
        rows4 = json.loads(result4)
        if rows4 and rows4[0].get("result") and isinstance(rows4[0]["result"], list):
            data["admission_records"] = rows4[0]["result"]

    return data


def extract_haq_ii_scores(text: str) -> dict:
    """
    Extract HAQ-II functional item responses from clinical text.

    HAQ-II items (10 total):
    1. Stand up from a straight chair
    2. Walk outdoors on flat ground
    3. Get on and off the toilet
    4. Reach and get down a 5-pound object from just above the head
    5. Open car doors
    6. Do outside work (such as yard work)
    7. Wait in a line for 15 minutes
    8. Lift heavy objects
    9. Move heavy objects
    10. Go up 2 or more flights of stairs

    Scoring:
    - Without any difficulty = 0
    - With some difficulty = 1
    - With much difficulty = 2
    - Unable = 3
    """
    text_lower = text.lower()
    scores = {}

    # Difficulty levels ordered from most severe to least for matching priority
    # Include variations: 'no difficulty' = 0, 'difficult' = 2
    difficulty_levels = [
        ('unable', 3),
        ('much difficulty', 2),
        ('some difficulty', 1),
        ('no difficulty', 0),
        ('without any difficulty', 0),
        ('without difficulty', 0),
    ]
    # 'difficult' standalone (NOT part of 'difficulty') - score 2
    standalone_difficult_pattern = r'difficult(?!y)'

    # Build difficulty-aware sections: find each difficulty phrase and capture
    # the text until the next difficulty phrase, semicolon, or period
    # This handles patterns like:
    #   "much difficulty opening car doors and jars"
    #   "some difficulty with dressing, reaching overhead, stairs, standing from a chair"
    #   "no difficulty with walking on flat ground or basic hygiene"
    #   "heavy lifting/outdoor chores difficult"
    difficulty_sections = []

    # Find all difficulty level mentions with their positions
    level_positions = []
    for level, score_val in difficulty_levels:
        for match in re.finditer(re.escape(level), text_lower):
            level_positions.append((match.start(), match.end(), level, score_val))

    # Also find standalone 'difficult' (not part of 'difficulty')
    for match in re.finditer(standalone_difficult_pattern, text_lower):
        level_positions.append((match.start(), match.end(), 'difficult', 2))

    # Sort by position in text
    level_positions.sort(key=lambda x: x[0])

    # Remove overlapping matches (e.g., 'much difficulty' and 'difficult' within it)
    # Keep the earlier/longer match when positions overlap
    filtered_positions = []
    for pos in level_positions:
        start, end, level, score_val = pos
        # Check if this position is already covered by a previous match
        overlap = False
        for fp in filtered_positions:
            fstart, fend, flevel, fscore = fp
            if start >= fstart and start < fend:
                overlap = True
                break
        if not overlap:
            filtered_positions.append(pos)
    level_positions = filtered_positions

    # For each difficulty mention, grab text from the end of the difficulty phrase
    # to the start of the next difficulty phrase, semicolon, or period
    all_boundaries = []
    for i, (start, end, level, score_val) in enumerate(level_positions):
        # Find the end of this section
        next_start = len(text_lower)
        # Look for next difficulty level, semicolon, or period
        remaining = text_lower[end:]
        # Find earliest of: next difficulty level, semicolon, or period
        earliest_end = len(remaining)
        # Check for semicolons and periods
        for sep in [';', '.']:
            sep_pos = remaining.find(sep)
            if sep_pos >= 0 and sep_pos < earliest_end:
                earliest_end = sep_pos
        # Check for next difficulty level
        for j in range(i + 1, len(level_positions)):
            next_diff_start = level_positions[j][0] - end
            if 0 < next_diff_start < earliest_end:
                earliest_end = next_diff_start
                break

        section_text = text_lower[end:end + earliest_end]
        difficulty_sections.append((section_text, score_val, level))

    # HAQ-II item definitions with keyword patterns
    haq_item_keywords = [
        ('Stand up from a straight chair', [
            r'(?:rising|rising from|getting up from|stand(?:ing)?)\s+(?:from\s+)?(?:a\s+)?(?:straight\s+)?chair',
            r'stand(?:ing)?\s+from\s+a\s+chair',
            r'chair',
        ]),
        ('Walk outdoors on flat ground', [
            r'walk(?:ing)?\s+(?:outdoors|on flat ground|outside)',
            r'walking on flat ground',
            r'walk(?:ing)?\s+outdoors',
            r'walk(?:ing)?\s+(?:on\s+)?flat\s+ground',
        ]),
        ('Get on and off the toilet', [
            r'(?:get on and off|getting on and off|toilet transfer)',
            r'toilet',
            r'basic hygiene',
        ]),
        ('Reach overhead 5-lb object', [
            r'reach(?:ing)?\s+(?:overhead|above|up)',
            r'reach(?:ing)?\s+for',
            r'5.{0,3}lb',
            r'reach(?:ing)?\s+overhead',
        ]),
        ('Open car doors', [
            r'open(?:ing)?\s+(?:car\s+)?doors?',
            r'car doors',
        ]),
        ('Do outside work (yard work)', [
            r'(?:yard|outside|outdoor)\s*(?:work|chores)',
            r'yard work',
            r'outside work',
            r'outdoor\s*(?:work|chores)',
        ]),
        ('Wait in line 15 minutes', [
            r'wait(?:ing)?\s+(?:in\s+)?line',
            r'wait(?:ing)?\s+in',
        ]),
        ('Lift heavy objects', [
            r'lift(?:ing)?\s+(?:or\s+mov(?:ing)?\s+)?heavy',
            r'lift(?:ing)?\s+heavy',
            r'heavy\s*lift(?:ing)?',
        ]),
        ('Move heavy objects', [
            r'mov(?:ing)?\s+(?:or\s+lift(?:ing)?\s+)?heavy',
            r'mov(?:ing)?\s+heavy',
        ]),
        ('Go up 2+ flights of stairs', [
            r'(?:climb|climbing|going up|go up)\s+[^.;]*stairs',
            r'stairs',
        ]),
    ]

    # For each HAQ-II item, find the matching difficulty level
    for item_name, keyword_patterns in haq_item_keywords:
        score = None

        # Strategy 1: Check difficulty sections (e.g., "much difficulty opening car doors")
        for section_text, section_score, level in difficulty_sections:
            for kw_pattern in keyword_patterns:
                if re.search(kw_pattern, section_text):
                    # Use the most severe score if multiple matches
                    if score is None or section_score > score:
                        score = section_score
                    break

        # Strategy 2: Direct pattern - difficulty level followed by item keyword in full text
        if score is None:
            for level, score_val in difficulty_levels:
                for kw_pattern in keyword_patterns:
                    # Pattern: difficulty_level [with] item_keyword
                    pattern = re.escape(level) + r'[^.;]*?' + kw_pattern
                    if re.search(pattern, text_lower):
                        if score is None or score_val > score:
                            score = score_val
                        break

        # Strategy 3: Item keyword followed by 'difficult' in full text
        if score is None:
            for kw_pattern in keyword_patterns:
                pattern = kw_pattern + r'[^.;]*?difficult'
                if re.search(pattern, text_lower):
                    if score is None or 2 > score:
                        score = 2
                    break

        # Strategy 4: "no difficulty with [activities including keyword]"
        if score is None:
            for kw_pattern in keyword_patterns:
                pattern = r'no difficulty[^.;]*?' + kw_pattern
                if re.search(pattern, text_lower):
                    score = 0
                    break

        scores[item_name] = score

    return scores


def extract_pain_vas(text: str) -> float:
    """Extract Pain VAS (0-10) from examination report text."""
    patterns = [
        r'pain\s+(\d+(?:\.\d+)?)\s*/\s*10',
        r'pain[^.]*?(\d+(?:\.\d+)?)\s*/\s*10',
        r'pain\s+(?:score|rating|level)?\s*:?\s*(\d+(?:\.\d+)?)\s*(?:/|out of)\s*10',
    ]
    for pattern in patterns:
        match = re.search(pattern, text.lower())
        if match:
            return float(match.group(1))
    return None


def extract_ptga(text: str) -> float:
    """Extract Patient Global Assessment (0-10) from examination report text."""
    for pattern in [
        r'patient global health\s+(\d+(?:\.\d+)?)\s*/\s*10',
        r'patient global assessment\s+(\d+(?:\.\d+)?)\s*/\s*10',
        r'patient global[^.]*?(\d+(?:\.\d+)?)\s*/\s*10',
        r'ptga\s*:?\s*(\d+(?:\.\d+)?)\s*(?:/|out of)?\s*10',
    ]:
        match = re.search(pattern, text.lower())
        if match:
            return float(match.group(1))
    return None


def calculate_haq_ii(scores: dict) -> float:
    """
    Calculate HAQ-II score as the mean of all item scores.

    HAQ-II = sum of item scores / number of answered items
    Range: 0-3

    Per HAQ-II scoring rules, if at least 8 of 10 items are answered,
    use the mean of answered items. Otherwise, HAQ-II cannot be calculated.
    """
    valid_scores = [s for s in scores.values() if s is not None]
    if len(valid_scores) < 8:
        return None
    return sum(valid_scores) / len(valid_scores)


def calculate_pas_ii(pain_vas: float, ptga: float, haq_ii: float) -> float:
    """
    Calculate PAS II score.

    PAS II = (Pain VAS + PtGA + HAQ-II * 3.33) / 3
    Range: 0-10
    """
    return (pain_vas + ptga + (haq_ii * 3.33)) / 3


def interpret_pas_ii(pas_ii: float) -> str:
    """Interpret PAS II disease activity category."""
    if pas_ii < 1.9:
        return "Remission"
    elif pas_ii <= 3.2:
        return "Low disease activity"
    elif pas_ii <= 5.3:
        return "Moderate disease activity"
    else:
        return "High disease activity"


async def main_async(patient_id: str):
    """Main async function to calculate PAS II for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query all patient data
        data = await query_patient_data(patient_id, manager)

        print("=" * 60)
        print("Patient Activity Scale II (PAS II) for RA")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")

        # Combine available text fields from examination reports
        combined_text = ""
        for report in data.get("examination_reports", []):
            for field in ['intact_exam_report', 'exam_findings', 'medical_history']:
                if report.get(field):
                    combined_text += report[field] + "\n"

        # Also search orders for any HAQ/VAS/pain assessment text
        for order in data.get("orders", []):
            for field in ['order_name', 'order_advice', 'procedure_name']:
                if order.get(field):
                    combined_text += order[field] + "\n"

        # Also search admission records for patient-reported outcomes
        for adm in data.get("admission_records", []):
            for field in ['chief_complaints', 'present_illness', 'physical_examination', 'document_content']:
                if adm.get(field):
                    combined_text += adm[field] + "\n"

        # Extract HAQ-II item scores
        haq_scores = {}
        haq_ii = None
        pain_vas = None
        ptga = None

        if combined_text.strip():
            haq_scores = extract_haq_ii_scores(combined_text)
            pain_vas = extract_pain_vas(combined_text)
            ptga = extract_ptga(combined_text)
            haq_ii = calculate_haq_ii(haq_scores)

        # Display extracted data
        print(f"\n--- HAQ-II Item Scores ---")
        if haq_scores:
            for item, score in haq_scores.items():
                difficulty_label = {0: 'Without any difficulty', 1: 'With some difficulty',
                                  2: 'With much difficulty', 3: 'Unable'}.get(score, 'Not found')
                print(f"  {item}: {score} ({difficulty_label})")
        else:
            print("  No HAQ-II data found in EHR records.")

        if haq_ii is not None:
            print(f"\nHAQ-II Score: {haq_ii:.2f} (range 0-3)")
        else:
            print(f"\nHAQ-II Score: Could not be calculated (missing data)")

        print(f"\n--- Patient-Reported Scores ---")
        print(f"Pain VAS: {pain_vas}/10" if pain_vas is not None else "Pain VAS: Not found in EHR")
        print(f"Patient Global Assessment: {ptga}/10" if ptga is not None else "Patient Global Assessment: Not found in EHR")

        # Calculate PAS II if all components available
        if haq_ii is not None and pain_vas is not None and ptga is not None:
            pas_ii = calculate_pas_ii(pain_vas, ptga, haq_ii)
            category = interpret_pas_ii(pas_ii)

            print(f"\n--- PAS II Calculation ---")
            print(f"PAS II = (Pain VAS + PtGA + HAQ-II × 3.33) / 3")
            print(f"PAS II = ({pain_vas} + {ptga} + {haq_ii:.2f} × 3.33) / 3")
            print(f"PAS II = ({pain_vas} + {ptga} + {haq_ii * 3.33:.2f}) / 3")
            print(f"PAS II = {pain_vas + ptga + haq_ii * 3.33:.2f} / 3")
            print(f"\n*** PAS II Score: {pas_ii:.2f} ***")
            print(f"*** Disease Activity: {category} ***")

            print(f"\n--- Interpretation ---")
            print("PAS II Disease Activity Categories:")
            print("  < 1.9  : Remission")
            print("  1.9-3.2: Low disease activity")
            print("  3.3-5.3: Moderate disease activity")
            print("  > 5.3  : High disease activity")
        else:
            print(f"\n--- PAS II: Cannot be calculated — patient-reported data not available ---")
            missing = []
            if haq_ii is None:
                missing.append("HAQ-II (Health Assessment Questionnaire-II)")
            if pain_vas is None:
                missing.append("Pain VAS (Visual Analog Scale)")
            if ptga is None:
                missing.append("PtGA (Patient Global Assessment)")
            print(f"\nMissing components: {', '.join(missing)}")

            # Provide clinical context from available data
            print(f"\n--- Available Clinical Context ---")
            for report in data.get("examination_reports", []):
                if report.get("exam_findings"):
                    print(f"Exam Findings: {report['exam_findings']}")
                if report.get("medical_history"):
                    print(f"Medical History: {report['medical_history']}")

            # Show relevant lab results
            relevant_labs = ['Erythrocyte Sedimentation Rate', 'C-reactive protein',
                           'Rheumatoid factor', 'Anti-CCP antibody']
            print(f"\nRelevant Laboratory Results:")
            for lab in data.get("lab_results", []):
                if lab.get("test_item_name") in relevant_labs:
                    flag = f" ({lab['abnormal_flag']})" if lab.get("abnormal_flag") else ""
                    ref = f" (ref: {lab['normal_low']}-{lab['normal_high']} {lab.get('unit', '')})" if lab.get("normal_low") is not None else ""
                    print(f"  {lab['test_item_name']}: {lab['test_result']} {lab.get('unit', '')}{flag}{ref}")

            print(f"\n--- Clinical Guidance ---")
            print("The PAS II score requires patient-reported outcome measures (PROs)")
            print("that must be directly collected from the patient at the time of visit.")
            print("These include:")
            print("  1. HAQ-II: 10-item functional disability questionnaire (0-3 scale)")
            print("  2. Pain VAS: Patient-rated pain on 0-10 scale")
            print("  3. PtGA: Patient-rated global disease activity on 0-10 scale")
            print("\nAction required: Administer the HAQ-II questionnaire and VAS/PtGA")
            print("scales to the patient, then recalculate PAS II with the obtained scores.")

        print("\n" + "=" * 60)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description='Calculate PAS II for RA')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR database')
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
