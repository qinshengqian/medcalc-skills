#!/usr/bin/env python3
"""
Horowitz Index (P/F Ratio) Calculator

Calculates the PaO2/FiO2 ratio from the most recent ABG results
to assess severity of oxygenation impairment and classify ARDS.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_pf_data(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for PaO2 and FiO2 values.

    FiO2 may be stored either as a separate test item or embedded in the
    comment field of ABG results (e.g. 'FiO2 0.40').  This function checks
    both locations.
    """

    import re

    # Query for ABG rows with PaO2 and FiO2, including report_time for grouping
    query = (
        "SELECT test_item_name, test_result, unit, abnormal_flag, comment, report_time "
        "FROM laboratory_result "
        "WHERE patient_id = '" + patient_id + "' "
        "AND (test_item_name ILIKE '%pao2%' OR test_item_name ILIKE '%po2%' OR test_item_name ILIKE '%fio2%' "
        "OR test_report_name ILIKE '%blood gas%' OR test_report_name ILIKE '%abg%') "
        "ORDER BY report_time DESC NULLS LAST, create_time DESC NULLS LAST"
    )

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse results - handle various response formats from MCP
    rows = result

    # Helper to recursively extract the data rows from nested structures
    def extract_rows(data):
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                return None
        if isinstance(data, dict):
            if "result" in data:
                return extract_rows(data["result"])
            return None
        if isinstance(data, list):
            if len(data) == 0:
                return []
            # Check if it's a list of row dicts (has test_item_name)
            if isinstance(data[0], dict) and "test_item_name" in data[0]:
                return data
            # Check if it's the sql_id/result wrapper
            if isinstance(data[0], dict) and "result" in data[0]:
                # Flatten all result arrays from each sql_id entry
                all_rows = []
                for entry in data:
                    if isinstance(entry, dict) and "result" in entry:
                        inner = entry["result"]
                        if isinstance(inner, list):
                            all_rows.extend(inner)
                        elif isinstance(inner, str):
                            try:
                                parsed = json.loads(inner)
                                if isinstance(parsed, list):
                                    all_rows.extend(parsed)
                            except json.JSONDecodeError:
                                pass
                return all_rows if all_rows else None
        return data

    rows = extract_rows(rows)
    if rows is None:
        print("ERROR: Could not parse query result.")
        sys.exit(1)

    # Strategy: First, try to pair each PaO2 row with FiO2 from its own comment.
    # This handles cases where multiple ABGs share the same (or null) report_time
    # but have different FiO2 values noted in their individual comments.
    # Fall back to report_time grouping for standalone FiO2 rows.
    from collections import defaultdict

    abg_sets = []           # completed pairs from per-row comment matching
    unpaired_pao2 = []      # PaO2 rows without FiO2 in their own comment
    time_groups = defaultdict(dict)   # for fallback grouping
    seen_pao2_indices = set()         # track which PaO2 rows were already paired

    # Pass 1: Check each PaO2 row for FiO2 in its own comment
    for idx, row in enumerate(rows):
        test_name = row.get("test_item_name", "").strip().lower()
        test_result = row.get("test_result", "")
        comment = row.get("comment", "") or ""
        report_time = str(row.get("report_time", ""))

        is_pao2 = "pao2" in test_name or ("po2" in test_name and "paco2" not in test_name and "spo2" not in test_name and "saturation" not in test_name)

        if is_pao2:
            try:
                pao2_val = float(test_result)
            except (ValueError, TypeError):
                continue

            # Check this row's comment for FiO2
            fio2_match = re.search(r'FiO2\s+([0-9]*\.?[0-9]+)(%?)', comment, re.IGNORECASE)
            if fio2_match:
                try:
                    fio2_val = float(fio2_match.group(1))
                    fio2_u = "%" if fio2_match.group(2) == '%' else ""
                    abg_sets.append({
                        "pao2": pao2_val,
                        "fio2_raw": fio2_val,
                        "fio2_unit": fio2_u,
                        "report_time": report_time,
                    })
                    seen_pao2_indices.add(idx)
                except (ValueError, TypeError):
                    unpaired_pao2.append((idx, row, pao2_val))
            else:
                unpaired_pao2.append((idx, row, pao2_val))

        # Also collect standalone FiO2 test rows for time-group fallback
        if "fio2" in test_name:
            try:
                time_groups[report_time]["fio2_raw"] = float(test_result)
                time_groups[report_time]["fio2_unit"] = row.get("unit", "")
            except (ValueError, TypeError):
                pass

    # Pass 2: For any PaO2 rows not yet paired, try comment-based FiO2 from other
    # rows at the same report_time, then standalone FiO2 rows
    for idx, row, pao2_val in unpaired_pao2:
        report_time = str(row.get("report_time", ""))
        comment = row.get("comment", "") or ""

        # Check if any other row at same report_time has FiO2 in comment
        found_fio2 = False
        for other_row in rows:
            other_name = other_row.get("test_item_name", "").strip().lower()
            other_comment = other_row.get("comment", "") or ""
            other_rt = str(other_row.get("report_time", ""))
            if other_rt == report_time and other_comment:
                fio2_match = re.search(r'FiO2\s+([0-9]*\.?[0-9]+)(%?)', other_comment, re.IGNORECASE)
                if fio2_match:
                    try:
                        fio2_val = float(fio2_match.group(1))
                        fio2_u = "%" if fio2_match.group(2) == '%' else ""
                        abg_sets.append({
                            "pao2": pao2_val,
                            "fio2_raw": fio2_val,
                            "fio2_unit": fio2_u,
                            "report_time": report_time,
                        })
                        found_fio2 = True
                        break
                    except (ValueError, TypeError):
                        pass

        if not found_fio2 and "fio2_raw" in time_groups.get(report_time, {}):
            group = time_groups[report_time]
            abg_sets.append({
                "pao2": pao2_val,
                "fio2_raw": group["fio2_raw"],
                "fio2_unit": group.get("fio2_unit", ""),
                "report_time": report_time,
            })
        elif not found_fio2:
            # PaO2 without any FiO2 information – store with FiO2 = None
            abg_sets.append({
                "pao2": pao2_val,
                "fio2_raw": None,
                "fio2_unit": "",
                "report_time": report_time,
            })

    # Sort by report_time descending, with None/empty last
    abg_sets.sort(key=lambda x: (x["report_time"] == "None" or x["report_time"] == "", x["report_time"]), reverse=True)

    return {"abg_sets": abg_sets}


