#!/usr/bin/env python3
"""
HAT (Hemorrhage After Thrombolysis) Score for Predicting Post-tPA Hemorrhage

Calculates the HAT score based on:
1. History of Diabetes OR Initial Glucose >200 mg/dL
2. Pre-tPA NIHSS
3. Easily visible hypodensity on initial Head CT
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse SQL result from MCPManager into a list of row dicts."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # Handle format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            elif rows is None:
                return []
            else:
                # Could be a string like "Query executed successfully. No results returned."
                return []
        return parsed
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all required patient data from the EHR database."""
    data = {
        "diabetes_history": False,
        "glucose_value": None,
        "nihss_score": None,
        "ct_hypodensity": None,  # Will be: None, "less_than_third", "third_or_more"
        "ct_findings": "",
        "ct_conclusion": ""
    }

    # 1. Query diabetes diagnosis
    diabetes_query = f"""
    SELECT diagnosis_name FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    AND (LOWER(diagnosis_name) LIKE '%diabetes%' OR LOWER(diagnosis_name) LIKE '%diabetic%'
         OR LOWER(diagnosis_name) LIKE '%dm2%' OR LOWER(diagnosis_name) LIKE '%dm1%'
         OR LOWER(diagnosis_name) LIKE '%type 2 diabetes%' OR LOWER(diagnosis_name) LIKE '%type 1 diabetes%'
         OR LOWER(diagnosis_name) LIKE '%hyperglycemia%')
    AND (is_valid IS NULL OR is_valid = true);
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diabetes_query}
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0:
        data["diabetes_history"] = True

    # 2. Query glucose level
    glucose_query = f"""
    SELECT test_item_name, test_result, unit FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    AND (LOWER(test_item_name) LIKE '%glucose%' OR LOWER(test_item_name) LIKE '%glu%'
         OR LOWER(test_item_name) LIKE '%blood sugar%' OR LOWER(test_item_name) LIKE '%血糖%')
    AND (is_valid IS NULL OR is_valid = true)
    ORDER BY report_time DESC LIMIT 5;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": glucose_query}
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0:
        for row in rows:
            try:
                val = row.get("test_result") if isinstance(row, dict) else row[1]
                glucose_val = float(val)
                data["glucose_value"] = glucose_val
                break
            except (ValueError, TypeError, IndexError):
                continue

    # 3. Query NIHSS from examination reports
    nihss_query = f"""
    SELECT exam_item_name, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    AND (LOWER(exam_item_name) LIKE '%nihss%' OR LOWER(exam_item_name) LIKE '%nih%'
         OR LOWER(exam_findings) LIKE '%nihss%' OR LOWER(exam_conclusion) LIKE '%nihss%'
         OR LOWER(intact_exam_report) LIKE '%nihss%' OR LOWER(exam_item_name) LIKE '%stroke scale%')
    AND (is_valid IS NULL OR is_valid = true)
    ORDER BY report_time DESC LIMIT 5;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": nihss_query}
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0:
        for row in rows:
            if isinstance(row, dict):
                text = (row.get("exam_findings", "") or "") + " " + (row.get("exam_conclusion", "") or "") + " " + (row.get("intact_exam_report", "") or "")
            else:
                text = str(row)
            nihss_match = re.search(r'NIHSS\s*(?:score|)?\s*(?::|=|is|of)?\s*(\d+)', text, re.IGNORECASE)
            if nihss_match:
                data["nihss_score"] = int(nihss_match.group(1))
                break

    # If NIHSS not found, try admission_record
    if data["nihss_score"] is None:
        nihss_admit_query = f"""
        SELECT physical_examination, document_content, accessory_examination
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        AND (is_valid IS NULL OR is_valid = true)
        ORDER BY admission_time DESC LIMIT 3;
        """
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": nihss_admit_query}
        )
        rows = parse_sql_result(result)
        if rows and len(rows) > 0:
            for row in rows:
                if isinstance(row, dict):
                    text = (row.get("physical_examination", "") or "") + " " + (row.get("document_content", "") or "") + " " + (row.get("accessory_examination", "") or "")
                else:
                    text = str(row)
                nihss_match = re.search(r'NIHSS\s*(?:score|)?\s*(?::|=|is|of)?\s*(\d+)', text, re.IGNORECASE)
                if nihss_match:
                    data["nihss_score"] = int(nihss_match.group(1))
                    break

    # 4. Query Head CT findings
    ct_query = f"""
    SELECT exam_item_name, exam_findings, exam_conclusion, radiology_note, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    AND (LOWER(exam_item_name) LIKE '%head ct%' OR LOWER(exam_item_name) LIKE '%ct head%'
         OR LOWER(exam_item_name) LIKE '%ct brain%' OR LOWER(exam_item_name) LIKE '%non-contrast%'
         OR LOWER(exam_item_name) LIKE '%ncct%' OR LOWER(exam_item_name) LIKE '%head without%'
         OR LOWER(exam_item_name) LIKE '%head without contrast%')
    AND (is_valid IS NULL OR is_valid = true)
    ORDER BY report_time DESC LIMIT 5;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ct_query}
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0:
        row = rows[0]
        if isinstance(row, dict):
            findings = (row.get("exam_findings", "") or "") + " " + (row.get("exam_conclusion", "") or "") + " " + (row.get("radiology_note", "") or "") + " " + (row.get("intact_exam_report", "") or "")
            data["ct_conclusion"] = row.get("exam_conclusion", "") or ""
        else:
            findings = str(row)
            data["ct_conclusion"] = ""

        data["ct_findings"] = findings
        text_lower = findings.lower()

        # Check for easily visible hypodensity and extent
        has_hypodensity = False
        hypodensity_keywords = ["hypodensity", "hypoattenuation", "low attenuation", "dark", "decreased attenuation"]
        for kw in hypodensity_keywords:
            if kw in text_lower:
                has_hypodensity = True
                break

        # Check for subtle descriptors - these indicate NOT easily visible
        subtle_keywords = ["subtle", "minimal", "mild", "early ischemic change", "loss of gray-white differentiation"]
        is_subtle = any(kw in text_lower for kw in subtle_keywords)

        # Check for extent descriptors
        extensive_keywords = ["greater than one-third", ">1/3", "≥1/3", "extensive", "large territory", "massive"]
        less_than_third_keywords = ["less than one-third", "<1/3", "≤1/3", "not extensive", "limited", "small"]

        if has_hypodensity and not is_subtle:
            # Easily visible hypodensity
            is_extensive = any(kw in text_lower for kw in extensive_keywords)
            is_limited = any(kw in text_lower for kw in less_than_third_keywords)

            if is_extensive:
                data["ct_hypodensity"] = "third_or_more"
            elif is_limited:
                data["ct_hypodensity"] = "less_than_third"
            else:
                data["ct_hypodensity"] = "less_than_third"
        else:
            # No easily visible hypodensity (subtle changes only, or no hypodensity mentioned)
            data["ct_hypodensity"] = None

    return data


