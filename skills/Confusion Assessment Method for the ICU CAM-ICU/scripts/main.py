#!/usr/bin/env python3
"""
Confusion Assessment Method for the ICU (CAM-ICU) Calculator

Assesses for the presence of delirium based on 4 features:
1. Acute onset or fluctuating course
2. Inattention
3. Altered level of consciousness
4. Disorganized thinking

Delirium is present if: Feature 1 (+) AND Feature 2 (+) AND (Feature 3 (+) OR Feature 4 (+))
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from the EHR database for CAM-ICU assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for clinical presentation
    sql_admission = f"""
    SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY create_time DESC LIMIT 5
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    # Query diagnostic records
    sql_diagnosis = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC LIMIT 10
    """

    result_diagnosis = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_diagnosis}
    )

    await manager.cleanup()

    # Parse results - handle nested JSON structure from MCP
    def parse_mcp_result(raw_result):
        """Parse MCP result which may be nested JSON."""
        data = raw_result
        if isinstance(data, str):
            data = json.loads(data)
        # Handle nested result structure: [{"sql_id": 0, "result": [...]}]
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, str):
                        inner = json.loads(inner)
                    return inner
            return data
        if isinstance(data, dict) and "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                inner = json.loads(inner)
            return inner
        return data if isinstance(data, list) else []

    admission_rows = parse_mcp_result(result_admission)
    diagnosis_rows = parse_mcp_result(result_diagnosis)

    clinical_text = ""
    if admission_rows:
        for row in admission_rows:
            if isinstance(row, dict):
                for key in ["chief_complaints", "present_illness", "physical_examination", "admission_diagnosis", "initial_diagnosis"]:
                    if row.get(key):
                        clinical_text += " " + str(row[key])

    diagnosis_names = []
    if diagnosis_rows:
        for row in diagnosis_rows:
            if isinstance(row, dict) and row.get("diagnosis_name"):
                diagnosis_names.append(row["diagnosis_name"])

    clinical_text += " " + " ".join(diagnosis_names)

    return {
        "clinical_text": clinical_text.lower(),
        "diagnosis_names": diagnosis_names,
    }


def assess_feature_1(clinical_text: str, diagnosis_names: list) -> dict:
    """
    Feature 1: Acute Onset or Fluctuating Course
    Is there an acute change in mental status from baseline?
    OR has the mental status fluctuated in the past 24 hours?
    """
    acute_keywords = [
        "acute onset", "acute change", "acute mental status", "fluctuat",
        "acute confusion", "sudden onset", "sudden change", "altered mental status",
        "acute delirium", "acute encephalopathy", "waxing and waning",
        "delirium, acute", "acute delirium"
    ]

    evidence = []
    for keyword in acute_keywords:
        if keyword in clinical_text:
            evidence.append(keyword)

    # Also check diagnosis names
    for diag in diagnosis_names:
        diag_lower = diag.lower()
        if any(kw in diag_lower for kw in ["delirium", "acute", "fluctuat", "confusion", "encephalopathy"]):
            evidence.append(f"diagnosis: {diag}")

    positive = len(evidence) > 0
    return {
        "feature": "Feature 1: Acute Onset or Fluctuating Course",
        "positive": positive,
        "evidence": evidence,
        "rationale": (
            f"Evidence of acute onset or fluctuating course found: {', '.join(evidence)}"
            if positive
            else "No evidence of acute onset or fluctuating course found in clinical data."
        )
    }


def assess_feature_2(clinical_text: str) -> dict:
    """
    Feature 2: Inattention
    Does the patient have difficulty focusing attention?
    Determined from documented inattention, errors on attention testing,
    or inability to maintain focus.
    """
    inattention_keywords = [
        "inattentive", "inattention", "inattent", "difficulty focusing",
        "unable to focus", "poor concentration", "distract",
        "errors on", "stops early", "unable to complete",
        "spelling backward", "months backward", "ase letters",
        "letters", "spelling", "backward", "attention"
    ]

    evidence = []
    for keyword in inattention_keywords:
        if keyword in clinical_text:
            evidence.append(keyword)

    # More specific patterns
    patterns = [
        r"errors? on (orientation|spelling|attention)",
        r"(months|spelling) backward",
        r"stops? early",
        r"unable to (focus|maintain|concentrate|complete)",
        r"difficulty (focusing|maintaining|concentrating)",
    ]
    for pattern in patterns:
        matches = re.findall(pattern, clinical_text)
        if matches:
            evidence.append(f"pattern: {pattern}")

    positive = len(evidence) > 0
    return {
        "feature": "Feature 2: Inattention",
        "positive": positive,
        "evidence": evidence[:5],  # Limit evidence items
        "rationale": (
            f"Evidence of inattention found: {', '.join(evidence[:5])}"
            if positive
            else "No evidence of inattention found in clinical data."
        )
    }


def assess_feature_3(clinical_text: str) -> dict:
    """
    Feature 3: Altered Level of Consciousness
    Is the patient's level of consciousness anything other than alert and calm?
    Includes drowsy, restless, lethargic, stuporous, etc.
    """
    altered_loc_keywords = [
        "drowsy", "drowsiness", "lethargic", "lethargy",
        "restless", "restlessness", "agitated", "agitation",
        "stuporous", "stupor", "comatose", "obtunded",
        "somnolent", "somnolence", "sedated", "slow to arouse",
        "difficult to arouse", "altered level of consciousness",
        "altered consciousness", "decreased consciousness",
        "altered mental status", "clouding", "clouded",
        "arousable but", "alert to voice", "mildly drowsy",
    ]

    evidence = []
    for keyword in altered_loc_keywords:
        if keyword in clinical_text:
            evidence.append(keyword)

    # Check for specific RASS-related descriptions
    patterns = [
        r"rass [-\d+]",
        r"mildly drowsy",
        r"easily arousable",
        r"arousable",
    ]
    for pattern in patterns:
        matches = re.findall(pattern, clinical_text)
        if matches:
            evidence.append(f"pattern: {pattern}")

    positive = len(evidence) > 0
    return {
        "feature": "Feature 3: Altered Level of Consciousness",
        "positive": positive,
        "evidence": evidence[:5],
        "rationale": (
            f"Evidence of altered level of consciousness found: {', '.join(evidence[:5])}"
            if positive
            else "No evidence of altered level of consciousness found in clinical data."
        )
    }


def assess_feature_4(clinical_text: str) -> dict:
    """
    Feature 4: Disorganized Thinking
    Does the patient demonstrate disorganized thinking?
    Determined from documented disorientation, illogical responses,
    errors on yes/no questions, or inability to follow commands.
    """
    disorganized_keywords = [
        "disoriented", "disorientation", "disorganiz",
        "illogical", "incoherent", "confused", "confusion",
        "delusional", "hallucinat",
        "unable to follow", "cannot follow",
        "errors on orientation",
        "disoriented to", "disoriented to location",
        "disoriented to place", "disoriented to time",
    ]

    evidence = []
    for keyword in disorganized_keywords:
        if keyword in clinical_text:
            evidence.append(keyword)

    # Specific patterns for disorganized thinking
    patterns = [
        r"disoriented to (location|place|time|person|hospital|floor)",
        r"errors? on orientation",
        r"(cannot|unable to) follow (commands|instructions)",
        r"illogical (thinking|responses|answers)",
    ]
    for pattern in patterns:
        matches = re.findall(pattern, clinical_text)
        if matches:
            evidence.append(f"pattern: {pattern}")

    positive = len(evidence) > 0
    return {
        "feature": "Feature 4: Disorganized Thinking",
        "positive": positive,
        "evidence": evidence[:5],
        "rationale": (
            f"Evidence of disorganized thinking found: {', '.join(evidence[:5])}"
            if positive
            else "No evidence of disorganized thinking found in clinical data."
        )
    }


def calculate_cam_icu(patient_data: dict) -> dict:
    """Perform the full CAM-ICU assessment."""
    clinical_text = patient_data["clinical_text"]
    diagnosis_names = patient_data["diagnosis_names"]

    feature_1 = assess_feature_1(clinical_text, diagnosis_names)
    feature_2 = assess_feature_2(clinical_text)
    feature_3 = assess_feature_3(clinical_text)
    feature_4 = assess_feature_4(clinical_text)

    # CAM-ICU decision rule:
    # Delirium present if: Feature 1 (+) AND Feature 2 (+) AND (Feature 3 (+) OR Feature 4 (+))
    delirium_present = (
        feature_1["positive"]
        and feature_2["positive"]
        and (feature_3["positive"] or feature_4["positive"])
    )

    result = {
        "cam_icu_result": "Positive" if delirium_present else "Negative",
        "feature_1_acute_onset_fluctuating": {
            "present": feature_1["positive"],
            "rationale": feature_1["rationale"],
        },
        "feature_2_inattention": {
            "present": feature_2["positive"],
            "rationale": feature_2["rationale"],
        },
        "feature_3_altered_loc": {
            "present": feature_3["positive"],
            "rationale": feature_3["rationale"],
        },
        "feature_4_disorganized_thinking": {
            "present": feature_4["positive"],
            "rationale": feature_4["rationale"],
        },
        "decision_rule": (
            f"Feature 1 ({'+' if feature_1['positive'] else '-'}) AND "
            f"Feature 2 ({'+' if feature_2['positive'] else '-'}) AND "
            f"(Feature 3 ({'+' if feature_3['positive'] else '-'}) OR "
            f"Feature 4 ({'+' if feature_4['positive'] else '-'})) = "
            f"{'Delirium Present' if delirium_present else 'No Delirium'}"
        ),
        "clinical_significance": (
            "CAM-ICU POSITIVE: Delirium is present. This indicates an acute confusional state "
            "requiring enhanced monitoring, identification and treatment of underlying causes, "
            "non-pharmacological delirium interventions, and consideration of care escalation "
            "to a higher level of observation."
            if delirium_present
            else "CAM-ICU NEGATIVE: No delirium detected at this time. Continue routine monitoring "
            "and reassess if clinical status changes."
        ),
    }

    return result


async def main_async(patient_id: str):
    """Main async function."""
    patient_data = await get_patient_data(patient_id)
    result = calculate_cam_icu(patient_data)

    print("=" * 60)
    print("CAM-ICU Assessment Result")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"\nCAM-ICU Result: {result['cam_icu_result']}")
    print(f"\n--- Feature Assessment ---")
    print(f"Feature 1 (Acute Onset/Fluctuating): {'POSITIVE' if result['feature_1_acute_onset_fluctuating']['present'] else 'NEGATIVE'}")
    print(f"  Rationale: {result['feature_1_acute_onset_fluctuating']['rationale']}")
    print(f"Feature 2 (Inattention): {'POSITIVE' if result['feature_2_inattention']['present'] else 'NEGATIVE'}")
    print(f"  Rationale: {result['feature_2_inattention']['rationale']}")
    print(f"Feature 3 (Altered LOC): {'POSITIVE' if result['feature_3_altered_loc']['present'] else 'NEGATIVE'}")
    print(f"  Rationale: {result['feature_3_altered_loc']['rationale']}")
    print(f"Feature 4 (Disorganized Thinking): {'POSITIVE' if result['feature_4_disorganized_thinking']['present'] else 'NEGATIVE'}")
    print(f"  Rationale: {result['feature_4_disorganized_thinking']['rationale']}")
    print(f"\n--- Decision Rule ---")
    print(result['decision_rule'])
    print(f"\n--- Clinical Significance ---")
    print(result['clinical_significance'])
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(description="CAM-ICU Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
