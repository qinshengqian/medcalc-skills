#!/usr/bin/env python3
"""
Absolute Neutrophil Count (ANC) Calculator

Calculates ANC from WBC count and differential (neutrophils % + bands %),
and grades the severity of neutropenia.

ANC = WBC × (Neutrophils% + Bands%) / 100
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_lab_results(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for WBC and differential values."""
    query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%White Blood Cell%'
        OR test_item_name ILIKE '%WBC%'
        OR test_item_name ILIKE '%Neutrophils%%'
        OR test_item_name ILIKE '%Bands%%'
        OR test_item_name ILIKE '%Segment%'
        OR test_item_name ILIKE '%Absolute Neutrophil%'
      )
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Robustly parse the MCP result which may be nested JSON strings
    parsed = result
    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except json.JSONDecodeError:
            return []

    # Iteratively unwrap nested structures
    for _ in range(5):  # max depth 5 to avoid infinite loops
        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except json.JSONDecodeError:
                return []
        elif isinstance(parsed, dict):
            if "result" in parsed:
                parsed = parsed["result"]
            else:
                break
        elif isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                parsed = first_item["result"]
            else:
                break
        else:
            break

    if isinstance(parsed, list):
        return parsed
    return []


def parse_lab_values(rows: list) -> dict:
    """Parse the lab results into structured values."""
    lab_values = {
        "wbc": None,
        "neutrophils_percent": None,
        "bands_percent": None,
        "anc_reported": None,
        "report_time": None,
    }

    for row in rows:
        name = row.get("test_item_name", "").lower()
        value = row.get("test_result", None)
        report_time = row.get("report_time", None)

        if value is None:
            continue

        try:
            numeric_value = float(value)
        except (ValueError, TypeError):
            continue

        if "white blood cell" in name or name.startswith("wbc"):
            if lab_values["wbc"] is None:
                lab_values["wbc"] = numeric_value
                lab_values["report_time"] = report_time
        elif "absolute neutrophil" in name:
            if lab_values["anc_reported"] is None:
                lab_values["anc_reported"] = numeric_value
        elif "band" in name and "percent" not in name and "neutrophil" not in name:
            if lab_values["bands_percent"] is None:
                lab_values["bands_percent"] = numeric_value
        elif "neutrophil" in name and "absolute" not in name:
            if lab_values["neutrophils_percent"] is None:
                lab_values["neutrophils_percent"] = numeric_value

    return lab_values


def calculate_anc(wbc: float, neutrophils_percent: float, bands_percent: float) -> dict:
    """Calculate ANC and determine severity grade."""
    # ANC = WBC × (Neutrophils% + Bands%) / 100
    anc_thousands = wbc * (neutrophils_percent + bands_percent) / 100.0
    anc_cells = anc_thousands * 1000.0

    # Determine severity grade
    if anc_cells >= 1500:
        grade = "Normal"
    elif anc_cells >= 1000:
        grade = "Mild neutropenia"
    elif anc_cells >= 500:
        grade = "Moderate neutropenia"
    elif anc_cells >= 100:
        grade = "Severe neutropenia"
    else:
        grade = "Very severe (profound) neutropenia"

    return {
        "anc_x10e3_per_uL": round(anc_thousands, 3),
        "anc_cells_per_uL": round(anc_cells, 1),
        "severity_grade": grade,
        "calculation": f"ANC = {wbc} × ({neutrophils_percent} + {bands_percent}) / 100 = {round(anc_thousands, 3)} x10³/µL = {round(anc_cells, 1)} cells/µL"
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate Absolute Neutrophil Count (ANC)")
    parser.add_argument("--patient_id", required=True, help="Patient ID to calculate ANC for")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab results from EHR
        rows = await get_lab_results(patient_id, manager)

        if not rows:
            print(json.dumps({"error": f"No relevant lab results found for patient {patient_id}"}))
            sys.exit(1)

        # Parse lab values
        lab_values = parse_lab_values(rows)

        wbc = lab_values["wbc"]
        neutrophils_pct = lab_values["neutrophils_percent"]
        bands_pct = lab_values["bands_percent"] or 0  # Default bands to 0 if not available

        if wbc is None:
            print(json.dumps({"error": "WBC count not found in lab results"}))
            sys.exit(1)
        if neutrophils_pct is None:
            print(json.dumps({"error": "Neutrophil percentage not found in lab results"}))
            sys.exit(1)

        # Calculate ANC
        result = calculate_anc(wbc, neutrophils_pct, bands_pct)

        # Compile output
        output = {
            "patient_id": patient_id,
            "report_time": lab_values["report_time"],
            "inputs": {
                "wbc_x10e3_per_uL": wbc,
                "neutrophils_percent": neutrophils_pct,
                "bands_percent": bands_pct,
            },
            "anc_reported_by_lab_x10e3_per_uL": lab_values.get("anc_reported"),
            "results": result,
            "febrile_neutropenia_note": (
                "ANC < 500 cells/µL meets criteria for severe neutropenia. "
                "If fever ≥ 38.3°C (single) or ≥ 38.0°C (sustained >1hr), "
                "this constitutes febrile neutropenia – a medical emergency requiring "
                "emergent empiric broad-spectrum antibiotics."
                if result["anc_cells_per_uL"] < 500
                else "ANC ≥ 500 cells/µL does not meet severe neutropenia criteria for febrile neutropenia definition."
            )
        }

        print(json.dumps(output, indent=2, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
