#!/usr/bin/env python3
"""
Oxygenation Index (OI) Calculator

Calculates OI = (FiO2% × MAP) / PaO2
Also calculates P/F ratio = PaO2 / (FiO2 / 100)

Data sources from EHR:
- PaO2 from laboratory_result table
- FiO2 and Mean Airway Pressure (MAP) from clinical ventilator settings
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str, manager: MCPManager, fio2_override: float = None) -> dict:
    """Fetch PaO2 and FiO2 from the EHR laboratory results.

    When multiple ABG panels exist, attempts to match PaO2 to the FiO2 override
    value so that the correct blood gas panel is used for the calculation.
    """

    # Query for all relevant ABG values, ordered by report_time
    # Use row number as a sequential index to identify proximity within panels
    lab_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%pao2%' OR test_item_name ILIKE '%po2%' OR test_item_name ILIKE '%fio2%')
    ORDER BY report_time DESC NULLS LAST;
    """

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Parse lab results
    data = {"fio2": None, "pao2": None}

    result_str = lab_result
    if isinstance(lab_result, dict) and "result" in lab_result:
        result_str = lab_result["result"]

    if result_str:
        if isinstance(result_str, str):
            try:
                parsed = json.loads(result_str)
            except json.JSONDecodeError:
                parsed = []
        elif isinstance(result_str, list):
            parsed = result_str
        else:
            parsed = []

        rows = []
        if isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, dict) and "result" in item:
                    if isinstance(item["result"], list):
                        rows.extend(item["result"])
                else:
                    rows.append(item)

        # Collect all PaO2 and FiO2 values with their sequential index
        # Exclude entries that are ratios (e.g. "PaO2/FiO2 ratio")
        pao2_entries = []  # list of (value, index)
        fio2_entries = []  # list of (value_as_percent, index)

        for idx, row in enumerate(rows):
            if isinstance(row, dict):
                item_name = row.get("test_item_name", "").lower()
                test_result = row.get("test_result")
                unit = (row.get("unit") or "").lower()

                # Skip ratio entries
                if "ratio" in item_name:
                    continue

                if test_result:
                    try:
                        value = float(test_result)
                    except (ValueError, TypeError):
                        continue

                    if "fio2" in item_name:
                        # Normalize FiO2 to percentage for consistent handling
                        # If value <= 1.0 and unit contains "fraction" or value is clearly a fraction, convert
                        if value <= 1.0 and ("fraction" in unit or value < 1.0 or (value == 1.0 and "fraction" in unit)):
                            value = value * 100.0
                        fio2_entries.append((value, idx))
                    elif "pao2" in item_name or "po2" in item_name:
                        pao2_entries.append((value, idx))

        # If FiO2 override provided, find the matching FiO2 entry and pair with
        # the nearest PaO2 entry from the same ABG panel
        if fio2_override is not None and fio2_entries:
            # Find the FiO2 entry that matches the override value
            best_fio2_idx = None
            best_fio2_row_idx = None
            for i, (val, row_idx) in enumerate(fio2_entries):
                if abs(val - fio2_override) < 1.0:  # close match
                    best_fio2_idx = i
                    best_fio2_row_idx = row_idx
                    break

            if best_fio2_idx is not None and pao2_entries:
                # Find the PaO2 entry closest in row index to the matching FiO2
                # (entries from the same ABG panel appear close together)
                closest_pao2 = min(pao2_entries, key=lambda x: abs(x[1] - best_fio2_row_idx))
                data["pao2"] = closest_pao2[0]
                data["fio2"] = fio2_entries[best_fio2_idx][0]
            else:
                # Fallback: use first PaO2
                if pao2_entries:
                    data["pao2"] = pao2_entries[0][0]
                if fio2_entries:
                    data["fio2"] = fio2_entries[0][0]
        else:
            # No override - use first entries
            if pao2_entries:
                data["pao2"] = pao2_entries[0][0]
            if fio2_entries:
                data["fio2"] = fio2_entries[0][0]

    return data


