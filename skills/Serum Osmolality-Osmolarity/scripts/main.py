#!/usr/bin/env python3
"""
Serum Osmolality/Osmolarity Calculator

Calculates serum osmolality and osmolar gap to help identify unmeasured
osmotically active substances such as toxic alcohols.

Also calculates glucose-corrected sodium for hyperglycemic patients.

Formula:
  Calculated Osmolality = 2 × Na + Glucose/18 + BUN/2.8
  Corrected Na = Measured Na + 1.6 × (Glucose - 100) / 100
  Osmolar Gap = Measured Osmolality - Calculated Osmolality
"""

import argparse
import os
import psycopg2
import json
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(description="Serum Osmolality/Osmolarity Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    # Connect to the database
    db_dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(db_dsn)
    cursor = conn.cursor()

    # Query lab results with report_time so we can match concurrent labs
    sql_query = """
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = %s
      AND (is_valid IS NULL OR is_valid = true)
      AND (
        LOWER(test_item_name) LIKE '%%sodium%%'
        OR LOWER(test_item_name) LIKE '%%glucose%%'
        OR LOWER(test_item_name) LIKE '%%bun%%'
        OR LOWER(test_item_name) LIKE '%%urea nitrogen%%'
        OR LOWER(test_item_name) LIKE '%%osmol%%'
        OR LOWER(test_item_name) LIKE '%%ethanol%%'
        OR LOWER(test_item_name) LIKE '%%alcohol%%'
      )
    ORDER BY report_time ASC
    """

    cursor.execute(sql_query, (patient_id,))
    rows = cursor.fetchall()

    # Group lab values by time to find concurrent draws
    # We round times to the nearest minute for grouping
    labs_by_time = defaultdict(dict)
    ethanol = None
    toxic_alcohols = {}

    for row in rows:
        item_name = row[0].lower()
        test_result = row[1]
        unit = row[2].lower() if row[2] else ""
        report_time = row[3]
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        # Skip urine results - we only want serum/plasma/blood values
        is_urine = "urine" in item_name

        # Round time to nearest minute for grouping
        time_key = report_time.strftime("%Y-%m-%d %H:%M") if report_time else "unknown"

        if "sodium" in item_name and not is_urine:
            # Skip corrected/adjusted sodium entries — we need MEASURED sodium
            if "corrected" in item_name or "adjusted" in item_name:
                continue
            if "sodium" not in labs_by_time[time_key]:
                labs_by_time[time_key]["sodium"] = value
        elif "glucose" in item_name and not is_urine:
            if "glucose" not in labs_by_time[time_key]:
                labs_by_time[time_key]["glucose"] = value
        elif ("bun" in item_name or "urea nitrogen" in item_name) and not is_urine:
            if "bun" not in labs_by_time[time_key]:
                labs_by_time[time_key]["bun"] = value
        elif "osmol" in item_name and not is_urine:
            if "osmolality" not in labs_by_time[time_key]:
                labs_by_time[time_key]["osmolality"] = value
        elif "methanol" in item_name:
            toxic_alcohols["methanol"] = {"value": value, "unit": unit}
        elif "ethylene glycol" in item_name:
            toxic_alcohols["ethylene_glycol"] = {"value": value, "unit": unit}
        elif "isopropyl" in item_name:
            toxic_alcohols["isopropyl_alcohol"] = {"value": value, "unit": unit}
        elif "ethanol" in item_name:
            if ethanol is None:
                ethanol = value

    cursor.close()
    conn.close()

    # Find the best time point: prefer the one with the most concurrent lab values,
    # especially measured osmolality + sodium + glucose + BUN
    best_time = None
    best_count = 0
    best_has_osmol = False
    for time_key, labs in labs_by_time.items():
        count = len(labs)
        has_osmol = "osmolality" in labs
        # Prefer time points with osmolality, then most labs
        if (has_osmol and not best_has_osmol) or (has_osmol == best_has_osmol and count > best_count):
            best_time = time_key
            best_count = count
            best_has_osmol = has_osmol

    # Extract values from the best concurrent time point
    if best_time is None:
        # Fallback: just take the latest values
        sodium = None
        glucose = None
        bun = None
        measured_osmolality = None
        for time_key in sorted(labs_by_time.keys(), reverse=True):
            labs = labs_by_time[time_key]
            if sodium is None and "sodium" in labs:
                sodium = labs["sodium"]
            if glucose is None and "glucose" in labs:
                glucose = labs["glucose"]
            if bun is None and "bun" in labs:
                bun = labs["bun"]
            if measured_osmolality is None and "osmolality" in labs:
                measured_osmolality = labs["osmolality"]
    else:
        # Use labs from the best concurrent time point
        best_labs = labs_by_time[best_time]
        sodium = best_labs.get("sodium")
        glucose = best_labs.get("glucose")
        bun = best_labs.get("bun")
        measured_osmolality = best_labs.get("osmolality")

        # If sodium is missing from the best time, find the nearest sodium
        if sodium is None:
            for time_key in sorted(labs_by_time.keys()):
                if "sodium" in labs_by_time[time_key]:
                    sodium = labs_by_time[time_key]["sodium"]
                    break

        # If glucose or BUN missing from best time, find nearest
        if glucose is None:
            for time_key in sorted(labs_by_time.keys()):
                if "glucose" in labs_by_time[time_key]:
                    glucose = labs_by_time[time_key]["glucose"]
                    break
        if bun is None:
            for time_key in sorted(labs_by_time.keys()):
                if "bun" in labs_by_time[time_key]:
                    bun = labs_by_time[time_key]["bun"]
                    break

    print(f"=== Serum Osmolality/Osmolarity for Patient {patient_id} ===")
    print()

    if sodium is None or glucose is None or bun is None:
        print("ERROR: Missing required lab values.")
        if sodium is None:
            print("  - Missing: Sodium")
        if glucose is None:
            print("  - Missing: Glucose")
        if bun is None:
            print("  - Missing: BUN")
        return

    # Calculate glucose-corrected sodium
    # Corrected Na = Measured Na + 1.6 × (Glucose - 100) / 100
    if glucose > 100:
        sodium_correction = 1.6 * (glucose - 100) / 100
        corrected_sodium = sodium + sodium_correction
    else:
        sodium_correction = 0
        corrected_sodium = sodium

    print(f"Input Lab Values (from concurrent draw at {best_time}):")
    print(f"  Sodium (measured):   {sodium} mEq/L")
    if glucose > 100:
        print(f"  Glucose:             {glucose} mg/dL")
        print(f"  Corrected Sodium:    {corrected_sodium:.1f} mEq/L (Na + 1.6 × (Glucose - 100) / 100 = {sodium} + {sodium_correction:.1f})")
    else:
        print(f"  Glucose:             {glucose} mg/dL")
    print(f"  BUN:                 {bun} mg/dL")
    if ethanol is not None:
        print(f"  Ethanol:             {ethanol} mg/dL")
    if measured_osmolality is not None:
        print(f"  Measured Osmolality: {measured_osmolality} mOsm/kg")
    if toxic_alcohols:
        for name, info in toxic_alcohols.items():
            print(f"  {name}: {info['value']} {info['unit']}")
    print()

    # Calculate serum osmolality using the standard formula with MEASURED sodium
    # Serum Osmolality = 2 × [Na] + [Glucose]/18 + [BUN]/2.8 + [Ethanol]/4.6
    # IMPORTANT: Use measured (uncorrected) sodium, NOT glucose-corrected sodium,
    # because the glucose term already accounts for glucose's osmotic contribution.
    glucose_mmol = glucose / 18.0
    bun_mmol = bun / 2.8
    calculated_osmolality = (2 * sodium) + glucose_mmol + bun_mmol

    print(f"Calculation Steps (Standard Formula without Ethanol):")
    print(f"  Using MEASURED sodium ({sodium} mEq/L), NOT corrected sodium ({corrected_sodium:.1f} mEq/L)")
    print(f"  Step 1: 2 × Sodium = 2 × {sodium} = {2 * sodium:.2f} mOsm/kg")
    print(f"  Step 2: Glucose / 18 = {glucose} / 18 = {glucose_mmol:.2f} mOsm/kg")
    print(f"  Step 3: BUN / 2.8 = {bun} / 2.8 = {bun_mmol:.2f} mOsm/kg")
    print(f"  Step 4: Sum = {2*sodium:.2f} + {glucose_mmol:.2f} + {bun_mmol:.2f} = {calculated_osmolality:.2f} mOsm/kg")
    print()

    # If ethanol is present, also calculate ethanol-corrected osmolality
    ethanol_mmol = None
    calculated_osmolality_corrected = None
    if ethanol is not None and ethanol > 0:
        ethanol_mmol = ethanol / 4.6
        calculated_osmolality_corrected = calculated_osmolality + ethanol_mmol
        print(f"Ethanol-Corrected Calculation:")
        print(f"  Ethanol contribution: {ethanol} / 4.6 = {ethanol_mmol:.2f} mOsm/kg")
        print(f"  Ethanol-corrected Osmolality = {calculated_osmolality:.2f} + {ethanol_mmol:.2f} = {calculated_osmolality_corrected:.2f} mOsm/kg")
        print()

    print(f"Calculated Serum Osmolality: {calculated_osmolality:.2f} mOsm/kg")
    print()

    # Interpretation of calculated osmolality
    if calculated_osmolality < 275:
        print("Interpretation of Calculated Osmolality: Hypoosmolar (< 275 mOsm/kg)")
    elif calculated_osmolality > 295:
        print("Interpretation of Calculated Osmolality: Hyperosmolar (> 295 mOsm/kg)")
    else:
        print("Interpretation of Calculated Osmolality: Normal range (275-295 mOsm/kg)")
    print()

    # Calculate osmolar gap if measured osmolality is available
    osmolar_gap = None
    osmolar_gap_corrected = None
    if measured_osmolality is not None:
        osmolar_gap = measured_osmolality - calculated_osmolality
        print(f"Osmolar Gap (Uncorrected):")
        print(f"  Measured Osmolality: {measured_osmolality} mOsm/kg")
        print(f"  Calculated Osmolality: {calculated_osmolality:.2f} mOsm/kg")
        print(f"  Osmolar Gap = Measured - Calculated = {measured_osmolality} - {calculated_osmolality:.2f} = {osmolar_gap:.2f} mOsm/kg")

        if calculated_osmolality_corrected is not None:
            osmolar_gap_corrected = measured_osmolality - calculated_osmolality_corrected
            print(f"\nOsmolar Gap (Ethanol-Corrected):")
            print(f"  Ethanol-Corrected Calculated Osmolality: {calculated_osmolality_corrected:.2f} mOsm/kg")
            print(f"  Osmolar Gap = Measured - Corrected = {measured_osmolality} - {calculated_osmolality_corrected:.2f} = {osmolar_gap_corrected:.2f} mOsm/kg")

        print()

        # Use ethanol-corrected gap for interpretation if ethanol is present
        gap_for_interpretation = osmolar_gap_corrected if osmolar_gap_corrected is not None else osmolar_gap
        gap_label = "Ethanol-Corrected Osmolar Gap" if osmolar_gap_corrected is not None else "Osmolar Gap"

        print(f"Interpretation of {gap_label} ({gap_for_interpretation:.2f} mOsm/kg):")
        if gap_for_interpretation > 50:
            print("  Markedly elevated (> 50 mOsm/kg) – highly suggestive of toxic alcohol poisoning; requires immediate treatment")
        elif gap_for_interpretation > 25:
            print("  Significantly elevated (25-50 mOsm/kg) – strongly suggests presence of unmeasured osmotically active substances (e.g., toxic alcohols)")
        elif gap_for_interpretation > 10:
            print("  Mildly elevated (10-25 mOsm/kg) – consider toxic alcohol or other osmoles; may be early ingestion")
        elif gap_for_interpretation < -10:
            print("  Negative osmolar gap (< -10 mOsm/kg) – may indicate laboratory error or rarely, severe hyperlipidemia/hyperproteinemia")
        else:
            print("  Normal osmolar gap (<= 10 mOsm/kg) – no significant unmeasured osmoles detected")

        print()
        print("  Note: A normal osmolar gap does NOT rule out toxic alcohol ingestion,")
        print("  as the gap narrows over time as alcohols are metabolized to their toxic metabolites.")
        print("  Correlate with anion gap, clinical presentation, and direct alcohol levels when available.")

        if toxic_alcohols:
            print()
            print("  ⚠ DETECTED TOXIC ALCOHOLS IN LAB RESULTS:")
            for name, info in toxic_alcohols.items():
                print(f"    - {name}: {info['value']} {info['unit']}")
            print("  This finding strongly supports toxic alcohol ingestion as the cause of the elevated osmolar gap.")
    else:
        print("Measured serum osmolality not available - cannot calculate osmolar gap.")

    # Output structured JSON result
    result = {
        "patient_id": patient_id,
        "sodium_measured": sodium,
        "sodium_corrected": round(corrected_sodium, 1),
        "glucose": glucose,
        "bun": bun,
        "ethanol": ethanol,
        "calculated_osmolality": round(calculated_osmolality, 2),
        "calculated_osmolality_ethanol_corrected": round(calculated_osmolality_corrected, 2) if calculated_osmolality_corrected is not None else None,
        "measured_osmolality": measured_osmolality,
        "osmolar_gap": round(osmolar_gap, 2) if osmolar_gap is not None else None,
        "osmolar_gap_ethanol_corrected": round(osmolar_gap_corrected, 2) if osmolar_gap_corrected is not None else None,
        "toxic_alcohols_detected": {k: v for k, v in toxic_alcohols.items()} if toxic_alcohols else None,
    }
    print()
    print(f"=== JSON Output ===")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()