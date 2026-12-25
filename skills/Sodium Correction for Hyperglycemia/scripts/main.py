#!/usr/bin/env python3
"""
Sodium Correction for Hyperglycemia Calculator

Corrects measured serum sodium for the dilutional effect of hyperglycemia.
Formula: Corrected Na+ = Measured Na+ + 1.6 × (Glucose - 100) / 100
  (for glucose > 100 mg/dL; no correction if glucose ≤ 100 mg/dL)
"""

import os
import sys
import argparse
import asyncio
import json
from mymcp.manager import MCPManager


def convert_glucose_to_mgdl(value, unit):
    """Convert glucose to mg/dL if in mmol/L."""
    if unit and "mmol" in unit.lower():
        return value * 18.018
    return value


def convert_sodium_to_meqdl(value, unit):
    """Sodium: mmol/L = mEq/L, so no conversion needed."""
    return value


def parse_mcp_result(result):
    """Parse the MCP executor result and extract the record list."""
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        data = result

    # Expected format: [{"sql_id": 0, "result": [...records...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                # Result might be a string like "No results returned"
                return []
            if isinstance(inner, list):
                return inner

    # Fallback: if it's already a list of records
    if isinstance(data, list):
        return data

    return []


async def get_lab_values(manager, patient_id):
    """Retrieve the most recent paired sodium and glucose values from the same report time."""

    # Query for sodium
    sodium_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN ('Sodium', 'Sodium, Serum', 'Sodium (repeat)')
      AND unit IN ('mEq/L', 'mmol/L')
      AND (is_valid = true OR is_valid IS NULL)
    ORDER BY report_time ASC
    """

    sodium_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sodium_query}
    )

    # Query for glucose
    glucose_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN (
          'Glucose',
          'Glucose, serum',
          'Glucose, Serum',
          'Glucose (serum)',
          'Glucose (plasma)',
          'Glucose, plasma',
          'Glucose, POC',
          'Glucose (POC)',
          'Glucose, bedside',
          'Glucose, capillary (random)',
          'Glucose (whole blood)',
          'Glucose, Whole Blood (POC)',
          'Glucose, capillary (POC)',
          'Plasma Glucose (concurrent)',
          'Glucose, random',
          'Glucose, fasting',
          'Glucose (concurrent with C-peptide)'
      )
      AND unit IN ('mg/dL', 'mmol/L')
      AND (is_valid = true OR is_valid IS NULL)
    ORDER BY report_time ASC,
      CASE test_item_name
        WHEN 'Glucose, random' THEN 1
        WHEN 'Glucose' THEN 2
        WHEN 'Glucose, Serum' THEN 3
        WHEN 'Glucose, serum' THEN 3
        WHEN 'Glucose (serum)' THEN 4
        WHEN 'Plasma Glucose (concurrent)' THEN 5
        WHEN 'Glucose (concurrent with C-peptide)' THEN 6
        WHEN 'Glucose, fasting' THEN 7
        ELSE 8
      END ASC
    """

    glucose_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": glucose_query}
    )

    # Parse sodium results
    # MCP executor returns: [{"sql_id": 0, "result": [...records...]}]
    sodium_records = parse_mcp_result(sodium_result)
    glucose_records = parse_mcp_result(glucose_result)

    return sodium_records, glucose_records