def calculate_pf_ratio(pao2: float, fio2_raw: float, fio2_unit: str = "") -> dict:
    """Calculate the P/F ratio and classify severity."""

    # Determine whether fio2_raw is a fraction (0-1) or percentage (0-100)
    fio2_unit_lower = (fio2_unit or "").strip().lower()
    if fio2_unit_lower == "%":
        # Explicitly stored as percentage
        fio2_percent = fio2_raw
        fio2_fraction = fio2_raw / 100.0
    elif fio2_unit_lower == "fraction":
        # Explicitly stored as fraction
        fio2_fraction = fio2_raw
        fio2_percent = fio2_raw * 100.0
    elif fio2_raw > 1.0:
        # No explicit unit but value > 1.0 → treat as percentage
        fio2_percent = fio2_raw
        fio2_fraction = fio2_raw / 100.0
    else:
        # Value ≤ 1.0 and no explicit percentage unit → treat as fraction
        fio2_fraction = fio2_raw
        fio2_percent = fio2_raw * 100.0

    pf_ratio = pao2 / fio2_fraction

    # Classify severity based on Berlin criteria
    if pf_ratio > 400:
        severity = "Normal lung function"
    elif pf_ratio > 300:
        severity = "Acute lung injury (mild)"
    elif pf_ratio > 200:
        severity = "Mild ARDS"
    elif pf_ratio > 100:
        severity = "Moderate ARDS"
    else:
        severity = "Severe ARDS"

    return {
        "pao2_mmHg": pao2,
        "fio2_percent": fio2_percent,
        "fio2_fraction": fio2_fraction,
        "pf_ratio_mmHg": round(pf_ratio, 1),
        "severity": severity,
    }


