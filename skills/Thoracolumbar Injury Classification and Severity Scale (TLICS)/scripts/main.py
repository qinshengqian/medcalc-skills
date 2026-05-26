#!/usr/bin/env python3
"""
Thoracolumbar Injury Classification and Severity Scale (TLICS) Calculator

Classifies thoracolumbar spine injuries (T1-L5) based on:
  1. Injury Morphology (1-4 points)
  2. Posterior Ligamentous Complex (PLC) Integrity (0-3 points)
  3. Neurologic Status (0-3 points)

Total score guides surgical vs. non-surgical management:
  <=3: Non-operative
  4: Indeterminate
  >=5: Operative

References:
  Vaccaro AR et al. Spine. 2005;30(20):2325-2333.
  Vaccaro AR et al. J Bone Joint Surg Am. 2006;88(7):1462-1469.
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
    start = 0
    while True:
        idx = text_lower.find(kw_lower, start)
        if idx == -1:
            break
        preceding = text_lower[max(0, idx - 30):idx]
        following = text_lower[idx + len(kw_lower):idx + len(kw_lower) + 30]
        negation_patterns = [
            "no ", "not ", "without ", "absent ", "denies ",
            "negative for ", "no evidence of ", "no definite ",
            "ruled out ", "rules out ", "unlikely ",
            "free of ", "without evidence of "
        ]
        # Check preceding negation
        for neg in negation_patterns:
            if neg in preceding:
                return True
        # Check following negation (e.g., "cauda equina intact", "conus intact")
        following_negation_patterns = [
            " intact", " is intact", " remains intact", " are intact",
            " preserved", " is preserved", " normal", " is normal",
            " unremarkable", " negative", " free"
        ]
        for fneg in following_negation_patterns:
            if following.startswith(fneg) or following.lstrip().startswith(fneg.lstrip()):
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
    """Query EHR database for thoracolumbar spine imaging and neurologic data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for thoracolumbar spine CT findings
    exam_query = """
    SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (
        exam_item_name ILIKE '%thoracolumbar%'
        OR exam_site ILIKE '%thoracolumbar%'
        OR exam_findings ILIKE '%thoracolumbar%'
        OR exam_conclusion ILIKE '%thoracolumbar%'
        OR exam_item_name ILIKE '%lumbar%'
        OR exam_site ILIKE '%lumbar%'
        OR exam_findings ILIKE '%lumbar%'
        OR exam_conclusion ILIKE '%lumbar%'
        OR exam_item_name ILIKE '%t-spine%'
        OR exam_item_name ILIKE '%thoracic spine%'
        OR exam_site ILIKE '%thoracic%'
      )
    ORDER BY exam_time DESC
    """.format(patient_id=patient_id)

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query diagnostic records for thoracolumbar-specific diagnoses
    # Exclude cervical-specific diagnoses to avoid contaminating TLICS scoring
    diag_query = """
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (
        diagnosis_name ILIKE '%thoracolumbar%'
        OR diagnosis_name ILIKE '%lumbar%'
        OR diagnosis_name ILIKE '%thoracic%'
        OR (diagnosis_name ILIKE '%burst%' AND diagnosis_name ILIKE '%fracture%')
        OR (diagnosis_name ILIKE '%L1%' AND diagnosis_name ILIKE '%fracture%')
        OR (diagnosis_name ILIKE '%L2%' AND diagnosis_name ILIKE '%fracture%')
        OR (diagnosis_name ILIKE '%L3%' AND diagnosis_name ILIKE '%fracture%')
        OR (diagnosis_name ILIKE '%L4%' AND diagnosis_name ILIKE '%fracture%')
        OR (diagnosis_name ILIKE '%L5%' AND diagnosis_name ILIKE '%fracture%')
        OR (diagnosis_name ILIKE '%cauda equina%')
      )
      AND diagnosis_name NOT ILIKE '%cervical%'
      AND diagnosis_name NOT ILIKE '%c-spine%'
      AND diagnosis_name NOT ILIKE '%c_spine%'
      AND diagnosis_name NOT ILIKE '%subaxial%'
      AND NOT (diagnosis_name ~* 'C\\d+')
    ORDER BY diagnosis_seq
    """.format(patient_id=patient_id)

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    # Query all exam reports for neurologic status information
    neuro_query = """
    SELECT exam_item_name, exam_site, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY exam_time DESC
    """.format(patient_id=patient_id)

    neuro_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": neuro_query}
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

        if isinstance(parsed, list) and len(parsed) > 0:
            first_entry = try_parse(parsed[0]) if isinstance(parsed[0], str) else parsed[0]
            if isinstance(first_entry, dict) and "result" in first_entry:
                return first_entry["result"]
            return parsed

        return []

    exam_reports = parse_mcp_result(exam_result)
    diagnoses = parse_mcp_result(diag_result)
    all_reports = parse_mcp_result(neuro_result)

    return {
        "exam_reports": exam_reports if isinstance(exam_reports, list) else [],
        "diagnoses": diagnoses if isinstance(diagnoses, list) else [],
        "all_reports": all_reports if isinstance(all_reports, list) else []
    }