def find_paired_values(sodium_records, glucose_records):
    """Find the earliest sodium and glucose from the same report_time (initial presentation)."""
    # Build dictionaries keyed by report_time
    sodium_by_time = {}
    for rec in sodium_records:
        rt = rec.get("report_time")
        if rt:
            sodium_by_time[rt] = rec

    glucose_by_time = {}
    for rec in glucose_records:
        rt = rec.get("report_time")
        if rt:
            glucose_by_time[rt] = rec

    # Find matching report times
    common_times = set(sodium_by_time.keys()) & set(glucose_by_time.keys())

    if common_times:
        # Use the earliest matching time (initial presentation)
        earliest = min(common_times)
        return sodium_by_time[earliest], glucose_by_time[earliest]

    # If no exact match, use the earliest sodium and select the best glucose
    if sodium_records and glucose_records:
        sodium_rec = sodium_records[0]
        # Prefer glucose most likely drawn with the same panel as sodium (BMP/CMP):
        # 'Glucose, random' > 'Glucose' > 'Glucose, Serum' > 'Plasma Glucose (concurrent)'
        # Deprioritize 'Glucose, fasting' since fasting panels are often drawn separately
        preferred_order = [
            'Glucose, random',
            'Glucose',
            'Glucose, Serum',
            'Glucose, serum',
            'Glucose (serum)',
            'Glucose (plasma)',
            'Glucose, plasma',
            'Plasma Glucose (concurrent)',
            'Glucose (concurrent with C-peptide)',
            'Glucose, POC',
            'Glucose (POC)',
            'Glucose, bedside',
            'Glucose, capillary (random)',
            'Glucose (whole blood)',
            'Glucose, Whole Blood (POC)',
            'Glucose, capillary (POC)',
            'Glucose, fasting',
        ]
        glucose_by_name = {rec.get('test_item_name'): rec for rec in glucose_records}
        for name in preferred_order:
            if name in glucose_by_name:
                return sodium_rec, glucose_by_name[name]
        # Fallback to first glucose record
        return sodium_rec, glucose_records[0]

    return None, None


def calculate_corrected_sodium(measured_sodium_meqL, glucose_mgdl):
    """Apply the Katz correction factor for hyperglycemia."""
    if glucose_mgdl <= 100:
        correction = 0.0
    else:
        correction = 1.6 * (glucose_mgdl - 100) / 100

    corrected_sodium = measured_sodium_meqL + correction
    return corrected_sodium, correction


async def main():
    parser = argparse.ArgumentParser(description="Sodium Correction for Hyperglycemia")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        sodium_records, glucose_records = await get_lab_values(manager, patient_id)

        sodium_rec, glucose_rec = find_paired_values(sodium_records, glucose_records)

        if not sodium_rec or not glucose_rec:
            print(f"ERROR: Could not find sodium and/or glucose values for patient {patient_id}")
            sys.exit(1)

        # Parse values
        measured_sodium = float(sodium_rec["test_result"])
        sodium_unit = sodium_rec.get("unit", "mEq/L")
        glucose_value = float(glucose_rec["test_result"])
        glucose_unit = glucose_rec.get("unit", "mg/dL")
        report_time = sodium_rec.get("report_time", "unknown")

        # Convert units
        measured_sodium_meqL = convert_sodium_to_meqdl(measured_sodium, sodium_unit)
        glucose_mgdl = convert_glucose_to_mgdl(glucose_value, glucose_unit)

        # Calculate corrected sodium
        corrected_sodium, correction_amount = calculate_corrected_sodium(measured_sodium_meqL, glucose_mgdl)

        # Output results
        print("=" * 60)
        print("  Sodium Correction for Hyperglycemia")
        print("=" * 60)
        print(f"  Patient ID:              {patient_id}")
        print(f"  Report Time:             {report_time}")
        print(f"  Measured Sodium:         {measured_sodium_meqL:.1f} mEq/L")
        print(f"  Glucose:                 {glucose_mgdl:.0f} mg/dL")
        print(f"  Glucose above 100:       {max(0, glucose_mgdl - 100):.0f} mg/dL")
        print(f"  Correction Factor:       1.6 mEq/L per 100 mg/dL above 100")
        print(f"  Sodium Correction:       +{correction_amount:.2f} mEq/L")
        print(f"  ────────────────────────────────────────")
        print(f"  Corrected Sodium:        {corrected_sodium:.1f} mEq/L")
        print("=" * 60)

        # Interpretation
        if corrected_sodium < 135:
            print("  Interpretation: TRUE HYPONATREMIA — Even after glucose")
            print("  correction, sodium remains below normal. Concurrent")
            print("  hyponatremia exists alongside hyperglycemia.")
        elif corrected_sodium <= 145:
            print("  Interpretation: NORMAL SODIUM after correction — The apparent")
            print("  hyponatremia was dilutional from hyperglycemia.")
        else:
            print("  Interpretation: TRUE HYPERNATREMIA — The patient is hypertonic.")
            print("  Requires careful free water management.")

        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
