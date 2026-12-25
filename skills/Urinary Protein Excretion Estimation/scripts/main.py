#!/usr/bin/env python3
"""
Urinary Protein Excretion Estimation Calculator

Quantifies 24-hour proteinuria using protein/creatinine ratio
from a single random urine sample.

Formula:
  UPCR = Urine Protein (mg/dL) / Urine Creatinine (mg/dL)
  UPEE (mg/day) = UPCR × 1000

Note: UPCR in mg/mg is numerically equivalent to g/day of protein excretion.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str) -> dict:
    """Query the EHR database for urine protein and creatinine values."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT
        test_item_name,
        test_result,
        unit,
        sample_name,
        report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%Urine%Protein%' OR test_item_name ILIKE '%Protein%Urine%'
           OR test_item_name ILIKE '%Urine%Creatinine%' OR test_item_name ILIKE '%Creatinine%Urine%')
      AND test_item_name NOT ILIKE '%Ratio%'
      AND sample_name ILIKE '%Urine%'
      AND (is_valid IS NULL OR is_valid = TRUE)
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def calculate_upee(urine_protein_mg_dl: float, urine_creatinine_mg_dl: float) -> dict:
    """
    Calculate Urinary Protein Excretion Estimation.

    Args:
        urine_protein_mg_dl: Urine protein concentration in mg/dL
        urine_creatinine_mg_dl: Urine creatinine concentration in mg/dL

    Returns:
        Dictionary containing UPCR, estimated 24hr protein, and interpretation
    """
    if urine_creatinine_mg_dl == 0:
        raise ValueError("Urine creatinine cannot be zero.")

    # Calculate protein/creatinine ratio (mg/mg)
    upcr = urine_protein_mg_dl / urine_creatinine_mg_dl

    # Estimated 24-hour protein excretion (mg/day)
    # UPCR in mg/mg × 1000 = mg/day
    estimated_24hr_protein_mg = upcr * 1000

    # Interpretation
    if upcr < 0.2:
        interpretation = "Normal proteinuria"
    elif upcr < 0.3:
        interpretation = "Microalbuminuria / borderline proteinuria"
    elif upcr <= 3.5:
        interpretation = "Significant proteinuria (meets preeclampsia criteria if ≥0.3 in pregnancy)"
    else:
        interpretation = "Nephrotic-range proteinuria"

    # Preeclampsia threshold
    meets_preeclampsia_criteria = upcr >= 0.3

    return {
        "urine_protein_mg_dl": urine_protein_mg_dl,
        "urine_creatinine_mg_dl": urine_creatinine_mg_dl,
        "protein_creatinine_ratio_mg_mg": round(upcr, 2),
        "estimated_24hr_protein_mg_day": round(estimated_24hr_protein_mg, 0),
        "estimated_24hr_protein_g_day": round(estimated_24hr_protein_mg / 1000, 2),
        "interpretation": interpretation,
        "meets_preeclampsia_criteria": meets_preeclampsia_criteria
    }


async def main_async(patient_id: str):
    """Main async function to run the calculator."""
    # Get lab values from database
    lab_result = await get_lab_values(patient_id)

    # Parse lab results
    urine_protein = None
    urine_creatinine = None

    # Handle various result formats from MCP
    lab_data = lab_result
    if isinstance(lab_result, str):
        try:
            lab_data = json.loads(lab_result)
        except json.JSONDecodeError:
            # Try stripping whitespace or finding JSON in the string
            lab_data = lab_result.strip()
            try:
                lab_data = json.loads(lab_data)
            except json.JSONDecodeError:
                print(f"ERROR: Could not parse lab result: {lab_result[:200]}")
                sys.exit(1)

    # Extract rows from the result
    # MCP run_read_only_sql returns: [{"sql_id": 0, "result": [...]}]
    if isinstance(lab_data, list) and len(lab_data) > 0:
        first_item = lab_data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            rows = first_item["result"]
        else:
            rows = lab_data
    elif isinstance(lab_data, dict) and "result" in lab_data:
        rows = lab_data["result"]
    else:
        rows = []

    for row in rows:
        if isinstance(row, dict):
            test_name = row.get("test_item_name", "")
            test_result = row.get("test_result", "")
            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue

            test_name_lower = test_name.lower()
            if "protein" in test_name_lower and "urine" in test_name_lower:
                urine_protein = value
            elif "creatinine" in test_name_lower and "urine" in test_name_lower:
                urine_creatinine = value

    if urine_protein is None or urine_creatinine is None:
        print("ERROR: Could not find urine protein and/or urine creatinine values in the database.")
        sys.exit(1)

    # Calculate UPEE
    results = calculate_upee(urine_protein, urine_creatinine)

    # Output results
    print("=" * 60)
    print("Urinary Protein Excretion Estimation")
    print("=" * 60)
    print(f"Patient ID:                    {patient_id}")
    print(f"Urine Protein:                 {results['urine_protein_mg_dl']:.1f} mg/dL")
    print(f"Urine Creatinine:              {results['urine_creatinine_mg_dl']:.1f} mg/dL")
    print("-" * 60)
    print(f"Protein/Creatinine Ratio:      {results['protein_creatinine_ratio_mg_mg']:.2f} mg/mg")
    print(f"Estimated 24-hr Protein:        {results['estimated_24hr_protein_mg_day']:.0f} mg/day ({results['estimated_24hr_protein_g_day']:.2f} g/day)")
    print("-" * 60)
    print(f"Interpretation:                {results['interpretation']}")
    print(f"Meets Preeclampsia Criteria:   {'Yes' if results['meets_preeclampsia_criteria'] else 'No'} (UPCR ≥ 0.3 mg/mg)")
    print("=" * 60)

    # Also output as JSON for programmatic use
    print("\nJSON_OUTPUT:")
    print(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Urinary Protein Excretion Estimation Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to look up lab values for"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()