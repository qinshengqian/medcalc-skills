#!/usr/bin/env python3
"""
C-Peptide to Glucose Ratio (CGR) Calculator

Assesses beta cell secretory function in patients with diabetes/prediabetes.
Formula: CGR = (C-peptide [ng/mL] / Plasma Glucose [mg/dL]) x 100

Interpretation:
  < 2:  Insulin deficiency - Insulin therapy is necessary
  2-5:  Impaired insulin secretion - Basal insulin plus other antidiabetic agents
  > 5:  Preserved insulin secretion - Insulin is usually unnecessary
"""

import argparse
import json
import os
import asyncio
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the MCP SQL executor result into a flat list of row dicts."""
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result

    if isinstance(data, list):
        rows = []
        for item in data:
            if isinstance(item, dict):
                inner = item.get("result")
                if isinstance(inner, str):
                    inner = json.loads(inner)
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, dict):
                    rows.append(inner)
                else:
                    rows.append(item)
        return rows
    return []


async def main():
    parser = argparse.ArgumentParser(description='C-Peptide to Glucose Ratio Calculator')
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Single query for both C-peptide and glucose values
    query = f"""
    SELECT test_item_name, test_result, unit, report_time, sample_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%c-peptide%' OR test_item_name ILIKE '%glucose%')
      AND (is_valid IS NOT FALSE)
    ORDER BY report_time DESC
    """

    raw_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = parse_sql_result(raw_result)

    c_peptide = None
    c_peptide_unit = None

    # Collect all glucose values with metadata for smart selection
    glucose_candidates = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        name = row.get("test_item_name", "")
        try:
            value = float(row.get("test_result", 0))
        except (ValueError, TypeError):
            continue
        unit = row.get("unit", "")
        sample = row.get("sample_name", "")

        name_lower = name.lower()
        sample_lower = sample.lower()

        # Match C-peptide precisely: must contain 'c-peptide' or 'c肽' but NOT 'glucose'
        if ("c-peptide" in name_lower or "c肽" in name_lower) and "glucose" not in name_lower and c_peptide is None:
            c_peptide = value
            c_peptide_unit = unit
            continue

        # Collect glucose candidates
        if "glucose" in name_lower and "c-peptide" not in name_lower:
            is_plasma_or_serum = "plasma" in name_lower or "serum" in name_lower or "plasma" in sample_lower or "serum" in sample_lower
            is_capillary = "capillary" in name_lower or "capillary" in sample_lower

            # Determine glucose type for scoring
            if "concurrent" in name_lower:
                g_type = "concurrent"
            elif "fasting" in name_lower or "pre-breakfast" in name_lower:
                g_type = "fasting"
            elif "random" in name_lower:
                g_type = "random"
            else:
                g_type = "generic"

            # Score: higher is better
            # Priority 1: Source (plasma/serum >> capillary)
            # Priority 2: Type (concurrent >> fasting >> random >> generic)
            type_score = {"concurrent": 40, "fasting": 30, "random": 20, "generic": 10}.get(g_type, 0)
            source_score = 50 if is_plasma_or_serum else (0 if is_capillary else 25)
            score = source_score + type_score

            glucose_candidates.append({
                "value": value,
                "unit": unit,
                "name": name,
                "sample": sample,
                "g_type": g_type,
                "is_plasma_or_serum": is_plasma_or_serum,
                "is_capillary": is_capillary,
                "score": score
            })

    # Select the best available glucose value (highest score)
    glucose = None
    glucose_unit = None
    glucose_source_name = None
    if glucose_candidates:
        best = max(glucose_candidates, key=lambda x: x["score"])
        glucose = best["value"]
        glucose_unit = best["unit"]
        glucose_source_name = best["name"]

    await manager.cleanup()

    if c_peptide is None or glucose is None:
        print(f"ERROR: Could not find required lab values for patient {patient_id}.")
        if c_peptide is None:
            print("  - C-peptide result not found")
        if glucose is None:
            print("  - Plasma glucose result not found")
        return

    # Calculate CGR = (C-peptide [ng/mL] / Glucose [mg/dL]) x 100
    cgr = (c_peptide / glucose) * 100

    # Interpretation
    if cgr < 2:
        interpretation = "Insulin deficiency - Insulin therapy is necessary"
        category = "<2"
    elif cgr <= 5:
        interpretation = "Impaired insulin secretion - Basal insulin plus other antidiabetic agents"
        category = "2-5"
    else:
        interpretation = "Preserved insulin secretion - Insulin is usually unnecessary"
        category = ">5"

    print(f"Patient ID: {patient_id}")
    print(f"Serum C-peptide: {c_peptide} {c_peptide_unit}")
    print(f"Plasma Glucose: {glucose} {glucose_unit} (Source: {glucose_source_name})")
    print(f"C-Peptide to Glucose Ratio (CGR): {cgr:.2f}")
    print(f"Category: {category}")
    print(f"Interpretation: {interpretation}")

    # Print all glucose candidates for transparency
    if glucose_candidates:
        print(f"\nGlucose candidates considered ({len(glucose_candidates)}):")
        for g in sorted(glucose_candidates, key=lambda x: x["score"], reverse=True):
            marker = " <-- selected" if g["value"] == glucose and g["name"] == glucose_source_name else ""
            print(f"  {g['name']}: {g['value']} {g['unit']} (score={g['score']}, type={g['g_type']}, "
                  f"plasma/serum={g['is_plasma_or_serum']}, capillary={g['is_capillary']}){marker}")


if __name__ == "__main__":
    asyncio.run(main())