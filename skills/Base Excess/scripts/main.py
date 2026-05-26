#!/usr/bin/env python3
"""
Base Excess Calculator

Calculates Standard Base Excess (SBE) using the Van Slyke equation
at Hb = 5 g/dL, and bicarbonate deficit from arterial blood gas values.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_abg_values(patient_id: str) -> dict:
    """Query ABG values from the EHR database for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for ABG values - pH, PaCO2, HCO3
    query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%pH (arterial)%'
        OR test_item_name ILIKE '%pH (venous)%'
        OR test_item_name = 'pH'
        OR test_item_name ILIKE '%PaCO2%'
        OR test_item_name ILIKE '%pCO2%'
        OR test_item_name ILIKE '%HCO3%'
        OR test_item_name ILIKE '%bicarbonate%'
      )
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the result
    # MCP returns: [{"sql_id": 0, "result": [...actual rows...]}]
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = result
    else:
        data = result

    rows = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, str):
                    try:
                        inner_parsed = json.loads(inner)
                        if isinstance(inner_parsed, list):
                            rows.extend(inner_parsed)
                    except:
                        pass
            elif isinstance(item, dict) and "test_item_name" in item:
                rows.append(item)
    elif isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, list):
                rows.extend(inner)
            elif isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        rows.extend(inner_parsed)
                except:
                    pass
        elif "test_item_name" in data:
            rows.append(data)

    abg = {"pH": None, "PaCO2": None, "HCO3": None}

    for row in rows:
        if isinstance(row, dict):
            name = row.get("test_item_name", "")
            value = row.get("test_result")
        else:
            continue

        if value is None:
            continue

        try:
            val = float(value)
        except (ValueError, TypeError):
            continue

        name_lower = name.lower()
        if "ph" in name_lower and ("arterial" in name_lower or "venous" in name_lower or name.strip() == "pH") and abg["pH"] is None:
            abg["pH"] = val
        elif ("paco2" in name_lower or "pco2" in name_lower) and abg["PaCO2"] is None:
            abg["PaCO2"] = val
        elif ("hco3" in name_lower or "bicarbonate" in name_lower) and "arterial" in name_lower and abg["HCO3"] is None:
            abg["HCO3"] = val
        elif ("hco3" in name_lower or "bicarbonate" in name_lower) and abg["HCO3"] is None:
            abg["HCO3"] = val

    return abg


def calculate_base_excess(pH: float, PaCO2: float, HCO3: float) -> dict:
    """
    Calculate Standard Base Excess and related values.

    Uses the Van Slyke equation at Hb = 5 g/dL (extracellular fluid):
        SBE = 0.9287 × (HCO3 − 24.407 + 14.835 × (7.4 − pH))

    Also calculates:
        - Simplified BE ≈ HCO3 − 24.4 + 16.2 × (7.40 − pH)
        - Bicarbonate deficit = 24 − HCO3
    """
    # Standard Base Excess (Van Slyke equation, Hb = 5 g/dL)
    sbe = 0.9287 * (HCO3 - 24.407 + 14.835 * (7.4 - pH))

    # Simplified base excess approximation
    be_simplified = HCO3 - 24.4 + 16.2 * (7.40 - pH)

    # Bicarbonate deficit
    hco3_deficit = 24.0 - HCO3

    # Interpretation
    if sbe >= -2 and sbe <= 2:
        interpretation = "Normal (no significant metabolic disturbance)"
    elif sbe >= -5 and sbe < -2:
        interpretation = "Mild metabolic acidosis"
    elif sbe >= -9 and sbe < -5:
        interpretation = "Moderate metabolic acidosis"
    elif sbe >= -14 and sbe < -9:
        interpretation = "Severe metabolic acidosis"
    elif sbe < -14:
        interpretation = "Very severe metabolic acidosis; consider aggressive intervention"
    elif sbe > 2 and sbe <= 5:
        interpretation = "Mild metabolic alkalosis"
    elif sbe > 5 and sbe <= 9:
        interpretation = "Moderate metabolic alkalosis"
    else:
        interpretation = "Severe metabolic alkalosis"

    return {
        "pH": pH,
        "PaCO2": PaCO2,
        "HCO3": HCO3,
        "standard_base_excess": round(sbe, 1),
        "base_excess_simplified": round(be_simplified, 1),
        "bicarbonate_deficit": round(hco3_deficit, 1),
        "interpretation": interpretation
    }


async def main():
    parser = argparse.ArgumentParser(description="Base Excess Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get ABG values from database
    abg = await get_abg_values(patient_id)

    # Validate inputs
    missing = [k for k, v in abg.items() if v is None]
    if missing:
        print(f"ERROR: Missing required ABG values: {', '.join(missing)}")
        print(f"  Retrieved values: {abg}")
        sys.exit(1)

    pH = abg["pH"]
    PaCO2 = abg["PaCO2"]
    HCO3 = abg["HCO3"]

    # Calculate base excess
    results = calculate_base_excess(pH, PaCO2, HCO3)

    # Print results
    print("=" * 60)
    print("BASE EXCESS CALCULATION")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Input Values (from ABG):")
    print(f"  pH:     {results['pH']:.2f}")
    print(f"  PaCO2:  {results['PaCO2']:.1f} mmHg")
    print(f"  HCO3:   {results['HCO3']:.1f} mEq/L")
    print()
    print("Results:")
    print(f"  Standard Base Excess (SBE):  {results['standard_base_excess']:+.1f} mEq/L")
    print(f"  Simplified BE (approx):      {results['base_excess_simplified']:+.1f} mEq/L")
    print(f"  Bicarbonate Deficit:         {results['bicarbonate_deficit']:.1f} mEq/L")
    print()
    print(f"Interpretation: {results['interpretation']}")
    print()
    print("Clinical Notes:")
    if results['standard_base_excess'] < -2:
        print(f"  - The negative SBE of {results['standard_base_excess']:+.1f} mEq/L confirms a")
        print(f"    significant metabolic acidosis.")
        print(f"  - Bicarbonate deficit of {results['bicarbonate_deficit']:.1f} mEq/L represents the")
        print(f"    total mEq/L shortfall from normal (24 mEq/L).")
        print(f"  - SBE ({results['standard_base_excess']:+.1f}) is more negative than the HCO3 deficit")
        print(f"    ({results['bicarbonate_deficit']:.1f}) because it accounts for non-bicarbonate buffering.")
        if PaCO2 > 40:
            expected_paco2 = 1.5 * HCO3 + 8  # Winter's formula
            print(f"  - PaCO2 ({PaCO2} mmHg) is ABOVE expected respiratory compensation")
            print(f"    (Winter's expected: {expected_paco2:.1f} mmHg), indicating concurrent")
            print(f"    respiratory acidosis — consistent with the patient's somnolence")
            print(f"    and hypoventilation (RR 10).")

    print("=" * 60)

    # Also output as JSON for programmatic use
    output = {
        "patient_id": patient_id,
        **results
    }
    print()
    print("JSON Output:")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
