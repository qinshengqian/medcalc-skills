#!/usr/bin/env python3
"""
Modified Hoehn and Yahr Scale for Parkinson's Disease Calculator

Stages disease severity in Parkinson's disease from 0 (no signs) to 5 (bedridden),
with half-point increments for transitional stages.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


def determine_hoehn_yahr_stage(
    has_pd_diagnosis=False,
    unilateral_only=False,
    axial_involvement=False,
    bilateral_involvement=False,
    postural_instability=False,
    recovers_unaided_pull_test=False,
    physically_independent=True,
    severe_disability=False,
    wheelchair_or_bedridden=False,
):
    """
    Determine the Modified Hoehn and Yahr stage based on clinical findings.

    Stages:
    0   - No signs of disease
    1   - Unilateral disease only
    1.5 - Unilateral and axial involvement
    2   - Bilateral disease without impairment of balance
    2.5 - Mild bilateral disease with recovery on pull test (recovers unaided)
    3   - Mild to moderate bilateral disease; some postural instability; physically independent
    4   - Severe disability; still able to walk or stand unassisted
    5   - Wheelchair bound or bedridden unless assisted

    Key distinction between Stage 2.5 and 3:
    - Stage 2.5: Patient has postural instability but recovers UNAIDED on pull test
      (takes corrective steps but does NOT need to be caught by examiner)
    - Stage 3: Patient would fall on pull test IF NOT CAUGHT by examiner,
      but is still physically independent
    """

    stage_descriptions = {
        0: "No signs of disease",
        1: "Unilateral disease only",
        1.5: "Unilateral and axial involvement",
        2: "Bilateral disease without impairment of balance",
        2.5: "Mild bilateral disease with recovery on pull test",
        3: "Mild to moderate bilateral disease; some postural instability; physically independent",
        4: "Severe disability; still able to walk or stand unassisted",
        5: "Wheelchair bound or bedridden unless assisted",
    }

    if not has_pd_diagnosis:
        stage = 0
    elif wheelchair_or_bedridden:
        stage = 5
    elif severe_disability:
        stage = 4
    elif bilateral_involvement and postural_instability and recovers_unaided_pull_test:
        # Stage 2.5: bilateral disease with postural instability but recovers unaided
        # MUST be checked before Stage 3
        stage = 2.5
    elif bilateral_involvement and postural_instability and physically_independent:
        # Stage 3: bilateral disease with postural instability, would fall without support,
        # but still physically independent
        stage = 3
    elif bilateral_involvement and not postural_instability:
        stage = 2
    elif unilateral_only and axial_involvement:
        stage = 1.5
    elif unilateral_only:
        stage = 1
    else:
        # Default: if bilateral but unclear postural status
        stage = 2

    return stage, stage_descriptions.get(stage, "Unknown stage")


def parse_clinical_findings(diagnoses, exam_findings):
    """
    Parse diagnostic records and examination findings to extract
    Modified Hoehn and Yahr staging parameters.
    """

    # Check for PD diagnosis
    has_pd_diagnosis = False
    has_postural_instability_diagnosis = False
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name") or "").lower()
        diag_code = diag.get("diagnosis_code", "")
        if "parkinson" in diag_name or diag_code == "G20":
            has_pd_diagnosis = True
        if "postural instability" in diag_name or "unsteadiness" in diag_name:
            has_postural_instability_diagnosis = True

    findings_lower = (exam_findings or "").lower()

    # Determine bilateral involvement
    bilateral_involvement = False
    bilateral_keywords = ["bilateral", "both hands", "both sides", "both limbs"]
    for kw in bilateral_keywords:
        if kw in findings_lower:
            bilateral_involvement = True
            break

    # Determine unilateral only (if bilateral not found and unilateral signs present)
    unilateral_only = False
    unilateral_keywords = ["unilateral", "one side", "asymmetric"]
    if not bilateral_involvement:
        for kw in unilateral_keywords:
            if kw in findings_lower:
                unilateral_only = True
                break

    # Determine axial involvement
    axial_involvement = False
    axial_keywords = ["axial", "stooped", "forward head", "trunk", "posture", "en bloc"]
    for kw in axial_keywords:
        if kw in findings_lower:
            axial_involvement = True
            break

    # Determine postural instability
    postural_instability = False
    postural_keywords = [
        "postural instability",
        "retropulsion",
        "corrective steps",
        "pull test positive",
        "unsteadiness on feet",
    ]
    for kw in postural_keywords:
        if kw in findings_lower:
            postural_instability = True
            break

    if has_postural_instability_diagnosis:
        postural_instability = True

    # Determine if patient recovers unaided on pull test (Stage 2.5 vs 3)
    # Key distinction: Stage 2.5 = recovers without being caught; Stage 3 = would fall if not caught
    recovers_unaided_pull_test = False

    # Patterns indicating patient recovers WITHOUT examiner support (Stage 2.5)
    recovers_unaided_patterns = [
        "recover without examiner",
        "recover without support",
        "recovers without",
        "recover unaided",
        "recovers unaided",
        "without examiner support",
        "without being caught",
        "corrective steps to recover without",
        "recovers independently",
    ]
    for pattern in recovers_unaided_patterns:
        if pattern in findings_lower:
            recovers_unaided_pull_test = True
            break

    # Also check for explicit mention of pull test/retropulsion with recovery without support
    if ("pull test" in findings_lower or "retropulsion" in findings_lower) and \
       ("recover" in findings_lower or "recovers" in findings_lower) and \
       ("without" in findings_lower or "unaided" in findings_lower or "no support" in findings_lower):
        recovers_unaided_pull_test = True

    # Patterns indicating patient would fall WITHOUT support (Stage 3, NOT 2.5)
    falls_without_support_patterns = [
        "would fall",
        "needs to be caught",
        "requires catching",
        "unable to recover",
        "falls without",
        "if not caught",
    ]
    for pattern in falls_without_support_patterns:
        if pattern in findings_lower:
            recovers_unaided_pull_test = False
            postural_instability = True
            break

    # Determine physical independence
    physically_independent = True
    independence_loss_keywords = [
        "wheelchair", "bedridden", "bed-bound",
        "requires assistance to walk", "cannot walk", "cannot stand",
    ]
    for kw in independence_loss_keywords:
        if kw in findings_lower:
            physically_independent = False
            break

    # Assistive devices don't remove independence for H&Y if patient walks without them
    if "without assistive" in findings_lower or "ambulates independently" in findings_lower or "independently at home" in findings_lower:
        physically_independent = True

    # Determine severe disability
    severe_disability = False
    severe_keywords = ["severe disability", "largely dependent", "requires substantial help", "requires assistance with adl"]
    for kw in severe_keywords:
        if kw in findings_lower:
            severe_disability = True
            break

    # Determine wheelchair or bedridden
    wheelchair_or_bedridden = False
    wb_keywords = ["wheelchair bound", "bedridden", "confined to wheelchair", "confined to bed"]
    for kw in wb_keywords:
        if kw in findings_lower:
            wheelchair_or_bedridden = True
            break

    return {
        "has_pd_diagnosis": has_pd_diagnosis,
        "unilateral_only": unilateral_only,
        "axial_involvement": axial_involvement,
        "bilateral_involvement": bilateral_involvement,
        "postural_instability": postural_instability,
        "recovers_unaided_pull_test": recovers_unaided_pull_test,
        "physically_independent": physically_independent,
        "severe_disability": severe_disability,
        "wheelchair_or_bedridden": wheelchair_or_bedridden,
    }


async def main():
    parser = argparse.ArgumentParser(description="Modified Hoehn and Yahr Scale Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP Manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
                     FROM diagnostic_record
                     WHERE patient_id = '{patient_id}' AND is_valid = true
                     ORDER BY diagnosis_time DESC"""
        }
    )

    # Parse diagnostic records result
    diagnoses = []
    try:
        diag_parsed = json.loads(diag_result) if isinstance(diag_result, str) else diag_result
        if isinstance(diag_parsed, list):
            for item in diag_parsed:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, str):
                        diagnoses = json.loads(inner)
                    elif isinstance(inner, list):
                        diagnoses = inner
                    break
            else:
                diagnoses = diag_parsed
        elif isinstance(diag_parsed, dict) and "result" in diag_parsed:
            inner = diag_parsed["result"]
            if isinstance(inner, str):
                diagnoses = json.loads(inner)
            elif isinstance(inner, list):
                diagnoses = inner

    except Exception as e:
        diagnoses = []

    # Query examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_findings, exam_conclusion, clinic_diag_name, medical_history
                     FROM examination_report
                     WHERE patient_id = '{patient_id}' AND is_valid = true
                     ORDER BY exam_time DESC LIMIT 1"""
        }
    )

    # Parse examination report result
    exam_data = []
    try:
        exam_parsed = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
        if isinstance(exam_parsed, list):
            for item in exam_parsed:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, str):
                        exam_data = json.loads(inner)
                    elif isinstance(inner, list):
                        exam_data = inner
                    break
            else:
                exam_data = exam_parsed
        elif isinstance(exam_parsed, dict) and "result" in exam_parsed:
            inner = exam_parsed["result"]
            if isinstance(inner, str):
                exam_data = json.loads(inner)
            elif isinstance(inner, list):
                exam_data = inner

    except Exception as e:
        exam_data = []

    # Extract exam findings
    exam_findings = ""
    if exam_data and len(exam_data) > 0:
        exam_findings = exam_data[0].get("exam_findings", "") or ""
        exam_conclusion = exam_data[0].get("exam_conclusion", "") or ""
        exam_findings += " " + exam_conclusion

    # Parse clinical findings
    params = parse_clinical_findings(diagnoses, exam_findings)

    # Calculate Hoehn and Yahr stage
    stage, description = determine_hoehn_yahr_stage(**params)

    # Output results
    result = {
        "patient_id": patient_id,
        "calculator": "Modified Hoehn and Yahr Scale for Parkinson's Disease",
        "clinical_parameters": params,
        "result": {
            "hoehn_yahr_stage": stage,
            "stage_description": description,
        }
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
