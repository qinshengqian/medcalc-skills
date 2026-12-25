#!/usr/bin/env python3
"""
Subaxial Injury Classification and Severity Scale (SLICS) Calculator

Classifies subaxial cervical spine injuries (C3-C7) based on:
  1. Injury Morphology (0-4 points)
  2. Disco-ligamentous Complex (DLC) Integrity (0-2 points)
  3. Neurologic Status (0-3 points, +1 for continuous cord compression)

Total score guides surgical vs. non-surgical management:
  <=3: Non-operative
  4: Indeterminate
  >=5: Operative

References:
  Vaccaro AR et al. Spine. 2009;34(21):2365-2374.
"""

import os
import sys
import json
import re
import argparse
import asyncio
from mymcp.manager import MCPManager


def is_negated(text: str, keyword: str) -> bool:
    """Check if a keyword is negated in the given text."""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    # Find all positions of the keyword
    start = 0
    while True:
        idx = text_lower.find(kw_lower, start)
        if idx == -1:
            break
        # Check for negation words within 30 characters before the keyword
        preceding = text_lower[max(0, idx - 30):idx]
        negation_patterns = [
            "no ", "not ", "without ", "absent ", "denies ",
            "negative for ", "no evidence of ", "no definite ",
            "ruled out ", "rules out ", "unlikely ",
            "free of ", "without evidence of "
        ]
        for neg in negation_patterns:
            if neg in preceding:
                return True
        start = idx + 1
    return False


def keyword_present_without_negation(text: str, keywords: list) -> tuple:
    """Check if any keyword is present and not negated. Returns (found, keyword)."""
    for kw in keywords:
        if kw.lower() in text.lower() and not is_negated(text, kw):
            return True, kw
    return False, None


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for cervical spine imaging and neurologic data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for cervical spine CT findings
    exam_query = """
    SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (
        exam_item_name ILIKE '%cervical%'
        OR exam_site ILIKE '%cervical%'
        OR exam_findings ILIKE '%cervical%'
        OR exam_conclusion ILIKE '%cervical%'
        OR exam_item_name ILIKE '%c-spine%'
        OR exam_item_name ILIKE '%neck%'
      )
    ORDER BY exam_time DESC
    """.format(patient_id=patient_id)

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query diagnostic records for cervical-specific diagnoses
    diag_query = """
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (
        diagnosis_name ILIKE '%cervical%'
        OR (diagnosis_name ILIKE '%spine%' AND diagnosis_name ILIKE '%fracture%')
        OR (diagnosis_name ILIKE '%neuro%' AND diagnosis_name ILIKE '%cervical%')
        OR (diagnosis_name ILIKE '%cord%' AND diagnosis_name NOT ILIKE '%thoracolumbar%')
        OR (diagnosis_name ILIKE '%radicul%' AND diagnosis_name NOT ILIKE '%lumbar%')
        OR diagnosis_name ILIKE '%c-spine%'
      )
    ORDER BY diagnosis_seq
    """.format(patient_id=patient_id)

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    await manager.cleanup()

    # Parse results - MCP may return nested formats
    def parse_mcp_result(raw_result):
        """Robustly parse MCP results handling various formats."""
        def try_parse(val):
            if isinstance(val, str):
                try:
                    return json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    return val
            return val

        parsed = try_parse(raw_result)

        # Handle case where result is a dict with "result" key
        if isinstance(parsed, dict):
            if "result" in parsed:
                inner = try_parse(parsed["result"])
                if isinstance(inner, list) and len(inner) > 0:
                    first = try_parse(inner[0]) if isinstance(inner[0], str) else inner[0]
                    if isinstance(first, dict) and "result" in first:
                        return first["result"]
                    return inner
                return inner if isinstance(inner, list) else []
            return []

        # Handle case where result is a list with sql entries
        if isinstance(parsed, list) and len(parsed) > 0:
            first_entry = try_parse(parsed[0]) if isinstance(parsed[0], str) else parsed[0]
            if isinstance(first_entry, dict) and "result" in first_entry:
                return first_entry["result"]
            return parsed

        return []

    exam_reports = parse_mcp_result(exam_result)
    diagnoses = parse_mcp_result(diag_result)

    return {
        "exam_reports": exam_reports if isinstance(exam_reports, list) else [],
        "diagnoses": diagnoses if isinstance(diagnoses, list) else []
    }


