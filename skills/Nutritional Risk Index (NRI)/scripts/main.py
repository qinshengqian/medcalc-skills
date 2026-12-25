#!/usr/bin/env python3
"""
Nutritional Risk Index (NRI) Calculator

Calculates NRI using the Buzby formula:
NRI = (1.519 × Serum Albumin in g/L) + (41.7 × Current Weight / Usual Weight) - 41.7
Note: 1.519 × g/L is equivalent to 45.7 × g/dL (since g/L = g/dL × 10).

Classification (Buzby et al., 1980):
- NRI > 100: No malnutrition
- NRI 80–100: Moderate malnutrition
- NRI < 80: Severe malnutrition
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def extract_rows(data) -> list:
    """Extract rows from the manager.execute result format.
    Expected format: '[{"sql_id": 0, "result": [...rows...]}]'
    """
    if isinstance(data, str):
        parsed = json.loads(data)
    elif isinstance(data, list):
        parsed = data
    elif isinstance(data, dict):
        if "result" in data:
            return data["result"]
        parsed = [data]
    else:
        return []

    rows = []
    for item in parsed:
        if isinstance(item, dict) and "result" in item:
            rows.extend(item["result"])
        else:
            rows.append(item)
    return rows


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch albumin and weight data from EHR database."""

    # Query serum albumin
    albumin_query = f"""
    SELECT test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '%albumin%'
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1;
    """

    albumin_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": albumin_query}
    )

    # Query weight history (ordered by measure_time to find earliest and latest)
    weight_query = f"""
    SELECT weight, height, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND weight IS NOT NULL
    ORDER BY measure_time ASC;
    """

    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": weight_query}
    )

    return {
        "albumin_raw": albumin_result,
        "weight_raw": weight_result
    }


def parse_albumin(raw_result) -> float:
    """Parse albumin value from SQL query result."""
    rows = extract_rows(raw_result)

    if not rows:
        raise ValueError("No albumin result found for this patient.")

    albumin_value = float(rows[0]["test_result"])
    return albumin_value


def parse_weights(raw_result) -> tuple:
    """Parse weight data from SQL query result.
    Returns (current_weight, usual_weight, height).
    - current_weight: most recent weight
    - usual_weight: earliest recorded weight (proxy for stable/usual weight)
    """
    rows = extract_rows(raw_result)

    if not rows:
        raise ValueError("No weight data found for this patient.")

    # Current weight = most recent (last row since ordered ASC)
    current_weight = float(rows[-1]["weight"])
    # Usual weight = earliest recorded weight (first row)
    earliest_weight = float(rows[0]["weight"])
    # Height from the most recent record
    height = float(rows[-1]["height"]) if rows[-1].get("height") else None

    # If only one weight record, use it as both current and usual
    usual_weight = earliest_weight

    return current_weight, usual_weight, height


def calculate_nri(albumin: float, current_weight: float, usual_weight: float) -> tuple:
    """Calculate the Nutritional Risk Index.

    Formula: NRI = (1.519 × Serum Albumin g/L) + (41.7 × Current Weight / Usual Weight)
    Note: Albumin from EHR is in g/dL and must be converted to g/L by multiplying by 10.

    Returns:
        (nri_score, severity_category)
    """
    # Convert albumin from g/dL to g/L as required by the Buzby formula
    albumin_g_L = albumin * 10
    weight_ratio = current_weight / usual_weight
    nri = (1.519 * albumin_g_L) + (41.7 * weight_ratio) - 41.7

    if nri > 100:
        severity = "No malnutrition"
    elif nri >= 80:
        severity = "Moderate malnutrition"

    return nri, severity


async def main():
    parser = argparse.ArgumentParser(description="Nutritional Risk Index (NRI) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID for EHR lookup")
    parser.add_argument("--usual_weight_kg", type=float, default=None,
                        help="Usual (baseline) body weight in kg. If not provided, estimated from EHR data.")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager for database access
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data from EHR
        data = await fetch_patient_data(patient_id, manager)

        # Parse albumin
        albumin = parse_albumin(data["albumin_raw"])
        print(f"Serum Albumin: {albumin} g/dL")

        # Parse weights
        current_weight, estimated_usual_weight, height = parse_weights(data["weight_raw"])
        print(f"Current Weight: {current_weight} kg")
        print(f"Estimated Usual Weight (earliest recorded): {estimated_usual_weight} kg")
        if height:
            print(f"Height: {height} cm")

        # Use provided usual weight or estimated value
        usual_weight = args.usual_weight_kg if args.usual_weight_kg is not None else estimated_usual_weight
        print(f"Usual Weight Used: {usual_weight} kg")

        # Calculate NRI
        nri, severity = calculate_nri(albumin, current_weight, usual_weight)

        weight_ratio = current_weight / usual_weight
        albumin_g_L = albumin * 10
        print(f"\n--- NRI Calculation ---")
        print(f"Albumin: {albumin} g/dL = {albumin_g_L} g/L")
        print(f"Weight Ratio (current/usual): {weight_ratio:.4f}")
        print(f"NRI = (1.519 × {albumin_g_L}) + (41.7 × {weight_ratio:.4f})")
        print(f"NRI = {(1.519 * albumin_g_L):.4f} + {(41.7 * weight_ratio):.4f}")
        print(f"NRI = {nri:.2f}")
        print(f"Severity: {severity}")

        # Output as structured JSON
        result = {
            "patient_id": patient_id,
            "albumin_g_dL": albumin,
            "current_weight_kg": current_weight,
            "usual_weight_used_kg": usual_weight,
            "weight_ratio": round(weight_ratio, 4),
            "nri_score": round(nri, 2),
            "severity": severity
        }
        print(f"\nJSON Result:\n{json.dumps(result, indent=2)}")

    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())