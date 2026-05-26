#!/usr/bin/env python3
"""
Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation

Clinical decision rule to rule out subarachnoid hemorrhage in patients
presenting with new severe atraumatic headache peaking within 1 hour.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


def extract_age(data: dict) -> int:
    """Extract patient age from visit_inpatient or examination_report."""
    # Try visit_inpatient first
    for visit in data.get("visits", []):
        if visit.get("patient_age") is not None and visit.get("patient_age_unit") == "years":
            return int(visit["patient_age"])
    # Try examination_report
    for exam in data.get("exams", []):
        if exam.get("patient_age") is not None and exam.get("patient_age_unit") == "years":
            return int(exam["patient_age"])
    # Try calculating from birth_date
    from datetime import date
    birth_date = data.get("patient", {}).get("birth_date")
    if birth_date:
        bd = date.fromisoformat(str(birth_date))
        today = date.today()
        return today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
    return None


def check_neck_pain_or_stiffness(data: dict) -> bool:
    """Check for neck pain or stiffness in clinical notes."""
    keywords = ["neck pain", "neck stiffness", "nuchal rigidity", "nuchal stiffness", "stiff neck", "neck rigidity"]
    text_fields = []
    for adm in data.get("admissions", []):
        for field in ["chief_complaints", "present_illness", "physical_examination", "document_content"]:
            val = adm.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    for exam in data.get("exams", []):
        for field in ["medical_history", "exam_findings", "exam_conclusion", "intact_exam_report"]:
            val = exam.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    combined = " ".join(text_fields)
    for kw in keywords:
        if kw.lower() in combined:
            return True
    return False


def check_witnessed_loc(data: dict) -> bool:
    """Check for witnessed loss of consciousness in clinical notes."""
    keywords = ["witnessed loss of consciousness", "witnessed loc", "brief loss of consciousness",
                "brief loc", "lost consciousness", "loss of consciousness", "syncope",
                "witnessed brief loc"]
    text_fields = []
    for adm in data.get("admissions", []):
        for field in ["chief_complaints", "present_illness", "physical_examination", "document_content"]:
            val = adm.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    for exam in data.get("exams", []):
        for field in ["medical_history", "exam_findings", "exam_conclusion", "intact_exam_report"]:
            val = exam.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    combined = " ".join(text_fields)
    for kw in keywords:
        if kw.lower() in combined:
            return True
    return False


def check_onset_during_exertion(data: dict) -> bool:
    """Check if headache onset occurred during exertion."""
    keywords = ["during exertion", "with exertion", "during exercise", "while exercising",
                "during physical", "exertional", "onset during exertion"]
    text_fields = []
    for adm in data.get("admissions", []):
        for field in ["chief_complaints", "present_illness", "document_content"]:
            val = adm.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    for exam in data.get("exams", []):
        for field in ["medical_history", "intact_exam_report"]:
            val = exam.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    combined = " ".join(text_fields)
    for kw in keywords:
        if kw.lower() in combined:
            return True
    return False


def check_thunderclap_headache(data: dict) -> bool:
    """Check for thunderclap headache (instantly peaking pain)."""
    keywords = ["thunderclap", "worst headache", "instantly peaking", "sudden severe headache",
                "abrupt onset", "explosive headache", "worst headache of"]
    text_fields = []
    for adm in data.get("admissions", []):
        for field in ["chief_complaints", "present_illness", "document_content"]:
            val = adm.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    for exam in data.get("exams", []):
        for field in ["medical_history", "intact_exam_report"]:
            val = exam.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    combined = " ".join(text_fields)
    for kw in keywords:
        if kw.lower() in combined:
            return True
    return False


def check_limited_neck_flexion(data: dict) -> bool:
    """Check for limited neck flexion on examination."""
    keywords = ["limited neck flexion", "limited flexion", "painful limited flexion",
                "limited flexion on examination", "unable to flex", "difficulty flexing"]
    text_fields = []
    for adm in data.get("admissions", []):
        for field in ["physical_examination", "present_illness", "document_content",
                      "intact_physical_examination", "special_examination"]:
            val = adm.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    for exam in data.get("exams", []):
        for field in ["exam_findings", "intact_exam_report"]:
            val = exam.get(field, "")
            if val:
                text_fields.append(str(val).lower())
    combined = " ".join(text_fields)
    for kw in keywords:
        if kw.lower() in combined:
            return True
    return False


def calculate_ottawa_sah_rule(data: dict) -> dict:
    """Calculate the Ottawa SAH Rule score from patient data."""
    age = extract_age(data)
    neck_pain_or_stiffness = check_neck_pain_or_stiffness(data)
    witnessed_loc = check_witnessed_loc(data)
    onset_exertion = check_onset_during_exertion(data)
    thunderclap = check_thunderclap_headache(data)
    limited_neck_flexion = check_limited_neck_flexion(data)

    score = 0
    criteria = []

    if age is not None and age >= 40:
        score += 1
        criteria.append("Age ≥40 (age: {})".format(age))
    if neck_pain_or_stiffness:
        score += 1
        criteria.append("Neck pain or stiffness")
    if witnessed_loc:
        score += 1
        criteria.append("Witnessed loss of consciousness")
    if onset_exertion:
        score += 1
        criteria.append("Onset during exertion")
    if thunderclap:
        score += 1
        criteria.append("Thunderclap headache (instantly peaking pain)")
    if limited_neck_flexion:
        score += 1
        criteria.append("Limited neck flexion on examination")

    if score >= 1:
        interpretation = ("Positive - Subarachnoid hemorrhage cannot be ruled out. "
                         "Further evaluation (e.g., non-contrast CT head, lumbar puncture, CTA) is required.")
    else:
        interpretation = ("Negative - Subarachnoid hemorrhage may be ruled out. "
                         "The Ottawa SAH Rule was 100% sensitive for SAH in its validation.")

    return {
        "score": score,
        "criteria_met": criteria,
        "interpretation": interpretation,
        "details": {
            "age": age,
            "age_ge_40": age is not None and age >= 40,
            "neck_pain_or_stiffness": neck_pain_or_stiffness,
            "witnessed_loss_of_consciousness": witnessed_loc,
            "onset_during_exertion": onset_exertion,
            "thunderclap_headache": thunderclap,
            "limited_neck_flexion": limited_neck_flexion
        }
    }


async def main(patient_id: str):
    """Main function to query EHR and calculate Ottawa SAH Rule."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient data from EHR
    sql_query = f"""
    SELECT jsonb_build_object(
        'patient', (row_to_json(p)::jsonb - 'is_valid' - 'create_time' - 'update_time' - 'medical_institution_code' - 'campus_name'),
        'visits', (
            SELECT COALESCE(jsonb_agg(row_to_json(v)::jsonb - 'is_valid' - 'create_time' - 'update_time' - 'medical_institution_code' - 'campus_name'), '[]'::jsonb)
            FROM visit_inpatient v
            WHERE v.patient_id = p.patient_id
        ),
        'admissions', (
            SELECT COALESCE(jsonb_agg(row_to_json(a)::jsonb - 'is_valid' - 'create_time' - 'update_time' - 'medical_institution_code' - 'campus_name'), '[]'::jsonb)
            FROM admission_record a
            WHERE a.patient_id = p.patient_id
        ),
        'exams', (
            SELECT COALESCE(jsonb_agg(row_to_json(e)::jsonb - 'is_valid' - 'create_time' - 'update_time' - 'medical_institution_code' - 'campus_name'), '[]'::jsonb)
            FROM examination_report e
            WHERE e.patient_id = p.patient_id
        ),
        'vitals', (
            SELECT COALESCE(jsonb_agg(row_to_json(vs)::jsonb - 'is_valid' - 'create_time' - 'update_time' - 'medical_institution_code' - 'campus_name'), '[]'::jsonb)
            FROM vital_signs vs
            WHERE vs.patient_id = p.patient_id
        ),
        'labs', (
            SELECT COALESCE(jsonb_agg(row_to_json(l)::jsonb - 'is_valid' - 'create_time' - 'update_time' - 'medical_institution_code' - 'campus_name'), '[]'::jsonb)
            FROM laboratory_result l
            WHERE l.patient_id = p.patient_id
        )
    )
    FROM patient_information p
    WHERE p.patient_id = '{patient_id}';
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    # Parse the result - MCP returns a string with nested JSON
    data = None
    try:
        # Step 1: The result from MCP is a string representation of JSON
        if isinstance(result, str):
            parsed = json.loads(result)
        elif isinstance(result, list):
            parsed = result
        elif isinstance(result, dict):
            parsed = result
        else:
            parsed = json.loads(str(result))

        # Step 2: Navigate the structure: [{"sql_id": 0, "result": [{"jsonb_build_object": "..."}]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first_row = parsed[0]
            if isinstance(first_row, dict) and "result" in first_row:
                inner_list = first_row["result"]
                if isinstance(inner_list, list) and len(inner_list) > 0:
                    inner_row = inner_list[0]
                    if isinstance(inner_row, dict) and "jsonb_build_object" in inner_row:
                        obj = inner_row["jsonb_build_object"]
                        # jsonb_build_object value is a JSON string that needs another parse
                        if isinstance(obj, str):
                            data = json.loads(obj)
                        else:
                            data = obj
                    else:
                        data = inner_row
                else:
                    data = inner_list
            elif isinstance(first_row, dict) and "jsonb_build_object" in first_row:
                obj = first_row["jsonb_build_object"]
                if isinstance(obj, str):
                    data = json.loads(obj)
                else:
                    data = obj
            else:
                data = first_row
        elif isinstance(parsed, dict):
            if "result" in parsed:
                inner_list = parsed["result"]
                if isinstance(inner_list, list) and len(inner_list) > 0:
                    inner_row = inner_list[0]
                    if isinstance(inner_row, dict) and "jsonb_build_object" in inner_row:
                        obj = inner_row["jsonb_build_object"]
                        if isinstance(obj, str):
                            data = json.loads(obj)
                        else:
                            data = obj
                    else:
                        data = inner_row
            elif "jsonb_build_object" in parsed:
                obj = parsed["jsonb_build_object"]
                if isinstance(obj, str):
                    data = json.loads(obj)
                else:
                    data = obj
            else:
                data = parsed
    except (json.JSONDecodeError, KeyError, TypeError, IndexError) as e:
        print(f"Error parsing result: {e}")
        print(f"Raw result type: {type(result)}")
        print(f"Raw result preview: {str(result)[:500]}")
        sys.exit(1)

    if data is None:
        print("Error: Could not parse patient data")
        sys.exit(1)

    # Calculate Ottawa SAH Rule
    ottawa_result = calculate_ottawa_sah_rule(data)

    # Output results
    print("=" * 70)
    print("Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print(f"Patient Name: {data.get('patient', {}).get('patient_name', 'N/A')}")
    print("-" * 70)
    print("Criteria Assessment:")
    for key, label in [
        ("age_ge_40", "Age ≥40"),
        ("neck_pain_or_stiffness", "Neck pain or stiffness"),
        ("witnessed_loss_of_consciousness", "Witnessed loss of consciousness"),
        ("onset_during_exertion", "Onset during exertion"),
        ("thunderclap_headache", "Thunderclap headache (instantly peaking)"),
        ("limited_neck_flexion", "Limited neck flexion on examination"),
    ]:
        val = ottawa_result["details"].get(key, False)
        marker = "[YES]" if val else "[NO]"
        if key == "age_ge_40" and ottawa_result["details"].get("age") is not None:
            label_str = f"{label} (age: {ottawa_result['details']['age']})"
        else:
            label_str = label
        print(f"  {marker} {label_str}")
    print("-" * 70)
    print(f"Score: {ottawa_result['score']} out of 6")
    print(f"Criteria Met: {', '.join(ottawa_result['criteria_met']) if ottawa_result['criteria_met'] else 'None'}")
    print("-" * 70)
    print(f"Interpretation: {ottawa_result['interpretation']}")
    print("=" * 70)

    await manager.cleanup()

    return ottawa_result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
