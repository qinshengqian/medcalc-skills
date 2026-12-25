#!/usr/bin/env python3
"""
Centor Score (Modified/McIsaac) for Strep Pharyngitis Calculator

Calculates the modified Centor (McIsaac) score to estimate the probability
of group A streptococcal pharyngitis.
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


def parse_sql_results(sql_result) -> list:
    """Parse SQL results from the MCP executor into a list of row dicts."""
    if isinstance(sql_result, str):
        try:
            parsed = json.loads(sql_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(sql_result, dict):
        if 'result' in sql_result:
            result_val = sql_result['result']
            if isinstance(result_val, str):
                return []
            if isinstance(result_val, list):
                return result_val
        parsed = [sql_result]
    elif isinstance(sql_result, list):
        parsed = sql_result
    else:
        return []

    # Unwrap the SQL result structure: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if 'result' in parsed[0]:
            result_val = parsed[0]['result']
            if isinstance(result_val, str):
                return []
            if isinstance(result_val, list):
                return result_val
        else:
            return parsed
    return parsed if isinstance(parsed, list) else []


def calculate_age(birth_date_str: str) -> int:
    """Calculate age from birth date string."""
    if not birth_date_str:
        return None
    birth_date = datetime.strptime(str(birth_date_str), "%Y-%m-%d")
    today = datetime.now()
    age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
    return age


def calculate_centor_score(patient_info, vitals, exams, age_override=None) -> dict:
    """
    Calculate the modified Centor (McIsaac) score.

    Criteria (each worth 1 point unless noted):
    1. Fever > 38°C (100.4°F)
    2. Absence of cough
    3. Swollen and tender anterior cervical lymph nodes
    4. Tonsillar exudate or swelling
    5. Age modifier:
       - Age 3-14: +1
       - Age 15-44: 0
       - Age ≥ 45: -1
    """
    score = 0
    details = {}

    # Determine age
    age = age_override
    if not age and patient_info:
        birth_date = patient_info[0].get("birth_date")
        if birth_date:
            age = calculate_age(str(birth_date))
    details["age"] = age

    # Check for fever > 38°C
    has_fever = False
    for v in vitals:
        temp_str = v.get("temperature", "")
        try:
            temp = float(temp_str)
            if temp > 38.0:
                has_fever = True
                break
        except (ValueError, TypeError):
            pass
    details["fever_gt_38"] = has_fever
    if has_fever:
        score += 1

    # Parse examination findings
    has_cough = None
    has_tonsillar_exudate = False
    has_lymphadenopathy = False
    combined_text = ""

    for exam in exams:
        findings = (exam.get("exam_findings", "") or "").lower()
        history = (exam.get("medical_history", "") or "").lower()
        combined_text += " " + findings + " " + history

    combined_text = combined_text.strip()

    # Check for absence of cough
    if "denies cough" in combined_text or "no cough" in combined_text or "absence of cough" in combined_text:
        has_cough = False
    elif "cough" in combined_text:
        words = combined_text.split()
        for i, w in enumerate(words):
            if "cough" in w:
                preceding = " ".join(words[max(0, i-3):i])
                if any(neg in preceding for neg in ["no", "denies", "without", "absent", "negative"]):
                    has_cough = False
                else:
                    if has_cough is None:
                        has_cough = True

    no_cough = has_cough is False
    details["absence_of_cough"] = no_cough
    if no_cough:
        score += 1

    # Check for tonsillar exudate or swelling
    if ("exudate" in combined_text or "tonsillar swelling" in combined_text or
        ("tonsils" in combined_text and ("enlarg" in combined_text or "swell" in combined_text or "exudate" in combined_text))):
        has_tonsillar_exudate = True
    details["tonsillar_exudate_or_swelling"] = has_tonsillar_exudate
    if has_tonsillar_exudate:
        score += 1

    # Check for anterior cervical lymphadenopathy
    if ("anterior cervical" in combined_text or "cervical lymph" in combined_text) and (
        "tender" in combined_text or "swollen" in combined_text or "enlarg" in combined_text or "lymphadenopathy" in combined_text):
        has_lymphadenopathy = True
    details["tender_anterior_cervical_lymphadenopathy"] = has_lymphadenopathy
    if has_lymphadenopathy:
        score += 1

    # Age modifier
    if age is not None:
        if 3 <= age <= 14:
            age_points = 1
        elif 15 <= age <= 44:
            age_points = 0
        elif age >= 45:
            age_points = -1
        else:
            age_points = 0
        score += age_points
        details["age_points"] = age_points
    else:
        details["age_points"] = None

    details["total_score"] = score

    # Interpretation
    interpretation = interpret_score(score)
    details["interpretation"] = interpretation

    return details


def interpret_score(score: int) -> dict:
    """Provide interpretation and management recommendation based on the score."""
    if score <= 0:
        return {
            "probability": "1-2.5%",
            "risk_level": "Very Low",
            "recommendation": "No testing or antibiotics indicated; offer supportive care only."
        }
    elif score == 1:
        return {
            "probability": "5-10%",
            "risk_level": "Low",
            "recommendation": "Consider rapid antigen testing; no empiric antibiotics. Supportive care if test negative."
        }
    elif score == 2:
        return {
            "probability": "11-17%",
            "risk_level": "Low to Intermediate",
            "recommendation": "Obtain rapid antigen detection test (RADT) ± throat culture; treat only if positive."
        }
    elif score == 3:
        return {
            "probability": "28-35%",
            "risk_level": "Intermediate",
            "recommendation": "Obtain RADT ± throat culture; treat if positive. Consider empiric therapy if testing unavailable."
        }
    elif score == 4:
        return {
            "probability": "51-53%",
            "risk_level": "Intermediate to High",
            "recommendation": "Obtain RADT; consider empiric antibiotic therapy or treat if test positive."
        }
    else:  # score >= 5
        return {
            "probability": "52-63%",
            "risk_level": "High",
            "recommendation": "Consider empiric antibiotic therapy, or test and treat if positive."
        }


async def main(patient_id: str, age_override: int = None):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient demographics
        sql_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        patient_info = parse_sql_results(sql_result)

        # Fetch vital signs (temperature)
        sql_result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, measure_time, temperature FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 5"
            }
        )
        vitals = parse_sql_results(sql_result2)

        # Fetch examination reports
        sql_result3 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, exam_item_name, exam_findings, exam_conclusion, medical_history FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY report_time DESC LIMIT 5"
            }
        )
        exams = parse_sql_results(sql_result3)

        # Calculate Centor score
        result = calculate_centor_score(patient_info, vitals, exams, age_override=age_override)

        # Display results
        print("=" * 60)
        print("Centor Score (Modified/McIsaac) for Strep Pharyngitis")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Criteria Assessment:")
        print(f"  Fever > 38°C:                              {'Yes (+1)' if result['fever_gt_38'] else 'No (+0)'}")
        print(f"  Absence of cough:                          {'Yes (+1)' if result['absence_of_cough'] else 'No (+0)'}")
        print(f"  Tonsillar exudate/swelling:                {'Yes (+1)' if result['tonsillar_exudate_or_swelling'] else 'No (+0)'}")
        print(f"  Tender anterior cervical lymphadenopathy:   {'Yes (+1)' if result['tender_anterior_cervical_lymphadenopathy'] else 'No (+0)'}")
        age_pts = result.get('age_points')
        age_pts_display = f'{age_pts:+d}' if isinstance(age_pts, int) else 'N/A'
        print(f"  Age points:                                {age_pts_display} (Age: {result.get('age', 'N/A')})")
        print()
        print(f"TOTAL CENTOR SCORE: {result['total_score']}")
        print()
        interp = result['interpretation']
        print("Interpretation:")
        print(f"  Estimated GAS Probability: {interp['probability']}")
        print(f"  Risk Level: {interp['risk_level']}")
        print(f"  Recommendation: {interp['recommendation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Centor Score (Modified/McIsaac) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--age", type=int, default=None, help="Override patient age (if not available in EHR)")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id, args.age))