def score_injury_morphology(combined_text: str) -> dict:
    """
    Determine injury morphology score based on CT findings.

    TLICS Scoring:
      1 = Compression (anterior wedge compression, lateral compression, endplate fracture)
      2 = Burst (vertebral body burst with retropulsion/communition)
      3 = Translation/Rotation (facet dislocation, fracture-dislocation, rotational malalignment)
      4 = Distraction (hyperextension distraction, longitudinal separation)
    """
    # Check in order of severity (highest first)

    # Distraction patterns (score = 4)
    found, kw = keyword_present_without_negation(combined_text, [
        "distraction injury", "distraction fracture", "hyperextension distraction",
        "longitudinal separation", "anterior and posterior column disruption with distraction",
        "distraction pattern"
    ])
    if found:
        return {
            "score": 4,
            "category": "Distraction",
            "reason": f"Findings consistent with distraction injury: '{kw}' identified in imaging."
        }

    # Translation/Rotation patterns (score = 3)
    found, kw = keyword_present_without_negation(combined_text, [
        "facet dislocation", "fracture-dislocation", "fracture dislocation",
        "rotatory malalignment", "rotational malalignment", "translation malalignment",
        "translational instability", "listhesis", "subluxation with rotation",
        "fracture dislocation", "lateral listhesis", "spondyloptosis",
        "bilateral facet dislocation", "unilateral facet dislocation",
        "facet subluxation", "rotational deformity"
    ])
    if found:
        return {
            "score": 3,
            "category": "Translation/Rotation",
            "reason": f"Findings consistent with translation/rotation injury: '{kw}' identified in imaging."
        }

    # Burst patterns (score = 2)
    found, kw = keyword_present_without_negation(combined_text, [
        "burst fracture", "burst component", "retropulsed", "retropulsion",
        "comminuted fracture", "comminution", "vertebral body burst",
        "canal encroachment", "canal narrowing from retropulsion"
    ])
    if found:
        return {
            "score": 2,
            "category": "Burst",
            "reason": f"Findings consistent with burst injury: '{kw}' identified in imaging."
        }

    # Compression patterns (score = 1)
    found, kw = keyword_present_without_negation(combined_text, [
        "compression fracture", "wedge compression", "vertebral body compression",
        "wedge fracture", "endplate fracture", "anterior wedge",
        "lateral compression"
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


def score_plc_integrity(combined_text: str) -> dict:
    """
    Determine Posterior Ligamentous Complex (PLC) integrity score.

    TLICS Scoring:
      0 = Intact (no evidence of PLC injury)
      2 = Indeterminate (equivocal findings, possible PLC injury on CT)
      3 = Disrupted (widened interspinous distance, facet malalignment, PLC disruption on MRI)
    """
    # Check for indeterminate PLC FIRST (score = 2)
    # Must be checked before disrupted to avoid misclassifying equivocal findings
    found, kw = keyword_present_without_negation(combined_text, [
        "indeterminate injury to the posterior ligamentous",
        "indeterminate injury to posterior ligamentous",
        "indeterminate plc", "plc indeterminate", "equivocal plc",
        "possible plc injury", "possible posterior ligamentous",
        "cannot exclude plc", "cannot exclude posterior ligamentous",
        "suggest mri", "mri recommended", "mri suggested", "may need mri",
        "plc equivocal", "plc status uncertain",
        "stir hyperintensity interspinous", "interspinous edema",
        "ligamentous edema", "possible ligamentous injury",
        "suspected plc injury", "suspected posterior ligamentous complex injury",
        "suspected posterior ligamentous injury",
        "suspected ligamentous injury", "suspected plc",
        "indeterminate injury", "indeterminate plc injury",
        "possible disruption", "possible injury to the posterior"
    ])
    if found:
        return {
            "score": 2,
            "category": "Indeterminate",
            "reason": f"PLC integrity is indeterminate: '{kw}' noted. MRI may be needed for confirmation."
        }

    # Check for disrupted PLC (score = 3)
    found, kw = keyword_present_without_negation(combined_text, [
        "posterior ligamentous complex disruption", "posterior ligamentous complex injury",
        "plc disruption", "plc injury", "plc disrupted",
        "interspinous widening", "widened interspinous", "widening of interspinous",
        "facet malalignment", "facet perch", "perched facet",
        "spinous process fracture with splaying", "splaying of spinous processes",
        "interspinous ligament disruption", "supraspinous ligament disruption",
        "ligamentum flavum disruption",
        "posterior element injury pattern", "posterior element disruption",
        "disrupted plc", "plc disruption confirmed"
    ])
    if found:
        return {
            "score": 3,
            "category": "Disrupted",
            "reason": f"Findings consistent with disrupted PLC: '{kw}' identified in imaging."
        }

    return {
        "score": 0,
        "category": "Intact",
        "reason": "No evidence of posterior ligamentous complex disruption on imaging."
    }


def score_neurologic_status(combined_text: str, diagnoses: list) -> dict:
    """
    Determine neurologic status score.

    TLICS Scoring:
      0 = Intact (normal neurologic exam)
      2 = Nerve root injury (radiculopathy) OR complete cord injury (ASIA A)
      3 = Incomplete cord injury (ASIA B-D) OR cauda equina syndrome
    """
    # Check for incomplete cord injury or cauda equina syndrome (score = 3)
    found, kw = keyword_present_without_negation(combined_text, [
        "incomplete cord", "incomplete spinal cord", "incomplete paralysis",
        "asia b", "asia c", "asia d", "partial cord", "central cord syndrome",
        "brown-sequard", "anterior cord syndrome", "posterior cord syndrome",
        "cauda equina", "cauda equina syndrome", "saddle anesthesia",
        "bowel bladder dysfunction", "urinary retention",
        "incomplete neurologic deficit", "incomplete deficit"
    ])
    if found:
        return {
            "score": 3,
            "category": "Incomplete cord injury / Cauda equina syndrome",
            "reason": f"Patient has findings consistent with incomplete cord injury or cauda equina syndrome: '{kw}' identified."
        }

    # Check for nerve root injury or complete cord injury (score = 2)
    found, kw = keyword_present_without_negation(combined_text, [
        "complete cord", "complete spinal cord", "complete paralysis",
        "asia a", "paraplegia", "paraplegic",
        "nerve root injury", "nerve root compression", "radiculopathy",
        "radicular", "root compression", "nerve root deficit"
    ])
    if found:
        # Determine which category
        if any(term in kw.lower() for term in ["complete cord", "complete spinal cord", "complete paralysis", "asia a", "paraplegia"]):
            return {
                "score": 2,
                "category": "Complete cord injury (ASIA A)",
                "reason": f"Patient has findings consistent with complete cord injury: '{kw}' identified."
            }
        else:
            # IMPORTANT: TLICS neurologic status should only reflect deficits related to the
            # THORACOLUMBAR injury. Cervical-level radiculopathies (C1-C8) must be excluded.
            is_cervical_rad = False
            cervical_patterns = [
                r'c\d+\s+radiculopathy', r'radiculopathy.*c\d+',
                r'cervical radiculopathy', r'cervical nerve root',
                r'c-spine.*radiculopathy', r'c\d+\s+nerve root',
                r'c\d+\s+radicular', r'cervical.*radicular'
            ]
            for pattern in cervical_patterns:
                if re.search(pattern, combined_text, re.IGNORECASE):
                    is_cervical_rad = True
                    break
            # Also check if the keyword is in a cervical context
            if not is_cervical_rad:
                text_lower = combined_text.lower()
                kw_lower = kw.lower()
                for match in re.finditer(re.escape(kw_lower), text_lower):
                    start = max(0, match.start() - 60)
                    end = min(len(text_lower), match.end() + 60)
                    context = text_lower[start:end]
                    if re.search(r'c\d+', context) or 'cervical' in context:
                        is_cervical_rad = True
                        break

            if is_cervical_rad:
                # Cervical radiculopathy does not count for TLICS neurologic scoring.
                # Check if there are also thoracolumbar-specific neurologic deficits.
                tl_neuro_patterns = [
                    r'l\d+\s+radiculopathy', r't\d+\s+radiculopathy',
                    r'lumbar radiculopathy', r'thoracic radiculopathy',
                    r'lumbar nerve root', r'thoracic nerve root',
                    r'lower extremity weakness', r'lower extremity deficit',
                    r'leg weakness', r'foot drop'
                ]
                tl_found = False
                for pattern in tl_neuro_patterns:
                    if re.search(pattern, combined_text, re.IGNORECASE):
                        tl_found = True
                        break
                if tl_found:
                    return {
                        "score": 2,
                        "category": "Nerve root injury",
                        "reason": "Thoracolumbar-level nerve root injury identified in clinical documentation."
                    }
                else:
                    return {
                        "score": 0,
                        "category": "Intact",
                        "reason": f"Radiculopathy identified ({kw}) is cervical-level and does not affect TLICS neurologic scoring. No thoracolumbar neurologic deficits identified."
                    }
            else:
                return {
                    "score": 2,
                    "category": "Nerve root injury",
                    "reason": f"Patient has findings consistent with nerve root injury: '{kw}' identified."
                }

    # Intact - no neurologic deficit identified
    # Check for explicit confirmation of intact neurologic status
    found_intact, _ = keyword_present_without_negation(combined_text, [
        "neurologically intact", "neurologically normal", "no motor deficit",
        "no sensory deficit", "no neurologic deficit", "moving all extremities",
        "intact neurologic", "normal neurologic", "motor and sensory intact",
        "no focal deficit", "no focal neurologic deficit"
    ])

    if found_intact:
        return {
            "score": 0,
            "category": "Intact",
            "reason": "No neurologic deficit identified on examination. Patient is neurologically intact."
        }

    return {
        "score": 0,
        "category": "Intact",
        "reason": "No neurologic deficit identified on examination. Patient is neurologically intact."
    }


def get_recommendation(total_score: int) -> str:
    """Determine management recommendation based on total TLICS score."""
    if total_score <= 3:
        return "Non-operative management (TLICS <=3). External immobilization (e.g., TLSO brace) typically sufficient."
    elif total_score == 4:
        return "Indeterminate (TLICS = 4). Consider patient factors, MRI findings, and clinical judgment. May require operative management."
    else:
        return "Operative management (TLICS >=5). Surgical stabilization strongly recommended due to instability."


def filter_thoracolumbar_diagnoses(diagnoses: list) -> list:
    """Filter diagnoses to exclude cervical-specific diagnoses that could contaminate TLICS scoring."""
    tl_diagnoses = []
    cervical_patterns = [r'cervical', r'c-spine', r'c_spine', r'subaxial', r'c\d+', r'facial dislocation']
    for d in diagnoses:
        name = (d.get("diagnosis_name", "") or "").lower()
        is_cervical = any(re.search(pat, name) for pat in cervical_patterns)
        # Keep if not cervical
        if not is_cervical:
            tl_diagnoses.append(d)
    return tl_diagnoses if tl_diagnoses else diagnoses


def filter_thoracolumbar_reports(exam_reports: list) -> list:
    """Filter exam reports to only include thoracolumbar spine specific reports."""
    tl_reports = []
    for r in exam_reports:
        site = (r.get("exam_site", "") or "").lower()
        item = (r.get("exam_item_name", "") or "").lower()
        findings = (r.get("exam_findings", "") or "").lower()
        conclusion = (r.get("exam_conclusion", "") or "").lower()

        # Include if specifically thoracolumbar/lumbar/thoracic
        is_tl = any([
            "thoracolumbar" in site,
            "thoracolumbar" in item,
            "lumbar" in site,
            "lumbar" in item,
            "l-spine" in item,
            "l spine" in item,
            "t-spine" in item,
            "thoracic" in site,
            "thoracic" in item,
        ])

        # Exclude if explicitly cervical only
        is_cervical_only = any([
            "cervical" in site and "thoracolumbar" not in site and "lumbar" not in site,
            "cervical" in item and "thoracolumbar" not in item and "lumbar" not in item,
            "c-spine" in item,
        ])

        if is_tl and not is_cervical_only:
            tl_reports.append(r)

    # If no thoracolumbar-specific reports found, return all
    return tl_reports if tl_reports else exam_reports


async def calculate_tlics(patient_id: str) -> dict:
    """Main function to calculate TLICS for a given patient."""

    # Step 1: Query patient data from EHR
    data = await query_patient_data(patient_id)
    exam_reports = data["exam_reports"]
    diagnoses = data["diagnoses"]
    all_reports = data["all_reports"]

    if not exam_reports:
        return {
            "error": f"No thoracolumbar spine imaging found for patient {patient_id}",
            "patient_id": patient_id
        }

    # Filter to thoracolumbar-specific reports and diagnoses only
    tl_reports = filter_thoracolumbar_reports(exam_reports)
    diagnoses = filter_thoracolumbar_diagnoses(diagnoses)

    # Use the most relevant thoracolumbar spine CT report
    ct_reports = [r for r in tl_reports if r.get("exam_type", "").upper() == "CT"]
    mri_reports = [r for r in tl_reports if r.get("exam_type", "").upper() == "MRI"]
    if not ct_reports:
        ct_reports = tl_reports

    primary_report = ct_reports[0]
    findings = primary_report.get("exam_findings", "") or ""
    conclusion = primary_report.get("exam_conclusion", "") or ""
    intact_report = primary_report.get("intact_exam_report", "") or ""

    # Build combined text from thoracolumbar-specific data
    # Filter out cervical-specific diagnoses to avoid contaminating TLICS scoring
    tl_diagnoses = []
    cervical_keywords = ["cervical", "c-spine", "c5", "c6", "c7", "subaxial", "c1", "c2", "c3", "c4", "c8"]
    for d in diagnoses:
        diag_name = d.get("diagnosis_name", "").lower()
        is_cervical = any(kw in diag_name for kw in cervical_keywords)
        if not is_cervical:
            tl_diagnoses.append(d)
    diag_text = " ".join([d.get("diagnosis_name", "") for d in tl_diagnoses])
    tl_text = findings + " " + conclusion + " " + intact_report + " " + diag_text

    # For neurologic status, also consider all available clinical data
    all_findings = " ".join([
        (r.get("exam_findings", "") or "") + " " + (r.get("exam_conclusion", "") or "")
        for r in all_reports
    ])
    neuro_text = tl_text + " " + all_findings

    # Step 2: Score injury morphology
    morphology = score_injury_morphology(tl_text)

    # Step 3: Score PLC integrity
    if mri_reports:
        mri_findings = (mri_reports[0].get("exam_findings", "") or "") + " " + (mri_reports[0].get("exam_conclusion", "") or "") + " " + (mri_reports[0].get("intact_exam_report", "") or "")
        plc = score_plc_integrity(tl_text + " " + mri_findings)
    else:
        plc = score_plc_integrity(tl_text)

    # Step 4: Score neurologic status
    neurologic = score_neurologic_status(neuro_text, diagnoses)

    # Step 5: Calculate total score
    total_score = morphology["score"] + plc["score"] + neurologic["score"]

    # Step 6: Get recommendation
    recommendation = get_recommendation(total_score)

    # Extract injury level from findings
    level_match = re.search(r'(T\d+\s*-?\s*T?\d+|L\d+\s*-?\s*L?\d+|T\d+-L\d+)', tl_text.upper())
    injury_level = level_match.group(1).strip() if level_match else "Thoracolumbar"

    result = {
        "patient_id": patient_id,
        "injury_level": injury_level,
        "imaging_used": primary_report.get("exam_item_name", "Unknown"),
        "injury_morphology": morphology,
        "plc_integrity": plc,
        "neurologic_status": neurologic,
        "tlics_total": total_score,
        "recommendation": recommendation,
        "component_breakdown": {
            "morphology_score": morphology["score"],
            "plc_score": plc["score"],
            "neurologic_score": neurologic["score"],
            "total": total_score
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate TLICS score for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    result = asyncio.run(calculate_tlics(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()