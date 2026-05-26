#!/usr/bin/env python3
"""
Osteoporosis Risk Assessment Instrument (ORAI) Calculator

Identifies postmenopausal women at risk for osteoporosis and recommends
bone densitometry based on age, weight, and current estrogen use.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse the result from run_read_only_sql MCP tool."""
    if result is None:
        return []
    # Result may be a string or already parsed
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    # Result format: [{"sql_id": 0, "result": [...]}]
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict):
            inner = first.get("result")
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []
            # If no result key, the dict itself might be data
            return [first]
    elif isinstance(result, dict):
        inner = result.get("result")
        if isinstance(inner, list):
            return inner
        return [result]
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient age and weight
    query = f"""
    SELECT pi.patient_id, pi.birth_date, vi.patient_age, vi.patient_age_unit, vs.weight
    FROM patient_information pi
    LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
    LEFT JOIN vital_signs vs ON pi.patient_id = vs.patient_id
    WHERE pi.patient_id = '{patient_id}'
    AND vs.weight IS NOT NULL
    ORDER BY vs.measure_time DESC
    LIMIT 1;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = parse_sql_result(result)
    patient_data = rows[0] if rows else {}

    # Query estrogen use
    estrogen_query = f"""
    SELECT patient_id, order_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    AND (order_name ILIKE '%estrogen%'
         OR order_name ILIKE '%oestrogen%'
         OR order_name ILIKE '%estradiol%'
         OR order_name ILIKE '%conjugat%'
         OR order_name ILIKE '%premarin%'
         OR order_name ILIKE '%雌激素%');
    """

    estrogen_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": estrogen_query}
    )

    e_rows = parse_sql_result(estrogen_result)
    # Only set True if we found actual estrogen orders with order_name
    current_estrogen_use = False
    for row in e_rows:
        if isinstance(row, dict) and row.get("order_name"):
            current_estrogen_use = True
            break

    # Also check medical history from examination_report for estrogen use
    if not current_estrogen_use:
        history_query = f"""
        SELECT patient_id, medical_history
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND medical_history IS NOT NULL
        ORDER BY report_time DESC NULLS LAST
        LIMIT 1;
        """
        history_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": history_query}
        )
        h_rows = parse_sql_result(history_result)
        for row in h_rows:
            if isinstance(row, dict) and row.get("medical_history"):
                history_lower = row["medical_history"].lower()
                # Check for negation patterns first
                negation_patterns = [
                    "not on estrogen", "no estrogen", "not on hrt",
                    "no hormone replacement", "not on hormone therapy",
                    "no estrogen therapy", "not on estrogen therapy",
                ]
                positive_patterns = [
                    "on estrogen therapy", "estrogen replacement",
                    "hormone replacement therapy", "on hrt",
                    "taking estrogen", "current estrogen use",
                ]
                is_negated = any(pat in history_lower for pat in negation_patterns)
                if is_negated:
                    current_estrogen_use = False
                elif any(pat in history_lower for pat in positive_patterns):
                    current_estrogen_use = True
                break

    patient_data["current_estrogen_use"] = current_estrogen_use

    await manager.cleanup()
    return patient_data


def calculate_orai(age: int, weight_kg: float, current_estrogen_use: bool) -> dict:
    """
    Calculate the ORAI score.

    Parameters:
        age: Patient age in years
        weight_kg: Patient weight in kilograms
        current_estrogen_use: Whether the patient is currently on estrogen therapy

    Returns:
        Dictionary with score components, total score, and recommendation
    """

    # Step 1: Age Score
    if age >= 75:
        age_score = 15
    elif age >= 65:
        age_score = 9
    elif age >= 55:
        age_score = 5
    elif age >= 45:
        age_score = 0
    else:
        age_score = 0  # ORAI designed for women 45+, but default to 0

    # Step 2: Weight Score
    if weight_kg < 60:
        weight_score = 9
    elif weight_kg <= 69:
        weight_score = 3
    else:
        weight_score = 0

    # Step 3: Estrogen Use Score
    estrogen_score = 0 if current_estrogen_use else 2

    # Step 4: Total Score
    total_score = age_score + weight_score + estrogen_score

    # Interpretation
    if total_score >= 9:
        recommendation = "High risk for osteoporosis; bone densitometry (DXA) screening is recommended"
    else:
        recommendation = "Lower risk profile; clinical judgment should guide further assessment"

    return {
        "age": age,
        "age_score": age_score,
        "weight_kg": weight_kg,
        "weight_score": weight_score,
        "current_estrogen_use": current_estrogen_use,
        "estrogen_score": estrogen_score,
        "orai_score": total_score,
        "recommendation": recommendation
    }


async def main():
    parser = argparse.ArgumentParser(description="ORAI Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data
    patient_data = await get_patient_data(patient_id)

    # Extract values
    age = patient_data.get("patient_age")
    if age is None and patient_data.get("birth_date"):
        birth = datetime.strptime(patient_data["birth_date"], "%Y-%m-%d")
        age = (datetime.now() - birth).days // 365

    weight_str = patient_data.get("weight")
    weight_kg = float(weight_str) if weight_str else None
    current_estrogen_use = patient_data.get("current_estrogen_use", False)

    if age is None or weight_kg is None:
        print(f"ERROR: Missing required data. Age: {age}, Weight: {weight_kg}")
        sys.exit(1)

    # Calculate ORAI
    result = calculate_orai(age, weight_kg, current_estrogen_use)

    # Output
    print("=" * 60)
    print("Osteoporosis Risk Assessment Instrument (ORAI)")
    print("=" * 60)
    print(f"Patient ID:               {patient_id}")
    print(f"Age:                      {result['age']} years")
    print(f"  Age Score:              {result['age_score']} (age {result['age']} -> ", end="")
    if result['age'] >= 75:
        print("≥75 -> 15 pts)")
    elif result['age'] >= 65:
        print("65-74 -> 9 pts)")
    elif result['age'] >= 55:
        print("55-64 -> 5 pts)")
    else:
        print("45-54 -> 0 pts)")
    print(f"Weight:                   {result['weight_kg']} kg")
    print(f"  Weight Score:           {result['weight_score']} (weight {result['weight_kg']} kg -> ", end="")
    if result['weight_kg'] < 60:
        print("<60 -> 9 pts)")
    elif result['weight_kg'] <= 69:
        print("60-69 -> 3 pts)")
    else:
        print(">69 -> 0 pts)")
    print(f"Current Estrogen Use:     {result['current_estrogen_use']}")
    print(f"  Estrogen Score:         {result['estrogen_score']} ({'Yes' if result['current_estrogen_use'] else 'No'} estrogen -> {0 if result['current_estrogen_use'] else 2} pts)")
    print("-" * 60)
    print(f"Total ORAI Score:         {result['orai_score']}")
    print(f"Recommendation:           {result['recommendation']}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
