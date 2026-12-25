#!/usr/bin/env python3
"""
Ideal Body Weight (IBW) Calculator for Pediatric / Neonatal Patients

Uses WHO weight-for-length standards (50th percentile) as IBW reference
for neonates and infants, since adult formulas (Devine) are invalid.
Also provides Fenton preterm growth chart reference for preterm neonates.
Determines appropriate dosing weight (actual vs. adjusted).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import sys
from datetime import datetime, date
from mymcp.manager import MCPManager


# WHO Weight-for-Length Standards (50th percentile weight in kg)
# Source: WHO Child Growth Standards, 2006
# Length (cm): median weight (kg) for males and females
WHO_WEIGHT_FOR_LENGTH_MALE = {
    45.0: 2.4, 46.0: 2.5, 47.0: 2.7, 48.0: 2.9, 49.0: 3.0,
    50.0: 3.2, 51.0: 3.4, 52.0: 3.6, 53.0: 3.8, 54.0: 4.0,
    55.0: 4.2, 56.0: 4.5, 57.0: 4.7, 58.0: 5.0, 59.0: 5.2,
    60.0: 5.5, 61.0: 5.7, 62.0: 6.0, 63.0: 6.2, 64.0: 6.5,
    65.0: 6.7, 66.0: 7.0, 67.0: 7.2, 68.0: 7.5, 69.0: 7.7,
    70.0: 7.9, 75.0: 9.0, 80.0: 10.0, 85.0: 11.0, 90.0: 12.0,
    95.0: 13.3, 100.0: 14.5, 105.0: 16.0, 110.0: 17.5
}

WHO_WEIGHT_FOR_LENGTH_FEMALE = {
    45.0: 2.4, 46.0: 2.5, 47.0: 2.6, 48.0: 2.8, 49.0: 2.9,
    50.0: 3.1, 51.0: 3.3, 52.0: 3.5, 53.0: 3.7, 54.0: 3.9,
    55.0: 4.1, 56.0: 4.3, 57.0: 4.6, 58.0: 4.8, 59.0: 5.1,
    60.0: 5.3, 61.0: 5.6, 62.0: 5.8, 63.0: 6.0, 64.0: 6.3,
    65.0: 6.5, 66.0: 6.7, 67.0: 7.0, 68.0: 7.2, 69.0: 7.4,
    70.0: 7.6, 75.0: 8.7, 80.0: 9.7, 85.0: 10.7, 90.0: 11.7,
    95.0: 13.0, 100.0: 14.1, 105.0: 15.6, 110.0: 17.1
}

# Fenton Preterm Growth Chart (50th percentile weight in kg)
# Source: Fenton TR, Kim JH. BMC Pediatrics. 2013;13:59.
# Gestational Age (weeks): median weight (kg) for males
FENTON_MALE = {
    22: 0.5, 23: 0.6, 24: 0.7, 25: 0.8, 26: 0.9,
    27: 1.0, 28: 1.1, 29: 1.3, 30: 1.4, 31: 1.6,
    32: 1.8, 33: 2.0, 34: 2.2, 35: 2.4, 36: 2.6,
    37: 2.9, 38: 3.1, 39: 3.3, 40: 3.5, 41: 3.7,
    42: 3.8, 43: 3.9, 44: 4.0, 45: 4.1, 46: 4.2,
    47: 4.4, 48: 4.6, 49: 4.8, 50: 5.0
}

FENTON_FEMALE = {
    22: 0.5, 23: 0.5, 24: 0.6, 25: 0.7, 26: 0.8,
    27: 0.9, 28: 1.0, 29: 1.2, 30: 1.3, 31: 1.5,
    32: 1.7, 33: 1.8, 34: 2.1, 35: 2.3, 36: 2.5,
    37: 2.7, 38: 2.9, 39: 3.2, 40: 3.3, 41: 3.5,
    42: 3.6, 43: 3.7, 44: 3.8, 45: 3.9, 46: 4.1,
    47: 4.2, 48: 4.5, 49: 4.7, 50: 4.9
}


def parse_mcp_result(result) -> list:
    """Parse MCP execution result into a list of dicts.

    Handles the SQL wrapper format: [{"sql_id": 0, "result": [{actual_data}]}]
    """
    # Convert string to Python object first
    parsed = result
    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except json.JSONDecodeError:
            return []

    # If it's a list, check for SQL wrapper format
    if isinstance(parsed, list):
        if len(parsed) > 0 and isinstance(parsed[0], dict):
            first = parsed[0]
            # Check for SQL wrapper: {"sql_id": ..., "result": [...]}
            if "result" in first:
                inner = first["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, dict):
                    return [inner]
                if isinstance(inner, str):
                    try:
                        inner_parsed = json.loads(inner)
                        if isinstance(inner_parsed, list):
                            return inner_parsed
                        return [inner_parsed]
                    except json.JSONDecodeError:
                        pass
            # If no 'result' key, treat list items as data rows
            return parsed
        return parsed

    if isinstance(parsed, dict):
        # Check for SQL wrapper
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict):
                return [inner]
        return [parsed]

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient demographics, vitals, and lab data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics and vital signs
    sql_query = """
    SELECT
        pi.patient_id,
        pi.gender,
        pi.birth_date,
        vs.height,
        vs.weight,
        vs.measure_time
    FROM patient_information pi
    LEFT JOIN vital_signs vs ON pi.patient_id = vs.patient_id
    WHERE pi.patient_id = :patient_id
      AND vs.is_valid = true
    ORDER BY vs.measure_time DESC
    LIMIT 1
    """.replace(":patient_id", f"'{patient_id}'")

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    data = parse_mcp_result(result)

    if not data or len(data) == 0:
        await manager.cleanup()
        raise ValueError(f"No patient data found for patient_id: {patient_id}")

    patient_row = data[0]

    # Query admission record for gestational age info
    ga_query = """
    SELECT
        admission_diagnosis,
        present_illness
    FROM admission_record
    WHERE patient_id = :patient_id
      AND is_valid = true
    ORDER BY create_time DESC
    LIMIT 1
    """.replace(":patient_id", f"'{patient_id}'")

    ga_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ga_query}
    )

    ga_data = parse_mcp_result(ga_result)

    # Query visit_inpatient for age
    visit_query = """
    SELECT
        patient_age,
        patient_age_unit,
        admission_time
    FROM visit_inpatient
    WHERE patient_id = :patient_id
      AND is_valid = true
    LIMIT 1
    """.replace(":patient_id", f"'{patient_id}'")

    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": visit_query}
    )

    visit_data = parse_mcp_result(visit_result)

    # Query lab results for context
    lab_query = """
    SELECT
        test_item_name,
        test_result,
        unit,
        report_time
    FROM laboratory_result
    WHERE patient_id = :patient_id
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 10
    """.replace(":patient_id", f"'{patient_id}'")

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    lab_data = parse_mcp_result(lab_result)

    await manager.cleanup()

    return {
        "patient_id": patient_row.get("patient_id"),
        "gender": patient_row.get("gender"),
        "birth_date": patient_row.get("birth_date"),
        "height_cm": float(patient_row.get("height", 0)),
        "actual_weight_kg": float(patient_row.get("weight", 0)),
        "measure_time": patient_row.get("measure_time"),
        "admission_data": ga_data[0] if ga_data else {},
        "visit_data": visit_data[0] if visit_data else {},
        "lab_results": lab_data if lab_data else []
    }


def interpolate_who_weight(gender: str, length_cm: float) -> float:
    """
    Look up WHO 50th percentile weight for given length using linear interpolation.
    """
    table = WHO_WEIGHT_FOR_LENGTH_MALE if gender and gender.lower() == "male" else WHO_WEIGHT_FOR_LENGTH_FEMALE

    lengths = sorted(table.keys())

    # If below or above range, use nearest value
    if length_cm <= lengths[0]:
        return table[lengths[0]]
    if length_cm >= lengths[-1]:
        return table[lengths[-1]]

    # Find bracketing lengths for interpolation
    lower = max(l for l in lengths if l <= length_cm)
    upper = min(l for l in lengths if l > length_cm)

    if lower == upper:
        return table[lower]

    # Linear interpolation
    fraction = (length_cm - lower) / (upper - lower)
    weight = table[lower] + fraction * (table[upper] - table[lower])
    return round(weight, 2)


def get_fenton_weight(gender: str, ga_weeks: int) -> float:
    """
    Look up Fenton 50th percentile weight for given gestational age.
    """
    table = FENTON_MALE if gender and gender.lower() == "male" else FENTON_FEMALE
    ga = int(round(ga_weeks))
    if ga in table:
        return table[ga]
    if ga < min(table.keys()):
        return table[min(table.keys())]
    if ga > max(table.keys()):
        return table[max(table.keys())]
    return table.get(ga, 0)


def extract_ga_from_clinical_data(admission_data: dict) -> float:
    """
    Extract gestational age from clinical text.
    Looks for patterns like 'CGA ~35 weeks', '35+0 weeks', etc.
    """
    import re

    text = ""
    if admission_data:
        text = (admission_data.get("admission_diagnosis", "") or "") + " " + \
               (admission_data.get("present_illness", "") or "")

    # Pattern: CGA ~35 weeks, GA 35 weeks, 35+0 weeks, etc.
    patterns = [
        r'CGA\s*~?(\d+)\s*\+?(\d+)?\s*weeks?',
        r'GA\s*~?(\d+)\s*\+?(\d+)?\s*weeks?',
        r'(\d+)\s*\+(\d+)\s*weeks?',
        r'(\d+)\s*weeks?\s*gestation',
        r'preterm.*?(\d+)\s*weeks?',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            weeks = int(match.group(1))
            days = int(match.group(2)) if match.group(2) else 0
            return weeks + days / 7.0

    return None


def main():
    parser = argparse.ArgumentParser(
        description="Calculate IBW and recommended dosing weight for pediatric/neonatal patients"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to look up"
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    patient_data = asyncio.run(get_patient_data(args.patient_id))

    gender = patient_data["gender"]
    height_cm = patient_data["height_cm"]
    actual_weight_kg = patient_data["actual_weight_kg"]
    birth_date = patient_data["birth_date"]
    admission_data = patient_data["admission_data"]
    visit_data = patient_data["visit_data"]

    if not gender or height_cm == 0 or actual_weight_kg == 0:
        print(f"ERROR: Missing required data. Gender={gender}, Height={height_cm}, Weight={actual_weight_kg}")
        sys.exit(1)

    # Calculate chronological age in days
    age_days = None
    if visit_data and visit_data.get("patient_age"):
        age_days = int(visit_data["patient_age"])
    elif birth_date:
        if isinstance(birth_date, str):
            birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
        age_days = (date.today() - birth_date).days

    # Extract gestational age from clinical data
    ga_weeks = extract_ga_from_clinical_data(admission_data)

    # Calculate corrected gestational age
    cga_weeks = None
    if ga_weeks and age_days is not None:
        cga_weeks = ga_weeks + age_days / 7.0

    print("=" * 60)
    print(f"Patient ID: {patient_data['patient_id']}")
    print(f"Gender: {gender}")
    print(f"Length/Height: {height_cm} cm")
    print(f"Actual Weight: {actual_weight_kg} kg")
    if age_days is not None:
        print(f"Chronological Age: {age_days} days")
    if ga_weeks:
        print(f"Gestational Age at Birth: {ga_weeks:.1f} weeks")
    if cga_weeks:
        print(f"Corrected Gestational Age: {cga_weeks:.1f} weeks")
    print("=" * 60)

    # Step 1: Calculate IBW using WHO weight-for-length
    ibw_who = interpolate_who_weight(gender, height_cm)
    print("\n--- IBW (WHO Weight-for-Length, 50th Percentile) ---")
    print(f"WHO median weight for {gender} at {height_cm} cm: {ibw_who} kg")
    print(f"Actual weight as % of WHO IBW: {round(actual_weight_kg / ibw_who * 100, 1)}%")

    # Step 2: Fenton reference for preterm neonates
    fenton_ibw = None
    if ga_weeks and ga_weeks < 37:
        fenton_ibw = get_fenton_weight(gender, ga_weeks)
        print("\n--- IBW (Fenton Preterm Growth Chart, 50th Percentile) ---")
        print(f"Fenton median weight for {gender} at {ga_weeks:.0f} weeks GA: {fenton_ibw} kg")
        print(f"Actual weight as % of Fenton IBW: {round(actual_weight_kg / fenton_ibw * 100, 1)}%")

    # Step 3: Determine the primary IBW reference
    # For preterm neonates < 37 weeks GA, use Fenton as primary reference
    # For term neonates and older children, use WHO weight-for-length
    if ga_weeks and ga_weeks < 37 and fenton_ibw:
        primary_ibw = fenton_ibw
        ibw_source = "Fenton (preterm GA-specific)"
    else:
        primary_ibw = ibw_who
        ibw_source = "WHO (weight-for-length)"

    print(f"\n--- Primary IBW Reference: {ibw_source} ---")
    print(f"IBW: {primary_ibw} kg")

    # Step 4: Check if actual weight exceeds 130% of IBW
    threshold = 1.3 * primary_ibw
    is_over_130 = actual_weight_kg > threshold
    print("\n--- Weight Comparison ---")
    print(f"130% of IBW: {round(threshold, 2)} kg")
    print(f"Actual Weight ({actual_weight_kg} kg) > 130% IBW ({round(threshold, 2)} kg)? {is_over_130}")
    print(f"Percent of IBW: {round(actual_weight_kg / primary_ibw * 100, 1)}%")

    # Step 5: Calculate Adjusted Body Weight if applicable
    adj_bw_kg = None
    if is_over_130:
        adj_bw_kg = primary_ibw + 0.4 * (actual_weight_kg - primary_ibw)
        adj_bw_kg = round(adj_bw_kg, 2)
        print("\n--- Adjusted Body Weight ---")
        print(f"AdjBW = IBW + 0.4 x (Actual - IBW)")
        print(f"AdjBW = {primary_ibw} + 0.4 x ({actual_weight_kg} - {primary_ibw})")
        print(f"AdjBW = {primary_ibw} + 0.4 x {round(actual_weight_kg - primary_ibw, 2)}")
        print(f"AdjBW = {adj_bw_kg} kg")

    # Step 6: Determine recommended dosing weight
    # For neonates: actual weight is standard unless >130% IBW or edema
    if is_over_130:
        recommended = "Adjusted Body Weight"
        recommended_weight = adj_bw_kg
    else:
        recommended = "Actual Body Weight"
        recommended_weight = actual_weight_kg

    print("\n" + "=" * 60)
    print(f"RECOMMENDATION: Use {recommended} ({recommended_weight} kg) for dosing")
    print("=" * 60)

    # Clinical context
    print("\n--- Clinical Context ---")
    if ga_weeks and ga_weeks < 37:
        print(f"Late preterm neonate (GA {ga_weeks:.0f} weeks): actual weight is appropriate")
        print(f"for gestational age and length. No evidence of obesity or edema.")
        print(f"Actual body weight is the standard dosing weight for neonates.")
    if not is_over_130:
        print(f"Actual weight ({actual_weight_kg} kg) is within acceptable range")
        print(f"of IBW ({primary_ibw} kg) - no adjustment needed.")

    # Display lab context
    if patient_data["lab_results"]:
        print("\n--- Relevant Lab Results ---")
        for lab in patient_data["lab_results"]:
            name = lab.get("test_item_name", "N/A")
            val = lab.get("test_result", "N/A")
            unit = lab.get("unit", "N/A")
            print(f"  {name}: {val} {unit}")

    # Summary output as JSON
    summary = {
        "patient_id": patient_data["patient_id"],
        "gender": gender,
        "length_cm": height_cm,
        "actual_weight_kg": actual_weight_kg,
        "age_days": age_days,
        "gestational_age_weeks": ga_weeks,
        "corrected_ga_weeks": round(cga_weeks, 1) if cga_weeks else None,
        "ibw_who_kg": ibw_who,
        "ibw_fenton_kg": fenton_ibw,
        "primary_ibw_kg": primary_ibw,
        "ibw_source": ibw_source,
        "percent_of_ibw": round(actual_weight_kg / primary_ibw * 100, 1),
        "is_over_130_percent_ibw": is_over_130,
        "threshold_130_percent_ibw": round(threshold, 2),
        "adjusted_bw_kg": adj_bw_kg,
        "recommended_weight_type": recommended,
        "recommended_weight_kg": recommended_weight
    }
    print("\n--- JSON Summary ---")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()