#!/usr/bin/env python3
"""
RiskE Score for Cardiac Surgery in Active Infective Endocarditis

Calculates the RiskE Score to predict perioperative in-hospital mortality
in patients with active left-sided infective endocarditis undergoing cardiac surgery.

Based on: Olmos C, et al. Heart. 2017;103(23):1923-1930.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from EHR database for RiskE Score calculation."""

    # Query patient demographics (age from exam report)
    age_query = f"""
    SELECT e.patient_age
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
    AND e.patient_age IS NOT NULL
    ORDER BY e.report_time DESC
    LIMIT 1;
    """

    # Query laboratory results (platelets, creatinine, organism)
    lab_query = f"""
    SELECT l.test_item_name, l.test_result, l.unit, l.normal_low, l.normal_high, l.sample_name
    FROM laboratory_result l
    WHERE l.patient_id = '{patient_id}'
    AND (
        l.test_item_name ILIKE '%platelet%'
        OR l.test_item_name ILIKE '%creatinine%'
        OR l.test_item_name ILIKE '%organism%'
        OR l.test_item_name ILIKE '%blood culture%'
    )
    ORDER BY l.report_time DESC;
    """

    # Query examination reports (periannular complications, prosthetic valve)
    exam_query = f"""
    SELECT e.exam_findings, e.exam_conclusion, e.medical_history, e.clinic_diag_name
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
    ORDER BY e.report_time DESC;
    """

    # Query diagnostic records (septic shock, cardiogenic shock, AKI, prosthetic IE)
    diag_query = f"""
    SELECT d.diagnosis_name, d.diagnosis_code, d.main_flag
    FROM diagnostic_record d
    WHERE d.patient_id = '{patient_id}'
    ORDER BY d.diagnosis_time DESC;
    """

    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": age_query}
    )

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    return {
        "age_data": age_result,
        "lab_data": lab_result,
        "exam_data": exam_result,
        "diag_data": diag_result
    }


def parse_mcp_result(raw_result) -> list:
    """Parse MCP tool execution result into a list of row dicts."""
    if raw_result is None:
        return []

    parsed = None

    # If it's already a list or dict, use directly
    if isinstance(raw_result, (list, dict)):
        parsed = raw_result
    # If it's a string, try to parse as JSON
    elif isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            # Try finding JSON in string
            start = raw_result.find("[")
            end = raw_result.rfind("]") + 1
            if start >= 0 and end > start:
                try:
                    parsed = json.loads(raw_result[start:end])
                except (json.JSONDecodeError, TypeError, ValueError):
                    return []
            else:
                return []
    else:
        # Try converting to string and parsing
        try:
            s = str(raw_result)
            start = s.find("[")
            end = s.rfind("]") + 1
            if start >= 0 and end > start:
                parsed = json.loads(s[start:end])
        except (json.JSONDecodeError, TypeError, ValueError):
            return []

    if parsed is None:
        return []

    # Unwrap MCP SQL executor format: [{"sql_id": N, "result": [<actual_rows>]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first and "sql_id" in first:
            # This is the SQL executor wrapper format
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, dict):
                return [inner]
            elif isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        return inner_parsed
                    return [inner_parsed] if inner_parsed else []
                except (json.JSONDecodeError, TypeError):
                    return []
        # Regular list of row dicts
        return parsed

    if isinstance(parsed, dict):
        # Check for single SQL executor wrapper without outer list
        if "sql_id" in parsed and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        return inner_parsed
                    return [inner_parsed] if inner_parsed else []
                except (json.JSONDecodeError, TypeError):
                    return []
        return [parsed]

    return []


