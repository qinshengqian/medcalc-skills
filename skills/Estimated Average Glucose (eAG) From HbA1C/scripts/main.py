#!/usr/bin/env python3
"""
Estimated Average Glucose (eAG) From HbA1c Calculator

Uses the ADAG study formula to convert HbA1c to estimated average glucose.
Formula: eAG (mg/dL) = 28.7 × HbA1c − 46.7
         eAG (mmol/L) = 1.59 × HbA1c − 2.59

Reference: Nathan DM, Kuenen J, Borg R, et al. Diabetes Care. 2008;31(8):1473-1478.
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_hba1c(patient_id: str) -> float:
    """Query the EHR database for the most recent HbA1c value in percentage (%).

    Prioritizes HbA1c results reported in DCCT/NGSP percentage units.
    If only IFCC (mmol/mol) values are available, converts to percentage using:
        HbA1c(%) = (IFCC_mmol_mol / 10.929) + 2.15
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # First, try to get HbA1c in percentage (DCCT/NGSP) units
    # Exclude IFCC results and prefer results with '%' in reference range
    query_pct = f"""
    SELECT test_result, test_item_name, reference_range, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%HbA1c%'
        OR test_item_name ILIKE '%hemoglobin A1c%'
        OR test_item_name ILIKE '%glycated%'
        OR test_item_name ILIKE '%glycosylated%'
        OR test_item_name ILIKE '%A1C%')
      AND test_item_name NOT ILIKE '%IFCC%'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query_pct}
    )

    data = _parse_mcp_result(result)

    if isinstance(data, list) and len(data) > 0:
        row = data[0]
        if isinstance(row, dict) and "test_result" in row:
            hba1c_val = float(row["test_result"])
            # Sanity check: a valid HbA1c in % should be between 2 and 20
            if 2 <= hba1c_val <= 20:
                await manager.cleanup()
                return hba1c_val

    # Fallback: get IFCC value and convert
    query_ifcc = f"""
    SELECT test_result, test_item_name, reference_range, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%HbA1c%'
        OR test_item_name ILIKE '%hemoglobin A1c%'
        OR test_item_name ILIKE '%glycated%'
        OR test_item_name ILIKE '%glycosylated%'
        OR test_item_name ILIKE '%A1C%')
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query_ifcc}
    )

    await manager.cleanup()

    data = _parse_mcp_result(result)

    if isinstance(data, list) and len(data) > 0:
        row = data[0]
        if isinstance(row, dict) and "test_result" in row:
            hba1c_val = float(row["test_result"])
            # Check if this is likely an IFCC value (mmol/mol, typically 20-150)
            if hba1c_val > 20:
                # Convert IFCC (mmol/mol) to DCCT (%)
                # Formula: HbA1c(%) = (IFCC_mmol_mol / 10.929) + 2.15
                hba1c_pct = round((hba1c_val / 10.929) + 2.15, 1)
                return hba1c_pct
            elif 2 <= hba1c_val <= 20:
                return hba1c_val

    raise ValueError(f"Could not retrieve HbA1c value for patient {patient_id}")


def _parse_mcp_result(result):
    """Parse MCP result data, handling nested formats."""
    try:
        data = result
        if isinstance(result, str):
            data = json.loads(result)

        # Unwrap the outer sql_id wrapper if present
        if isinstance(data, list) and len(data) > 0:
            first_item = data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                data = first_item["result"]
        elif isinstance(data, dict):
            if "result" in data:
                data = data["result"]

        return data
    except (json.JSONDecodeError, ValueError, TypeError):
        return None


def calculate_eag(hba1c: float) -> dict:
    """
    Calculate Estimated Average Glucose from HbA1c using the ADAG study formula.

    Args:
        hba1c: HbA1c value in percentage (%)

    Returns:
        Dictionary with eAG in mg/dL and mmol/L
    """
    eag_mg_dL = round(28.7 * hba1c - 46.7, 1)
    eag_mmol_L = round(1.59 * hba1c - 2.59, 1)

    return {
        "hba1c_percent": hba1c,
        "eAG_mg_dL": eag_mg_dL,
        "eAG_mmol_L": eag_mmol_L
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate eAG from HbA1c")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Step 1: Get HbA1c from EHR
    hba1c = await get_hba1c(args.patient_id)
    print(f"Retrieved HbA1c: {hba1c}%")

    # Step 2: Calculate eAG
    result = calculate_eag(hba1c)

    # Step 3: Output results
    print(f"\n=== Estimated Average Glucose (eAG) Results ===")
    print(f"HbA1c: {result['hba1c_percent']}%")
    print(f"eAG:   {result['eAG_mg_dL']} mg/dL")
    print(f"eAG:   {result['eAG_mmol_L']} mmol/L")
    print(f"\n=== Clinical Context ===")
    print(f"Target HbA1c for most non-pregnant adults: <7.0% (eAG ~154 mg/dL)")
    print(f"Patient's HbA1c of {result['hba1c_percent']}% corresponds to an average glucose of {result['eAG_mg_dL']} mg/dL")

    if result['eAG_mg_dL'] > 154:
        diff = round(result['eAG_mg_dL'] - 154, 1)
        print(f"This is {diff} mg/dL above the target average glucose of 154 mg/dL (HbA1c 7.0%).")

    return result


if __name__ == "__main__":
    asyncio.run(main())