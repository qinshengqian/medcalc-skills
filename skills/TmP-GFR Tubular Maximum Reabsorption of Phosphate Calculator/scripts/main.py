#!/usr/bin/env python3
"""
TmP/GFR (Tubular Maximum Reabsorption of Phosphate) Calculator

Calculates TmP/GFR from spot urine and serum values to assess
renal phosphate handling.
"""

import argparse
import asyncio
import os
import sys

from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str):
    """Query the EHR database for required lab values."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for serum and urine phosphate, creatinine values
    query = f"""
    SELECT test_item_name, test_result, unit, sample_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (
        test_item_name ILIKE '%phosphate%'
        OR test_item_name ILIKE '%phosph%'
        OR test_item_name ILIKE '%creatinine%'
        OR test_item_name ILIKE '%creatinin%'
      )
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_lab_values(raw_data):
    """Parse lab results into a structured dictionary."""
    import json

    labs = {
        "serum_phosphate": None,
        "urine_phosphate": None,
        "serum_creatinine": None,
        "urine_creatinine": None,
    }

    # Normalize raw_data to a Python object
    data = raw_data
    if isinstance(raw_data, str):
        try:
            data = json.loads(raw_data)
        except json.JSONDecodeError:
            pass

    # Extract list of result rows
    results = []

    # Handle various response formats
    if isinstance(data, list):
        # Could be: [{"sql_id": 0, "result": [...]}] or just [{...rows...}]
        if len(data) > 0 and isinstance(data[0], dict):
            if "result" in data[0]:
                # Format: [{"sql_id": 0, "result": [...rows...]}]
                for item in data:
                    if "result" in item:
                        inner = item["result"]
                        if isinstance(inner, str):
                            results.extend(json.loads(inner))
                        elif isinstance(inner, list):
                            results.extend(inner)
                        else:
                            results.append(inner)
            else:
                # Direct list of rows
                results = data
    elif isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                results = json.loads(inner)
            elif isinstance(inner, list):
                # Check if inner is [{"sql_id": 0, "result": [...]}]
                if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                    for item in inner:
                        if "result" in item:
                            res = item["result"]
                            if isinstance(res, str):
                                results.extend(json.loads(res))
                            elif isinstance(res, list):
                                results.extend(res)
                else:
                    results = inner
        elif "rows" in data:
            results = data["rows"]

    for row in results:
        if isinstance(row, dict):
            name = row.get("test_item_name", "").lower()
            sample = row.get("sample_name", "").lower()
            value = row.get("test_result")

            try:
                value = float(value)
            except (ValueError, TypeError):
                continue

            # Urine samples first (more specific matching)
            if "phosphate" in name and "urine" in sample:
                if labs["urine_phosphate"] is None:
                    labs["urine_phosphate"] = value
            elif "creatinine" in name and "urine" in sample:
                if labs["urine_creatinine"] is None:
                    labs["urine_creatinine"] = value
            # Serum samples
            elif "phosphate" in name and ("serum" in sample or "plasma" in sample):
                if labs["serum_phosphate"] is None:
                    labs["serum_phosphate"] = value
            elif "creatinine" in name and ("serum" in sample or "plasma" in sample) and "urine" not in name:
                if labs["serum_creatinine"] is None:
                    labs["serum_creatinine"] = value

    return labs


