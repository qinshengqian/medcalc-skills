#!/usr/bin/env python3
"""
Fractional Excretion of Calcium (FeCa) Calculator

Calculates FeCa to help distinguish between primary hyperparathyroidism (PHPT)
and familial hypocalciuric hypercalcemia (FHH).

Formula: FeCa (%) = [(U_Ca x S_Cr) / (S_Ca x U_Cr)] x 100
"""

import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Recursively parse MCP result to extract list of rows."""
    if isinstance(result, list):
        # Check if this is a list of dicts with our expected keys
        if result and isinstance(result[0], dict) and 'test_item_name' in result[0]:
            return result
        # Try parsing each element if it's a string
        parsed = []
        for item in result:
            sub = parse_mcp_result(item)
            if sub:
                parsed.extend(sub if isinstance(sub, list) else [sub])
        return parsed
    elif isinstance(result, dict):
        # Check if this dict is a row itself
        if 'test_item_name' in result:
            return [result]
        # Try common keys
        for key in ['result', 'results', 'data', 'rows', 'output']:
            if key in result:
                sub = parse_mcp_result(result[key])
                if sub:
                    return sub
        # Try all values
        for v in result.values():
            sub = parse_mcp_result(v)
            if sub:
                return sub
    elif isinstance(result, str):
        try:
            parsed = json.loads(result)
            return parse_mcp_result(parsed)
        except (json.JSONDecodeError, TypeError):
            pass
    return []


async def get_lab_values(patient_id: str) -> dict:
    """Query the database for required lab values."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT test_item_name, test_result, unit, sample_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (
        (test_item_name ILIKE '%calcium%' AND sample_name ILIKE '%urine%')
        OR (test_item_name ILIKE '%creatinine%' AND sample_name ILIKE '%urine%')
        OR (test_item_name ILIKE '%calcium%total%' AND sample_name ILIKE '%serum%')
        OR (test_item_name = 'Creatinine' AND sample_name ILIKE '%serum%')
      )
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    rows = parse_mcp_result(result)

    if not rows:
        print(f"DEBUG: No rows found. Raw result type: {type(result)}")
        print(f"DEBUG: Raw result: {str(result)[:1000]}")

    lab_values = {
        "urine_calcium": None,
        "urine_creatinine": None,
        "serum_calcium": None,
        "serum_creatinine": None
    }

    for row in rows:
        item_name = row.get("test_item_name", "").lower()
        sample = row.get("sample_name", "").lower()
        test_result = row.get("test_result", "")

        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if "calcium" in item_name and "urine" in sample and lab_values["urine_calcium"] is None:
            lab_values["urine_calcium"] = value
        elif "creatinine" in item_name and "urine" in sample and lab_values["urine_creatinine"] is None:
            lab_values["urine_creatinine"] = value
        elif "calcium" in item_name and "total" in item_name and "serum" in sample and lab_values["serum_calcium"] is None:
            lab_values["serum_calcium"] = value
        elif item_name == "creatinine" and "serum" in sample and lab_values["serum_creatinine"] is None:
            lab_values["serum_creatinine"] = value

    return lab_values


def calculate_feca(urine_calcium, serum_creatinine, serum_calcium, urine_creatinine):
    """
    Calculate Fractional Excretion of Calcium.

    FeCa (%) = [(U_Ca x S_Cr) / (S_Ca x U_Cr)] x 100
    """
    feca = (urine_calcium * serum_creatinine) / (serum_calcium * urine_creatinine) * 100

    if feca < 1.0:
        interpretation = "FeCa < 1%: Suggests Familial Hypocalciuric Hypercalcemia (FHH) - inappropriate renal calcium retention due to altered CASR sensing."
    elif feca <= 2.0:
        interpretation = "FeCa 1-2%: Indeterminate - consider additional testing (genetic testing for CASR mutation, 24-hour urine calcium, family screening)."
    else:
        interpretation = "FeCa > 2%: Suggests Primary Hyperparathyroidism (PHPT) - appropriate calciuric response to hypercalcemia."

    return {
        "feca_percent": round(feca, 2),
        "interpretation": interpretation,
        "inputs": {
            "urine_calcium_mg_dL": urine_calcium,
            "serum_creatinine_mg_dL": serum_creatinine,
            "serum_calcium_mg_dL": serum_calcium,
            "urine_creatinine_mg_dL": urine_creatinine
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="Fractional Excretion of Calcium (FeCa) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    lab_values = await get_lab_values(args.patient_id)

    missing = [k for k, v in lab_values.items() if v is None]
    if missing:
        print(f"ERROR: Missing required lab values: {', '.join(missing)}")
        print(f"Available values: {lab_values}")
        return

    result = calculate_feca(
        urine_calcium=lab_values["urine_calcium"],
        serum_creatinine=lab_values["serum_creatinine"],
        serum_calcium=lab_values["serum_calcium"],
        urine_creatinine=lab_values["urine_creatinine"]
    )

    print("=" * 60)
    print("Fractional Excretion of Calcium (FeCa) Calculator")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    print()
    print("Inputs:")
    print(f"  Urine Calcium (spot):    {result['inputs']['urine_calcium_mg_dL']} mg/dL")
    print(f"  Serum Creatinine:        {result['inputs']['serum_creatinine_mg_dL']} mg/dL")
    print(f"  Serum Calcium (total):   {result['inputs']['serum_calcium_mg_dL']} mg/dL")
    print(f"  Urine Creatinine (spot): {result['inputs']['urine_creatinine_mg_dL']} mg/dL")
    print()
    print("Calculation:")
    print(f"  FeCa (%) = [(U_Ca x S_Cr) / (S_Ca x U_Cr)] x 100")
    print(f"  FeCa (%) = [({result['inputs']['urine_calcium_mg_dL']} x {result['inputs']['serum_creatinine_mg_dL']}) / ({result['inputs']['serum_calcium_mg_dL']} x {result['inputs']['urine_creatinine_mg_dL']})] x 100")
    num = result['inputs']['urine_calcium_mg_dL'] * result['inputs']['serum_creatinine_mg_dL']
    den = result['inputs']['serum_calcium_mg_dL'] * result['inputs']['urine_creatinine_mg_dL']
    print(f"  FeCa (%) = [{num:.1f} / {den:.1f}] x 100")
    print(f"  FeCa = {result['feca_percent']}%")
    print()
    print("Interpretation:")
    print(f"  {result['interpretation']}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())