def calculate_hat_score(diabetes_or_high_glucose: bool, nihss: int, ct_hypodensity) -> dict:
    """
    Calculate the HAT Score.
    """
    score_components = {}

    # Component 1: Diabetes OR Glucose >200 mg/dL
    if diabetes_or_high_glucose:
        score_components["diabetes_or_high_glucose"] = 1
    else:
        score_components["diabetes_or_high_glucose"] = 0

    # Component 2: Pre-tPA NIHSS
    if nihss >= 20:
        score_components["nihss"] = 2
    elif 15 <= nihss <= 20:
        score_components["nihss"] = 1
    else:
        score_components["nihss"] = 0

    # Component 3: Easily visible hypodensity on initial Head CT
    if ct_hypodensity == "third_or_more":
        score_components["ct_hypodensity"] = 2
    elif ct_hypodensity == "less_than_third":
        score_components["ct_hypodensity"] = 1
    else:
        score_components["ct_hypodensity"] = 0

    total_score = sum(score_components.values())

    # Interpretation
    symptomatic_ich_risk = ""
    fatal_ich_risk = ""
    risk_category = ""

    if total_score == 0:
        symptomatic_ich_risk = "~2%"
        fatal_ich_risk = "~0%"
        risk_category = "Low"
    elif total_score == 1:
        symptomatic_ich_risk = "~4-5%"
        fatal_ich_risk = "~1%"
        risk_category = "Low"
    elif total_score == 2:
        symptomatic_ich_risk = "~8-10%"
        fatal_ich_risk = "~2-3%"
        risk_category = "Moderate"
    elif total_score == 3:
        symptomatic_ich_risk = "~13-15%"
        fatal_ich_risk = "~5-6%"
        risk_category = "High"
    elif total_score >= 4:
        symptomatic_ich_risk = "~20-30%+"
        fatal_ich_risk = "~10%+"
        risk_category = "High"

    return {
        "hat_score": total_score,
        "score_components": score_components,
        "symptomatic_ich_risk": symptomatic_ich_risk,
        "fatal_ich_risk": fatal_ich_risk,
        "risk_category": risk_category
    }