def score_injury_morphology(combined_text: str) -> dict:
    """
    Determine injury morphology score based on CT findings.

    Scoring:
      0 = No abnormality
      1 = Compression (simple wedge compression)
      2 = Burst (vertebral body burst with comminution/retropulsion)
      3 = Distraction (perched facet, hyperextension distraction)
      4 = Rotation/Translation (facet dislocation, fracture-dislocation, rotational malalignment)
    """
    # Check in order of severity (highest first)
    # Rotation/Translation patterns
    found, kw = keyword_present_without_negation(combined_text, [
        "facet dislocation", "unilateral facet dislocation", "bilateral facet dislocation",
        "fracture-dislocation", "fracture dislocation", "rotatory malalignment",
        "rotational malalignment", "translation malalignment",
        "listhesis", "subluxation with rotation"
    ])
    if found:
        return {
            "score": 4,
            "category": "Rotation/Translation",
            "reason": f"Findings consistent with rotation/translation injury: '{kw}' identified in imaging."
        }

    # Distraction patterns
    found, kw = keyword_present_without_negation(combined_text, [
        "perched facet", "hyperextension distraction", "distraction injury",
        "hyperextension", "disc space widening"
    ])
    if found:
        return {
            "score": 3,
            "category": "Distraction",
            "reason": f"Findings consistent with distraction injury: '{kw}' identified in imaging."
        }

    # Burst patterns
    found, kw = keyword_present_without_negation(combined_text, [
        "burst fracture", "burst component", "retropulsed", "retropulsion",
        "comminuted fracture", "comminution"
    ])
    if found:
        return {
            "score": 2,
            "category": "Burst",
            "reason": f"Findings consistent with burst injury: '{kw}' identified in imaging."
        }

    # Compression patterns
    found, kw = keyword_present_without_negation(combined_text, [
        "compression fracture", "wedge compression", "vertebral body compression",
        "wedge fracture", "endplate fracture"
    ])
    if found:
        return {
            "score": 1,
            "category": "Compression",
            "reason": f"Findings consistent with compression injury: '{kw}' identified in imaging."
        }

    return {
        "score": 0,
        "category": "No abnormality",
        "reason": "No injury morphology identified on imaging."
    }


def score_dlc_integrity(combined_text: str) -> dict:
    """
    Determine disco-ligamentous complex (DLC) integrity score.

    Scoring:
      0 = Intact
      1 = Indeterminate (equivocal findings)
      2 = Disrupted (widened interspinous distance, facet malalignment, disc disruption)
    """
    # Check for disrupted DLC
    found, kw = keyword_present_without_negation(combined_text, [
        "interspinous widening", "widened interspinous", "widening of interspinous",
        "facet malalignment", "facet perch", "perched facet",
        "posterior element malalignment",
        "disco-ligamentous complex injury", "discoligamentous complex injury",
        "ligamentous disruption", "ligament disruption", "disc disruption",
        "disc space widening", "anterior longitudinal ligament disruption",
        "posterior longitudinal ligament disruption", "interspinous ligament disruption",
        "ligamentum flavum disruption", "dlc injury", "posterior ligamentous complex disruption",
        "plc disruption", "posterior ligamentous complex injury",
        "interspinous ligamentous disruption", "ligamentous injury"
    ])
    if found:
        return {
            "score": 2,
            "category": "Disrupted",
            "reason": f"Findings consistent with disrupted DLC: '{kw}' identified in imaging."
        }

    # Check for indeterminate DLC
    found, kw = keyword_present_without_negation(combined_text, [
        "indeterminate", "equivocal", "possible ligamentous", "cannot exclude ligamentous",
        "suggest mri", "mri recommended", "mri suggested", "may need mri",
        "ligamentous sprain", "stir hyperintensity", "interspinous stir",
        "interspinous edema", "ligamentous edema"
    ])
    if found:
        return {
            "score": 1,
            "category": "Indeterminate",
            "reason": f"Findings are indeterminate for DLC integrity: '{kw}' noted. MRI may be needed for confirmation."
        }

    return {
        "score": 0,
        "category": "Intact",
        "reason": "No evidence of disco-ligamentous complex disruption on imaging."
    }