def extract_variables(data: dict) -> dict:
    """Extract RiskE Score variables from queried EHR data."""

    variables = {
        "age": None,
        "prosthetic_endocarditis": False,
        "virulent_organism": False,
        "septic_shock": False,
        "thrombocytopenia": False,
        "acute_renal_insufficiency": False,
        "cardiogenic_shock": False,
        "periannular_complications": False,
        "details": {}
    }

    # Parse age
    age_rows = parse_mcp_result(data.get("age_data"))
    if age_rows and len(age_rows) > 0:
        first = age_rows[0]
        if isinstance(first, dict):
            variables["age"] = first.get("patient_age")

    # Parse lab results
    lab_rows = parse_mcp_result(data.get("lab_data"))
    for row in lab_rows:
        if isinstance(row, dict):
            test_name = str(row.get("test_item_name", "")).lower()
            test_result = str(row.get("test_result", ""))

            # Check for platelet count (thrombocytopenia)
            if "platelet" in test_name:
                try:
                    platelet_val = float(test_result)
                    variables["thrombocytopenia"] = platelet_val < 150
                    variables["details"]["platelet_count"] = f"{test_result} {row.get('unit', '')}"
                except (ValueError, TypeError):
                    pass

            # Check for creatinine (acute renal insufficiency)
            if "creatinine" in test_name:
                try:
                    creatinine_val = float(test_result)
                    variables["details"]["creatinine"] = f"{test_result} {row.get('unit', '')}"
                except (ValueError, TypeError):
                    pass

            # Check for virulent organism (S. aureus or fungi)
            if "organism" in test_name or "culture" in test_name:
                result_lower = test_result.lower()
                if "staphylococcus aureus" in result_lower or "s. aureus" in result_lower or "mssa" in result_lower or "mrsa" in result_lower:
                    variables["virulent_organism"] = True
                    variables["details"]["organism"] = test_result
                elif "fung" in result_lower or "candid" in result_lower or "aspergill" in result_lower:
                    variables["virulent_organism"] = True
                    variables["details"]["organism"] = test_result

    # Parse diagnostic records
    diag_rows = parse_mcp_result(data.get("diag_data"))
    for row in diag_rows:
        if isinstance(row, dict):
            diag_name = str(row.get("diagnosis_name", "")).lower()

            # Septic shock
            if "septic shock" in diag_name or ("sepsis" in diag_name and "shock" in diag_name):
                variables["septic_shock"] = True
            # If diagnosis explicitly says 'without shock', ensure septic_shock is False
            if "without shock" in diag_name:
                variables["septic_shock"] = False

            # Cardiogenic shock
            if "cardiogenic shock" in diag_name:
                variables["cardiogenic_shock"] = True

            # Acute renal insufficiency / AKI
            if "acute kidney" in diag_name or "acute renal" in diag_name or "aki" in diag_name:
                variables["acute_renal_insufficiency"] = True

            # Virulent organism from diagnosis (S. aureus or fungi)
            if not variables["virulent_organism"]:
                if "staphylococcus aureus" in diag_name or "s. aureus" in diag_name or "mssa" in diag_name or "mrsa" in diag_name:
                    variables["virulent_organism"] = True
                    variables["details"]["organism_source"] = "diagnosis"
                elif "fung" in diag_name or "candid" in diag_name or "aspergill" in diag_name:
                    variables["virulent_organism"] = True
                    variables["details"]["organism_source"] = "diagnosis"

            # Prosthetic endocarditis
            if "prosthetic" in diag_name and ("endocarditis" in diag_name or "valve" in diag_name):
                variables["prosthetic_endocarditis"] = True

    # Parse examination reports
    exam_rows = parse_mcp_result(data.get("exam_data"))
    for row in exam_rows:
        if isinstance(row, dict):
            findings = str(row.get("exam_findings", "")).lower()
            conclusion = str(row.get("exam_conclusion", "")).lower()
            med_history = str(row.get("medical_history", "")).lower()
            combined_text = findings + " " + conclusion + " " + med_history

            # Periannular complications (abscess, pseudoaneurysm, fistula, dehiscence)
            if any(term in combined_text for term in ["abscess", "pseudoaneurysm", "pseudo-aneurysm", "fistula", "dehiscence"]):
                variables["periannular_complications"] = True
            # Explicitly check for 'no abscess' or 'no periannular'
            if "no abscess" in combined_text or "no periannular" in combined_text:
                variables["periannular_complications"] = False

            # Prosthetic valve from exam findings
            if "prosthetic" in combined_text and ("valve" in combined_text or "material" in combined_text):
                # But check if explicitly stated as native valve
                if "native valve" in combined_text or "no prosthetic" in combined_text:
                    variables["prosthetic_endocarditis"] = False
                else:
                    variables["prosthetic_endocarditis"] = True

    return variables


