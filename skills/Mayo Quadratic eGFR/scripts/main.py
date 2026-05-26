#!/usr/bin/env python3
"""
Mayo Quadratic eGFR Calculator

Estimates glomerular filtration rate using the Mayo Clinic Quadratic equation.
Formula: GFR = exp(1.911 + 5.249/SCr - 2.114/SCr^2 - 0.00686 * Age - 0.205 [if Female])
If SCr < 0.8, set SCr = 0.8 (floor value per original equation).

Reference: Rule AD et al. Using serum creatinine to estimate glomerular filtration rate:
accuracy in good health and in chronic kidney disease. Ann Intern Med 2004; 141(12): 929-37.
"""

import argparse
import json
import math
import os
import asyncio
from mymcp.manager import MCPManager


def calculate_mayo_quadratic_egfr(serum_creatinine: float, age: int, sex: str) -> dict:
    """
    Calculate Mayo Quadratic eGFR.

    Args:
        serum_creatinine: Serum creatinine in mg/dL
        age: Patient age in years
        sex: Patient sex ('Male' or 'Female')

    Returns:
        Dictionary with eGFR result and calculation details
    """
    # Apply floor: if SCr < 0.8, set SCr = 0.8
    scr_used = max(serum_creatinine, 0.8)

    # Mayo Quadratic formula
    log_gfr = 1.911 + 5.249 / scr_used - 2.114 / (scr_used ** 2) - 0.00686 * age

    # Apply female adjustment if applicable
    is_female = sex.strip().lower() in ('female', 'f')
    if is_female:
        log_gfr -= 0.205

    egfr = math.exp(log_gfr)

    # Determine CKD stage
    if egfr >= 90:
        ckd_stage = "Stage 1"
        ckd_description = "Normal or high (with other evidence of kidney damage)"
    elif egfr >= 60:
        ckd_stage = "Stage 2"
        ckd_description = "Mildly decreased"
    elif egfr >= 45:
        ckd_stage = "Stage 3a"
        ckd_description = "Mildly to moderately decreased"
    elif egfr >= 30:
        ckd_stage = "Stage 3b"
        ckd_description = "Moderately to severely decreased"
    elif egfr >= 15:
        ckd_stage = "Stage 4"
        ckd_description = "Severely decreased"
    else:
        ckd_stage = "Stage 5"
        ckd_description = "Kidney failure"

    return {
        "mayo_quadratic_eGFR": round(egfr, 1),
        "scr_used": scr_used,
        "scr_floor_applied": serum_creatinine < 0.8,
        "age": age,
        "sex": sex,
        "is_female_adjustment": is_female,
        "log_gfr_components": {
            "intercept": 1.911,
            "reciprocal_scr_term": round(5.249 / scr_used, 4),
            "reciprocal_scr_squared_term": round(-2.114 / (scr_used ** 2), 4),
            "age_term": round(-0.00686 * age, 4),
            "female_adjustment": -0.205 if is_female else 0.0
        },
        "CKD_stage": ckd_stage,
        "CKD_description": ckd_description
    }


def parse_mcp_result(raw_result):
    """Safely parse MCP execution result, handling nested SQL executor format."""
    if raw_result is None:
        return []
    try:
        data = json.loads(str(raw_result))
    except (json.JSONDecodeError, TypeError):
        return []

    # Handle nested SQL executor format: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict):
                return [inner]
            # Try parsing inner as JSON string
            try:
                inner_parsed = json.loads(str(inner))
                if isinstance(inner_parsed, list):
                    return inner_parsed
                return [inner_parsed]
            except (json.JSONDecodeError, TypeError):
                return []
        # Direct list of records
        return data

    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, list):
                return inner
            try:
                inner_parsed = json.loads(str(inner))
                if isinstance(inner_parsed, list):
                    return inner_parsed
                return [inner_parsed]
            except (json.JSONDecodeError, TypeError):
                return []
        return [data]

    return []