def compute_nihss_from_exam(physical_exam: str) -> int:
    """
    Attempt to compute NIHSS from physical exam description.
    Best-effort estimation based on typical clinical descriptions.
    """
    nihss = 0
    text = physical_exam.lower()

    # 1a. Level of Consciousness
    if "alert" in text and "follows commands" in text:
        nihss += 0
    elif "not alert" in text or "obtunded" in text or "stuporous" in text:
        nihss += 2

    # 1b. LOC Questions - aphasia assessment
    if "aphasia" in text:
        if "severe" in text or "global" in text or "no speech" in text:
            nihss += 2
        elif "mild-to-moderate" in text or "moderate" in text:
            nihss += 1  # at least mild impairment of communication
        elif "mild" in text or "expressive" in text or "word-finding" in text:
            nihss += 1
        else:
            nihss += 1  # default mild if aphasia mentioned

    # 1c. LOC Commands - assume 0 if following commands

    # 2. Best Gaze - default 0 if not mentioned

    # 3. Visual Fields - assume full if not mentioned

    # 4. Facial Palsy
    if "facial weakness" in text or "face droop" in text:
        if "complete" in text or "total" in text:
            nihss += 3
        elif "lower facial" in text:
            nihss += 2
        elif "minor" in text or "slight" in text:
            nihss += 1
        else:
            nihss += 2

    # 5a. Motor Arm (right) - assuming right is affected based on description
    arm_affected = True
    if "arm" in text:
        if "no movement" in text or "0/5" in text:
            nihss += 4
        elif "barely" in text and "gravity" in text:
            nihss += 3  # some effort against gravity but can't sustain
        elif "3/5" in text or "against gravity" in text:
            nihss += 3
        elif "1/5" in text or "2/5" in text:
            nihss += 3
        elif "drift" in text:
            nihss += 1
        elif "4/5" in text:
            nihss += 1

    # 5b. Motor Arm (left) - assume 0 if not mentioned

    # 6a. Motor Leg (right)
    if "leg" in text or "lower extremity" in text:
        if "drift" in text and ("leg" in text or "lower" in text):
            nihss += 1
        elif "4/5" in text:
            nihss += 1
        elif "3/5" in text:
            nihss += 3
        elif "mild weakness" in text:
            nihss += 1

    # 9. Best Language
    if "aphasia" in text:
        if "severe" in text or "global" in text:
            nihss += 3
        elif "moderate" in text:
            nihss += 2
        elif "mild" in text or "word-finding" in text:
            nihss += 1
        else:
            nihss += 1

    # 10. Dysarthria
    if "dysarthria" in text:
        if "severe" in text:
            nihss += 2
        else:
            nihss += 1

    return nihss


async def main(patient_id: str, nihss_override: int = None):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Determine diabetes or high glucose
        diabetes_or_high_glucose = data["diabetes_history"] or (data["glucose_value"] is not None and data["glucose_value"] > 200)

        # Determine NIHSS (use override if provided)
        if nihss_override is not None:
            nihss = nihss_override
        else:
            nihss = data["nihss_score"]
        if nihss is None:
            # Try to compute from admission physical exam
            exam_query = f"""
            SELECT physical_examination FROM admission_record
            WHERE patient_id = '{patient_id}'
            AND (is_valid IS NULL OR is_valid = true)
            ORDER BY admission_time DESC LIMIT 1;
            """
            result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={"query": exam_query}
            )
            rows = parse_sql_result(result)
            if rows and len(rows) > 0:
                row = rows[0]
                physical_exam = row.get("physical_examination", "") if isinstance(row, dict) else str(row)
                nihss = compute_nihss_from_exam(physical_exam)
            else:
                nihss = 0

        # Calculate HAT Score
        result = calculate_hat_score(
            diabetes_or_high_glucose=diabetes_or_high_glucose,
            nihss=nihss,
            ct_hypodensity=data["ct_hypodensity"]
        )

        # Print results
        print("=" * 60)
        print("HAT (Hemorrhage After Thrombolysis) Score")
        print("=" * 60)
        print()
        print("Patient Data:")
        print(f"  Diabetes History: {'Yes' if data['diabetes_history'] else 'No'}")
        glucose_str = f"{data['glucose_value']} mg/dL" if data['glucose_value'] is not None else "Not available"
        print(f"  Glucose Level: {glucose_str}")
        print(f"  Pre-tPA NIHSS: {nihss}")
        ct_desc = 'No easily visible hypodensity' if data['ct_hypodensity'] is None else data['ct_hypodensity']
        print(f"  CT Hypodensity: {ct_desc}")
        print()
        print("Score Components:")
        print(f"  Diabetes OR Glucose >200 mg/dL: {result['score_components']['diabetes_or_high_glucose']} point(s)")
        nihss_range = f'<15' if nihss < 15 else ('15-20' if nihss <= 20 else '>=20')
        print(f"  NIHSS ({nihss}, range {nihss_range}): {result['score_components']['nihss']} point(s)")
        print(f"  CT Hypodensity ({ct_desc}): {result['score_components']['ct_hypodensity']} point(s)")
        print()
        print(f"Total HAT Score: {result['hat_score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Symptomatic ICH Risk: {result['symptomatic_ich_risk']}")
        print(f"Fatal ICH Risk: {result['fatal_ich_risk']}")
        print()
        if result['risk_category'] == 'Low':
            print("Recommendation: Standard monitoring post-tPA.")
        elif result['risk_category'] == 'Moderate':
            print("Recommendation: Enhanced monitoring, more frequent neuro checks.")
        elif result['risk_category'] == 'High':
            print("Recommendation: Intensive monitoring, consider neuro-ICU, aggressive BP control.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HAT Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--nihss", type=int, default=None, help="Pre-tPA NIHSS value (overrides EHR-derived value)")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id, args.nihss))
