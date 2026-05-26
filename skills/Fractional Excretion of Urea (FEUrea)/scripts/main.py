#!/usr/bin/env python3
"""
Fractional Excretion of Urea (FEUrea) Calculator

Calculates FEUrea to differentiate prerenal from intrinsic acute kidney injury,
especially in patients on diuretics.

Formula:
    FEUrea (%) = (Urine Urea / Serum BUN) / (Urine Creatinine / Serum Creatinine) × 100

Interpretation:
    FEUrea < 35%  → Prerenal azotemia
    FEUrea ≥ 35%  → Intrinsic renal injury (e.g., acute tubular necrosis)
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str) -> dict:
    """Query the EHR database for serum BUN, serum creatinine, urine urea, and urine creatinine."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = """
    SELECT 
        test_item_name,
        test_result,
        unit,
        sample_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN ('BUN', 'Creatinine, Serum', 'Urea Nitrogen, Urine', 'Creatinine, Urine')
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_lab_values(raw_result) -> dict:
    """Parse the SQL query result into a dictionary of lab values."""
    labs = {}
    
    # Parse the result - handle various formats
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            parsed = raw_result
    else:
        parsed = raw_result
    
    # Extract rows from the result
    rows = []
    if isinstance(parsed, list):
        rows = parsed
    elif isinstance(parsed, dict):
        # Try to find the result data in common structures
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                rows = inner
            elif isinstance(inner, str):
                try:
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list):
                        rows = inner_parsed
                except json.JSONDecodeError:
                    pass
    
    for row in rows:
        if isinstance(row, dict):
            test_name = row.get("test_item_name", "")
            test_result = row.get("test_result", "")
            unit = row.get("unit", "")
            sample = row.get("sample_name", "")
            
            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue
            
            if test_name == "BUN" and sample == "Serum":
                labs["serum_bun"] = value
            elif test_name == "Creatinine, Serum":
                labs["serum_creatinine"] = value
            elif test_name == "Urea Nitrogen, Urine":
                labs["urine_urea"] = value
            elif test_name == "Creatinine, Urine":
                labs["urine_creatinine"] = value
    
    return labs


def calculate_feurea(serum_bun: float, serum_creatinine: float,
                     urine_urea: float, urine_creatinine: float) -> float:
    """Calculate Fractional Excretion of Urea."""
    if serum_bun == 0 or serum_creatinine == 0 or urine_creatinine == 0:
        raise ValueError("Serum BUN, serum creatinine, and urine creatinine must be non-zero.")
    
    feurea = (urine_urea / serum_bun) / (urine_creatinine / serum_creatinine) * 100.0
    return feurea


def interpret_feurea(feurea: float) -> str:
    """Provide clinical interpretation of FEUrea result."""
    if feurea < 35:
        return ("FEUrea < 35% suggests PRERENAL AZOTEMIA. "
                "The kidneys are retaining urea in an effort to maintain intravascular volume. "
                "Consider volume resuscitation and addressing the underlying cause of renal hypoperfusion.")
    else:
        return ("FEUrea ≥ 35% suggests INTRINSIC RENAL INJURY (e.g., acute tubular necrosis). "
                "The damaged tubules cannot appropriately reabsorb urea. "
                "Focus on supportive care and avoiding further nephrotoxic insults.")


async def main_async(patient_id: str):
    """Main async function to orchestrate the FEUrea calculation."""
    # Step 1: Get lab values from the database
    raw_result = await get_lab_values(patient_id)
    
    # Step 2: Parse lab values
    labs = parse_lab_values(raw_result)
    
    # Step 3: Validate required inputs
    required = ["serum_bun", "serum_creatinine", "urine_urea", "urine_creatinine"]
    missing = [k for k in required if k not in labs]
    if missing:
        print(f"ERROR: Missing required lab values: {', '.join(missing)}")
        print(f"Available lab values: {labs}")
        return
    
    # Step 4: Calculate FEUrea
    feurea = calculate_feurea(
        serum_bun=labs["serum_bun"],
        serum_creatinine=labs["serum_creatinine"],
        urine_urea=labs["urine_urea"],
        urine_creatinine=labs["urine_creatinine"]
    )
    
    # Step 5: Interpret and display results
    interpretation = interpret_feurea(feurea)
    
    print("=" * 60)
    print("Fractional Excretion of Urea (FEUrea)")
    print("=" * 60)
    print(f"Patient ID:              {patient_id}")
    print(f"Serum BUN:               {labs['serum_bun']:.1f} mg/dL")
    print(f"Serum Creatinine:        {labs['serum_creatinine']:.1f} mg/dL")
    print(f"Urine Urea Nitrogen:     {labs['urine_urea']:.1f} mg/dL")
    print(f"Urine Creatinine:        {labs['urine_creatinine']:.1f} mg/dL")
    print("-" * 60)
    print(f"FEUrea:                  {feurea:.2f}%")
    print("-" * 60)
    print(f"Interpretation:          {interpretation}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Fractional Excretion of Urea (FEUrea)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for whom to calculate FEUrea"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))
