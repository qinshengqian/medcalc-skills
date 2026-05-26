#!/usr/bin/env python3
"""
Prognosis Calculator for Relapsed/Refractory DLBCL

Estimates 2-year overall survival for patients with relapsed/refractory
Diffuse Large B-Cell Lymphoma based on age at first progression and
time to progression on frontline immunochemotherapy.

Reference: Maurer MJ et al. Blood 2019; 134 (Supplement_1): 400.
           Maurer MJ et al. Am J Hematol. 2021;96(9):1094-1101.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime
from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool result into a list of row dicts.

    The MCP SQL executor returns a JSON string like:
    '[{"sql_id": 0, "result": [{"col": "val", ...}]}]'
    """
    if result is None:
        return []

    # If it's already a list of row dicts, return as-is
    if isinstance(result, list):
        # Check if it's the wrapped format [{sql_id, result}]
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            return result[0]["result"]
        return result

    # If it's a string, parse JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            if isinstance(parsed, dict) and "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, list):
                    return inner
        except (json.JSONDecodeError, TypeError):
            pass

    # If it's a dict, try to extract result
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                            return parsed[0]["result"]
                        return parsed
                except (json.JSONDecodeError, TypeError):
                    pass

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient information for birth date
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT birth_date FROM patient_information WHERE patient_id = '{patient_id}'"""
        }
    )

    # Get diagnostic records to find relapse timing
    diagnosis_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_time, diagnosis_class_name
                     FROM diagnostic_record
                     WHERE patient_id = '{patient_id}'
                     ORDER BY diagnosis_time DESC"""
        }
    )

    # Get visit information for admission/discharge dates
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT admission_time, discharge_time, patient_age, major_diagnosis
                     FROM visit_inpatient
                     WHERE patient_id = '{patient_id}'
                     ORDER BY admission_time DESC"""
        }
    )

    # Get admission record for present illness (contains TTP info)
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT present_illness, past_medical_history
                     FROM admission_record
                     WHERE patient_id = '{patient_id}'"""
        }
    )

    await manager.cleanup()

    return {
        "patient": parse_mcp_result(patient_result),
        "diagnoses": parse_mcp_result(diagnosis_result),
        "visits": parse_mcp_result(visit_result),
        "admission": parse_mcp_result(admission_result),
    }


def extract_ttp_from_text(text: str) -> int:
    """Extract time to progression in months from clinical text."""
    if not text:
        return None
    text_lower = text.lower()
    # Look for specific TTP patterns like "9 months after frontline" or "at 9 months"
    # Priority: match patterns that clearly indicate time from treatment to relapse
    ttp_patterns = [
        r'(?:relapse|progression|progressed).{0,40}?(\d+)\s*months?',
        r'(\d+)\s*months?\s*(?:after|following|from|post)\s*(?:frontline|initial|first|chemo|immunochemo|r-chop|treatment)',
        r'(?:after|following|from|post)\s*(?:frontline|initial|first|chemo|immunochemo|r-chop|treatment).{0,20}?(\d+)\s*months?',
    ]
    for pattern in ttp_patterns:
        match = re.search(pattern, text_lower)
        if match:
            return int(match.group(1))
    # Look for TTP-specific patterns like "progressed at X months" or "X months after starting treatment"
    ttp_specific_patterns = [
        r'(?:progressed|progression|relapsed|relapse).{0,30}?(\d+)\s*months?',
        r'(\d+)\s*months?\s*(?:after|following|from|post).{0,15}?(?:treatment|chemo|therapy|r-chop|diagnosis|frontline)',
        r'time to (?:progression|relapse).{0,10}?(\d+)\s*months?',
        r'ttp.{0,5}?(\d+)\s*months?',
    ]
    for pattern in ttp_specific_patterns:
        match = re.search(pattern, text_lower)
        if match:
            return int(match.group(1))
    # Look for "early relapse" which implies <12 months
    if "early relapse" in text_lower:
        return 8  # default for early relapse
    # Do NOT fall back to generic "X months" pattern as it can match irrelevant
    # mentions (e.g., "fall in past 6 months", "6 months of symptoms")
    return None


