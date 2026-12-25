#!/usr/bin/env python3
"""
Glasgow Modified Alcohol Withdrawal Scale (GMAWS) Calculator

Calculates GMAWS score based on clinical observations retrieved from the EHR.
GMAWS assesses 5 domains: Tremor, Sweating, Hallucinations, Orientation, Agitation.
Each domain is scored 0-2, total score range 0-10.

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


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for patient clinical data relevant to GMAWS scoring."""
    query = """
    SELECT jsonb_build_object(
        'exams', (
            SELECT jsonb_agg(row_to_json(e.*)::jsonb
                - 'is_valid' - 'create_time' - 'update_time'
                - 'medical_institution_code' - 'campus_name'
                ORDER BY e.report_time DESC)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'admissions', (
            SELECT jsonb_agg(row_to_json(a.*)::jsonb
                - 'is_valid' - 'create_time' - 'update_time'
                - 'medical_institution_code' - 'campus_name'
                ORDER BY a.record_time DESC)
            FROM admission_record a
            WHERE a.patient_id = p.patient_id
        ),
        'vitals', (
            SELECT jsonb_agg(row_to_json(v.*)::jsonb
                - 'is_valid' - 'create_time' - 'update_time'
                - 'medical_institution_code' - 'campus_name'
                ORDER BY v.measure_time DESC)
            FROM vital_signs v
            WHERE v.patient_id = p.patient_id
        )
    )
    FROM patient_information p
    WHERE p.patient_id = %s;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query.replace("%s", f"'{patient_id}'")}
    )

    # Helper to recursively parse nested JSON strings
    def deep_parse(obj):
        if isinstance(obj, str):
            try:
                return deep_parse(json.loads(obj))
            except (json.JSONDecodeError, ValueError):
                return obj
        elif isinstance(obj, list):
            return [deep_parse(item) for item in obj]
        elif isinstance(obj, dict):
            return {k: deep_parse(v) for k, v in obj.items()}
        return obj

    # Parse result - handle MCP response format
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return {}

    parsed = deep_parse(parsed)

    # Navigate the nested structure
    # The SQL returns: [{"sql_id": 0, "result": [{"jsonb_build_object": {...}}]}]
    # After MCP wrapping it may come as a string or dict
    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        # Check if it has 'result' key (SQL result wrapper)
        if isinstance(first_item, dict) and "result" in first_item:
            inner = first_item["result"]
            if isinstance(inner, list) and len(inner) > 0:
                return inner[0].get("jsonb_build_object", {})
            elif isinstance(inner, dict):
                return inner.get("jsonb_build_object", {})
        # Direct format - might already be the jsonb_build_object
        elif isinstance(first_item, dict) and "jsonb_build_object" in first_item:
            return first_item.get("jsonb_build_object", {})
        elif isinstance(first_item, dict):
            # Maybe the list is the inner result - check first item for jsonb_build_object
            return first_item
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list) and len(inner) > 0:
                first = inner[0]
                if isinstance(first, dict) and "jsonb_build_object" in first:
                    return first.get("jsonb_build_object", {})
                return first
            elif isinstance(inner, dict):
                return inner.get("jsonb_build_object", {})
        if "jsonb_build_object" in parsed:
            return parsed.get("jsonb_build_object", {})
        # Maybe the parsed dict IS the data
        if "exams" in parsed or "admissions" in parsed or "vitals" in parsed:
            return parsed
        return parsed

    return {}


def extract_clinical_text(data: dict) -> str:
    """Extract and combine all relevant clinical text from EHR data."""
    text_parts = []

    # From examination reports
    exams = data.get("exams") or []
    for exam in exams:
        for field in ["exam_findings", "exam_conclusion", "intact_exam_report",
                      "medical_history", "summary_note"]:
            val = exam.get(field)
            if val:
                text_parts.append(val)

    # From admission records
    admissions = data.get("admissions") or []
    for adm in admissions:
        for field in ["physical_examination", "present_illness", "chief_complaints",
                      "document_content", "intact_physical_examination"]:
            val = adm.get(field)
            if val:
                text_parts.append(val)

    return " ".join(text_parts).lower()


def score_tremor(clinical_text: str) -> int:
    """
    Score tremor (0-2):
    0 = None
    1 = Present with arms extended
    2 = Present with arms at rest
    """
    # First check for tremor at rest (score 2) - must be specific phrase near 'tremor'
    if re.search(r'tremor[^.;]*at rest|resting tremor|tremor[^.;]*without extension', clinical_text):
        return 2
    if re.search(r'tremor|tremulous', clinical_text):
        # Check for arms extended specification (within same phrase)
        if re.search(r'tremor[^.;]*arms extended|tremor[^.;]*outstretched|postural tremor|tremor[^.;]*with extension', clinical_text):
            return 1
        # Check for at rest in same phrase as tremor
        if re.search(r'tremor[^.;]*at rest', clinical_text):
            return 2
        # If tremor present but not specified, check for severity cues
        if re.search(r'fine.*tremor|mild tremor|slight tremor', clinical_text):
            return 1
        # Default to 1 if tremor noted but location unspecified
        return 1
    return 0


def score_sweating(clinical_text: str) -> int:
    """
    Score sweating (0-2):
    0 = None
    1 = Moist skin
    2 = Drenching sweat
    """
    if re.search(r'drenching|profuse sweat|soaked|wringing wet', clinical_text):
        return 2
    if re.search(r'diaphoretic|sweating|sweat|perspir|moist skin|beads of sweat', clinical_text):
        # Check for drenching indicators
        if re.search(r'drenching|profuse|soaked|wringing|heavy sweat', clinical_text):
            return 2
        # Diaphoretic with beads of sweat suggests more than just moist
        if re.search(r'beads of sweat|warm, moist|warm moist', clinical_text):
            return 2
        return 1
    if re.search(r'moist', clinical_text):
        return 1
    return 0


def score_hallucinations(clinical_text: str) -> int:
    """
    Score hallucinations (0-2):
    0 = None
    1 = Uncertain, or patient reports but not distressed
    2 = Present and distressed
    """
    if re.search(r'hallucinat', clinical_text):
        # Check for distress
        if re.search(r'hallucinat.*distress|distress.*hallucinat|terrified|frightened', clinical_text):
            return 2
        # Check for denial or uncertain
        if re.search(r'no hallucinat|denies hallucinat|uncertain', clinical_text):
            return 0
        # Hallucinations reported but distress level unclear
        return 1
    if re.search(r'visual disturb|tactile disturb|seeing things|hearing things|bugs crawling', clinical_text):
        return 1
    # Explicit denial of hallucinations
    if re.search(r'no hallucinat|denies hallucinat|without hallucination', clinical_text):
        return 0
    return 0


def score_orientation(clinical_text: str) -> int:
    """
    Score orientation (0-2):
    0 = Orientated
    1 = Uncertain or disoriented in one domain
    2 = Disoriented in ≥2 domains
    """
    if re.search(r'disoriented|confused|delirious|disorient', clinical_text):
        # Check for multiple domains
        if re.search(r'disoriented.*\d|disoriented in (two|2|three|3|multiple)', clinical_text):
            return 2
        return 1
    if re.search(r'oriented x3|oriented x4|oriented to|fully oriented|alert and oriented', clinical_text):
        return 0
    if re.search(r'uncertain.*orient|orient.*uncertain', clinical_text):
        return 1
    # If mental status described as alert, coherent, etc. without disorientation
    if re.search(r'alert.*coherent|coherent.*thought|cooperative', clinical_text):
        return 0
    return 0


def score_agitation(clinical_text: str) -> int:
    """
    Score agitation (0-2):
    0 = None
    1 = Anxious/restless
    2 = Distressed or pacing
    """
    if re.search(r'pacing|severely agitat|distressed|extremely agitat', clinical_text):
        return 2
    if re.search(r'agitat|anxious|restless|fidgety|unable to sit still', clinical_text):
        return 1
    return 0


def determine_risk_category(total_score: int) -> str:
    """Determine risk category based on total GMAWS score."""
    if total_score == 0:
        return "Minimal"
    elif total_score <= 3:
        return "Moderate"
    elif total_score <= 8:
        return "Severe"
    else:
        return "Very Severe"


def get_medication_recommendation(total_score: int) -> str:
    """Get recommended medication based on GMAWS score."""
    if total_score == 0:
        return "No benzodiazepine"
    elif total_score <= 3:
        return "Diazepam 10 mg PO/IV ×1 (Alt: Lorazepam 2 mg)"
    elif total_score <= 8:
        return "Diazepam 20 mg PO/IV ×1 (Alt: Lorazepam 4 mg)"
    else:
        return "Diazepam 20 mg PO/IV ×1 (Alt: Lorazepam 4 mg)"


def get_reassessment_interval(total_score: int) -> str:
    """Get recommended reassessment interval based on GMAWS score."""
    if total_score == 0:
        return "Reassess in 2 hours"
    elif total_score <= 3:
        return "Reassess in 2 hours"
    else:
        return "Reassess in 1 hour"


def calculate_gmaws(data: dict) -> dict:
    """
    Calculate GMAWS score from patient EHR data.
    
    Returns a dictionary with individual domain scores, total score,
    risk category, and management recommendations.
    """
    clinical_text = extract_clinical_text(data)

    tremor = score_tremor(clinical_text)
    sweating = score_sweating(clinical_text)
    hallucinations = score_hallucinations(clinical_text)
    orientation = score_orientation(clinical_text)
    agitation = score_agitation(clinical_text)

    total = tremor + sweating + hallucinations + orientation + agitation
    risk_category = determine_risk_category(total)
    medication = get_medication_recommendation(total)
    reassessment = get_reassessment_interval(total)

    return {
        "gmaws_total": total,
        "tremor_score": tremor,
        "sweating_score": sweating,
        "hallucinations_score": hallucinations,
        "orientation_score": orientation,
        "agitation_score": agitation,
        "risk_category": risk_category,
        "recommended_medication": medication,
        "reassessment_interval": reassessment
    }


async def main_async(patient_id: str):
    """Main async function to calculate GMAWS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await query_patient_data(patient_id, manager)
        if not data:
            print(f"No data found for patient_id: {patient_id}")
            sys.exit(1)

        result = calculate_gmaws(data)

        print("=" * 60)
        print("Glasgow Modified Alcohol Withdrawal Scale (GMAWS)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print("-")
        print(f"Tremor:          {result['tremor_score']}/2")
        print(f"Sweating:        {result['sweating_score']}/2")
        print(f"Hallucinations:  {result['hallucinations_score']}/2")
        print(f"Orientation:     {result['orientation_score']}/2")
        print(f"Agitation:       {result['agitation_score']}/2")
        print("-")
        print(f"GMAWS Total:     {result['gmaws_total']}/10")
        print(f"Risk Category:   {result['risk_category']}")
        print(f"Medication:      {result['recommended_medication']}")
        print(f"Reassessment:    {result['reassessment_interval']}")
        print("=" * 60)

        # Also output as JSON for programmatic use
        print("\nJSON_OUTPUT:")
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Glasgow Modified Alcohol Withdrawal Scale (GMAWS)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for GMAWS calculation"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
