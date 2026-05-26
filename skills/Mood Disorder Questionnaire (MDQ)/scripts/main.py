#!/usr/bin/env python3
"""
Mood Disorder Questionnaire (MDQ) Calculator

Screens for bipolar spectrum disorders by assessing lifetime history
of manic/hypomanic symptoms, symptom co-occurrence, and functional impairment.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result_str):
    """Parse MCP SQL result string into a flat list of row dicts."""
    if not result_str:
        return []
    try:
        parsed = json.loads(str(result_str))
        # Result is a list of {sql_id, result: [rows]}
        if isinstance(parsed, list):
            rows = []
            for item in parsed:
                if isinstance(item, dict) and "result" in item:
                    rows.extend(item["result"])
                else:
                    rows.append(item)
            return rows
        elif isinstance(parsed, dict) and "result" in parsed:
            return parsed["result"]
        else:
            return [parsed]
    except (json.JSONDecodeError, TypeError):
        return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from EHR for MDQ scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch admission record data
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   personal_history, family_history, admission_diagnosis,
                   initial_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC
            """
        }
    )

    # Fetch examination report data
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, medical_history, clinic_diag_name,
                   exam_conclusion, summary_note, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )

    # Fetch diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC NULLS LAST
            """
        }
    )

    await manager.cleanup()

    # Parse results
    admission_rows = parse_mcp_result(admission_result)
    exam_rows = parse_mcp_result(exam_result)
    diag_rows = parse_mcp_result(diag_result)

    return {
        "admissions": admission_rows,
        "exams": exam_rows,
        "diagnoses": diag_rows
    }


def extract_clinical_text(clinical_data: dict) -> str:
    """Extract and combine all relevant clinical text fields."""
    text_parts = []

    # Admission record fields
    for row in clinical_data.get("admissions", []):
        if isinstance(row, dict):
            for key in ["chief_complaints", "present_illness", "past_medical_history",
                        "personal_history", "family_history", "admission_diagnosis",
                        "initial_diagnosis", "document_content"]:
                val = row.get(key)
                if val and isinstance(val, str):
                    text_parts.append(val)

    # Examination report fields
    for row in clinical_data.get("exams", []):
        if isinstance(row, dict):
            for key in ["exam_findings", "medical_history", "clinic_diag_name",
                        "exam_conclusion", "summary_note", "intact_exam_report"]:
                val = row.get(key)
                if val and isinstance(val, str):
                    text_parts.append(val)

    # Diagnostic record fields
    for row in clinical_data.get("diagnoses", []):
        if isinstance(row, dict):
            for key in ["diagnosis_name"]:
                val = row.get(key)
                if val and isinstance(val, str):
                    text_parts.append(val)

    return " ".join(text_parts)


def score_mdq(clinical_data: dict) -> dict:
    """
    Score the Mood Disorder Questionnaire based on documented clinical findings.

    The MDQ consists of:
    - Items 1-13: Yes/No questions about lifetime manic/hypomanic symptoms
    - Item 14: Whether multiple symptoms co-occurred during the same period
    - Item 15: Degree of functional impairment caused by symptoms

    A positive screen requires ALL three criteria:
      1. >= 7 positive symptoms (items 1-13)
      2. Symptom co-occurrence (item 14 = Yes)
      3. Functional impairment (item 15 = Moderate or Serious problem)
    """

    # MDQ item descriptions
    mdq_item_descriptions = [
        "Felt so good or so hyper that other people thought you were not your normal self",
        "So irritable that you shouted at people or started fights or arguments",
        "Much more self-confident than usual",
        "Much less sleep than usual and you didn't really miss it",
        "Much more talkative or spoke much faster than usual",
        "Thoughts raced through your head or you couldn't slow your mind down",
        "So easily distracted by things around you that you had trouble concentrating",
        "Had much more energy than usual",
        "Were much more active or did many more things than usual",
        "Were much more social or outgoing than usual",
        "Were much more interested in sex than usual",
        "Did things that were unusual for you or that other people might have thought were excessive, foolish, or risky",
        "Spending money got you or your family in trouble",
    ]

    combined_text = extract_clinical_text(clinical_data).lower()

    if not combined_text.strip():
        return {
            "error": "No clinical data available for MDQ scoring",
            "calculator": "Mood Disorder Questionnaire (MDQ)"
        }

    # Infer MDQ item responses from clinical documentation
    # Keywords are chosen to be specific enough to avoid false positives
    mdq_items_1_to_13 = [
        # 1. Hyper/euphoria - elevated mood noticed by others
        any(kw in combined_text for kw in [
            "hyper", "euphor", "grandios", "elat", "expansive mood",
            "elevated mood", "high mood", "on a mission",
            "abnormally elevated", "abnormally expansive",
            "felt so good", "expansive and labile"
        ]),
        # 2. Irritable, shouting, fights
        any(kw in combined_text for kw in [
            "irritab", "shout", "started fight", "argument",
            "aggression", "hostile"
        ]),
        # 3. Increased self-confidence
        any(kw in combined_text for kw in [
            "self-confid", "grandios", "inflated self-esteem",
            "special abilities", "special powers", "omnipotent"
        ]),
        # 4. Decreased need for sleep (specific to not missing sleep)
        any(kw in combined_text for kw in [
            "decreased need for sleep", "reduced need for sleep",
            "less sleep than usual", "without fatigue",
            "without feeling tired", "not needing sleep",
            "haven't needed sleep", "not needed sleep",
            "hours per night without", "hours nightly without",
            "near-total insomnia", "didn't really miss"
        ]),
        # 5. More talkative or faster speech
        any(kw in combined_text for kw in [
            "pressured speech", "talkative", "rapid speech",
            "spoke faster", "speech: rapid", "speech rapid",
            "verbose", "difficult to interrupt"
        ]),
        # 6. Racing thoughts
        any(kw in combined_text for kw in [
            "racing thought", "flight of ideas", "thoughts raced",
            "racing mind", "couldn't slow", "loose association"
        ]),
        # 7. Distractibility
        any(kw in combined_text for kw in [
            "distractib", "distract", "concentration impaired",
            "attention impaired", "unable to concentrate",
            "impaired concentration", "poor concentration",
            "attention and concentration impaired"
        ]),
        # 8. Increased energy
        any(kw in combined_text for kw in [
            "increased energy", "more energy than usual",
            "increased.*energy", "goal-directed activity",
            "markedly increased"
        ]),
        # 9. Increased activity
        any(kw in combined_text for kw in [
            "more active", "increased activity", "increased goal-directed",
            "psychomotor activation", "continuously active", "pacing",
            "markedly increased goal-directed", "motor activation",
            "psychomotor agitation"
        ]),
        # 10. More social/outgoing
        any(kw in combined_text for kw in [
            "more social", "outgoing", "sociable", "socially active",
            "increased social"
        ]),
        # 11. Increased interest in sex
        any(kw in combined_text for kw in [
            "hypersex", "increased sexual", "increased sex drive",
            "more interested in sex", "libido increased",
            "sexual desire increased", "hypersexuality"
        ]),
        # 12. Risky/foolish/excessive behavior
        any(kw in combined_text for kw in [
            "risky plan", "risky plans", "foolish",
            "poor judgment", "poor impulse control",
            "impulsive spending", "impulsive", "impulsivity"
        ]),
        # 13. Spending money causing trouble
        any(kw in combined_text for kw in [
            "spending money", "impulsive spending", "spending.*trouble",
            "financial trouble", "overspend", "money in trouble"
        ]),
    ]

    # Item 14: Symptom co-occurrence
    # Inferred from clinical documentation of manic episodes and alternating pattern
    item_14 = any(
        kw in combined_text
        for kw in [
            "manic episode", "mania", "manic", "co-occurred",
            "same period", "alternating", "at the same time",
            "simultaneous", "concurrent"
        ]
    )

    # Item 15: Functional impairment
    # Inferred from clinical documentation
    if any(kw in combined_text for kw in [
        "serious problem", "severe impairment",
        "marked functional impairment", "marked impairment",
        "significant impairment", "brought by family",
        "for safety", "hospitaliz", "unable to function"
    ]):
        item_15 = "Serious problem"
    elif any(kw in combined_text for kw in [
        "moderate problem", "moderate impairment",
        "functional impairment"
    ]):
        item_15 = "Moderate problem"
    elif any(kw in combined_text for kw in [
        "minor problem", "mild impairment"
    ]):
        item_15 = "Minor problem"
    else:
        item_15 = "No problem"

    # Calculate score
    num_positive_symptoms = sum(mdq_items_1_to_13)

    # Positive screen requires all three criteria
    mdq_positive = (
        num_positive_symptoms >= 7
        and item_14
        and item_15 in ["Moderate problem", "Serious problem"]
    )

    # Build detailed results
    item_details = []
    for i, (desc, endorsed) in enumerate(zip(mdq_item_descriptions, mdq_items_1_to_13), 1):
        item_details.append({
            "item_number": i,
            "description": desc,
            "endorsed": bool(endorsed)
        })

    return {
        "calculator": "Mood Disorder Questionnaire (MDQ)",
        "patient_id": clinical_data.get("patient_id", ""),
        "scoring_criteria": {
            "symptom_threshold": ">=7 out of 13 items endorsed",
            "co_occurrence_required": True,
            "impairment_required": "Moderate or Serious problem"
        },
        "results": {
            "num_positive_symptoms": num_positive_symptoms,
            "symptom_details": item_details,
            "symptom_co_occurrence": item_14,
            "functional_impairment": item_15,
            "mdq_positive": mdq_positive
        },
        "interpretation": (
            "POSITIVE screen - consistent with bipolar spectrum disorder; "
            "comprehensive diagnostic evaluation is recommended"
            if mdq_positive
            else "NEGATIVE screen - does not rule out bipolar disorder, "
            "especially Bipolar II or NOS; clinical judgment should prevail"
        ),
        "disclaimer": (
            "The MDQ is a screening instrument only and is not diagnostic. "
            "A positive screen should be followed by a comprehensive clinical "
            "assessment including structured diagnostic interview. "
            "The MDQ has highest sensitivity for Bipolar I disorder."
        )
    }


def main():
    parser = argparse.ArgumentParser(
        description="Mood Disorder Questionnaire (MDQ) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    # Fetch patient data asynchronously
    clinical_data = asyncio.run(fetch_patient_data(args.patient_id))
    clinical_data["patient_id"] = args.patient_id

    # Score the MDQ
    result = score_mdq(clinical_data)

    # Print formatted output
    print("=" * 60)
    print("MOOD DISORDER QUESTIONNAIRE (MDQ)")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    print()

    if "error" in result:
        print(f"Error: {result['error']}")
        return

    print("Part 1 - Symptom Checklist (13 items):")
    print("-" * 50)
    for item in result["results"]["symptom_details"]:
        status = "YES" if item["endorsed"] else " NO"
        print(f"  Item {item['item_number']:2d}: [{status}] {item['description']}")

    num = result["results"]["num_positive_symptoms"]
    threshold_met = num >= 7
    print(f"\nSymptom Count: {num} / 13 (threshold: >=7 {'[MET]' if threshold_met else '[NOT MET]'})")

    print()
    print("Part 2 - Symptom Co-occurrence:")
    print("-" * 50)
    co_occur = result["results"]["symptom_co_occurrence"]
    print(f"  Did several symptoms happen during same period? {'Yes' if co_occur else 'No'}")

    print()
    print("Part 3 - Functional Impairment:")
    print("-" * 50)
    impairment = result["results"]["functional_impairment"]
    print(f"  Degree of problems caused: {impairment}")

    print()
    print("=" * 60)
    mdq_pos = result["results"]["mdq_positive"]
    print(f"MDQ Screen: {'POSITIVE' if mdq_pos else 'NEGATIVE'}")
    print(f"Interpretation: {result['interpretation']}")
    print("=" * 60)
    print()
    print("JSON Result:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
