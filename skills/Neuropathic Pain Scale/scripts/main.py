#!/usr/bin/env python3
"""
Neuropathic Pain Scale (NPS) Calculator

Quantifies severity of neuropathic pain across 10 distinct pain qualities
using patient self-report on 0-10 numeric rating scales.

Reference: Galer BS, Jensen MP. Neurology. 1997;48(2):332-338.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch pain assessment data from EHR for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT exam_findings, exam_conclusion, exam_item_name, exam_type
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%pain%' OR exam_item_name ILIKE '%pain%')
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC NULLS LAST
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_sql_result(raw_result) -> list:
    """Parse the SQL result from MCP executor into a list of row dicts."""
    data = raw_result

    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    rows = []

    # Handle format: [{"sql_id": 0, "result": [{...}, {...}]}]
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                if 'result' in item:
                    result_val = item['result']
                    if isinstance(result_val, str):
                        try:
                            result_val = json.loads(result_val)
                        except Exception:
                            pass
                    if isinstance(result_val, list):
                        rows.extend(result_val)
                    elif isinstance(result_val, dict):
                        rows.append(result_val)
                elif 'exam_findings' in item:
                    rows.append(item)
        if not rows:
            for item in data:
                if isinstance(item, dict) and any(k for k in item if k not in ('sql_id', 'result')):
                    rows.append(item)
    elif isinstance(data, dict):
        if 'result' in data:
            result_val = data['result']
            if isinstance(result_val, str):
                try:
                    result_val = json.loads(result_val)
                except Exception:
                    pass
            if isinstance(result_val, list):
                rows.extend(result_val)
            elif isinstance(result_val, dict):
                rows.append(result_val)
        else:
            rows.append(data)

    return rows


def extract_score(text: str, keyword: str) -> int:
    """Extract a numeric pain score (0-10) from clinical text for a given keyword."""
    patterns = [
        rf'{keyword}[^\d]*(\d+(?:\.\d+)?)',
        rf'{keyword}[^\d]*?(\d+(?:\.\d+)?)/10',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            score = float(match.group(1))
            return int(min(max(score, 0), 10))
    return 0


def determine_time_quality(text: str) -> tuple:
    """
    Determine the time quality category from clinical text.
    Returns (category_description, score).
    """
    text_lower = text.lower()

    if 'constant background' in text_lower and ('flare' in text_lower or 'breakthrough' in text_lower):
        return ('Constant background pain with occasional breakthrough flares', 10)
    elif 'constant' in text_lower and 'all the time' in text_lower:
        return ('Single type of pain present all the time', 10)
    elif 'sometimes' in text_lower or 'intermittent' in text_lower:
        return ('Single type of pain only sometimes present', 10)
    else:
        return ('Unable to determine from text', 0)


def calculate_nps(exam_findings: str) -> dict:
    """
    Calculate the Neuropathic Pain Scale (NPS) from examination findings text.

    NPS Items (each 0-10):
    1. Intensity - How intense is the pain?
    2. Sharp - How sharp is the pain? ('like a knife')
    3. Hot - How hot is the pain? ('on fire')
    4. Dull - How dull is the pain?
    5. Cold - How cold is the pain? ('freezing')
    6. Sensitive - How sensitive is the skin to light touch? ('raw skin')
    7. Itchy - How itchy is the pain?
    8. Unpleasant - How unpleasant is the pain? ('intolerable')
    9. Deep - Deep pain intensity (0 if no deep pain)
    10. Surface - Surface pain intensity (0 if no surface pain)

    Plus: Time quality (categorical descriptor)

    Total NPS = Sum of 10 numeric items (range 0-100)
    """
    text = exam_findings

    intense = extract_score(text, 'pain intensity')
    sharp = extract_score(text, 'sharp')
    hot = extract_score(text, 'hot/burning')
    if hot == 0:
        hot = extract_score(text, 'hot')
    if hot == 0:
        hot = extract_score(text, 'burning')
    dull = extract_score(text, 'dull')
    cold = extract_score(text, 'cold')
    sensitive = extract_score(text, 'sensitivity to light touch')
    if sensitive == 0:
        sensitive = extract_score(text, 'sensitive')
    if sensitive == 0:
        sensitive = extract_score(text, 'light touch')
    itchy = extract_score(text, 'itch')
    unpleasant = extract_score(text, 'unpleasant')
    deep = extract_score(text, 'deep pain intensity')
    if deep == 0:
        deep = extract_score(text, 'deep')
    surface = extract_score(text, 'surface pain intensity')
    if surface == 0:
        surface = extract_score(text, 'surface')

    time_quality_desc, time_quality_score = determine_time_quality(text)

    item_scores = [intense, sharp, hot, dull, cold, sensitive, itchy, unpleasant, deep, surface]
    total_nps = sum(item_scores)

    result = {
        'items': {
            'intense': intense,
            'sharp': sharp,
            'hot': hot,
            'dull': dull,
            'cold': cold,
            'sensitive': sensitive,
            'itchy': itchy,
            'unpleasant': unpleasant,
            'deep': deep,
            'surface': surface
        },
        'time_quality': time_quality_desc,
        'total_nps': total_nps,
        'max_possible': 100
    }

    return result


def interpret_nps(result: dict) -> str:
    """Provide clinical interpretation of NPS results."""
    total = result['total_nps']
    items = result['items']

    interpretation_parts = []

    if total >= 70:
        interpretation_parts.append(f"Total NPS = {total}/100: Severe neuropathic pain.")
    elif total >= 40:
        interpretation_parts.append(f"Total NPS = {total}/100: Moderate neuropathic pain.")
    elif total >= 20:
        interpretation_parts.append(f"Total NPS = {total}/100: Mild neuropathic pain.")
    else:
        interpretation_parts.append(f"Total NPS = {total}/100: Minimal neuropathic pain.")

    sorted_items = sorted(items.items(), key=lambda x: x[1], reverse=True)
    dominant = [f"{k} ({v}/10)" for k, v in sorted_items if v >= 6]
    if dominant:
        interpretation_parts.append(f"Dominant pain qualities: {', '.join(dominant)}")

    if items['surface'] > items['deep'] + 2:
        interpretation_parts.append("Surface pain predominates over deep pain, suggesting cutaneous/nerve involvement.")
    elif items['deep'] > items['surface'] + 2:
        interpretation_parts.append("Deep pain predominates over surface pain, suggesting deep somatic involvement.")

    if items['hot'] >= 6:
        interpretation_parts.append("High burning pain: consider gabapentinoids (gabapentin, pregabalin) or SNRIs (duloxetine, venlafaxine).")
    if items['sharp'] >= 6:
        interpretation_parts.append("High sharp/shooting pain: consider sodium channel blockers or gabapentinoids.")
    if items['sensitive'] >= 6:
        interpretation_parts.append("High tactile allodynia: consider gabapentinoids or topical lidocaine.")
    if items['unpleasant'] >= 7:
        interpretation_parts.append("High unpleasantness: addresses affective pain component; multimodal approach may be needed.")

    interpretation_parts.append(f"Time quality: {result['time_quality']}")
    if 'breakthrough' in result['time_quality'].lower() or 'flare' in result['time_quality'].lower():
        interpretation_parts.append("Breakthrough flares present: consider both long-acting basal and short-acting rescue analgesic strategy.")

    return ' '.join(interpretation_parts)


async def main_async(patient_id: str):
    """Main async function to calculate NPS for a given patient."""
    raw_result = await fetch_patient_data(patient_id)

    rows = parse_sql_result(raw_result)

    # Prioritize exam_type = 'Pain assessment' records
    pain_assessment_findings = None
    any_findings = None
    for row in rows:
        if isinstance(row, dict) and row.get('exam_findings'):
            exam_type = row.get('exam_type', '').lower()
            if 'pain assessment' in exam_type or 'pain_assessment' in exam_type:
                pain_assessment_findings = row['exam_findings']
                break
            elif any_findings is None:
                any_findings = row['exam_findings']

    exam_findings = pain_assessment_findings or any_findings or ""

    if not exam_findings:
        print(f"No pain assessment data found for patient {patient_id}.")
        return

    nps_result = calculate_nps(exam_findings)

    print("=" * 60)
    print("NEUROPATHIC PAIN SCALE (NPS)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Individual Item Scores (0-10 each):")
    print(f"  1. Intensity:              {nps_result['items']['intense']}/10")
    print(f"  2. Sharp:                  {nps_result['items']['sharp']}/10")
    print(f"  3. Hot/Burning:            {nps_result['items']['hot']}/10")
    print(f"  4. Dull:                   {nps_result['items']['dull']}/10")
    print(f"  5. Cold:                   {nps_result['items']['cold']}/10")
    print(f"  6. Sensitivity to touch:   {nps_result['items']['sensitive']}/10")
    print(f"  7. Itchy:                  {nps_result['items']['itchy']}/10")
    print(f"  8. Unpleasantness:         {nps_result['items']['unpleasant']}/10")
    print(f"  9. Deep pain:              {nps_result['items']['deep']}/10")
    print(f" 10. Surface pain:           {nps_result['items']['surface']}/10")
    print()
    print(f"Time Quality: {nps_result['time_quality']}")
    print()
    print(f"Total NPS Score: {nps_result['total_nps']}/{nps_result['max_possible']}")
    print()
    print("Interpretation:")
    interpretation = interpret_nps(nps_result)
    for line in interpretation.split('. '):
        if line.strip():
            print(f"  - {line.strip().rstrip('.')}.")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description='Calculate Neuropathic Pain Scale (NPS)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()