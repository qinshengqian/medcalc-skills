#!/usr/bin/env python3
"""
Seizure vs Syncope Calculator

Differentiates seizure from syncope as the cause of loss of consciousness
using the validated 9-question historical criteria from Sheldon et al. (2002).

Scoring:
  Questions 1-6 (seizure predictors): +1 each if positive
  Questions 7-9 (syncope predictors): -1 each if positive
  Positive total → seizure favored; Negative total → syncope favored; Zero → indeterminate
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from the EHR for the Seizure vs Syncope assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for clinical narrative
    admission_query = f"""
    SELECT chief_complaints, present_illness, past_medical_history, physical_examination, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY record_time DESC NULLS LAST
    LIMIT 1;
    """

    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_query}
    )

    # Query examination reports for event description
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC NULLS LAST;
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query vital signs
    vital_query = f"""
    SELECT systolic_pressure, diastolic_pressure, heart_rate, temperature
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 1;
    """

    vital_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vital_query}
    )

    # Parse results
    data = {
        "admission": [],
        "exams": [],
        "vitals": []
    }

    def _extract_result(raw):
        """Extract the 'result' list from the MCP SQL response format.
        The MCP returns: [{"sql_id": 0, "result": [...]}]
        """
        if not raw:
            return []
        parsed = json.loads(raw)
        if isinstance(parsed, list) and len(parsed) > 0:
            item = parsed[0]
            if isinstance(item, dict) and "result" in item:
                return item["result"]
        elif isinstance(parsed, dict) and "result" in parsed:
            return parsed["result"]
        return []

    try:
        data["admission"] = _extract_result(admission_result)
    except (json.JSONDecodeError, TypeError) as e:
        print(f"[DEBUG] admission parse error: {e}")

    try:
        data["exams"] = _extract_result(exam_result)
    except (json.JSONDecodeError, TypeError) as e:
        print(f"[DEBUG] exam parse error: {e}")

    try:
        data["vitals"] = _extract_result(vital_result)
    except (json.JSONDecodeError, TypeError):
        pass

    await manager.cleanup()
    return data


def extract_clinical_text(data: dict) -> str:
    """Combine all relevant text fields for keyword analysis."""
    texts = []

    for adm in data.get("admission", []):
        for field in ["chief_complaints", "present_illness", "past_medical_history",
                      "physical_examination", "document_content"]:
            if adm.get(field):
                texts.append(adm[field])

    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "medical_history", "intact_exam_report"]:
            if exam.get(field):
                texts.append(exam[field])

    return " ".join(texts).lower()


def assess_seizure_vs_syncope(clinical_text: str) -> dict:
    """
    Assess the 9 historical criteria from Sheldon et al. (2002)
    based on available clinical text from the EHR.

    Returns a dict with each criterion, its assessed value,
    and the resulting score.
    """
    # Define keyword patterns for each criterion
    criteria = {
        "cut_tongue": {
            "question": "At times do you wake with a cut tongue after your spells?",
            "type": "seizure",
            "positive_keywords": ["cut tongue", "tongue bite", "tongue biting", "bit tongue", "bitten tongue", "tongue laceration", "laceration of tongue", "tongue injury", "biting tongue", "bite on tongue"],
            "value": False
        },
        "deja_vu": {
            "question": "At times do you have a sense of deja vu or jamais vu before your spells?",
            "type": "seizure",
            "positive_keywords": ["deja vu", "jamais vu", "familiar feeling", "unfamiliar feeling"],
            "value": False
        },
        "emotional_stress": {
            "question": "At times is emotional stress associated with losing consciousness?",
            "type": "seizure",
            "positive_keywords": ["emotional stress", "stress trigger", "anxiety trigger", "emotional trigger", "stress-induced"],
            "value": False
        },
        "head_turning": {
            "question": "Has anyone ever noted your head turning during a spell?",
            "type": "seizure",
            "positive_keywords": ["head turning", "head turned", "head turn", "head deviation", "head deviated", "gaze deviation", "gaze deviated", "version", "versive"],
            "value": False
        },
        "unresponsiveness_or_jerking": {
            "question": "Has anyone ever noted that you are unresponsive, have unusual posturing OR have jerking limbs during your spells or have no memory of your spells afterwards?",
            "type": "seizure",
            "positive_keywords": ["jerking", "convulsion", "unresponsive", "posturing", "shaking", "seizure activity", "twitching", "no memory of", "tonic-clonic", "tonic–clonic", "tonic clonic", "convulsive", "generalized convulsion", "generalized seizure", "clonic", "epileptic", "epilepsy", "ictal", "no recollection", "amnesia for event", "unconscious", "tonic activity", "clonic activity", "generalized tonic"],
            "value": False
        },
        "post_spell_confusion": {
            "question": "Has anyone ever noted that you are confused after a spell?",
            "type": "seizure",
            "positive_keywords": ["post-ictal", "postictal", "confused after", "confusion after spell", "confusion after event", "postictal state", "postictal confusion", "post-ictal confusion", "post-ictal state", "minutes of confusion", "period of confusion", "confusion following", "confusion after"],
            "value": False
        },
        "lightheaded_spells": {
            "question": "Have you ever had lightheaded spells?",
            "type": "syncope",
            "positive_keywords": ["lightheaded", "light-headed", "dizzy", "dizziness", "presyncope", "pre-syncopal"],
            "value": False
        },
        "sweating_before_spells": {
            "question": "At times do you sweat before your spells?",
            "type": "syncope",
            "positive_keywords": ["diaphoretic", "sweating", "perspiration", "clammy", "sweat before", "diaphoresis"],
            "value": False
        },
        "prolonged_standing": {
            "question": "Is prolonged sitting or standing associated with your spells?",
            "type": "syncope",
            "positive_keywords": ["prolonged standing", "standing for long", "orthostatic", "position change", "standing up", "standing trigger"],
            "value": False
        }
    }

    # Assess each criterion using keyword matching with negation awareness
    negation_patterns = ["no ", "denies ", "not ", "without ", "negative for "]

    for key, criterion in criteria.items():
        for kw in criterion["positive_keywords"]:
            if kw in clinical_text:
                # Check for negation before the keyword
                idx = clinical_text.find(kw)
                preceding_text = clinical_text[max(0, idx - 20):idx]
                negated = any(neg in preceding_text for neg in negation_patterns)
                if not negated:
                    criterion["value"] = True
                    break

    # Calculate score
    score = 0
    for key, criterion in criteria.items():
        if criterion["value"]:
            if criterion["type"] == "seizure":
                score += 1
            else:
                score -= 1

    # Interpretation
    if score > 0:
        interpretation = "Features favor SEIZURE as the cause of the event."
    elif score < 0:
        interpretation = "Features favor SYNCOPE as the cause of the event."
    else:
        interpretation = "Indeterminate — neither seizure nor syncope is strongly favored by historical criteria alone. Consider alternative etiologies (e.g., acute stroke, migraine, functional)."

    return {
        "criteria": {k: {"question": v["question"], "type": v["type"], "value": v["value"]} for k, v in criteria.items()},
        "score": score,
        "interpretation": interpretation
    }


async def main(patient_id: str):
    """Main entry point for the Seizure vs Syncope calculator."""
    print(f"=" * 60)
    print(f"Seizure vs Syncope Assessment — Sheldon et al. (2002)")
    print(f"=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Extract combined clinical text
    clinical_text = extract_clinical_text(data)

    # Assess criteria
    result = assess_seizure_vs_syncope(clinical_text)

    # Print detailed results
    print("Historical Criteria Assessment:")
    print("-" * 60)
    for key, info in result["criteria"].items():
        status = "YES (+1)" if info["value"] and info["type"] == "seizure" else \
                 "YES (-1)" if info["value"] and info["type"] == "syncope" else "No (0)"
        print(f"  {info['question']}")
        print(f"    → {status}")
    print()

    print(f"Seizure vs Syncope Score: {result['score']}")
    print(f"Interpretation: {result['interpretation']}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seizure vs Syncope Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))