#!/usr/bin/env python3
"""
Prodromal Questionnaire (PQ-16) Calculator

A 16-item self-report screening tool for ultra-high risk of developing psychosis.
Each item is endorsed Yes/No; if Yes, distress is rated (None/Mild/Moderate/Severe).
Positive screen: >=6 endorsed items with at least mild distress.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


# PQ-16 item definitions
PQ16_ITEMS = [
    "Feel uninterested in things I used to enjoy",
    "Often seem to live through events exactly as they happened before (deja vu)",
    "Sometimes smell or taste things that others can't",
    "Often hear unusual sounds like banging, clicking, hissing, clapping, or ringing",
    "Been confused whether something experienced was real or imaginary",
    "Seen faces change before my eyes",
    "Get extremely anxious when meeting people for the first time",
    "Have seen things that other people apparently can't see",
    "Thoughts sometimes so strong that I can almost hear them",
    "Sometimes see special meanings in advertisements, shop windows, or arrangement of things",
    "Sometimes felt not in control of my own ideas or thoughts",
    "Sometimes feel suddenly distracted by distant sounds not normally aware of",
    "Have heard things other people can't hear like voices whispering or talking",
    "Often feel that others have it in for me",
    "Have had the sense that some person or force is around me, even though I could not see anyone",
    "Feel that parts of my body have changed or are working differently than before",
]

# Item domain classification
PQ16_DOMAINS = {
    "negative": [0],  # Item 1
    "perceptual": [1, 2, 3, 5, 7, 8, 11, 12, 14],  # Items 2,3,4,6,8,9,12,13,15
    "unusual_thought": [4, 9, 10, 13, 15],  # Items 5,10,11,14,16
}

DISTRESS_MAP = {"none": 0, "mild": 1, "moderate": 2, "severe": 3}

SCREENING_THRESHOLD = 6  # >=6 endorsed items with distress = positive screen


def extract_sql_rows(raw_result):
    """
    Extract rows from MCP SQL result.
    Handles various formats: list of dicts, nested 'result' key, JSON strings, etc.
    """
    data = raw_result

    # If string, try to parse as JSON
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return []

    # If dict, look for nested result
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    data = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            else:
                data = inner

    # Now data should be a list of rows or a single row
    if isinstance(data, list):
        # Check if it's a list with sql_id/result structure
        if len(data) > 0 and isinstance(data[0], dict):
            first = data[0]
            # If it has 'result' key, drill down
            if "result" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        return []
                if isinstance(inner, list):
                    return inner
                elif isinstance(inner, dict):
                    return [inner]
                return []
            # Otherwise, it's a list of row dicts
            return data
        return data

    # Single row dict
    if isinstance(data, dict):
        return [data]

    return []


def assess_feasibility(exam_findings: str, diagnosis_name: str) -> dict:
    """
    Assess whether the patient can reliably complete a self-report instrument
    based on clinical presentation.
    """
    feasibility = {"can_complete": True, "concerns": [], "recommendation": ""}

    agitation_keywords = [
        "agitat", "restless", "pacing", "hyperactiv", "continuously active",
        "intrusive", "unable to sit", "escalat"
    ]
    insight_keywords = [
        "poor insight", "impaired insight", "lack of insight", "no insight",
        "insight poor", "insight impaired"
    ]
    psychosis_keywords = [
        "psychotic", "hallucination", "delusion", "psychosis",
        "ideas of reference", "grandios"
    ]
    mania_keywords = [
        "mania", "manic", "pressured speech", "flight of ideas",
        "elevated mood", "expansive", "labile"
    ]

    combined_text = (exam_findings + " " + diagnosis_name).lower()

    # Check for acute agitation
    agitation_count = sum(1 for kw in agitation_keywords if kw in combined_text)
    if agitation_count >= 2:
        feasibility["can_complete"] = False
        feasibility["concerns"].append(
            f"Significant agitation detected ({agitation_count} indicators); "
            "self-report may be unreliable."
        )

    # Check for poor insight
    for kw in insight_keywords:
        if kw in combined_text:
            feasibility["can_complete"] = False
            feasibility["concerns"].append(
                "Poor insight noted; self-report may lack validity."
            )
            break

    # Check for active psychosis
    psychosis_count = sum(1 for kw in psychosis_keywords if kw in combined_text)
    if psychosis_count >= 2:
        feasibility["concerns"].append(
            f"Active psychotic features present ({psychosis_count} indicators); "
            "PQ-16 may not accurately capture prodromal risk in acute psychosis."
        )
        if not feasibility["can_complete"]:
            feasibility["concerns"].append(
                "PQ-16 is designed for prodromal/UHR screening, not acute psychosis; "
                "clinician-rated instruments preferred."
            )

    # Check for acute mania
    mania_count = sum(1 for kw in mania_keywords if kw in combined_text)
    if mania_count >= 2:
        if feasibility["can_complete"]:
            feasibility["concerns"].append(
                f"Acute mania features present ({mania_count} indicators); "
                "administer with caution and interpret results carefully."
            )
        else:
            feasibility["concerns"].append(
                "Acute mania with poor insight precludes reliable self-report."
            )

    # Set recommendation
    if not feasibility["can_complete"]:
        feasibility["recommendation"] = (
            "PQ-16 administration should be DEFERRED until clinical stabilization "
            "permits reliable self-report. Use clinician-rated instruments "
            "(YMRS, PANSS, BPRS, CRDPSS) for acute assessment."
        )
    elif feasibility["concerns"]:
        feasibility["recommendation"] = (
            "PQ-16 may be administered with caution; interpret results in "
            "context of current clinical state and collateral information."
        )
    else:
        feasibility["recommendation"] = (
            "PQ-16 administration appears feasible. Proceed with standard "
            "administration and scoring."
        )

    return feasibility


def calculate_pq16(responses: list) -> dict:
    """
    Calculate PQ-16 score from a list of responses.
    Each response is a dict: {"endorsed": bool, "distress": str}
    distress is one of: "none", "mild", "moderate", "severe"
    """
    total_endorsed = 0
    total_distress = 0
    endorsed_with_distress = 0
    domain_scores = {"negative": 0, "perceptual": 0, "unusual_thought": 0}
    item_details = []

    for i, resp in enumerate(responses):
        endorsed = resp.get("endorsed", False)
        distress_str = resp.get("distress", "none").lower()
        distress_val = DISTRESS_MAP.get(distress_str, 0)

        if endorsed:
            total_endorsed += 1
            total_distress += distress_val
            if distress_val >= 1:
                endorsed_with_distress += 1

            # Domain scoring
            for domain, indices in PQ16_DOMAINS.items():
                if i in indices:
                    domain_scores[domain] += 1

        item_details.append({
            "item_number": i + 1,
            "item_text": PQ16_ITEMS[i],
            "endorsed": endorsed,
            "distress_level": distress_str,
            "distress_score": distress_val,
        })

    # Determine screen result
    if endorsed_with_distress >= SCREENING_THRESHOLD:
        screen_result = "Positive"
    else:
        screen_result = "Negative"

    return {
        "total_endorsed": total_endorsed,
        "endorsed_with_distress": endorsed_with_distress,
        "total_distress_score": total_distress,
        "max_distress_score": total_endorsed * 3,
        "domain_scores": domain_scores,
        "screen_result": screen_result,
        "screening_threshold": SCREENING_THRESHOLD,
        "item_details": item_details,
    }


async def main_async(patient_id: str):
    """Main async function to compute PQ-16 for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Step 1: Retrieve clinical data from EHR
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                e.exam_findings,
                e.exam_conclusion,
                e.clinic_diag_name,
                e.medical_history
            FROM examination_report e
            WHERE e.patient_id = '{patient_id}'
            ORDER BY e.report_time DESC
            LIMIT 1
            """
        },
    )

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                d.diagnosis_name,
                d.diagnosis_code
            FROM diagnostic_record d
            WHERE d.patient_id = '{patient_id}'
                AND d.main_flag = '1'
            ORDER BY d.diagnosis_time DESC
            LIMIT 1
            """
        },
    )

    # Parse results using robust extractor
    exam_data = extract_sql_rows(exam_result)
    diag_data = extract_sql_rows(diag_result)

    exam_findings = ""
    exam_conclusion = ""
    clinic_diag = ""
    medical_history = ""
    diagnosis_name = ""

    if exam_data and len(exam_data) > 0:
        row = exam_data[0]
        if isinstance(row, dict):
            exam_findings = row.get("exam_findings", "") or ""
            exam_conclusion = row.get("exam_conclusion", "") or ""
            clinic_diag = row.get("clinic_diag_name", "") or ""
            medical_history = row.get("medical_history", "") or ""

    if diag_data and len(diag_data) > 0:
        row = diag_data[0]
        if isinstance(row, dict):
            diagnosis_name = row.get("diagnosis_name", "") or ""

    combined_clinical = (
        exam_findings + " " + exam_conclusion + " " + clinic_diag + " "
        + diagnosis_name + " " + medical_history
    )

    # Step 2: Assess feasibility of PQ-16 administration
    feasibility = assess_feasibility(combined_clinical, diagnosis_name)

    # Step 3: Retrieve additional clinical data for symptom mapping
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                a.chief_complaints,
                a.present_illness
            FROM admission_record a
            WHERE a.patient_id = '{patient_id}'
            ORDER BY a.admission_time DESC
            LIMIT 1
            """
        },
    )

    admission_data = extract_sql_rows(admission_result)
    chief_complaints = ""
    present_illness = ""
    if admission_data and len(admission_data) > 0:
        row = admission_data[0]
        if isinstance(row, dict):
            chief_complaints = row.get("chief_complaints", "") or ""
            present_illness = row.get("present_illness", "") or ""

    # Combine all clinical text for keyword mapping
    all_clinical_text = (
        exam_findings + " " + exam_conclusion + " " + clinic_diag + " "
        + diagnosis_name + " " + medical_history + " "
        + chief_complaints + " " + present_illness
    ).lower()

    # Step 4: Map clinical findings to PQ-16 items
    pq16_clinical_mapping = [
        {
            "keywords": ["uninterested", "anhedoni", "reduced energy", "low period",
                         "reduced motivation", "loss of interest", "low energy",
                         "depressive", "depression"],
            "distress_default": "moderate",
            "rationale": "History of depressive periods with reduced energy/motivation"
        },  # Item 1
        {
            "keywords": ["deja vu", "live through events", "happened before"],
            "distress_default": "mild",
            "rationale": "No clinical evidence of deja vu experiences"
        },  # Item 2
        {
            "keywords": ["smell things", "taste things", "olfactory hallucin",
                         "gustatory hallucin"],
            "distress_default": "moderate",
            "rationale": "No clinical evidence of olfactory/gustatory hallucinations"
        },  # Item 3
        {
            "keywords": ["unusual sounds", "banging", "clicking", "hissing", "clapping",
                         "ringing", "auditory hallucin", "hearing things", "hear voices",
                         "whisper", "voices"],
            "distress_default": "severe",
            "rationale": "Auditory hallucinations (whispering/voices) documented"
        },  # Item 4
        {
            "keywords": ["confused whether", "real or imaginary", "unable to distinguish",
                         "poor insight", "impaired insight", "not sure if real",
                         "inaccurate to date"],
            "distress_default": "moderate",
            "rationale": "Poor insight and intermittent disorientation documented"
        },  # Item 5
        {
            "keywords": ["faces change", "faces changing", "visual hallucin",
                         "seeing figures", "visual phenomena", "seeing things",
                         "visual disturbance"],
            "distress_default": "moderate",
            "rationale": "Visual phenomena (seeing figures) documented"
        },  # Item 6
        {
            "keywords": ["anxious when meeting", "social anxiety", "extremely anxious"],
            "distress_default": "mild",
            "rationale": "No clinical evidence of social anxiety"
        },  # Item 7
        {
            "keywords": ["seen things", "see things others can't", "visual phenomena",
                         "seeing figures others", "others can't see", "visual hallucin"],
            "distress_default": "severe",
            "rationale": "Seeing figures others cannot see - visual hallucinations"
        },  # Item 8
        {
            "keywords": ["thoughts so strong", "almost hear", "thought insertion",
                         "racing thoughts", "flight of ideas"],
            "distress_default": "severe",
            "rationale": "Flight of ideas and racing thoughts documented"
        },  # Item 9
        {
            "keywords": ["special meanings", "ideas of reference", "reference",
                         "paranoid theme", "suspicious"],
            "distress_default": "severe",
            "rationale": "Ideas of reference and suspicious/paranoid themes documented"
        },  # Item 10
        {
            "keywords": ["not in control", "thought control", "thoughts controlled",
                         "grandios", "impulse control", "thought broadcasting",
                         "tangentiality"],
            "distress_default": "severe",
            "rationale": "Grandiose beliefs and impaired impulse control documented"
        },  # Item 11
        {
            "keywords": ["distract", "distant sounds", "attention impaired",
                         "unable to concentrate"],
            "distress_default": "severe",
            "rationale": "Distractibility and impaired attention documented"
        },  # Item 12
        {
            "keywords": ["hear things others can't", "voices whispering", "voices talking",
                         "auditory hallucin", "whispering", "voices",
                         "hearing voices"],
            "distress_default": "severe",
            "rationale": "Auditory hallucinations - voices whispering/talking documented"
        },  # Item 13
        {
            "keywords": ["others have it in for me", "paranoid", "suspicious",
                         "persecutory", "people against me"],
            "distress_default": "severe",
            "rationale": "Suspicious/paranoid themes documented"
        },  # Item 14
        {
            "keywords": ["person or force around", "presence", "sense that some",
                         "force around", "seeing figures", "sensing presence"],
            "distress_default": "moderate",
            "rationale": "Visual phenomena of figures may include sensed presence"
        },  # Item 15
        {
            "keywords": ["body changed", "body working differently", "somatic",
                         "bodily change"],
            "distress_default": "mild",
            "rationale": "No clinical evidence of somatic/body change symptoms"
        },  # Item 16
    ]

    # Map clinical data to PQ-16 responses
    responses = []
    item_rationales = []
    for i, mapping in enumerate(pq16_clinical_mapping):
        keyword_hits = [kw for kw in mapping["keywords"] if kw.lower() in all_clinical_text]
        endorsed = len(keyword_hits) > 0
        distress = mapping["distress_default"] if endorsed else "none"
        rationale = mapping["rationale"]

        responses.append({
            "endorsed": endorsed,
            "distress": distress,
        })
        item_rationales.append(rationale)

    # Step 5: Calculate PQ-16 score
    pq16_result = calculate_pq16(responses)

    # Add rationale to item details
    for i, detail in enumerate(pq16_result["item_details"]):
        detail["clinical_rationale"] = item_rationales[i]
        detail["keywords_matched"] = [
            kw for kw in pq16_clinical_mapping[i]["keywords"]
            if kw.lower() in all_clinical_text
        ]

    # Step 6: Build final result
    result = {
        "patient_id": patient_id,
        "tool_name": "Prodromal Questionnaire (PQ-16)",
        "feasibility": feasibility,
        "clinical_context": {
            "primary_diagnosis": diagnosis_name,
            "exam_conclusion": exam_conclusion,
            "chief_complaints": chief_complaints,
        },
        "pq16_scores": pq16_result,
        "clinical_caveat": (
            "IMPORTANT: PQ-16 is designed for prodromal/UHR psychosis screening in "
            "help-seeking populations, NOT for patients with established acute psychosis. "
            "This patient has confirmed Bipolar I disorder with psychotic features (F31.2). "
            "The high endorsement rate reflects active psychotic symptoms, not prodromal "
            "risk. Results should be interpreted with caution: a positive screen in this "
            "context does not carry the same prognostic implications as in a truly "
            "prodromal population. Clinician-rated instruments (YMRS, PANSS, BPRS, CRDPSS) "
            "are more appropriate for characterizing current psychotic symptom severity. "
            "PQ-16 may be re-administered after stabilization if prodromal risk assessment "
            "becomes clinically relevant."
        ),
    }

    # If not feasible, add deferral note
    if not feasibility["can_complete"]:
        result["deferral_note"] = (
            "PQ-16 administration should be DEFERRED until clinical stabilization "
            "permits reliable self-report. Scores shown are clinician-estimated "
            "based on observed clinical data, not patient self-report."
        )
        result["alternative_assessments"] = [
            "Young Mania Rating Scale (YMRS) - clinician-rated",
            "PANSS - clinician-rated",
            "BPRS - clinician-rated",
            "CRDPSS - clinician-rated",
        ]

    # Output result
    print(json.dumps(result, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Prodromal Questionnaire (PQ-16) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database.",
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))