def calculate_riske_score(variables: dict) -> dict:
    """Calculate the RiskE Score based on extracted variables."""

    score = 0
    score_breakdown = {}

    # Age scoring
    age = variables.get("age")
    if age is not None:
        age = int(age)
        if age <= 51:
            age_points = 0
        elif 52 <= age <= 63:
            age_points = 9
        elif 64 <= age <= 72:
            age_points = 13
        else:
            age_points = 14
        score += age_points
        score_breakdown["age"] = {"value": age, "points": age_points}
    else:
        score_breakdown["age"] = {"value": None, "points": 0, "note": "Age not available"}

    # Prosthetic endocarditis
    prosthetic = variables.get("prosthetic_endocarditis", False)
    prosthetic_points = 6 if prosthetic else 0
    score += prosthetic_points
    score_breakdown["prosthetic_endocarditis"] = {"value": prosthetic, "points": prosthetic_points}

    # Virulent microorganism
    virulent = variables.get("virulent_organism", False)
    virulent_points = 9 if virulent else 0
    score += virulent_points
    score_breakdown["virulent_organism"] = {"value": virulent, "points": virulent_points}

    # Septic shock
    septic = variables.get("septic_shock", False)
    septic_points = 7 if septic else 0
    score += septic_points
    score_breakdown["septic_shock"] = {"value": septic, "points": septic_points}

    # Thrombocytopenia
    thrombocytopenia = variables.get("thrombocytopenia", False)
    thrombocytopenia_points = 7 if thrombocytopenia else 0
    score += thrombocytopenia_points
    score_breakdown["thrombocytopenia"] = {"value": thrombocytopenia, "points": thrombocytopenia_points}

    # Acute renal insufficiency
    aki = variables.get("acute_renal_insufficiency", False)
    aki_points = 5 if aki else 0
    score += aki_points
    score_breakdown["acute_renal_insufficiency"] = {"value": aki, "points": aki_points}

    # Cardiogenic shock
    cardiogenic = variables.get("cardiogenic_shock", False)
    cardiogenic_points = 15 if cardiogenic else 0
    score += cardiogenic_points
    score_breakdown["cardiogenic_shock"] = {"value": cardiogenic, "points": cardiogenic_points}

    # Periannular complications
    periannular = variables.get("periannular_complications", False)
    periannular_points = 5 if periannular else 0
    score += periannular_points
    score_breakdown["periannular_complications"] = {"value": periannular, "points": periannular_points}

    # Determine mortality risk category
    if score <= 9:
        mortality_category = "Low"
        mortality_range = "~3-5%"
    elif score <= 19:
        mortality_category = "Intermediate"
        mortality_range = "~10-15%"
    elif score <= 29:
        mortality_category = "High"
        mortality_range = "~25-30%"
    else:
        mortality_category = "Very High"
        mortality_range = "~40-50%"

    return {
        "riske_score": score,
        "predicted_mortality_category": mortality_category,
        "predicted_mortality_range": mortality_range,
        "score_breakdown": score_breakdown,
        "details": variables.get("details", {})
    }


async def main_async(patient_id: str):
    """Main async function to calculate RiskE Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Extract variables from raw data
        variables = extract_variables(data)

        # Calculate RiskE Score
        result = calculate_riske_score(variables)

        # Output result
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate RiskE Score for Cardiac Surgery in Active Infective Endocarditis"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for whom to calculate the RiskE Score"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()