def calculate_tmp_gfr(serum_phosphate, urine_phosphate, serum_creatinine, urine_creatinine):
    """
    Calculate TmP/GFR and Fractional Excretion of Phosphate.

    TmP/GFR = Serum Phosphate - (Urine Phosphate × Serum Creatinine) / Urine Creatinine
    FePi% = 100 × (Urine Phosphate × Serum Creatinine) / (Serum Phosphate × Urine Creatinine)

    Parameters (all in mg/dL):
        serum_phosphate: Serum phosphate (mg/dL)
        urine_phosphate: Spot urine phosphate (mg/dL)
        serum_creatinine: Serum creatinine (mg/dL)
        urine_creatinine: Spot urine creatinine (mg/dL)

    Returns:
        dict with TmP/GFR, FePi%, and interpretation
    """
    # Calculate fractional excretion of phosphate
    fepi = (urine_phosphate * serum_creatinine) / (serum_phosphate * urine_creatinine)
    fepi_percent = fepi * 100

    # Calculate TmP/GFR
    tmp_gfr = serum_phosphate * (1 - fepi)
    # Equivalent: tmp_gfr = serum_phosphate - (urine_phosphate * serum_creatinine) / urine_creatinine

    # Interpretation
    if tmp_gfr < 2.0:
        interpretation = "Markedly low — significant renal phosphate wasting (consistent with PTH excess, FGF23-mediated wasting, or tubular defect)"
    elif tmp_gfr < 2.5:
        interpretation = "Low — renal phosphate wasting (suggests PTH-mediated or FGF23-mediated phosphate loss)"
    elif tmp_gfr <= 4.2:
        interpretation = "Normal range — appropriate renal phosphate handling"
    else:
        interpretation = "Elevated — renal phosphate retention (suggests hypoparathyroidism or renal failure)"

    # FePi interpretation
    if fepi_percent > 20:
        fepi_interpretation = "Elevated — significant renal phosphate wasting"
    elif fepi_percent > 5:
        fepi_interpretation = "Mildly elevated — some renal phosphate wasting"
    else:
        fepi_interpretation = "Normal — appropriate renal phosphate conservation"

    return {
        "serum_phosphate": serum_phosphate,
        "urine_phosphate": urine_phosphate,
        "serum_creatinine": serum_creatinine,
        "urine_creatinine": urine_creatinine,
        "fepi_percent": round(fepi_percent, 2),
        "tmp_gfr": round(tmp_gfr, 2),
        "interpretation": interpretation,
        "fepi_interpretation": fepi_interpretation,
    }


async def main_async(patient_id: str):
    """Main async function."""
    # Get lab values from database
    raw_data = await get_lab_values(patient_id)
    labs = parse_lab_values(raw_data)

    # Check for missing values
    missing = [k for k, v in labs.items() if v is None]
    if missing:
        print(f"ERROR: Missing required lab values: {', '.join(missing)}")
        print(f"Found values: {labs}")
        sys.exit(1)

    # Calculate TmP/GFR
    result = calculate_tmp_gfr(
        serum_phosphate=labs["serum_phosphate"],
        urine_phosphate=labs["urine_phosphate"],
        serum_creatinine=labs["serum_creatinine"],
        urine_creatinine=labs["urine_creatinine"],
    )

    # Print results
    print("=" * 60)
    print("TmP/GFR (Tubular Maximum Reabsorption of Phosphate) Calculator")
    print("=" * 60)
    print(f"Patient ID:              {patient_id}")
    print(f"Serum Phosphate:         {result['serum_phosphate']} mg/dL")
    print(f"Urine Phosphate:         {result['urine_phosphate']} mg/dL")
    print(f"Serum Creatinine:        {result['serum_creatinine']} mg/dL")
    print(f"Urine Creatinine:        {result['urine_creatinine']} mg/dL")
    print("-" * 60)
    print(f"FePi (Fractional Excretion of Phosphate): {result['fepi_percent']}%")
    print(f"  → {result['fepi_interpretation']}")
    print(f"TmP/GFR:                 {result['tmp_gfr']} mg/dL")
    print(f"  → {result['interpretation']}")
    print("=" * 60)

    # Normal range context
    print(f"\nNormal TmP/GFR range: 2.5 – 4.2 mg/dL")
    print(f"Patient TmP/GFR ({result['tmp_gfr']} mg/dL) is ", end="")
    if result['tmp_gfr'] < 2.5:
        print("BELOW normal — indicates renal phosphate wasting.")
    elif result['tmp_gfr'] > 4.2:
        print("ABOVE normal — indicates renal phosphate retention.")
    else:
        print("within normal range.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="TmP/GFR Calculator — Assess renal phosphate handling"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data lookup"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