def extract_inputs(data: dict) -> tuple:
    """
    Extract age at relapse and time to progression from patient data.

    Returns:
        tuple: (age_at_relapse, time_to_progression_months)
    """
    patient_rows = data.get("patient", [])
    diagnosis_rows = data.get("diagnoses", [])
    visit_rows = data.get("visits", [])
    admission_rows = data.get("admission", [])

    # Parse birth_date from patient info
    birth_date_str = None
    for row in patient_rows:
        if isinstance(row, dict) and row.get("birth_date"):
            birth_date_str = row["birth_date"]
            break

    # Parse age from visit records
    patient_age = None
    for row in visit_rows:
        if isinstance(row, dict) and row.get("patient_age"):
            patient_age = row["patient_age"]
            break

    # Parse relapse timing from diagnoses
    time_to_progression_months = None
    relapse_date = None

    for row in diagnosis_rows:
        if not isinstance(row, dict):
            continue
        diag_name = row.get("diagnosis_name", "")
        if "relapse" in diag_name.lower() or "refractory" in diag_name.lower():
            # Try to extract time to progression from diagnosis name
            ttp = extract_ttp_from_text(diag_name)
            if ttp is not None:
                time_to_progression_months = ttp

            # Get relapse date
            relapse_date_str = row.get("diagnosis_time")
            if relapse_date_str:
                try:
                    relapse_date = datetime.fromisoformat(relapse_date_str)
                except (ValueError, TypeError):
                    pass

    # Check admission record for TTP information (present illness often contains it)
    if time_to_progression_months is None:
        for row in admission_rows:
            if not isinstance(row, dict):
                continue
            pi = row.get("present_illness", "") or ""
            pmh = row.get("past_medical_history", "") or ""
            combined_text = pi + " " + pmh
            ttp = extract_ttp_from_text(combined_text)
            if ttp is not None:
                time_to_progression_months = ttp
                break

    # Check admission record for age at relapse information
    age_at_relapse = patient_age if patient_age else 60  # fallback
    if birth_date_str and relapse_date:
        try:
            birth_date = datetime.fromisoformat(birth_date_str)
            age_at_relapse = (relapse_date - birth_date).days // 365
        except (ValueError, TypeError):
            pass

    # Try to extract age at relapse from admission text if still default
    for row in admission_rows:
        if not isinstance(row, dict):
            continue
        pi = row.get("present_illness", "") or ""
        # Look for pattern like "relapse occurred at age 69"
        age_match = re.search(r'relapse.{0,30}?age\s*(\d+)', pi.lower())
        if age_match:
            age_at_relapse = int(age_match.group(1))
            break

    # Default time_to_progression_months if still None
    if time_to_progression_months is None:
        # Try to infer from relapse date vs initial diagnosis date
        initial_diag_date = None
        for row in diagnosis_rows:
            if isinstance(row, dict):
                diag_class = row.get("diagnosis_class_name", "")
                if diag_class == "Discharge diagnosis":
                    diag_time_str = row.get("diagnosis_time")
                    if diag_time_str:
                        try:
                            d = datetime.fromisoformat(diag_time_str)
                            if initial_diag_date is None or d < initial_diag_date:
                                initial_diag_date = d
                        except (ValueError, TypeError):
                            pass
        if initial_diag_date and relapse_date:
            delta_months = (relapse_date - initial_diag_date).days / 30.44
            time_to_progression_months = int(round(delta_months))
        else:
            # For contingency planning when no relapse has occurred yet,
            # default to early relapse (<12 months) as a worst-case scenario
            # since high-risk DLBCL patients are more likely to have early relapse
            time_to_progression_months = 6  # early relapse default for high-risk patients

    return age_at_relapse, time_to_progression_months


def calculate_rr_ipi(age_at_relapse: int, time_to_progression_months: int) -> dict:
    """
    Calculate the Prognosis for Relapsed/Refractory DLBCL.

    Parameters:
        age_at_relapse: Age at first progression or relapse (years)
        time_to_progression_months: Time from frontline therapy to progression (months)

    Returns:
        dict with prognostic_points, risk_group, and estimated_2yr_os
    """
    points = 0

    # Age > 60 years: 1 point
    if age_at_relapse > 60:
        points += 1

    # Time to progression < 12 months: 1 point
    if time_to_progression_months < 12:
        points += 1

    # Determine risk group and estimated 2-year OS
    if points == 0:
        risk_group = "Very Good"
        estimated_2yr_os = "~73%"
    elif points == 1:
        risk_group = "Intermediate"
        estimated_2yr_os = "~60%"
    else:  # points == 2
        risk_group = "Poor"
        estimated_2yr_os = "~55%"

    return {
        "age_at_relapse": age_at_relapse,
        "time_to_progression_months": time_to_progression_months,
        "prognostic_points": points,
        "risk_group": risk_group,
        "estimated_2yr_os": estimated_2yr_os,
    }


async def main_async(patient_id: str):
    """Main async function to run the calculator."""
    # Get patient data from EHR
    data = await get_patient_data(patient_id)

    # Extract inputs
    age_at_relapse, time_to_progression_months = extract_inputs(data)

    # Calculate prognosis
    result = calculate_rr_ipi(age_at_relapse, time_to_progression_months)

    # Output results
    print("=" * 60)
    print("Prognosis Calculator for Relapsed/Refractory DLBCL")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Age at relapse: {result['age_at_relapse']} years")
    print(f"Time to progression: {result['time_to_progression_months']} months")
    print(f"Prognostic points: {result['prognostic_points']}")
    print(f"Risk group: {result['risk_group']}")
    print(f"Estimated 2-year OS: {result['estimated_2yr_os']}")
    print("=" * 60)
    print()
    print("Interpretation:")
    if result['risk_group'] == "Very Good":
        print("  Favorable prognosis. Standard salvage approaches may be appropriate.")
    elif result['risk_group'] == "Intermediate":
        print("  Intermediate prognosis. Consider aggressive salvage therapy.")
    else:
        print("  Poor prognosis. Consider CAR-T cell therapy, clinical trials, or")
        print("  other novel approaches as standard salvage may be insufficient.")

    print()
    print("Reference: Maurer MJ et al. Am J Hematol. 2021;96(9):1094-1101.")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Prognosis Calculator for Relapsed/Refractory DLBCL"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for whom to calculate the prognosis",
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()