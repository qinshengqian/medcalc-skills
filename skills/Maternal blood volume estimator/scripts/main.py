#!/usr/bin/env python3
"""
Maternal Blood Volume Estimator

Estimates maternal circulating blood volume after 34 weeks gestation
using height, weight, and gestational age.

Formula:
  Blood Volume (mL) = 0.75 x [(height_in x 50) + (weight_lb x 25)]

References:
  Kennedy H, Haynes SL, Shelton CL. Maternal body weight and estimated
  circulating blood volume. Br J Anaesth. 2022;129(5):716-725.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime, date

from mymcp.manager import MCPManager


def _parse_sql_result(raw_result):
    """
    Parse the result from MCP run_read_only_sql.
    Handles multiple formats: string JSON, list of dicts with 'result' key, etc.
    Returns the first data row as a dict, or None.
    """
    if not raw_result:
        return None

    # If it's a string, parse as JSON
    if isinstance(raw_result, str):
        try:
            raw_result = json.loads(raw_result)
        except json.JSONDecodeError:
            return None

    # Format: list of objects with 'sql_id' and 'result' keys
    if isinstance(raw_result, list) and len(raw_result) > 0:
        first_item = raw_result[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_val = first_item["result"]
            if isinstance(result_val, str):
                try:
                    rows = json.loads(result_val)
                except json.JSONDecodeError:
                    return None
            elif isinstance(result_val, list):
                rows = result_val
            else:
                return None
            if isinstance(rows, list) and len(rows) > 0:
                return rows[0] if isinstance(rows[0], dict) else None
        # Direct list of row dicts
        elif isinstance(first_item, dict) and "height" in first_item or "exam_conclusion" in first_item:
            return first_item

    # Format: dict with 'result' key
    if isinstance(raw_result, dict) and "result" in raw_result:
        inner = raw_result["result"]
        if isinstance(inner, str):
            try:
                rows = json.loads(inner)
            except json.JSONDecodeError:
                return None
        elif isinstance(inner, list):
            rows = inner
        else:
            return None
        if isinstance(rows, list) and len(rows) > 0:
            return rows[0] if isinstance(rows[0], dict) else None

    return None


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch height, weight, and gestational age data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch height and weight from vital_signs
    vitals_query = f"""
    SELECT height, weight, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND height IS NOT NULL
      AND weight IS NOT NULL
      AND is_valid = TRUE
    ORDER BY measure_time DESC
    LIMIT 1
    """
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_query}
    )

    vitals_data = _parse_sql_result(vitals_result)

    # Fetch EDD from examination_report - look for dating ultrasound or any report with EDD
    edd_query = f"""
    SELECT exam_conclusion, summary_note, exam_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND exam_type LIKE '%%Obstetric%%'
      AND (exam_conclusion ILIKE '%%EDD%%' OR summary_note ILIKE '%%EDD%%'
           OR exam_item_name ILIKE '%%Dating%%')
      AND is_valid = TRUE
    ORDER BY exam_time ASC
    LIMIT 1
    """
    edd_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": edd_query}
    )

    edd_info = _parse_sql_result(edd_result)

    await manager.cleanup()

    return {
        "vitals": vitals_data,
        "edd_info": edd_info
    }


def compute_blood_volume(height_cm: float, weight_kg: float) -> float:
    """
    Calculate estimated maternal blood volume in mL.

    Formula: Blood Volume (mL) = 0.75 x [(height_in x 50) + (weight_lb x 25)]

    Args:
        height_cm: Maternal height in centimeters
        weight_kg: Maternal weight in kilograms

    Returns:
        Estimated blood volume in mL
    """
    # Convert to imperial units
    height_in = height_cm / 2.54
    weight_lb = weight_kg * 2.20462

    # Apply formula
    blood_volume_ml = 0.75 * ((height_in * 50) + (weight_lb * 25))

    return blood_volume_ml


def compute_gestational_age_weeks(edd_str: str, today_str: str = None) -> float:
    """
    Compute gestational age in weeks from EDD.
    GA = 280 - (EDD - today) in days, then convert to weeks.

    Args:
        edd_str: Estimated due date in YYYY-MM-DD format
        today_str: Today's date in YYYY-MM-DD format (defaults to today)

    Returns:
        Gestational age in weeks (float)
    """
    if today_str is None:
        today = date.today()
    else:
        today = datetime.strptime(today_str, "%Y-%m-%d").date()

    edd = datetime.strptime(edd_str, "%Y-%m-%d").date()
    days_remaining = (edd - today).days
    ga_days = 280 - days_remaining
    ga_weeks = ga_days / 7.0
    return ga_weeks


def extract_edd(exam_conclusion: str, summary_note: str) -> str:
    """
    Extract EDD from examination report text fields.
    Looks for date pattern near 'EDD' or 'due date' keywords.

    Args:
        exam_conclusion: The exam conclusion text
        summary_note: The summary note text

    Returns:
        EDD string in YYYY-MM-DD format, or None if not found
    """
    date_pattern = r'(\d{4}-\d{2}-\d{2})'

    # Search in conclusion first, then summary
    for text in [exam_conclusion or '', summary_note or '']:
        # Look for EDD-related context
        edd_contexts = re.findall(r'(?:EDD|due date)[^\n]*?(\d{4}-\d{2}-\d{2})', text, re.IGNORECASE)
        if edd_contexts:
            return edd_contexts[0]
        # Fallback: find any date in the text
        dates = re.findall(date_pattern, text)
        if dates:
            return dates[0]
    return None


async def main(patient_id: str, reference_date: str = None):
    """Main function to compute maternal blood volume estimate."""
    print("=" * 60)
    print("Maternal Blood Volume Estimator")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    if reference_date:
        print(f"Reference Date: {reference_date}")
    print()

    # Fetch data from EHR
    data = await fetch_patient_data(patient_id)

    # Validate data availability
    if not data["vitals"]:
        print("ERROR: No height/weight data found in vital_signs for this patient.")
        return

    vitals = data["vitals"]
    height_cm = float(vitals.get("height", 0))
    weight_kg = float(vitals.get("weight", 0))

    if height_cm <= 0 or weight_kg <= 0:
        print(f"ERROR: Invalid height ({height_cm}) or weight ({weight_kg}) values.")
        return

    print(f"Height: {height_cm} cm")
    print(f"Weight: {weight_kg} kg")

    # Calculate BMI for validity check
    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)
    print(f"BMI: {bmi:.1f} kg/m^2")

    if bmi > 50:
        print("WARNING: BMI > 50. This calculator is not recommended for BMI > 50.")
        print("Results may overestimate blood volume.")

    # Attempt to determine gestational age
    ga_weeks = None
    if data["edd_info"]:
        conclusion = data["edd_info"].get("exam_conclusion", "")
        summary = data["edd_info"].get("summary_note", "")
        edd_str = extract_edd(conclusion, summary)
        if edd_str:
            ga_weeks = compute_gestational_age_weeks(edd_str, reference_date)
            ga_full_weeks = int(ga_weeks)
            ga_remaining_days = round((ga_weeks - ga_full_weeks) * 7)
            print(f"EDD: {edd_str}")
            print(f"Gestational Age: {ga_full_weeks} weeks {ga_remaining_days} days ({ga_weeks:.1f} weeks)")

            if ga_weeks < 34:
                print("WARNING: Gestational age < 34 weeks. This calculator is designed for use after 34 weeks.")

    if ga_weeks is None:
        print("Note: Could not determine gestational age from records.")
        print("This calculator is designed for use after 34 weeks gestation.")

    # Compute blood volume
    blood_volume_ml = compute_blood_volume(height_cm, weight_kg)

    print()
    print("=" * 60)
    print("RESULT")
    print("=" * 60)
    print(f"Estimated Maternal Blood Volume: {blood_volume_ml:.0f} mL")
    print()
    print("Clinical Context:")
    print(f"  - Typical term maternal blood volume: 4500-6500 mL")
    print(f"  - A 500 mL loss = ~{500/blood_volume_ml*100:.1f}% of estimated blood volume")
    print(f"  - A 1000 mL loss = ~{1000/blood_volume_ml*100:.1f}% of estimated blood volume")
    print(f"  - A 1500 mL loss = ~{1500/blood_volume_ml*100:.1f}% of estimated blood volume")
    print()
    print("References:")
    print("  Kennedy H et al. Br J Anaesth. 2022;129(5):716-725.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Estimate maternal blood volume after 34 weeks gestation"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--reference_date",
        type=str,
        required=False,
        default=None,
        help="Reference date for GA calculation (YYYY-MM-DD). Defaults to today."
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id, args.reference_date))