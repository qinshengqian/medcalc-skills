#!/usr/bin/env python3
"""
NYHA Functional Classification for Heart Failure Calculator

Determines the NYHA functional class (I-IV) based on patient symptoms
retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse SQL result from MCP executor, handling both list and dict formats."""
    if not raw_result:
        return []
    # Handle case where SQL returns no results as a plain string
    if isinstance(raw_result, str) and ("No results returned" in raw_result or "Query executed successfully" in raw_result):
        return []
    try:
        parsed = json.loads(raw_result)
    except (json.JSONDecodeError, TypeError):
        return []
    if isinstance(parsed, list) and len(parsed) > 0:
        # Format: [{"sql_id": 0, "result": [...]}]
        rows = parsed[0].get("result", [])
        if isinstance(rows, str):
            if "No results returned" in rows:
                return []
            try:
                return json.loads(rows)
            except (json.JSONDecodeError, TypeError):
                return []
        return rows if isinstance(rows, list) else []
    elif isinstance(parsed, dict):
        rows = parsed.get("result", [])
        if isinstance(rows, str):
            if "No results returned" in rows:
                return []
            try:
                return json.loads(rows)
            except (json.JSONDecodeError, TypeError):
                return []
        return rows if isinstance(rows, list) else []
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve relevant clinical data from the EHR for NYHA classification."""
    data = {}

    # Query admission record for symptoms and diagnoses
    admission_sql = f"""
    SELECT chief_complaints, present_illness, admission_diagnosis, discharge_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_sql}
    )
    rows = parse_sql_result(result)
    if rows:
        data["admission"] = rows[0]

    # Query diagnostic records for heart failure diagnoses
    diagnostic_sql = f"""
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diagnostic_sql}
    )
    data["diagnoses"] = parse_sql_result(result)

    # Query examination reports (echo) for supporting evidence
    exam_sql = f"""
    SELECT exam_item_name, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    AND (exam_item_name ILIKE '%echo%' OR exam_item_name ILIKE '%ultrasound%'
         OR exam_item_name ILIKE '%cardiac%')
    ORDER BY exam_time DESC
    LIMIT 3
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_sql}
    )
    data["examinations"] = parse_sql_result(result)

    # Query lab results for BNP
    lab_sql = f"""
    SELECT test_item_name, test_result, unit, reference_range, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    AND (test_item_name ILIKE '%BNP%' OR test_item_name ILIKE '%B-type%'
         OR test_item_name ILIKE '%natriuretic%')
    ORDER BY report_time DESC
    LIMIT 3
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_sql}
    )
    rows = parse_sql_result(result)
    if rows:
        data["bnp"] = rows[0]

    return data


def determine_nyha_class(data: dict) -> dict:
    """
    Determine NYHA functional class based on clinical data.

    NYHA Classes:
    I   - No limitation of physical activity. Ordinary activity does not cause symptoms.
    II  - Slight limitation. Comfortable at rest; ordinary activity causes symptoms.
    III - Marked limitation. Comfortable at rest; less than ordinary activity causes symptoms.
    IV  - Unable to carry on any physical activity without discomfort. Symptoms at rest.
    """

    # Collect all text to analyze
    texts = []

    admission = data.get("admission", {})
    if admission:
        for key in ["chief_complaints", "present_illness", "admission_diagnosis", "discharge_diagnosis"]:
            val = admission.get(key)
            if val:
                texts.append(val)

    diagnoses = data.get("diagnoses", [])
    for d in diagnoses:
        if d.get("diagnosis_name"):
            texts.append(d["diagnosis_name"])

    combined_text = " ".join(texts).lower()

    # First check for explicitly documented NYHA class
    nyha_class = None
    nyha_match = re.search(r'nyha\s*(class)?\s*([iv]+)', combined_text)
    if nyha_match:
        class_str = nyha_match.group(2).lower()
        roman_to_class = {"i": "I", "ii": "II", "iii": "III", "iv": "IV"}
        nyha_class = roman_to_class.get(class_str)

    # If no explicit NYHA class, determine from symptom descriptions
    if nyha_class is None:
        # Check for symptoms at rest (Class IV)
        # Note: "at rest" alone can mean "comfortable at rest", so we check specifically
        # for symptoms occurring at rest
        rest_symptoms = any(
            kw in combined_text for kw in [
                "symptoms at rest", "dyspnea at rest",
                "shortness of breath at rest", "unable to carry on any physical activity",
                "symptoms while resting",
                "symptomatic at rest", "breathless at rest", "discomfort at rest"
            ]
        )

        # Comfortable at rest but symptomatic with less than ordinary activity (Class III)
        less_than_ordinary = any(
            kw in combined_text for kw in [
                "less than ordinary", "marked limitation", "minimal activity",
                "slight exertion", "minimal exertion", "walking to the bathroom",
                "getting dressed", "basic activities", "basic things",
                "walking around the house", "activities of daily living",
                "walking across the room", "routine activities", "daily activities",
                "progressive dyspnea", "progressive exertional",
                "progressive shortness of breath", "with routine"
            ]
        )

        # Comfortable at rest, symptoms with ordinary activity (Class II)
        ordinary_activity = any(
            kw in combined_text for kw in [
                "ordinary activity", "slight limitation", "climbing stairs",
                "brisk walking", "moderate exertion"
            ]
        )

        # No limitation (Class I)
        no_limitation = any(
            kw in combined_text for kw in [
                "no limitation", "asymptomatic", "no symptoms"
            ]
        )

        comfortable_at_rest = any(
            kw in combined_text for kw in [
                "comfortable at rest", "resting comfortably"
            ]
        )

        # Additional symptom keywords suggesting functional limitation
        has_dyspnea = "dyspnea" in combined_text or "shortness of breath" in combined_text
        has_fatigue = any(kw in combined_text for kw in ["fatigue", "wiped out", "tired", "malaise"])
        has_exertional = "exertional" in combined_text or "with activity" in combined_text or "on exertion" in combined_text

        # Check for severe valve disease / hemodynamic compromise
        has_severe_disease = any(
            kw in combined_text for kw in [
                "severe regurgitation", "severe stenosis", "severe acute",
                "severe aortic regurgitation", "severe mitral regurgitation",
                "leaflet perforation", "perivalvular abscess", "periannular abscess"
            ]
        )

        if rest_symptoms and not comfortable_at_rest:
            nyha_class = "IV"
        elif less_than_ordinary or (has_dyspnea and has_exertional and has_severe_disease) or (comfortable_at_rest and has_dyspnea and has_fatigue and has_exertional):
            nyha_class = "III"
        elif ordinary_activity or (comfortable_at_rest and (has_dyspnea or has_fatigue)):
            nyha_class = "II"
        elif no_limitation:
            nyha_class = "I"
        else:
            # Default assessment based on available evidence
            if has_dyspnea and has_exertional and has_severe_disease:
                nyha_class = "III"
            elif has_dyspnea and has_fatigue and comfortable_at_rest:
                nyha_class = "III"
            elif has_dyspnea or has_fatigue:
                nyha_class = "II"
            else:
                nyha_class = "I"

    # Build class descriptions
    class_descriptions = {
        "I": "No limitation of physical activity. Ordinary physical activity does not cause undue fatigue, palpitation, or dyspnea.",
        "II": "Slight limitation of physical activity. Comfortable at rest, but ordinary physical activity results in fatigue, palpitation, or dyspnea.",
        "III": "Marked limitation of physical activity. Comfortable at rest, but less than ordinary physical activity causes fatigue, palpitation, or dyspnea.",
        "IV": "Unable to carry on any physical activity without discomfort. Symptoms of heart failure at rest. If any physical activity is undertaken, discomfort is increased."
    }

    # Collect supporting evidence
    supporting_evidence = []

    # BNP evidence
    bnp = data.get("bnp", {})
    if bnp:
        bnp_value = bnp.get("test_result", "N/A")
        bnp_unit = bnp.get("unit", "")
        bnp_flag = bnp.get("abnormal_flag", "")
        supporting_evidence.append(f"BNP: {bnp_value} {bnp_unit} (abnormal: {bnp_flag == 'H'})")

    # Echo evidence
    examinations = data.get("examinations", [])
    for exam in examinations:
        if exam.get("exam_conclusion"):
            supporting_evidence.append(f"{exam.get('exam_item_name', 'Exam')}: {exam['exam_conclusion']}")

    return {
        "nyha_class": nyha_class,
        "nyha_description": class_descriptions.get(nyha_class, "Unknown"),
        "supporting_evidence": supporting_evidence
    }


async def main():
    parser = argparse.ArgumentParser(description="NYHA Functional Classification Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(args.patient_id, manager)

        if not data:
            print(json.dumps({"error": f"No data found for patient {args.patient_id}"}))
            return

        # Determine NYHA class
        result = determine_nyha_class(data)

        # Output result
        output = {
            "patient_id": args.patient_id,
            "nyha_class": result["nyha_class"],
            "nyha_description": result["nyha_description"],
            "supporting_evidence": result["supporting_evidence"]
        }

        print(json.dumps(output, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())