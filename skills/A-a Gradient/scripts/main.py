#!/usr/bin/env python3
"""
A-a Gradient (Alveolar-arterial Oxygen Gradient) Calculator

Calculates the A-a gradient from patient ABG data and demographics,
and determines whether adjunctive corticosteroids are indicated for PCP.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient demographics and ABG data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics (birth_date, gender)
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, birth_date, gender
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    demographics = unwrap_sql_result(demo_result)

    # Get ABG values (PaO2, PaCO2) - most recent
    abg_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%PaO2%' OR test_item_name ILIKE '%PaCO2%'
                   OR test_item_name ILIKE '%pO2%arterial%' OR test_item_name ILIKE '%pCO2%arterial%'
                   OR (test_item_name ILIKE '%pO2%' AND test_item_name NOT ILIKE '%pCO2%')
                   OR test_item_name ILIKE '%pCO2%')
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time DESC
            LIMIT 10
            """
        },
    )
    abg_data = unwrap_sql_result(abg_result)

    # Get FiO2 from ventilator/oxygen therapy records if available
    fio2_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%FiO2%' OR test_item_name ILIKE '%FIO2%')
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time DESC
            LIMIT 5
            """
        },
    )
    fio2_data = unwrap_sql_result(fio2_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "abg_data": abg_data,
        "fio2_data": fio2_data,
    }


def calculate_age(birth_date_str: str) -> int:
    """Calculate age from birth date string."""
    if not birth_date_str:
        return None
    try:
        birth_date = datetime.strptime(birth_date_str, "%Y-%m-%d")
        today = datetime.now()
        age = today.year - birth_date.year - (
            (today.month, today.day) < (birth_date.month, birth_date.day)
        )
        return age
    except (ValueError, TypeError):
        return None


def calculate_aa_gradient(
    age: int,
    PaO2: float,
    PaCO2: float,
    FiO2: float = 0.21,
    Patm: float = 760.0,
    PH2O: float = 47.0,
    RQ: float = 0.8,
) -> dict:
    """
    Calculate the A-a gradient using the alveolar gas equation.

    Parameters:
        age: Patient age in years
        PaO2: Arterial partial pressure of oxygen (mmHg)
        PaCO2: Arterial partial pressure of carbon dioxide (mmHg)
        FiO2: Fraction of inspired oxygen (default 0.21 for room air)
        Patm: Atmospheric pressure (default 760 mmHg at sea level)
        PH2O: Water vapor pressure (default 47 mmHg at 37°C)
        RQ: Respiratory quotient (default 0.8)

    Returns:
        Dictionary with calculation results
    """
    # Calculate PAO2 using the alveolar gas equation
    PAO2 = FiO2 * (Patm - PH2O) - (PaCO2 / RQ)

    # Calculate A-a gradient
    Aa_gradient = PAO2 - PaO2

    # Calculate expected A-a gradient for age
    expected_Aa = (age / 4) + 4

    # PCP corticosteroid indication
    pcp_steroids_indicated = PaO2 < 70 or Aa_gradient > 35

    return {
        "FiO2": FiO2,
        "Patm": Patm,
        "PH2O": PH2O,
        "RQ": RQ,
        "PaO2": PaO2,
        "PaCO2": PaCO2,
        "PAO2": round(PAO2, 2),
        "Aa_gradient": round(Aa_gradient, 2),
        "expected_Aa_age": round(expected_Aa, 1),
        "elevation_above_expected": round(Aa_gradient - expected_Aa, 1),
        "pcp_steroids_indicated": pcp_steroids_indicated,
        "pcp_criteria_PaO2_met": PaO2 < 70,
        "pcp_criteria_Aa_met": Aa_gradient > 35,
    }


def unwrap_sql_result(raw_result) -> list:
    """Unwrap MCP SQL executor result format: [{"sql_id": 0, "result": [...]}] -> [...]"""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_result

    # Handle the wrapped format
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        else:
            return parsed
    return parsed if isinstance(parsed, list) else []


def extract_abg_values(abg_data: list) -> tuple:
    """Extract PaO2 and PaCO2 from ABG lab results."""
    PaO2 = None
    PaCO2 = None

    if not abg_data:
        return PaO2, PaCO2

    # Get the most recent values
    for record in abg_data:
        if isinstance(record, dict):
            item_name = record.get("test_item_name", "")
            test_result = record.get("test_result")
            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue

            name_lower = item_name.lower()
            # Match PaO2 / pO2 (but not pCO2)
            if ("pao2" in name_lower or ("po2" in name_lower and "pco2" not in name_lower)) and PaO2 is None:
                PaO2 = value
            # Match PaCO2 / pCO2
            elif ("paco2" in name_lower or "pco2" in name_lower) and PaCO2 is None:
                PaCO2 = value

    return PaO2, PaCO2


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate A-a Gradient for a patient"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR"
    )
    parser.add_argument(
        "--age", type=int, default=None,
        help="Patient age (overrides database value if provided)"
    )
    parser.add_argument(
        "--PaO2", type=float, default=None,
        help="Arterial PO2 in mmHg (overrides database value if provided)"
    )
    parser.add_argument(
        "--PaCO2", type=float, default=None,
        help="Arterial PCO2 in mmHg (overrides database value if provided)"
    )
    parser.add_argument(
        "--FiO2", type=float, default=0.21,
        help="Fraction of inspired oxygen (default: 0.21 for room air)"
    )
    args = parser.parse_args()

    # Fetch data from EHR
    patient_data = await get_patient_data(args.patient_id)

    # Extract age
    age = args.age
    if age is None:
        demographics = patient_data.get("demographics", [])
        if demographics:
            birth_date = demographics[0].get("birth_date")
            age = calculate_age(birth_date)

    # Extract ABG values
    PaO2 = args.PaO2
    PaCO2 = args.PaCO2
    if PaO2 is None or PaCO2 is None:
        db_PaO2, db_PaCO2 = extract_abg_values(patient_data.get("abg_data", []))
        if PaO2 is None:
            PaO2 = db_PaO2
        if PaCO2 is None:
            PaCO2 = db_PaCO2

    # Extract FiO2 from database if available, otherwise use default/argument
    FiO2 = args.FiO2

    # Validate required inputs
    missing = []
    if age is None:
        missing.append("age")
    if PaO2 is None:
        missing.append("PaO2")
    if PaCO2 is None:
        missing.append("PaCO2")

    if missing:
        print(f"ERROR: Missing required parameters: {', '.join(missing)}")
        print("Please provide via command-line arguments or ensure they exist in the EHR.")
        sys.exit(1)

    # Calculate A-a gradient
    results = calculate_aa_gradient(
        age=age, PaO2=PaO2, PaCO2=PaCO2, FiO2=FiO2
    )

    # Output results
    print("=" * 55)
    print("  A-a Gradient (Alveolar-arterial Oxygen Gradient)")
    print("=" * 55)
    print(f"  Patient ID:       {args.patient_id}")
    print(f"  Age:              {age} years")
    print(f"  FiO2:             {FiO2}")
    print("-" * 55)
    print(f"  PaO2 (measured):  {PaO2} mmHg")
    print(f"  PaCO2 (measured): {PaCO2} mmHg")
    print(f"  PAO2 (calculated):{results['PAO2']} mmHg")
    print("-" * 55)
    print(f"  A-a Gradient:     {results['Aa_gradient']} mmHg")
    print(f"  Expected for age: {results['expected_Aa_age']} mmHg")
    print(f"  Above expected:   {results['elevation_above_expected']} mmHg")
    print("-" * 55)
    print("  PCP Corticosteroid Criteria:")
    print(f"    PaO2 < 70 mmHg:       {results['pcp_criteria_PaO2_met']} (PaO2 = {PaO2})")
    print(f"    A-a gradient > 35:    {results['pcp_criteria_Aa_met']} (A-a = {results['Aa_gradient']})")
    print(f"    Steroids INDICATED:   {results['pcp_steroids_indicated']}")
    print("=" * 55)

    # Also output JSON for programmatic use
    results["patient_id"] = args.patient_id
    results["age"] = age
    print(f"\nJSON_OUTPUT: {json.dumps(results, indent=2)}")


if __name__ == "__main__":
    asyncio.run(main())