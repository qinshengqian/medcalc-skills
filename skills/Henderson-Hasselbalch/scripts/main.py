import argparse
import asyncio
import json
import math
import os
from mymcp.manager import MCPManager


async def get_abg_values(manager, patient_id):
    """Retrieve the most recent ABG values (pH, PaCO2, HCO3) from the EHR database."""

    query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN ('pH (arterial)', 'PaCO2 (arterial)', 'Bicarbonate (HCO3-) (arterial)')
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Robust JSON parsing - handle various return formats from MCP
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # Navigate the MCP result structure to get the actual data rows
    rows = None
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and "result" in parsed[0]:
            inner = parsed[0]["result"]
            if isinstance(inner, str):
                rows = json.loads(inner)
            else:
                rows = inner
        else:
            rows = parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            rows = json.loads(inner)
        else:
            rows = inner

    if rows is None:
        raise ValueError(f"Could not parse ABG results from database. Raw result: {result}")

    # Extract the most recent values for each parameter
    ph_value = None
    paco2_value = None
    hco3_value = None

    for row in rows:
        if not isinstance(row, dict):
            continue
        item_name = row["test_item_name"]
        test_result = float(row["test_result"])

        if item_name == 'pH (arterial)' and ph_value is None:
            ph_value = test_result
        elif item_name == 'PaCO2 (arterial)' and paco2_value is None:
            paco2_value = test_result
        elif item_name == 'Bicarbonate (HCO3-) (arterial)' and hco3_value is None:
            hco3_value = test_result

    return ph_value, paco2_value, hco3_value


def calculate_henderson_hasselbalch(ph_measured, paco2, hco3):
    """Calculate expected pH using the Henderson-Hasselbalch equation and verify consistency."""

    # Henderson-Hasselbalch equation: pH = pKa + log10(HCO3 / (alpha * PaCO2))
    pka = 6.1
    alpha = 0.03  # solubility coefficient of CO2

    calculated_ph = pka + math.log10(hco3 / (alpha * paco2))

    # Henderson equation: [H+] = 24 * PaCO2 / HCO3
    h_plus = 24 * paco2 / hco3  # in nmol/L

    # Calculate pH from [H+]
    ph_from_h_plus = -math.log10(h_plus * 1e-9)

    # Difference between measured and calculated pH
    ph_difference = abs(ph_measured - calculated_ph)

    # Determine consistency
    if ph_difference < 0.02:
        consistency = "Highly consistent – ABG values are internally valid"
        is_consistent = True
    elif ph_difference < 0.05:
        consistency = "Acceptably consistent – minor discrepancy, likely measurement variability"
        is_consistent = True
    else:
        consistency = "INCONSISTENT – significant discrepancy, consider lab error or sample issue"
        is_consistent = False

    return {
        "measured_pH": round(ph_measured, 4),
        "calculated_pH_HH": round(calculated_ph, 4),
        "calculated_pH_Henderson": round(ph_from_h_plus, 4),
        "pH_difference": round(ph_difference, 4),
        "H_concentration_nmol_L": round(h_plus, 2),
        "is_consistent": is_consistent,
        "consistency_interpretation": consistency,
        "pKa": pka,
        "alpha": alpha,
        "PaCO2": paco2,
        "HCO3": hco3
    }


async def main():
    parser = argparse.ArgumentParser(description="Henderson-Hasselbalch Equation - ABG Consistency Check")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get ABG values from database
        ph_value, paco2_value, hco3_value = await get_abg_values(manager, patient_id)

        if ph_value is None or paco2_value is None or hco3_value is None:
            print(json.dumps({
                "error": "Missing ABG values",
                "details": {
                    "pH (arterial)": ph_value,
                    "PaCO2": paco2_value,
                    "HCO3- (arterial)": hco3_value
                }
            }, indent=2))
            return

        print(f"\n=== Henderson-Hasselbalch Equation: ABG Consistency Check ===")
        print(f"Patient ID: {patient_id}")
        print(f"\n--- Measured ABG Values ---")
        print(f"  pH (arterial):     {ph_value}")
        print(f"  PaCO2:             {paco2_value} mmHg")
        print(f"  HCO3- (arterial):  {hco3_value} mEq/L")

        # Perform calculation
        results = calculate_henderson_hasselbalch(ph_value, paco2_value, hco3_value)

        print(f"\n--- Henderson-Hasselbalch Calculation ---")
        print(f"  Formula: pH = pKa + log10(HCO3 / (α × PaCO2))")
        print(f"  pKa = {results['pKa']}, α = {results['alpha']}")
        print(f"  Calculated pH = {results['pKa']} + log10({hco3_value} / ({results['alpha']} × {paco2_value}))")
        print(f"  Calculated pH = {results['pKa']} + log10({hco3_value} / {round(results['alpha'] * paco2_value, 4)})")
        print(f"  Calculated pH = {results['pKa']} + log10({round(hco3_value / (results['alpha'] * paco2_value), 4)})")
        print(f"  Calculated pH = {results['calculated_pH_HH']}")

        print(f"\n--- Henderson Equation (alternative) ---")
        print(f"  Formula: [H⁺] = 24 × PaCO2 / HCO3")
        print(f"  [H⁺] = 24 × {paco2_value} / {hco3_value} = {results['H_concentration_nmol_L']} nmol/L")
        print(f"  pH from [H⁺] = -log10({results['H_concentration_nmol_L']} × 10⁻⁹) = {results['calculated_pH_Henderson']}")

        print(f"\n--- Consistency Check ---")
        print(f"  Measured pH:    {results['measured_pH']}")
        print(f"  Calculated pH:  {results['calculated_pH_HH']}")
        print(f"  Difference:     {results['pH_difference']}")
        print(f"  Result:         {results['consistency_interpretation']}")

        print(f"\n--- Summary ---")
        if results['is_consistent']:
            print(f"  ✓ The ABG values are internally consistent.")
            print(f"  The measured pH of {results['measured_pH']} closely matches the calculated pH of {results['calculated_pH_HH']}.")
            print(f"  You can confidently proceed with acid-base interpretation.")
        else:
            print(f"  ✗ The ABG values are NOT internally consistent.")
            print(f"  The measured pH of {results['measured_pH']} does NOT match the calculated pH of {results['calculated_pH_HH']}.")
            print(f"  Consider laboratory error, venous contamination, or transcription error.")

        print(f"\n--- JSON Output ---")
        print(json.dumps(results, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())