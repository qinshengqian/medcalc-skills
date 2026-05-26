#!/usr/bin/env python3
"""
Winters' Formula for Metabolic Acidosis Compensation

Calculates the expected pCO2 for appropriate respiratory compensation
in metabolic acidosis and compares it to the patient's actual pCO2.

Formula: Expected pCO2 = 1.5 * HCO3 + 8 ± 2

Usage:
    python "Winters' Formula for Metabolic Acidosis Compensation/scripts/main.py" --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_args():
    parser = argparse.ArgumentParser(
        description="Winters' Formula for Metabolic Acidosis Compensation"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID"
    )
    return parser.parse_args()


def parse_mcp_result(raw_result, all_rows=False):
    """Parse MCP tool execution results into structured data."""
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        parsed = raw_result
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            rows = inner["result"]
            if isinstance(rows, list) and len(rows) > 0:
                if all_rows:
                    return rows
                else:
                    return rows[0]
    return [] if all_rows else {}


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> list:
    """Query the EHR database for HCO3 and pCO2 values."""
    query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%CO2%'
        OR test_item_name ILIKE '%pco2%'
        OR test_item_name ILIKE '%PCO2%'
        OR test_item_name ILIKE '%PaCO2%'
        OR test_item_name ILIKE '%bicarb%'
        OR test_item_name ILIKE '%HCO3%'
        OR test_item_name ILIKE '%hco3%'
        OR test_item_name ILIKE '%carbon dioxide%'
      )
    ORDER BY report_time DESC
    LIMIT 20;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    return parse_mcp_result(result, all_rows=True)


def extract_hco3_pco2(rows: list) -> dict:
    """Extract HCO3 and pCO2 values from the query result rows."""
    hco3_value = None
    pco2_value = None

    for row in rows:
        if isinstance(row, dict):
            item_name = row.get("test_item_name", "")
            test_result = row.get("test_result", "")

            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue

            item_upper = item_name.upper()
            # Match pCO2 / PaCO2
            if "PCO2" in item_upper or "PACO2" in item_upper:
                if pco2_value is None:
                    pco2_value = value
            # Match HCO3
            elif "HCO3" in item_upper or "BICARB" in item_upper:
                if hco3_value is None:
                    hco3_value = value
            # Match CO2 / carbon dioxide / bicarbonate (chemistry panel)
            elif "CARBON DIOXIDE" in item_upper or (
                "CO2" in item_upper
                and "PCO2" not in item_upper
                and "PACO2" not in item_upper
                and "HCO3" not in item_upper
            ):
                if hco3_value is None:
                    hco3_value = value

    return {"HCO3": hco3_value, "pCO2": pco2_value}


def calculate_winters_formula(hco3: float, actual_pco2: float) -> dict:
    """
    Calculate Winters' Formula for metabolic acidosis compensation.

    Expected pCO2 = 1.5 * HCO3 + 8 ± 2

    Returns interpretation of compensation status.
    """
    expected_pco2_mid = 1.5 * hco3 + 8
    expected_pco2_low = expected_pco2_mid - 2
    expected_pco2_high = expected_pco2_mid + 2

    if actual_pco2 < expected_pco2_low:
        status = "excessive"
        interpretation = (
            f"Excessive respiratory compensation (concurrent respiratory alkalosis). "
            f"Actual pCO2 ({actual_pco2:.1f} mmHg) is below the expected range "
            f"({expected_pco2_low:.1f}-{expected_pco2_high:.1f} mmHg). "
            f"Consider other causes of hyperventilation."
        )
    elif actual_pco2 > expected_pco2_high:
        status = "inadequate"
        interpretation = (
            f"Inadequate respiratory compensation (concurrent respiratory acidosis). "
            f"Actual pCO2 ({actual_pco2:.1f} mmHg) is above the expected range "
            f"({expected_pco2_low:.1f}-{expected_pco2_high:.1f} mmHg). "
            f"Patient may need ventilatory support."
        )
    else:
        status = "appropriate"
        interpretation = (
            f"Appropriate respiratory compensation. "
            f"Actual pCO2 ({actual_pco2:.1f} mmHg) falls within the expected range "
            f"({expected_pco2_low:.1f}-{expected_pco2_high:.1f} mmHg). "
            f"No additional primary respiratory disorder identified."
        )

    return {
        "HCO3": hco3,
        "actual_pCO2": actual_pco2,
        "expected_pCO2": round(expected_pco2_mid, 1),
        "expected_pCO2_low": round(expected_pco2_low, 1),
        "expected_pCO2_high": round(expected_pco2_high, 1),
        "compensation_status": status,
        "interpretation": interpretation,
    }


async def calculate_winters(patient_id: str) -> dict:
    """Main calculation flow for Winters' Formula."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        rows = await fetch_patient_data(manager, patient_id)
        extracted = extract_hco3_pco2(rows)

        hco3 = extracted["HCO3"]
        pco2 = extracted["pCO2"]

        if hco3 is None:
            return {"error": "HCO3 value not found for this patient"}

        expected_pco2_mid = 1.5 * hco3 + 8
        expected_pco2_low = expected_pco2_mid - 2
        expected_pco2_high = expected_pco2_mid + 2

        result = {
            "patient_id": patient_id,
            "HCO3": hco3,
            "expected_pCO2": round(expected_pco2_mid, 1),
            "expected_pCO2_low": round(expected_pco2_low, 1),
            "expected_pCO2_high": round(expected_pco2_high, 1),
        }

        if pco2 is None:
            result["actual_pCO2"] = None
            result["compensation_status"] = "unknown - pCO2 not available"
            result["interpretation"] = (
                f"No measured pCO2 available in the database. "
                f"For HCO3 = {hco3} mEq/L, expected pCO2 = {expected_pco2_mid:.1f} ± 2 mmHg "
                f"(range: {expected_pco2_low:.1f}-{expected_pco2_high:.1f} mmHg). "
                f"If actual pCO2 > {expected_pco2_high:.1f} mmHg → inadequate compensation (concurrent respiratory acidosis); "
                f"if actual pCO2 < {expected_pco2_low:.1f} mmHg → excessive compensation (concurrent respiratory alkalosis); "
                f"if within range → appropriate compensation."
            )
        else:
            winters_result = calculate_winters_formula(hco3, pco2)
            result.update(winters_result)

        return result

    finally:
        await manager.cleanup()


def main():
    args = parse_args()
    result = asyncio.run(calculate_winters(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
