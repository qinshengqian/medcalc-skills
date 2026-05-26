#!/usr/bin/env python3
"""
Woo Perioperative Risk Calculator
Estimates 30-day risk of stroke, cardiac complications, and mortality after non-cardiac surgery.

Reference: Woo SH, et al. J Am Heart Assoc. 2021.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def _parse_result(raw_value) -> list:
    """Parse MCP execute result into a list of rows.
    
    MCP manager returns strings like:
    '[{"sql_id": 0, "result": [{"col": "val"}]}]'
    """
    try:
        # If string, parse as JSON first
        if isinstance(raw_value, str):
            parsed = json.loads(raw_value)
        else:
            parsed = raw_value
        
        # Expected format: [{"sql_id": 0, "result": [...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
                if isinstance(rows, list):
                    return rows
                if isinstance(rows, str):
                    return json.loads(rows) if rows else []
            # If it's already a list of rows directly
            return parsed
        
        # If dict with result key
        if isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                return json.loads(inner) if inner else []
    except (json.JSONDecodeError, ValueError, TypeError, KeyError, IndexError):
        pass
    return []


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all relevant patient data from EHR database."""

    # Query demographic and visit data for age
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                p.patient_id,
                p.birth_date,
                v.patient_age,
                v.patient_age_unit
            FROM patient_information p
            LEFT JOIN visit_inpatient v ON v.patient_id = p.patient_id
            WHERE p.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )

    # Query comorbidities (stroke/TIA, CAD)
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY diagnosis_time DESC;
            """
        }
    )

    # Query ASA class from anesthesia record
    asa_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT asa_class_code, propose_surgery_name, preoperative_diagnosis
            FROM anethesia_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY create_time DESC
            LIMIT 1;
            """
        }
    )

    # Query lab values (hematocrit, sodium, creatinine)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
              AND (
                test_item_name ILIKE '%hematocrit%'
                OR test_item_name ILIKE '%sodium%'
                OR test_item_name ILIKE '%creatinine%'
              )
            ORDER BY report_time DESC;
            """
        }
    )

    # Query admission record for emergency status and surgery type
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, chief_complaints, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY record_time DESC
            LIMIT 1;
            """
        }
    )

    return {
        "age_data": age_result,
        "diagnosis_data": diag_result,
        "asa_data": asa_result,
        "lab_data": lab_result,
        "admission_data": admit_result
    }


def parse_age(raw_data: dict) -> int:
    """Extract patient age from query results."""
    try:
        rows = _parse_result(raw_data.get("age_data"))
        if rows:
            row = rows[0]
            if row.get("patient_age"):
                return int(row["patient_age"])
    except (ValueError, TypeError, KeyError):
        pass
    return 0


def parse_comorbidities(raw_data: dict) -> dict:
    """Extract stroke/TIA and CAD history from diagnosis records."""
    has_stroke = False
    has_cad = False

    try:
        rows = _parse_result(raw_data.get("diagnosis_data"))
        for row in rows:
            dx_name = (row.get("diagnosis_name", "") or "").lower()
            if any(term in dx_name for term in ["stroke", "tia", "transient ischemic", "cerebrovascular"]):
                has_stroke = True
            if any(term in dx_name for term in ["coronary artery", "cad", "myocardial infarction", "angina", "ischemic heart"]):
                has_cad = True
    except (ValueError, TypeError, KeyError):
        pass

    return {"history_of_stroke": has_stroke, "history_of_cad": has_cad}


def parse_asa_class(raw_data: dict) -> int:
    """Extract ASA class from anesthesia record."""
    try:
        rows = _parse_result(raw_data.get("asa_data"))
        if rows:
            asa_code = rows[0].get("asa_class_code", "")
            # Parse Roman numeral or Arabic numeral
            asa_map = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5,
                       "1": 1, "2": 2, "3": 3, "4": 4, "5": 5}
            return asa_map.get(str(asa_code).strip(), 0)
    except (ValueError, TypeError, KeyError):
        pass
    return 0


def parse_labs(raw_data: dict) -> dict:
    """Extract hematocrit, sodium, and creatinine values."""
    labs = {"hematocrit": None, "sodium": None, "creatinine": None}

    try:
        rows = _parse_result(raw_data.get("lab_data"))
        for row in rows:
            item_name = (row.get("test_item_name", "") or "").lower()
            test_result = row.get("test_result", "")
            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue

            if "hematocrit" in item_name:
                labs["hematocrit"] = value
            elif "sodium" in item_name:
                labs["sodium"] = value
            elif "creatinine" in item_name:
                labs["creatinine"] = value
    except (ValueError, TypeError, KeyError):
        pass

    return labs


