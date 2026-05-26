#!/usr/bin/env python3
"""
FeverPAIN Score for Strep Pharyngitis Calculator

Calculates the FeverPAIN clinical prediction score for streptococcal
pharyngitis based on patient EHR data.

FeverPAIN Criteria (each scores 1 point, range 0-5):
  F - Fever in last 24 hours
  P - Purulent tonsils
  A - Attend rapidly (within 3 days)
  I - Inflamed pharynx
  N - No cough or cold symptoms
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


def parse_mcp_result(raw):
    """Parse MCP SQL query results into a list of record dicts."""
    if isinstance(raw, str):
        data = json.loads(raw)
    else:
        data = raw
    # If it's a list with sql_id/result structure
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    # If it's a dict with result key
    if isinstance(data, dict) and "result" in data:
        return data["result"]
    return data if isinstance(data, list) else [data]


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch vital signs (temperature)
    temp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT temperature, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND temperature IS NOT NULL
                ORDER BY measure_time DESC
                LIMIT 10
            """
        }
    )

    # Fetch examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_findings, exam_conclusion, medical_history,
                       clinic_diag_name, exam_time
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                ORDER BY exam_time DESC
                LIMIT 10
            """
        }
    )

    # Fetch diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                  AND is_valid = true
                ORDER BY diagnosis_time DESC
                LIMIT 10
            """
        }
    )

    # Fetch admission record for chief complaints and present illness
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT chief_complaints, present_illness
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                LIMIT 1
            """
        }
    )

    await manager.cleanup()

    temp_data = parse_mcp_result(temp_result)
    exam_data = parse_mcp_result(exam_result)
    diag_data = parse_mcp_result(diag_result)
    admit_data = parse_mcp_result(admit_result)

    return {
        "vital_signs": temp_data if isinstance(temp_data, list) else [],
        "examination": exam_data if isinstance(exam_data, list) else [],
        "diagnostics": diag_data if isinstance(diag_data, list) else [],
        "admission": admit_data if isinstance(admit_data, list) else [],
    }


def assess_fever_last_24h(data: dict) -> int:
    """
    Assess whether the patient had fever (>38°C) in the last 24 hours.
    Check vital signs temperature and medical history for fever reports.
    """
    # Check vital signs for current/recent temperature
    vs_records = data.get("vital_signs", [])
    for record in vs_records:
        temp_str = record.get("temperature", "")
        if temp_str:
            try:
                temp_val = float(temp_str)
                if temp_val >= 38.0:
                    return 1
            except (ValueError, TypeError):
                pass

    # Check medical history for fever mentions
    exam_records = data.get("examination", [])
    for record in exam_records:
        history = record.get("medical_history", "") or ""
        findings = record.get("exam_findings", "") or ""
        combined = (history + " " + findings).lower()

        # Look for fever mentions with temperatures
        fever_patterns = [
            r"fever.*?\d+\.?\d*.*?c",
            r"tmax\s*\d+\.?\d*",
            r"temperature.*?\d+\.?\d*",
            r"fever",
        ]
        for pattern in fever_patterns:
            matches = re.findall(pattern, combined)
            if matches:
                # Try to extract temperature value
                temp_matches = re.findall(r'(\d+\.?\d*)\s*°?c', combined)
                for tm in temp_matches:
                    try:
                        if float(tm) >= 38.0:
                            return 1
                    except ValueError:
                        pass
                # If fever mentioned but no specific temp, still score
                if "fever" in combined:
                    return 1

    return 0


def assess_purulent_tonsils(data: dict) -> int:
    """
    Assess whether purulent tonsils or white exudates are present.
    Look for exudates, purulent discharge on tonsils in exam findings.
    """
    exam_records = data.get("examination", [])
    for record in exam_records:
        findings = record.get("exam_findings", "") or ""
        conclusion = record.get("exam_conclusion", "") or ""
        combined = (findings + " " + conclusion).lower()

        purulent_keywords = [
            "exudate", "exudates", "purulent", "white patch",
            "white spots", "white exudate", "patchy white",
            "tonsillar exudate", "pus", "pustule"
        ]
        for keyword in purulent_keywords:
            if keyword in combined:
                return 1

    return 0


def assess_attend_rapidly(data: dict) -> int:
    """
    Assess whether the patient sought care within 3 days of symptom onset.
    Look for duration of symptoms in admission record, medical history, or exam findings.
    """
    # Collect all text sources that might contain symptom duration
    text_sources = []

    # Check admission record (chief complaints, present illness)
    admit_records = data.get("admission", [])
    for record in admit_records:
        chief = record.get("chief_complaints", "") or ""
        pi = record.get("present_illness", "") or ""
        text_sources.append(chief + " " + pi)

    # Check examination records
    exam_records = data.get("examination", [])
    for record in exam_records:
        history = record.get("medical_history", "") or ""
        findings = record.get("exam_findings", "") or ""
        conclusion = record.get("exam_conclusion", "") or ""
        clinic_diag = record.get("clinic_diag_name", "") or ""
        text_sources.append(history + " " + findings + " " + conclusion + " " + clinic_diag)

    for text in text_sources:
        combined = text.lower()

        # Look for duration patterns indicating symptom onset within 3 days
        duration_patterns = [
            r"(\d+)\s*day",           # "2 days", "1 day"
            r"(\d+)\s*hr",            # hours
            r"onset.*?(\d+)\s*day",
            r"duration.*?(\d+)\s*day",
            r"x\s*(\d+)\s*day",
            r"for\s+(\d+)\s*day",     # "for 2 days"
        ]

        for pattern in duration_patterns:
            matches = re.findall(pattern, combined)
            for match in matches:
                try:
                    num = int(match)
                    # If duration is <= 3 days, patient attended rapidly
                    if 0 < num <= 3:
                        return 1
                    elif num > 3:
                        return 0
                except ValueError:
                    pass

        # Also check for hour-based durations
        hour_patterns = [r"(\d+)\s*hour"]
        for pattern in hour_patterns:
            matches = re.findall(pattern, combined)
            for match in matches:
                try:
                    num = int(match)
                    if num <= 72:  # 3 days = 72 hours
                        return 1
                except ValueError:
                    pass

    return 0


def assess_inflamed_pharynx(data: dict) -> int:
    """
    Assess whether the pharynx is inflamed (erythematous).
    Look for pharyngeal erythema, redness, inflammation in exam findings.
    """
    exam_records = data.get("examination", [])
    for record in exam_records:
        findings = record.get("exam_findings", "") or ""
        conclusion = record.get("exam_conclusion", "") or ""
        combined = (findings + " " + conclusion).lower()

        inflammation_keywords = [
            "erythema", "erythematous", "inflamed", "inflammation",
            "redness", "pharyngeal red", "oropharyngeal erythema",
            "pharyngitis", "diffuse red", "injected"
        ]
        for keyword in inflammation_keywords:
            if keyword in combined:
                return 1

    return 0


def assess_no_cough_cold(data: dict) -> int:
    """
    Assess whether the patient has NO cough or cold symptoms.
    Look for explicit denial of cough/cold or absence of these symptoms.
    Score 1 if NO cough and NO cold symptoms are present.
    """
    exam_records = data.get("examination", [])
    has_cough = False
    has_cold = False

    for record in exam_records:
        history = record.get("medical_history", "") or ""
        findings = record.get("exam_findings", "") or ""
        conclusion = record.get("exam_conclusion", "") or ""
        combined = (history + " " + findings + " " + conclusion).lower()

        # Check for presence of cough (but not denial)
        if re.search(r'\bcough\b', combined):
            # Check if it's a denial
            if re.search(r'denies\s*cough|no\s*cough|without\s*cough|absence\s*of\s*cough', combined):
                has_cough = False
            else:
                has_cough = True

        # Check for presence of cold/rhinorrhea/coryza
        cold_terms = ["rhinorrhea", "runny nose", "coryza", "nasal congestion", "cold symptoms"]
        for term in cold_terms:
            if term in combined:
                # Check if it's a denial
                if re.search(f'denies.*{term}|no\\s+{term}|without\\s+{term}|absence\\s+of\\s+{term}', combined):
                    has_cold = False
                else:
                    has_cold = True

        # Check for explicit denial patterns for rhinorrhea
        if re.search(r'denies\s*(cough|rhinorrhea|cold|runny nose)', combined):
            pass  # Denials already handled

        # Check for "no" prefix patterns
        if re.search(r'no\s+(cough|rhinorrhea|runny nose|cold)', combined):
            pass  # Already handled

        # Check for "without" in exam findings (e.g., "without rhinorrhea")
        if re.search(r'without\s+(cough|rhinorrhea|runny nose|cold|congestion)', combined):
            pass  # Already handled

    # Score 1 only if both cough and cold symptoms are absent
    if not has_cough and not has_cold:
        return 1
    return 0


def calculate_feverpain(data: dict) -> dict:
    """
    Calculate the FeverPAIN score and interpretation.
    """
    fever = assess_fever_last_24h(data)
    purulent = assess_purulent_tonsils(data)
    rapidly = assess_attend_rapidly(data)
    inflamed = assess_inflamed_pharynx(data)
    no_cough = assess_no_cough_cold(data)

    total = fever + purulent + rapidly + inflamed + no_cough

    # Interpretation
    if total <= 1:
        category = "Low"
        probability = "~17-18%"
        management = "No antibiotic needed; consider supportive care only"
    elif total <= 3:
        category = "Medium"
        probability = "~34-40%"
        management = "Consider rapid test; delayed antibiotic prescription"
    else:
        category = "High"
        probability = "~62-65%"
        management = "Consider immediate antibiotic or rapid test to confirm"

    return {
        "criteria": {
            "Fever in last 24 hours": fever,
            "Purulent tonsils/exudates": purulent,
            "Attend rapidly (within 3 days)": rapidly,
            "Inflamed pharynx": inflamed,
            "No cough or cold symptoms": no_cough,
        },
        "total_score": total,
        "probability_category": category,
        "strep_probability": probability,
        "management_suggestion": management,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="FeverPAIN Score for Strep Pharyngitis Calculator"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    print("=" * 60)
    print("FeverPAIN Score for Strep Pharyngitis")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    print()

    # Fetch patient data
    data = await fetch_patient_data(args.patient_id)

    # Calculate FeverPAIN score
    result = calculate_feverpain(data)

    # Print criteria breakdown
    print("FeverPAIN Criteria:")
    print("-" * 40)
    for criterion, score in result["criteria"].items():
        status = "✓ Present (+1)" if score == 1 else "✗ Absent (+0)"
        print(f"  {criterion}: {status}")
    print()

    # Print score and interpretation
    print(f"Total FeverPAIN Score: {result['total_score']} / 5")
    print(f"Probability Category: {result['probability_category']}")
    print(f"Estimated Strep Probability: {result['strep_probability']}")
    print(f"Management Suggestion: {result['management_suggestion']}")
    print("=" * 60)

    # Output as JSON for programmatic use
    print()
    print("JSON Output:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