async def main_async():
    parser = argparse.ArgumentParser(description="Mayo Quadratic eGFR Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics from patient_information
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        demo_data = parse_mcp_result(demo_result)

        if not demo_data:
            print(f"Error: No patient found with ID {patient_id}")
            return

        patient_info = demo_data[0]
        gender = patient_info.get("gender", "")
        age = None

        # Calculate age from birth_date if available
        birth_date = patient_info.get("birth_date")
        if birth_date:
            from datetime import date
            today = date.today()
            birth = date.fromisoformat(str(birth_date)) if isinstance(birth_date, str) else birth_date
            age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))

        # If age not available from birth_date, try visit_inpatient
        if age is None:
            age_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1"
                }
            )
            age_data = parse_mcp_result(age_result)
            if age_data:
                raw_age = age_data[0].get("patient_age")
                age_unit = age_data[0].get("patient_age_unit", "year")
                if raw_age is not None:
                    if age_unit and "year" in str(age_unit).lower():
                        age = int(raw_age)
                    else:
                        age = int(raw_age)  # Assume years if unit unclear

        # Get serum creatinine (most recent Serum or Plasma, not Urine/Clearance)
        scr_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT test_result, unit, report_time 
                         FROM laboratory_result 
                         WHERE patient_id = '{patient_id}' 
                         AND (test_item_name ILIKE '%Creatinine%Serum%' OR test_item_name ILIKE '%Creatinine%Plasma%')
                         AND test_item_name NOT ILIKE '%Clearance%'
                         AND test_item_name NOT ILIKE '%Urine%'
                         AND is_valid IS NOT FALSE
                         ORDER BY report_time DESC LIMIT 1"""
            }
        )
        scr_data = parse_mcp_result(scr_result)

        if not scr_data:
            # Broader fallback search
            scr_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""SELECT test_result, unit, report_time 
                             FROM laboratory_result 
                             WHERE patient_id = '{patient_id}' 
                             AND test_item_name ILIKE '%Creatinine%' 
                             AND test_item_name NOT ILIKE '%Clearance%'
                             AND test_item_name NOT ILIKE '%Urine%'
                             AND test_item_name NOT ILIKE '%Albumin%'
                             AND is_valid IS NOT FALSE
                             ORDER BY report_time DESC LIMIT 1"""
                }
            )
            scr_data = parse_mcp_result(scr_result)

        if not scr_data:
            print(f"Error: No serum creatinine found for patient {patient_id}")
            return

        scr_record = scr_data[0]
        serum_creatinine = float(scr_record.get("test_result", 0))

        if age is None:
            print(f"Error: Cannot calculate Mayo Quadratic eGFR without age")
            return

        # Calculate Mayo Quadratic eGFR
        result = calculate_mayo_quadratic_egfr(serum_creatinine, age, gender)

        # Print results
        print("=" * 60)
        print("Mayo Quadratic eGFR Calculation Result")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Serum Creatinine: {serum_creatinine} mg/dL")
        if result["scr_floor_applied"]:
            print(f"  (Floor applied: SCr < 0.8, using {result['scr_used']} mg/dL)")
        print(f"Age: {age} years")
        print(f"Sex: {gender}")
        if result["is_female_adjustment"]:
            print("  (Female adjustment of -0.205 applied)")
        print()
        print("Calculation Components:")
        comp = result["log_gfr_components"]
        print(f"  Intercept:              {comp['intercept']}")
        print(f"  5.249/SCr term:        +{comp['reciprocal_scr_term']}")
        print(f"  -2.114/SCr² term:      {comp['reciprocal_scr_squared_term']}")
        print(f"  -0.00686 × Age term:   {comp['age_term']}")
        if result["is_female_adjustment"]:
            print(f"  Female adjustment:      {comp['female_adjustment']}")
        print()
        print(f"Mayo Quadratic eGFR: {result['mayo_quadratic_eGFR']} mL/min/1.73 m²")
        print(f"CKD Stage: {result['CKD_stage']} — {result['CKD_description']}")
        print("=" * 60)

    finally:
        try:
            await manager.cleanup()
        except Exception:
            pass


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