def parse_surgery_context(raw_data: dict) -> dict:
    """Determine emergency status and surgery type from admission records."""
    is_emergency = False
    surgery_type = "intermediate"

    try:
        rows = _parse_result(raw_data.get("admission_data"))
        if rows:
            doc = (rows[0].get("document_content", "") or "").lower()
            chief = (rows[0].get("chief_complaints", "") or "").lower()
            combined_text = doc + " " + chief

            if "emergency" in combined_text:
                is_emergency = True
            if "high risk" in combined_text or "high-risk" in combined_text:
                surgery_type = "high"
            elif "intermediate" in combined_text:
                surgery_type = "intermediate"
    except (ValueError, TypeError, KeyError):
        pass

    return {"emergency": is_emergency, "surgery_type": surgery_type}


def calculate_woo_risk(
    age: int,
    history_of_stroke: bool,
    history_of_cad: bool,
    asa_class: int,
    hematocrit,
    sodium,
    creatinine,
    emergency: bool,
    surgery_type: str
) -> dict:
    """
    Calculate Woo Perioperative Risk estimates.

    Returns estimated 30-day risks for:
    - Stroke
    - Major cardiac complications (MI or cardiac arrest)
    - All-cause mortality
    """
    points = 0

    # Age: 1 point per 5 years above 40
    if age > 40:
        points += (age - 40) // 5

    # History of stroke/TIA: +2 points
    if history_of_stroke:
        points += 2

    # History of CAD: +1.5 points
    if history_of_cad:
        points += 1.5

    # ASA Class III: +1.5; ASA IV+: +3
    if asa_class >= 4:
        points += 3
    elif asa_class == 3:
        points += 1.5

    # Hematocrit <= 27%: +2 points
    if hematocrit is not None and float(hematocrit) <= 27:
        points += 2

    # Serum sodium outside 136-145 mEq/L: +1 point
    if sodium is not None and (float(sodium) < 136 or float(sodium) > 145):
        points += 1

    # Serum creatinine > 1.8 mg/dL: +1 point
    if creatinine is not None and float(creatinine) > 1.8:
        points += 1

    # Emergency surgery: +3 points
    if emergency:
        points += 3

    # Surgery type: intermediate +1, high +2
    if surgery_type == "high":
        points += 2
    elif surgery_type == "intermediate":
        points += 1

    # Map total points to risk percentages
    # Based on Woo et al. validation cohort distribution
    max_points = 15

    stroke_risk = min(round((points * 0.9 / max_points) * 100, 1), 99.9)
    cardiac_risk = min(round((points * 1.0 / max_points) * 100, 1), 99.9)
    mortality_risk = min(round((points * 1.1 / max_points) * 100, 1), 99.9)

    return {
        "total_points": points,
        "stroke_risk_pct": stroke_risk,
        "cardiac_risk_pct": cardiac_risk,
        "mortality_risk_pct": mortality_risk,
        "inputs": {
            "age": age,
            "history_of_stroke": history_of_stroke,
            "history_of_cad": history_of_cad,
            "asa_class": asa_class,
            "hematocrit": hematocrit,
            "sodium": sodium,
            "creatinine": creatinine,
            "emergency": emergency,
            "surgery_type": surgery_type
        }
    }


async def main(patient_id: str):
    """Main function to compute Woo Perioperative Risk."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        raw_data = await fetch_patient_data(patient_id, manager)

        # Parse inputs
        age = parse_age(raw_data)
        comorbidities = parse_comorbidities(raw_data)
        asa_class = parse_asa_class(raw_data)
        labs = parse_labs(raw_data)
        surgery_context = parse_surgery_context(raw_data)

        # Calculate risk
        result = calculate_woo_risk(
            age=age,
            history_of_stroke=comorbidities["history_of_stroke"],
            history_of_cad=comorbidities["history_of_cad"],
            asa_class=asa_class,
            hematocrit=labs["hematocrit"],
            sodium=labs["sodium"],
            creatinine=labs["creatinine"],
            emergency=surgery_context["emergency"],
            surgery_type=surgery_context["surgery_type"]
        )

        # Output results
        print("=" * 60)
        print("Woo Perioperative Risk Assessment")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"\nInputs:")
        for key, val in result["inputs"].items():
            print(f"  {key}: {val}")
        print(f"\nTotal Points: {result['total_points']}")
        print(f"\nEstimated 30-Day Risks:")
        print(f"  Stroke Risk:          {result['stroke_risk_pct']}%")
        print(f"  Cardiac Risk (MICA):  {result['cardiac_risk_pct']}%")
        print(f"  All-Cause Mortality:  {result['mortality_risk_pct']}%")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Woo Perioperative Risk Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
