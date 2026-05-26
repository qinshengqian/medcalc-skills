#!/usr/bin/env python3
"""
Fractional Excretion of Sodium (FENa) Calculator

Determines if acute kidney injury is due to prerenal or intrinsic renal pathology
by measuring the percentage of sodium filtered by the kidneys that is excreted in urine.

Formula: FENa = (U_Na × S_Cr) / (S_Na × U_Cr) × 100

Interpretation:
  - FENa < 1%  → Prerenal azotemia (volume-responsive)
  - FENa 1-2%  → Indeterminate
  - FENa > 2%  → Intrinsic renal injury (ATN)
"""

import argparse
import asyncio
import os
import sys
from mymcp.manager import MCPManager


async def get_lab_values(manager, patient_id):
    """Query EHR database for urine and serum sodium and creatinine values."""

    # Query for urine sodium, urine creatinine, serum sodium, serum creatinine
    query = f"""
    SELECT test_item_name, test_result, unit, sample_name, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%urine sodium%'
        OR test_item_name ILIKE '%urine creatinine%'
        OR test_item_name ILIKE '%sodium%'
        OR test_item_name ILIKE '%creatinine%'
      )
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    return result


def parse_lab_values(raw_results):
    """Parse lab results to extract the most recent values for each parameter."""
    import json

    # Parse the result
    if isinstance(raw_results, str):
        data = json.loads(raw_results)
    else:
        data = raw_results

    # Navigate the MCP result structure: [{"sql_id": 0, "result": [...rows...]}]
    rows = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                if "result" in item:
                    rows.extend(item["result"])
                else:
                    rows.append(item)
            else:
                rows.append(item)
    elif isinstance(data, dict):
        rows = data.get("result", [])
        if isinstance(rows, str):
            rows = json.loads(rows)

    urine_na = None
    urine_cr = None
    serum_na = None
    serum_cr = None

    for row in rows:
        if isinstance(row, dict):
            name = row.get("test_item_name", "").lower()
            sample = row.get("sample_name", "").lower()
            result_val = row.get("test_result")

            if result_val is None:
                continue

            try:
                val = float(result_val)
            except (ValueError, TypeError):
                continue

            # Urine sodium
            if "urine" in name and "sodium" in name or ("sodium" in name and "urine" in sample):
                if urine_na is None:
                    urine_na = val

            # Urine creatinine
            elif "urine" in name and "creatinine" in name or ("creatinine" in name and "urine" in sample):
                if urine_cr is None:
                    urine_cr = val

            # Serum sodium (not urine)
            elif "sodium" in name and "urine" not in name and "urine" not in sample and "ck" not in name:
                if serum_na is None:
                    serum_na = val

            # Serum creatinine (not urine, not CK)
            elif "creatinine" in name and "urine" not in name and "urine" not in sample and "ck" not in name and "creatine kinase" not in name:
                if serum_cr is None:
                    serum_cr = val

    return urine_na, urine_cr, serum_na, serum_cr


def calculate_fena(urine_na, urine_cr, serum_na, serum_cr):
    """Calculate Fractional Excretion of Sodium."""
    if any(v is None or v == 0 for v in [urine_na, urine_cr, serum_na, serum_cr]):
        return None

    fena = (urine_na * serum_cr) / (serum_na * urine_cr) * 100
    return fena


def interpret_fena(fena):
    """Provide clinical interpretation of FENa value."""
    if fena is None:
        return "Unable to calculate - missing or invalid values"

    if fena < 1:
        return (
            f"FENa = {fena:.2f}% (< 1%): Consistent with PRERENAL azotemia. "
            f"Kidneys are appropriately conserving sodium in response to perceived hypoperfusion. "
            f"Aggressive fluid resuscitation is warranted."
        )
    elif fena <= 2:
        return (
            f"FENa = {fena:.2f}% (1-2%): Indeterminate/gray zone. "
            f"Consider clinical context, diuretic use, and alternative indices (e.g., FEUrea). "
            f"May represent early ATN or mixed picture."
        )
    else:
        return (
            f"FENa = {fena:.2f}% (> 2%): Consistent with INTRINSIC renal injury (ATN). "
            f"Tubular damage has impaired sodium reabsorption. "
            f"Fluid resuscitation alone unlikely to reverse; consider nephrology consult."
        )


async def main():
    parser = argparse.ArgumentParser(description="Calculate Fractional Excretion of Sodium (FENa)")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab values from EHR
        raw_results = await get_lab_values(manager, patient_id)
        urine_na, urine_cr, serum_na, serum_cr = parse_lab_values(raw_results)

        # Display inputs
        print("=" * 60)
        print("Fractional Excretion of Sodium (FENa) Calculator")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Lab Values Retrieved:")
        print(f"  Urine Sodium:     {urine_na} mEq/L" if urine_na is not None else "  Urine Sodium:     NOT FOUND")
        print(f"  Urine Creatinine:  {urine_cr} mg/dL" if urine_cr is not None else "  Urine Creatinine:  NOT FOUND")
        print(f"  Serum Sodium:     {serum_na} mEq/L" if serum_na is not None else "  Serum Sodium:     NOT FOUND")
        print(f"  Serum Creatinine:  {serum_cr} mg/dL" if serum_cr is not None else "  Serum Creatinine:  NOT FOUND")
        print()

        # Check for missing values
        missing = []
        if urine_na is None:
            missing.append("Urine Sodium")
        if urine_cr is None:
            missing.append("Urine Creatinine")
        if serum_na is None:
            missing.append("Serum Sodium")
        if serum_cr is None:
            missing.append("Serum Creatinine")

        if missing:
            print(f"ERROR: Missing required values: {', '.join(missing)}")
            print("Cannot calculate FENa without all four values.")
            sys.exit(1)

        # Calculate FENa
        print("Calculation:")
        print(f"  FENa = (U_Na × S_Cr) / (S_Na × U_Cr) × 100")
        print(f"  FENa = ({urine_na} × {serum_cr}) / ({serum_na} × {urine_cr}) × 100")
        print(f"  FENa = {urine_na * serum_cr:.1f} / {serum_na * urine_cr:.1f} × 100")

        fena = calculate_fena(urine_na, urine_cr, serum_na, serum_cr)
        print(f"  FENa = {fena:.2f}%")
        print()

        # Interpretation
        print("Interpretation:")
        print(f"  {interpret_fena(fena)}")
        print()
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