async def main(patient_id: str, fio2_override: float = None):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get PaO2 and FiO2 from database
        data = await get_pf_data(patient_id, manager)

        abg_sets = data.get("abg_sets", [])

        # Extract all PaO2 values from the database even without FiO2 pairing
        query2 = (
            "SELECT test_item_name, test_result, unit, report_time "
            "FROM laboratory_result "
            "WHERE patient_id = '" + patient_id + "' "
            "AND (test_item_name ILIKE '%pao2%' OR test_item_name ILIKE '%po2%') "
            "ORDER BY report_time DESC NULLS LAST, create_time DESC NULLS LAST"
        )
        result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query2}
        )

        pao2_values = []
        rows2 = result2
        def extract_rows2(data):
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except json.JSONDecodeError:
                    return None
            if isinstance(data, dict):
                if "result" in data:
                    return extract_rows2(data["result"])
                return None
            if isinstance(data, list):
                if len(data) == 0:
                    return []
                if isinstance(data[0], dict) and "test_item_name" in data[0]:
                    return data
                if isinstance(data[0], dict) and "result" in data[0]:
                    all_rows = []
                    for entry in data:
                        if isinstance(entry, dict) and "result" in entry:
                            inner = entry["result"]
                            if isinstance(inner, list):
                                all_rows.extend(inner)
                            elif isinstance(inner, str):
                                try:
                                    parsed = json.loads(inner)
                                    if isinstance(parsed, list):
                                        all_rows.extend(parsed)
                                except json.JSONDecodeError:
                                    pass
                    return all_rows if all_rows else None
            return data

        rows2 = extract_rows2(rows2)
        if rows2:
            for row in rows2:
                test_name = row.get("test_item_name", "").strip().lower()
                test_result = row.get("test_result", "")
                if "pao2" in test_name or ("po2" in test_name and "paco2" not in test_name):
                    try:
                        pao2_values.append(float(test_result))
                    except (ValueError, TypeError):
                        pass

        # If FiO2 override provided and we have PaO2 values, use them
        if fio2_override is not None and pao2_values:
            abg_sets = []
            for pao2_val in pao2_values:
                abg_sets.append({
                    "pao2": pao2_val,
                    "fio2_raw": fio2_override,
                    "fio2_unit": "%",
                    "report_time": "override",
                })

        if not abg_sets and not pao2_values:
            print("ERROR: No PaO2 values found in laboratory results.")
            sys.exit(1)

        # Handle abg_sets that have fio2_raw=None (PaO2 found but no FiO2)
        for abg in abg_sets:
            if abg.get("fio2_raw") is None:
                if fio2_override is not None:
                    abg["fio2_raw"] = fio2_override
                    abg["fio2_unit"] = "%"
                else:
                    print(f"WARNING: No FiO2 for PaO2={abg['pao2']} mmHg. Using room air (21%) as default.")
                    print("         Provide --fio2 argument for accurate P/F ratio calculation.")
                    abg["fio2_raw"] = 21.0
                    abg["fio2_unit"] = "%"

        if not abg_sets:
            # We have PaO2 but no FiO2 - warn and default to room air
            print("WARNING: No FiO2 found in database. Using room air (21%) as default.")
            print("         Provide --fio2 argument for accurate P/F ratio calculation.")
            abg_sets = []
            for pao2_val in pao2_values:
                abg_sets.append({
                    "pao2": pao2_val,
                    "fio2_raw": 21.0,
                    "fio2_unit": "%",
                    "report_time": "default",
                })

        # Step 2: Calculate P/F ratio for each ABG measurement
        all_results = []
        for i, abg in enumerate(abg_sets):
            result = calculate_pf_ratio(abg["pao2"], abg["fio2_raw"], abg["fio2_unit"])
            all_results.append(result)

        # The most clinically relevant is the latest (last) measurement
        latest = all_results[-1]

        # Step 3: Output results
        print("=" * 60)
        print("  HOROWITZ INDEX (P/F RATIO) CALCULATION")
        print("=" * 60)
        print(f"  Patient ID:          {patient_id}")
        print(f"  Number of ABGs:      {len(all_results)}")
        print()

        # Print all ABG measurements
        settings = ["Initial", "Subsequent", "Latest"]
        for i, result in enumerate(all_results):
            label = settings[i] if i < len(settings) else f"ABG #{i+1}"
            if len(all_results) > 1 and i == len(all_results) - 1:
                label = "Latest (Primary)"
            print(f"  [{label}]")
            print(f"    PaO2:              {result['pao2_mmHg']} mmHg")
            print(f"    FiO2:              {result['fio2_percent']}% ({result['fio2_fraction']:.2f})")
            print(f"    P/F Ratio:         {result['pf_ratio_mmHg']} mmHg")
            print(f"    Severity:          {result['severity']}")
            print()

        print("-" * 60)
        print(f"  PRIMARY P/F Ratio:   {latest['pf_ratio_mmHg']} mmHg")
        print(f"  PRIMARY Severity:    {latest['severity']}")
        print("=" * 60)
        print()
        print("INTERPRETATION:")
        if latest["pf_ratio_mmHg"] <= 100:
            print("  P/F <= 100: SEVERE ARDS")
            print("  - Consider prone positioning (>12h/day)")
            print("  - Consider neuromuscular blockade")
            print("  - Evaluate for ECMO candidacy")
            print("  - Lung-protective ventilation mandatory")
        elif latest["pf_ratio_mmHg"] <= 200:
            print("  P/F 101-200: MODERATE ARDS")
            print("  - Lung-protective ventilation (low tidal volume)")
            print("  - Consider prone positioning if worsening")
            print("  - Target plateau pressure < 30 cmH2O")
        elif latest["pf_ratio_mmHg"] <= 300:
            print("  P/F 201-300: MILD ARDS")
            print("  - Close monitoring for deterioration")
            print("  - Optimize PEEP and oxygen delivery")
        elif latest["pf_ratio_mmHg"] <= 400:
            print("  P/F 301-400: Acute lung injury")
            print("  - Monitor for progression to ARDS")
        else:
            print("  P/F > 400: Normal lung function")

        # Print trajectory if multiple measurements
        if len(all_results) > 1:
            print()
            print("TRAJECTORY:")
            trajectory = " → ".join(str(r["pf_ratio_mmHg"]) for r in all_results)
            print(f"  P/F Ratio trend: {trajectory} mmHg")
            worsening = all(all_results[i]["pf_ratio_mmHg"] >= all_results[i+1]["pf_ratio_mmHg"] for i in range(len(all_results)-1))
            if worsening:
                print("  ⚠ WORSENING trend despite escalating support")
        print()

        # JSON output for programmatic use
        print("JSON_OUTPUT:")
        output = {
            "primary": latest,
            "all_measurements": all_results,
            "trajectory": {
                "pf_ratios": [r["pf_ratio_mmHg"] for r in all_results],
                "worsening": worsening if len(all_results) > 1 else None,
            }
        }
        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Horowitz Index (P/F Ratio)"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID to query from EHR database"
    )
    parser.add_argument(
        "--fio2",
        type=float,
        default=None,
        help="FiO2 as percentage (e.g., 80 for 80%%). Required if not in database for accurate P/F ratio."
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id, args.fio2))