def score_neurologic_status(combined_text: str, diagnoses: list) -> dict:
    """
    Determine neurologic status score.

    Scoring:
      0 = Intact (normal neurologic exam)
      1 = Nerve root injury (radiculopathy)
      2 = Complete cord injury (ASIA A)
      3 = Incomplete cord injury (ASIA B-D)
      +1 modifier if continuous spinal cord compression present
    """
    cord_compression = False

    # Check for continuous cord compression (not negated)
    found, kw = keyword_present_without_negation(combined_text, [
        "cord compression", "spinal cord compression", "canal compromise",
        "canal encroachment", "thecal sac compression", "cord effacement"
    ])
    if found:
        cord_compression = True

    # Check for neurologic deficits in order of severity
    # Incomplete cord injury
    found, kw = keyword_present_without_negation(combined_text, [
        "incomplete cord", "incomplete spinal cord", "incomplete paralysis",
        "asia b", "asia c", "asia d", "partial cord", "central cord syndrome",
        "brown-sequard", "anterior cord syndrome", "posterior cord syndrome"
    ])
    if found:
        score = 3
        if cord_compression:
            score += 1
        return {
            "score": score,
            "category": "Incomplete cord injury" + (" + continuous cord compression" if cord_compression else ""),
            "reason": "Patient has incomplete cord injury." + (" Continuous cord compression adds +1." if cord_compression else "")
        }

    # Complete cord injury
    found, kw = keyword_present_without_negation(combined_text, [
        "complete cord", "complete spinal cord", "complete paralysis",
        "asia a", "paraplegia", "quadriplegia", "tetraplegia"
    ])
    if found:
        score = 2
        if cord_compression:
            score += 1
        return {
            "score": score,
            "category": "Complete cord injury" + (" + continuous cord compression" if cord_compression else ""),
            "reason": "Patient has complete cord injury." + (" Continuous cord compression adds +1." if cord_compression else "")
        }

    # Nerve root injury
    found, kw = keyword_present_without_negation(combined_text, [
        "nerve root", "radiculopathy", "radicular", "nerve root injury",
        "root compression"
    ])
    if found:
        score = 1
        if cord_compression:
            score += 1
        return {
            "score": score,
            "category": "Nerve root injury" + (" + continuous cord compression" if cord_compression else ""),
            "reason": "Patient has nerve root injury/radiculopathy." + (" Continuous cord compression adds +1." if cord_compression else "")
        }

    # Intact - no neurologic deficit identified
    score = 0
    if cord_compression:
        score += 1
        return {
            "score": score,
            "category": "Intact + continuous cord compression",
            "reason": "No neurologic deficit identified, but continuous cord compression present (+1)."
        }
    return {
        "score": 0,
        "category": "Intact",
        "reason": "No neurologic deficit identified on examination. Patient is neurologically intact."
    }


def get_recommendation(total_score: int) -> str:
    """Determine management recommendation based on total SLICS score."""
    if total_score <= 3:
        return "Non-operative management (SLICS <=3). External immobilization typically sufficient."
    elif total_score == 4:
        return "Indeterminate (SLICS = 4). Consider patient factors, MRI findings, and clinical judgment. May require operative management."
    else:
        return "Operative management (SLICS >=5). Surgical fixation strongly recommended due to instability."


