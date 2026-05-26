#!/usr/bin/env python3
"""
Diabetes Distress Scale (DDS17) Calculator

Evaluates diabetes-related emotional distress across 4 subscales using a 17-item
patient-reported questionnaire. Each item is scored on a 6-point Likert scale
(1 = Not a problem, 6 = A very serious problem) for the past month.

Subscales:
- Emotional Burden (EB): Items 1-5
- Physician-related Distress (PD): Items 6-9
- Regimen-related Distress (RD): Items 10-14
- Diabetes-related Interpersonal Distress (ID): Items 15-17

Scoring:
- Each subscale: mean of its items
- Total DDS17: mean of all 17 items
- Distress levels:
    < 2.0  = Little or no distress
    2.0-2.9 = Moderate distress
    >= 3.0 = High distress

Any subscale mean >= 2.0 warrants clinical attention;
>= 3.0 indicates high distress in that domain.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch patient clinical data from EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query examination reports for any DDS17 or distress questionnaire data
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                       medical_history, intact_exam_report, comment
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC
                """
            }
        )

        # Query laboratory results (context for distress interpretation)
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC
                """
            }
        )

        # Query diagnostic records (context)
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, main_flag, diagnosis_code
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                ORDER BY diagnosis_time DESC
                """
            }
        )

        # Query visit info
        visit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_age, gender, major_diagnosis, admission_dept_name
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}'
                ORDER BY admission_time DESC LIMIT 1
                """
            }
        )

        return {
            "exams": exam_result,
            "labs": lab_result,
            "diagnoses": diag_result,
            "visit": visit_result,
        }

    finally:
        await manager.cleanup()


def parse_dds17_responses(data: dict) -> dict:
    """
    Attempt to extract DDS17 item responses from EHR data.

    The DDS17 is a patient-reported questionnaire; responses are typically
    not stored in structured fields in the EHR. This function searches for
    any references to DDS17 responses in examination reports or comments.

    Returns a dict with items 1-17 if found, or None if not available.
    """
    import re

    # Helper to safely parse MCP result data
    def safe_parse(raw):
        if raw is None:
            return []
        if isinstance(raw, list):
            return raw
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return parsed
                if isinstance(parsed, dict):
                    # Some MCP results wrap data in a 'result' key
                    return parsed.get("result", [parsed])
                return [parsed]
            except (json.JSONDecodeError, TypeError):
                return []
        if isinstance(raw, dict):
            return raw.get("result", [raw])
        return []

    # Search through exam reports for any DDS17 questionnaire data
    exams = safe_parse(data.get("exams"))

    # Search for DDS17 item responses in exam findings, comments, or reports
    dds_keywords = ["dds17", "dds-17", "diabetes distress scale", "distress scale",
                    "dds item", "dds score", "distress questionnaire"]
    text_fields = ["exam_findings", "exam_conclusion", "intact_exam_report",
                   "comment", "medical_history", "summary_note", "radiology_note"]

    for exam in exams:
        if isinstance(exam, dict):
            for field in text_fields:
                text = exam.get(field, "") or ""
                if any(kw in text.lower() for kw in dds_keywords):
                    # Attempt to extract numeric item scores from text
                    # Look for patterns like "item_1: 3" or "Item 1 = 3" etc.
                    items = {}
                    for i in range(1, 18):
                        patterns = [
                            rf"item[_\s]*{i}\s*[:=]\s*(\d+)",
                            rf"Q{i}\s*[:=]\s*(\d+)",
                            rf"#{i}\s*[:=]\s*(\d+)",
                        ]
                        for pat in patterns:
                            match = re.search(pat, text, re.IGNORECASE)
                            if match:
                                items[f"item_{i}"] = int(match.group(1))
                                break
                    if len(items) == 17:
                        return items

    # No structured DDS17 responses found
    return None


def calculate_dds17(items: dict) -> dict:
    """
    Calculate DDS17 scores from 17 item responses.

    Args:
        items: dict with keys 'item_1' through 'item_17', values 1-6

    Returns:
        dict with total mean, subscale means, and distress classification
    """
    # Validate all items are present and in range
    for i in range(1, 18):
        key = f"item_{i}"
        if key not in items:
            return {"error": f"Missing {key}"}
        val = items[key]
        if not isinstance(val, (int, float)) or val < 1 or val > 6:
            return {"error": f"{key} = {val} is out of range (1-6)"}

    # Emotional Burden (EB): Items 1-5
    eb_items = [items[f"item_{i}"] for i in range(1, 6)]
    eb_mean = sum(eb_items) / len(eb_items)

    # Physician-related Distress (PD): Items 6-9
    pd_items = [items[f"item_{i}"] for i in range(6, 10)]
    pd_mean = sum(pd_items) / len(pd_items)

    # Regimen-related Distress (RD): Items 10-14
    rd_items = [items[f"item_{i}"] for i in range(10, 15)]
    rd_mean = sum(rd_items) / len(rd_items)

    # Interpersonal Distress (ID): Items 15-17
    id_items = [items[f"item_{i}"] for i in range(15, 18)]
    id_mean = sum(id_items) / len(id_items)

    # Total DDS17 mean
    all_items = eb_items + pd_items + rd_items + id_items
    total_mean = sum(all_items) / len(all_items)

    # Classify distress level
    if total_mean < 2.0:
        distress_level = "Little or no distress"
    elif total_mean < 3.0:
        distress_level = "Moderate distress"
    else:
        distress_level = "High distress"

    # Identify subscales needing attention (mean >= 2.0)
    subscale_alerts = []
    subscale_details = {
        "Emotional Burden": eb_mean,
        "Physician-related Distress": pd_mean,
        "Regimen-related Distress": rd_mean,
        "Interpersonal Distress": id_mean,
    }
    for name, mean_val in subscale_details.items():
        if mean_val >= 3.0:
            subscale_alerts.append(f"{name}: HIGH distress (mean = {mean_val:.2f})")
        elif mean_val >= 2.0:
            subscale_alerts.append(f"{name}: Moderate distress (mean = {mean_val:.2f})")

    return {
        "dds17_total_mean": round(total_mean, 2),
        "eb_subscale_mean": round(eb_mean, 2),
        "pd_subscale_mean": round(pd_mean, 2),
        "rd_subscale_mean": round(rd_mean, 2),
        "id_subscale_mean": round(id_mean, 2),
        "distress_level": distress_level,
        "subscale_alerts": subscale_alerts if subscale_alerts else None,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Diabetes Distress Scale (DDS17) for a patient"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Attempt to extract DDS17 responses
    responses = parse_dds17_responses(data)

    if responses is None:
        result = {
            "patient_id": patient_id,
            "calculator": "Diabetes Distress Scale (DDS17)",
            "status": "INCOMPLETE",
            "message": (
                "DDS17 cannot be calculated: patient-reported responses to the 17-item "
                "questionnaire are not available in the EHR. The DDS17 is a self-report "
                "instrument that requires the patient to rate each of 17 items on a 1-6 "
                "Likert scale based on the past month. Please administer the questionnaire "
                "before scoring."
            ),
            "required_items": {
                "Emotional Burden (items 1-5)": [
                    "1. Diabetes taking up too much mental/physical energy",
                    "2. Feeling angry/scared/depressed about living with diabetes",
                    "3. Feeling diabetes controls my life",
                    "4. Feeling I will end up with complications no matter what I do",
                    "5. Feeling overwhelmed by demands of living with diabetes",
                ],
                "Physician-related Distress (items 6-9)": [
                    "6. Doctor doesn't know enough about diabetes care",
                    "7. Doctor doesn't give clear directions for diabetes management",
                    "8. Doctor doesn't take my concerns seriously",
                    "9. Don't have a doctor I can see regularly about diabetes",
                ],
                "Regimen-related Distress (items 10-14)": [
                    "10. Not testing blood sugars frequently enough",
                    "11. Often failing with diabetes regimen",
                    "12. Not confident in day-to-day ability to manage diabetes",
                    "13. Not sticking closely enough to a good meal plan",
                    "14. Not motivated to keep up diabetes self-management",
                ],
                "Interpersonal Distress (items 15-17)": [
                    "15. Friends/family not supportive of self-care efforts",
                    "16. Friends/family don't appreciate how difficult diabetes can be",
                    "17. Friends/family don't give me the emotional support I'd like",
                ],
            },
            "interpretation_guide": {
                "total_mean_lt_2.0": "Little or no distress",
                "total_mean_2.0_to_2.9": "Moderate distress - address specific sources",
                "total_mean_ge_3.0": "High distress - consider targeted intervention/referral",
                "subscale_note": "Any subscale mean >= 2.0 warrants attention; >= 3.0 indicates high domain-specific distress",
            },
        }
    else:
        # Calculate DDS17 scores from extracted responses
        scores = calculate_dds17(responses)
        result = {
            "patient_id": patient_id,
            "calculator": "Diabetes Distress Scale (DDS17)",
            "status": "COMPLETE",
            "item_responses": responses,
            **scores,
        }

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