def calculate_oxygenation_index(fio2_percent: float, map_cmh2o: float, pao2_mmhg: float) -> dict:
    """Calculate Oxygenation Index and P/F ratio."""

    # OI = (FiO2% × MAP) / PaO2
    oi = (fio2_percent * map_cmh2o) / pao2_mmhg

    # P/F ratio = PaO2 / (FiO2 / 100)
    fio2_fraction = fio2_percent / 100.0
    pf_ratio = pao2_mmhg / fio2_fraction

    # Interpret OI severity
    if oi < 5:
        oi_severity = "No significant hypoxemia"
        oi_action = "Continue current support"
    elif oi < 15:
        oi_severity = "Mild to moderate hypoxemia"
        oi_action = "Optimize conventional ventilation"
    elif oi < 25:
        oi_severity = "Moderate to severe hypoxemia"
        oi_action = "Consider HFOV; prepare for possible ECMO"
    elif oi < 40:
        oi_severity = "Severe hypoxemia"
        oi_action = "Strongly consider ECMO"
    else:
        oi_severity = "Very severe hypoxemia"
        oi_action = "ECMO indicated; high mortality risk"

    # Interpret P/F ratio (Berlin criteria)
    if pf_ratio > 300:
        pf_category = "Normal"
    elif pf_ratio > 200:
        pf_category = "Mild ARDS"
    elif pf_ratio > 100:
        pf_category = "Moderate ARDS"
    else:
        pf_category = "Severe ARDS"

    return {
        "fio2_percent": fio2_percent,
        "map_cmh2o": map_cmh2o,
        "pao2_mmhg": pao2_mmhg,
        "oxygenation_index": round(oi, 1),
        "pf_ratio": round(pf_ratio, 1),
        "oi_severity": oi_severity,
        "oi_action": oi_action,
        "pf_category": pf_category
    }


async def main_async(patient_id: str, map_override: float = None, fio2_override: float = None):
    """Main async function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data from EHR, passing FiO2 override for panel matching
        data = await fetch_patient_data(patient_id, manager, fio2_override=fio2_override)

        fio2 = fio2_override if fio2_override is not None else data.get("fio2")
        pao2 = data.get("pao2")
        map_val = map_override  # MAP is typically from ventilator settings, not lab

        # Validate required values
        missing = []
        if fio2 is None:
            missing.append("FiO2 (%)")
        if pao2 is None:
            missing.append("PaO2 (mm Hg)")
        if map_val is None:
            missing.append("Mean Airway Pressure (cm H2O)")

        if missing:
            print(f"ERROR: Missing required values: {', '.join(missing)}")
            print("Please provide these values via command-line arguments (--fio2, --map) or ensure they exist in the EHR.")
            await manager.cleanup()
            return

        # Calculate OI
        results = calculate_oxygenation_index(fio2, map_val, pao2)

        # Output results
        print("=" * 60)
        print("OXYGENATION INDEX CALCULATION")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("INPUT VALUES:")
        print(f"  FiO2: {results['fio2_percent']}%")
        print(f"  Mean Airway Pressure (MAP): {results['map_cmh2o']} cm H2O")
        print(f"  PaO2: {results['pao2_mmhg']} mm Hg")
        print()
        print("RESULTS:")
        print(f"  Oxygenation Index (OI): {results['oxygenation_index']}")
        print(f"  P/F Ratio: {results['pf_ratio']} mm Hg")
        print()
        print("INTERPRETATION:")
        print(f"  OI Severity: {results['oi_severity']}")
        print(f"  Recommended Action: {results['oi_action']}")
        print(f"  P/F Ratio Category: {results['pf_category']}")
        print()
        print("FORMULAS USED:")
        print(f"  OI = (FiO2% x MAP) / PaO2 = ({results['fio2_percent']} x {results['map_cmh2o']}) / {results['pao2_mmhg']} = {results['oxygenation_index']}")
        print(f"  P/F = PaO2 / (FiO2/100) = {results['pao2_mmhg']} / {results['fio2_percent']/100:.2f} = {results['pf_ratio']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Oxygenation Index Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--map", type=float, default=None,
                        help="Mean Airway Pressure in cm H2O (from ventilator settings)")
    parser.add_argument("--fio2", type=float, default=None,
                        help="FiO2 in percentage (e.g., 90 for 90%, from ventilator settings)")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id, args.map, args.fio2))


if __name__ == "__main__":
    main()