def filter_cervical_reports(exam_reports: list) -> list:
    """Filter exam reports to only include cervical spine specific reports."""
    cervical_reports = []
    for r in exam_reports:
        site = (r.get("exam_site", "") or "").lower()
        item = (r.get("exam_item_name", "") or "").lower()
        findings = (r.get("exam_findings", "") or "").lower()
        conclusion = (r.get("exam_conclusion", "") or "").lower()

        # Include if specifically cervical
        is_cervical = any([
            "cervical" in site,
            "cervical" in item,
            "c-spine" in item,
            "c spine" in item,
            "neck" in item,
        ])

        # Exclude if explicitly thoracolumbar/lumbar/thoracic without cervical
        is_thoracolumbar_only = any([
            "thoracolumbar" in site and "cervical" not in site,
            "thoracolumbar" in item and "cervical" not in item,
            "lumbar" in site and "cervical" not in site,
            "lumbar" in item and "cervical" not in item,
            "thoracic" in site and "cervical" not in site,
            "t12" in findings and "cervical" not in findings,
        ])

        if is_cervical and not is_thoracolumbar_only:
            cervical_reports.append(r)

    # If no cervical-specific reports found, return all
    return cervical_reports if cervical_reports else exam_reports


def filter_cervical_diagnoses(diagnoses: list) -> list:
    """Filter diagnoses to only include cervical spine specific diagnoses."""
    cervical_diags = []
    for d in diagnoses:
        name = (d.get("diagnosis_name", "") or "").lower()
        if "cervical" in name or "c-spine" in name:
            cervical_diags.append(d)

    return cervical_diags if cervical_diags else diagnoses


async def calculate_slics(patient_id: str) -> dict:
    """Main function to calculate SLICS for a given patient."""

    # Step 1: Query patient data from EHR
    data = await query_patient_data(patient_id)
    exam_reports = data["exam_reports"]
    diagnoses = data["diagnoses"]

    if not exam_reports:
        return {
            "error": f"No cervical spine imaging found for patient {patient_id}",
            "patient_id": patient_id
        }

    # Filter to cervical-specific reports and diagnoses only
    cervical_reports = filter_cervical_reports(exam_reports)
    cervical_diagnoses = filter_cervical_diagnoses(diagnoses)

    # Use the most relevant cervical spine CT report
    ct_reports = [r for r in cervical_reports if r.get("exam_type", "").upper() == "CT"]
    mri_reports = [r for r in cervical_reports if r.get("exam_type", "").upper() == "MRI"]
    if not ct_reports:
        ct_reports = cervical_reports

    primary_report = ct_reports[0]
    findings = primary_report.get("exam_findings", "") or ""
    conclusion = primary_report.get("exam_conclusion", "") or ""
    intact_report = primary_report.get("intact_exam_report", "") or ""

    # Build combined text from cervical-specific data only
    diag_text = " ".join([d.get("diagnosis_name", "") for d in cervical_diagnoses])
    cervical_text = findings + " " + conclusion + " " + intact_report + " " + diag_text

    # Step 2: Score injury morphology
    morphology = score_injury_morphology(cervical_text)

    # Step 3: Score DLC integrity
    if mri_reports:
        mri_findings = (mri_reports[0].get("exam_findings", "") or "") + " " + (mri_reports[0].get("exam_conclusion", "") or "") + " " + (mri_reports[0].get("intact_exam_report", "") or "")
        dlc = score_dlc_integrity(cervical_text + " " + mri_findings)
    else:
        dlc = score_dlc_integrity(cervical_text)

    # Step 4: Score neurologic status
    neurologic = score_neurologic_status(cervical_text, cervical_diagnoses)

    # Step 5: Calculate total score
    total_score = morphology["score"] + dlc["score"] + neurologic["score"]

    # Step 6: Get recommendation
    recommendation = get_recommendation(total_score)

    # Extract injury level from findings
    level_match = re.search(r'(C[3-7]\s*-?\s*C?[3-7]?)', cervical_text.upper())
    injury_level = level_match.group(1).strip() if level_match else "Subaxial cervical"

    result = {
        "patient_id": patient_id,
        "injury_level": injury_level,
        "imaging_used": primary_report.get("exam_item_name", "Unknown"),
        "injury_morphology": morphology,
        "dlc_integrity": dlc,
        "neurologic_status": neurologic,
        "slics_total": total_score,
        "recommendation": recommendation,
        "component_breakdown": {
            "morphology_score": morphology["score"],
            "dlc_score": dlc["score"],
            "neurologic_score": neurologic["score"],
            "total": total_score
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate SLICS score for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    result = asyncio.run(calculate_slics(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
