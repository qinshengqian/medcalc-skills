#!/usr/bin/env python3
"""
Urine Calcium/Creatinine Clearance Ratio (CCCC) Calculator

Calculates CCCR to differentiate primary hyperparathyroidism (PHPT)
from familial hypocalciuric hypercalcemia (FHH).

Formula: CCCR = (Urine Ca × Serum Cr) / (Serum Ca × Urine Cr) × 100

Interpretation:
  - CCCR < 0.01 (<1%):  Suggests FHH
  - CCCR 0.01–0.02 (1–2%): Indeterminate
  - CCCR > 0.02 (>2%):  Suggests PHPT
"""

import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP postgres_executor result into a list of row dicts."""
    rows = []

    # Parse string to object if needed
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return rows

    # Handle format: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict):
            if "result" in first and "sql_id" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    try:
                        rows = json.loads(inner)
                    except json.JSONDecodeError:
                        pass
                elif isinstance(inner, list):
                    rows = inner
            elif "test_item_name" in first:
                rows = parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    rows = json.loads(inner)
                except json.JSONDecodeError:
                    pass
            elif isinstance(inner, list):
                rows = inner
        elif "test_item_name" in parsed:
            rows = [parsed]

    return rows


async def get_lab_values(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve required lab values from EHR database."""

    # Single query for all relevant lab values
    lab_query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = TRUE
      AND (
        test_item_name ILIKE '%Calcium%'
        OR test_item_name ILIKE '%Creatinine%'
        OR test_item_name ILIKE '%Albumin%'
      )
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Parse results
    lab_values = {}
    rows = parse_mcp_result(result)

    for row in rows:
        if not isinstance(row, dict):
            continue

        name = row.get("test_item_name", "").strip()
        value_str = row.get("test_result", "").strip()

        try:
            value = float(value_str)
        except (ValueError, TypeError):
            continue

        name_lower = name.lower()

        if "albumin-corrected" in name_lower and "calcium" in name_lower:
            if "serum_ca_corrected" not in lab_values:
                lab_values["serum_ca_corrected"] = value
        elif "calcium, urine" in name_lower:
            if "urine_ca" not in lab_values:
                lab_values["urine_ca"] = value
        elif "creatinine, urine" in name_lower:
            if "urine_cr" not in lab_values:
                lab_values["urine_cr"] = value
        elif "calcium, total" in name_lower:
            if "serum_ca_total" not in lab_values:
                lab_values["serum_ca_total"] = value
        elif "creatinine" in name_lower and "urine" not in name_lower:
            if "serum_cr" not in lab_values:
                lab_values["serum_cr"] = value
        elif "albumin" in name_lower and "calcium" not in name_lower:
            if "albumin" not in lab_values:
                lab_values["albumin"] = value

    return lab_values


def calculate_cccr(urine_ca: float, serum_cr: float, serum_ca: float, urine_cr: float) -> dict:
    """Calculate the Calcium/Creatinine Clearance Ratio."""

    cccr_ratio = (urine_ca * serum_cr) / (serum_ca * urine_cr)
    cccr_percent = cccr_ratio * 100

    # Interpretation
    if cccr_ratio < 0.01:
        interpretation = "CCCR < 0.01 (<1%): Suggests Familial Hypocalciuric Hypercalcemia (FHH). Inappropriate renal calcium retention points toward a genetic cause (e.g., CASR mutation). Conservative management is typically appropriate; parathyroid surgery is not indicated."
    elif cccr_ratio > 0.02:
        interpretation = "CCCR > 0.02 (>2%): Suggests Primary Hyperparathyroidism (PHPT). Appropriate renal calcium excretion relative to filtered load supports a parathyroid-driven etiology. Surgical referral should be considered if clinically indicated."
    else:
        interpretation = "CCCR 0.01–0.02 (1–2%): Indeterminate zone. Cannot reliably distinguish PHPT from FHH based on CCCR alone. Consider additional testing such as genetic testing for CASR mutations, 24-hour urine calcium, and clinical correlation."

    return {
        "urine_ca": urine_ca,
        "serum_cr": serum_cr,
        "serum_ca": serum_ca,
        "urine_cr": urine_cr,
        "cccr_ratio": round(cccr_ratio, 6),
        "cccr_percent": round(cccr_percent, 2),
        "interpretation": interpretation
    }


async def main(patient_id: str):
    """Main function to calculate CCCR for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab values
        lab_values = await get_lab_values(manager, patient_id)

        print(f"Patient ID: {patient_id}")
        print(f"Retrieved lab values: {json.dumps(lab_values, indent=2)}")

        # Determine which serum calcium to use (prefer albumin-corrected)
        if "serum_ca_corrected" in lab_values:
            serum_ca = lab_values["serum_ca_corrected"]
            ca_type = "albumin-corrected"
        elif "serum_ca_total" in lab_values and "albumin" in lab_values:
            # Calculate corrected calcium using Payne's formula
            serum_ca = lab_values["serum_ca_total"] + 0.8 * (4.0 - lab_values["albumin"])
            ca_type = "calculated albumin-corrected"
        elif "serum_ca_total" in lab_values:
            serum_ca = lab_values["serum_ca_total"]
            ca_type = "total (uncorrected)"
        else:
            print("ERROR: No serum calcium value found.")
            return

        # Validate required values
        required = {"urine_ca": "Urine calcium", "serum_cr": "Serum creatinine", "urine_cr": "Urine creatinine"}
        for key, label in required.items():
            if key not in lab_values:
                print(f"ERROR: Missing required value: {label}")
                return

        urine_ca = lab_values["urine_ca"]
        serum_cr = lab_values["serum_cr"]
        urine_cr = lab_values["urine_cr"]

        # Calculate CCCR
        result = calculate_cccr(urine_ca, serum_cr, serum_ca, urine_cr)

        # Output results
        print(f"\n{'='*60}")
        print(f"Urine Calcium/Creatinine Clearance Ratio (CCCC) Calculator")
        print(f"{'='*60}")
        print(f"\nInput Values:")
        print(f"  Serum Calcium ({ca_type}):  {serum_ca} mg/dL")
        print(f"  Serum Creatinine:           {serum_cr} mg/dL")
        print(f"  Urine Calcium (spot):       {urine_ca} mg/dL")
        print(f"  Urine Creatinine (spot):    {urine_cr} mg/dL")
        print(f"\nCalculation:")
        print(f"  CCCR = (Urine Ca × Serum Cr) / (Serum Ca × Urine Cr) × 100")
        print(f"  CCCR = ({urine_ca} × {serum_cr}) / ({serum_ca} × {urine_cr}) × 100")
        print(f"  CCCR = {urine_ca * serum_cr:.1f} / {serum_ca * urine_cr:.1f} × 100")
        print(f"  CCCR = {result['cccr_ratio']} × 100")
        print(f"\nResult:")
        print(f"  CCCR = {result['cccr_percent']}% ({result['cccr_ratio']})")
        print(f"\nInterpretation:")
        print(f"  {result['interpretation']}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Urine Calcium/Creatinine Clearance Ratio (CCCC)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
