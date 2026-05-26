#!/usr/bin/env python3
"""
Mirels' Criteria for Prophylactic Fixation Calculator

Scores metastatic bone lesions to determine need for prophylactic
stabilization before pathologic fracture occurs.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Fetch relevant examination and diagnostic data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for bone/lesion-related findings
    query = f"""
    SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (
        exam_site ILIKE '%femur%'
        OR exam_site ILIKE '%hip%'
        OR exam_site ILIKE '%pelvis%'
        OR exam_item_name ILIKE '%femur%'
        OR exam_item_name ILIKE '%hip%'
        OR exam_findings ILIKE '%lytic%'
        OR exam_findings ILIKE '%blastic%'
        OR exam_findings ILIKE '%sclerotic%'
        OR exam_findings ILIKE '%lesion%'
        OR exam_findings ILIKE '%metast%'
        OR exam_conclusion ILIKE '%lytic%'
        OR exam_conclusion ILIKE '%metast%'
        OR exam_conclusion ILIKE '%lesion%'
      )
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    parsed = json.loads(result) if isinstance(result, str) else result
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
        exam_data = parsed[0]["result"]
    elif isinstance(parsed, list):
        exam_data = parsed
    else:
        exam_data = []

    # Query diagnostic records
    diag_query = f"""
    SELECT diagnosis_name, main_flag, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (
        diagnosis_name ILIKE '%metast%'
        OR diagnosis_name ILIKE '%femur%'
        OR diagnosis_name ILIKE '%fracture%'
        OR diagnosis_name ILIKE '%bone%'
        OR diagnosis_name ILIKE '%lytic%'
        OR diagnosis_name ILIKE '%hip%'
        OR diagnosis_name ILIKE '%lesion%'
      )
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    parsed_diag = json.loads(diag_result) if isinstance(diag_result, str) else diag_result
    if isinstance(parsed_diag, list) and len(parsed_diag) > 0 and isinstance(parsed_diag[0], dict) and "result" in parsed_diag[0]:
        diag_data = parsed_diag[0]["result"]
    elif isinstance(parsed_diag, list):
        diag_data = parsed_diag
    else:
        diag_data = []

    # Query admission records for pain-related clinical information
    admit_query = f"""
    SELECT chief_complaints, present_illness, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    """

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )

    parsed_admit = json.loads(admit_result) if isinstance(admit_result, str) else admit_result
    if isinstance(parsed_admit, list) and len(parsed_admit) > 0 and isinstance(parsed_admit[0], dict) and "result" in parsed_admit[0]:
        admit_data = parsed_admit[0]["result"]
    elif isinstance(parsed_admit, list):
        admit_data = parsed_admit
    else:
        admit_data = []

    await manager.cleanup()

    return {"examination_reports": exam_data, "diagnostic_records": diag_data, "admission_records": admit_data}


def extract_site(findings_text: str, site_text: str) -> str:
    """Determine lesion site category from clinical text."""
    combined = (findings_text + " " + site_text).lower()

    # Peritrochanteric includes proximal femur (femoral neck, greater trochanter, intertrochanteric)
    if "peritrochanteric" in combined or "pertrochanteric" in combined:
        return "peritrochanteric"
    elif "proximal femur" in combined or "proximal femoral" in combined:
        return "peritrochanteric"
    elif any(kw in combined for kw in ["lower extremity", "femur", "femoral", "tibia", "tibial"]):
        return "lower_extremity"
    elif any(kw in combined for kw in ["upper extremity", "humerus", "humeral", "radius", "ulna"]):
        return "upper_extremity"
    elif any(kw in combined for kw in ["hip", "pelvis"]):
        return "peritrochanteric"
    else:
        return "unknown"


def extract_lesion_type(findings_text: str, conclusion_text: str) -> str:
    """Determine lesion radiographic type from clinical text."""
    combined = (findings_text + " " + conclusion_text).lower()

    # Check "mixed" first since "mixed lytic-sclerotic" contains both "mixed" and "lytic"
    if "mixed" in combined:
        return "mixed"
    elif "lytic" in combined:
        return "lytic"
    elif "blastic" in combined or "sclerotic" in combined:
        return "blastic"
    else:
        return "unknown"


def extract_lesion_size(findings_text: str) -> str:
    """Determine cortical involvement category from clinical text."""
    findings_lower = findings_text.lower()

    # Look for percentage patterns
    pct_match = re.search(r'(\d+)%\s*(?:of\s*)?(?:cortical)?\s*diameter', findings_lower)
    if pct_match:
        pct = int(pct_match.group(1))
        if pct > 67:
            return "greater_than_two_thirds"
        elif pct >= 33:
            return "one_third_to_two_thirds"
        else:
            return "less_than_one_third"

    # Look for fraction patterns
    if re.search(r'>\s*2/3|greater than.{0,20}two.third|more than.{0,20}two.third', findings_lower):
        return "greater_than_two_thirds"
    elif re.search(r'1/3\s*to\s*2/3|one.third.{0,20}two.third', findings_lower):
        return "one_third_to_two_thirds"
    elif re.search(r'<\s*1/3|less than.{0,20}one.third', findings_lower):
        return "less_than_one_third"

    # Look for descriptive terms about cortical involvement
    if "marked cortical thinning" in findings_lower or "extensive" in findings_lower:
        return "greater_than_two_thirds"
    elif "cortical thinning" in findings_lower:
        return "one_third_to_two_thirds"

    return "unknown"


def extract_pain_level(findings_text: str, diag_names: list) -> str:
    """Determine pain level category from clinical text.

    Functional pain = pain with weight bearing / requiring analgesics / limiting function
    Moderate = pain present but not with weight bearing
    Mild = minimal discomfort
    """
    combined_text = (findings_text + " " + " ".join(diag_names)).lower()

    # Check for pain presence first
    has_pain = any(kw in combined_text for kw in ["pain", "discomfort", "ache", "aching"])

    # Functional pain indicators - pain with weight-bearing
    if any(kw in combined_text for kw in [
        "weight bearing", "weight-bearing", "weightbearing",
        "functional", "requiring analgesic", "significant pain",
        "unable to bear", "pain with ambulation",
        "pain with weight", "pain on weight"
    ]):
        return "functional"
    # Moderate pain - check for 'moderate' near 'pain' (not necessarily adjacent)
    elif "moderate" in combined_text and has_pain:
        return "moderate"
    elif any(kw in combined_text for kw in [
        "moderate pain", "moderate discomfort"
    ]):
        return "moderate"
    # Mild pain
    elif any(kw in combined_text for kw in [
        "mild pain", "mild discomfort", "minimal pain"
    ]):
        return "mild"
    elif "mild" in combined_text and has_pain:
        return "mild"
    elif has_pain:
        # Pain mentioned but severity not specified - default to moderate
        return "moderate"
    else:
        return "unknown"


def score_site(site: str) -> int:
    """Score lesion site."""
    scores = {
        "upper_extremity": 1,
        "lower_extremity": 2,
        "peritrochanteric": 3
    }
    return scores.get(site, 0)


def score_lesion_type(lesion_type: str) -> int:
    """Score lesion radiographic type."""
    scores = {
        "blastic": 1,
        "mixed": 2,
        "lytic": 3
    }
    return scores.get(lesion_type, 0)


def score_lesion_size(lesion_size: str) -> int:
    """Score cortical involvement."""
    scores = {
        "less_than_one_third": 1,
        "one_third_to_two_thirds": 2,
        "greater_than_two_thirds": 3
    }
    return scores.get(lesion_size, 0)


def score_pain(pain_level: str) -> int:
    """Score pain level."""
    scores = {
        "mild": 1,
        "moderate": 2,
        "functional": 3
    }
    return scores.get(pain_level, 0)


def get_recommendation(total_score: int) -> str:
    """Determine clinical recommendation based on total score."""
    if total_score >= 9:
        return "Prophylactic stabilization strongly recommended (high risk of pathologic fracture)"
    elif total_score == 8:
        return "Borderline - clinical judgment required; consider additional factors and close monitoring"
    else:
        return "Radiation therapy; prophylactic fixation not indicated (low risk of pathologic fracture)"


async def calculate_mirels(patient_id: str) -> dict:
    """Main calculation function."""
    data = await get_patient_data(patient_id)

    # Combine all examination report text for analysis
    all_findings = ""
    all_conclusions = ""
    all_sites = ""
    for report in data.get("examination_reports", []):
        all_findings += " " + (report.get("exam_findings") or "")
        all_conclusions += " " + (report.get("exam_conclusion") or "")
        all_sites += " " + (report.get("exam_site") or "")

    # Get diagnostic names
    diag_names = [
        d.get("diagnosis_name", "") for d in data.get("diagnostic_records", [])
    ]

    # Get admission record text for pain assessment
    admit_text = ""
    for record in data.get("admission_records", []):
        admit_text += " " + (record.get("chief_complaints") or "")
        admit_text += " " + (record.get("present_illness") or "")
        admit_text += " " + (record.get("admission_diagnosis") or "")
        admit_text += " " + (record.get("initial_diagnosis") or "")

    # Extract Mirels' criteria variables
    site = extract_site(all_findings, all_sites)
    lesion_type = extract_lesion_type(all_findings, all_conclusions)
    lesion_size = extract_lesion_size(all_findings)
    pain_level = extract_pain_level(all_findings + " " + all_conclusions + " " + admit_text, diag_names)

    # Calculate individual scores
    site_score = score_site(site)
    type_score = score_lesion_type(lesion_type)
    size_score = score_lesion_size(lesion_size)
    pain_score = score_pain(pain_level)

    total_score = site_score + type_score + size_score + pain_score
    recommendation = get_recommendation(total_score)

    result = {
        "patient_id": patient_id,
        "mirels_criteria": {
            "site": {"value": site, "score": site_score},
            "lesion_type": {"value": lesion_type, "score": type_score},
            "lesion_size": {"value": lesion_size, "score": size_score},
            "pain": {"value": pain_level, "score": pain_score},
            "total_score": total_score,
            "recommendation": recommendation
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Mirels' Criteria for Prophylactic Fixation Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for calculation")
    args = parser.parse_args()
    result = asyncio.run(calculate_mirels(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
