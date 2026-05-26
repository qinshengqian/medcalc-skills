#!/usr/bin/env python3
"""
Parkland Formula for Burns - Fluid Resuscitation Calculator

Calculates fluid resuscitation volume for burn patients using the Parkland formula:
  Total 24h volume = 4 mL × weight(kg) × %TBSA
  - First half given in the first 8 hours from time of injury
  - Second half given in the next 16 hours

Adjusts for time elapsed since injury to provide catch-up infusion rates.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_weight(patient_id: str) -> float:
    """Query the patient's weight from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT weight 
    FROM vital_signs 
    WHERE patient_id = '{patient_id}' 
      AND weight IS NOT NULL 
    ORDER BY measure_time DESC 
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the result - handle various MCP return formats
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            data = result
    else:
        data = result

    # Try to navigate the nested structure
    # Possible formats:
    # 1. [{"sql_id": 0, "result": [{"weight": "81.6", ...}]}]
    # 2. {"result": [{"weight": "81.6", ...}]}
    # 3. [{"weight": "81.6", ...}]

    rows = None
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            # Format 1: [{"sql_id": 0, "result": [...]}]
            rows = first["result"]
        elif isinstance(first, dict) and "weight" in first:
            # Format 3: [{"weight": "81.6", ...}]
            rows = data
    elif isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, list) and len(inner) > 0:
                if isinstance(inner[0], dict) and "result" in inner[0]:
                    rows = inner[0]["result"]
                elif isinstance(inner[0], dict) and "weight" in inner[0]:
                    rows = inner
                else:
                    rows = inner
            else:
                rows = inner
        elif "weight" in data:
            rows = [data]

    if not rows:
        raise ValueError(f"No weight found for patient {patient_id}")

    # Extract weight value
    row = rows[0] if isinstance(rows, list) else rows
    weight_str = row.get("weight", None) if isinstance(row, dict) else None

    if weight_str is None:
        raise ValueError(f"Could not extract weight from data: {row}")

    weight = float(weight_str)
    return weight


def parkland_calculation(weight_kg: float, tbsa_percent: float, hours_since_injury: float) -> dict:
    """
    Calculate Parkland Formula fluid resuscitation parameters.
    
    Parameters:
        weight_kg: Patient weight in kilograms
        tbsa_percent: Total Body Surface Area burned (partial-thickness and deeper), as percentage
        hours_since_injury: Hours elapsed since the time of burn injury
    
    Returns:
        Dictionary with all calculated fluid resuscitation parameters
    """
    # Step 1: Total 24-hour fluid volume (mL)
    total_fluid_24h = 4 * weight_kg * tbsa_percent

    # Step 2: First 8-hour volume (half of total)
    first_8h_volume = total_fluid_24h / 2

    # Step 3: Next 16-hour volume (half of total)
    next_16h_volume = total_fluid_24h / 2

    # Step 4: Calculate how much fluid should have been given by now
    if hours_since_injury <= 8:
        hourly_rate_first_8h = first_8h_volume / 8
        fluid_already_due = hourly_rate_first_8h * hours_since_injury
        remaining_first_8h_volume = first_8h_volume - fluid_already_due
        remaining_time_first_8h = 8 - hours_since_injury
        catch_up_rate = remaining_first_8h_volume / remaining_time_first_8h if remaining_time_first_8h > 0 else 0
    else:
        # Already past the first 8 hours
        fluid_already_due = first_8h_volume + (next_16h_volume / 16) * (hours_since_injury - 8)
        remaining_first_8h_volume = 0
        remaining_time_first_8h = 0
        catch_up_rate = 0

    # Step 5: Next 16-hour infusion rate
    next_16h_rate = next_16h_volume / 16

    return {
        "weight_kg": weight_kg,
        "tbsa_percent": tbsa_percent,
        "hours_since_injury": hours_since_injury,
        "total_fluid_24h_mL": round(total_fluid_24h, 1),
        "first_8h_volume_mL": round(first_8h_volume, 1),
        "next_16h_volume_mL": round(next_16h_volume, 1),
        "fluid_already_due_mL": round(fluid_already_due, 1),
        "remaining_first_8h_volume_mL": round(remaining_first_8h_volume, 1),
        "remaining_time_first_8h_hours": round(remaining_time_first_8h, 1),
        "catch_up_rate_mL_per_hour": round(catch_up_rate, 1),
        "next_16h_rate_mL_per_hour": round(next_16h_rate, 1),
    }


async def main():
    parser = argparse.ArgumentParser(description="Parkland Formula for Burns - Fluid Resuscitation Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--tbsa", type=float, required=True, help="Total Body Surface Area burned (%)")
    parser.add_argument("--hours_since_injury", type=float, required=True, help="Hours since burn injury")
    args = parser.parse_args()

    # Get patient weight from EHR
    weight_kg = await get_patient_weight(args.patient_id)
    print(f"Patient ID: {args.patient_id}")
    print(f"Weight: {weight_kg} kg")
    print(f"TBSA: {args.tbsa}%")
    print(f"Hours since injury: {args.hours_since_injury}")
    print()

    # Calculate Parkland Formula
    results = parkland_calculation(weight_kg, args.tbsa, args.hours_since_injury)

    # Display results
    print("=" * 60)
    print("PARKLAND FORMULA - FLUID RESUSCITATION CALCULATION")
    print("=" * 60)
    print(f"Formula: 4 mL × {weight_kg} kg × {args.tbsa}% TBSA")
    print()
    print(f"Total 24-hour fluid volume:     {results['total_fluid_24h_mL']:.1f} mL")
    print(f"  First 8 hours (from injury):  {results['first_8h_volume_mL']:.1f} mL")
    print(f"  Next 16 hours:                {results['next_16h_volume_mL']:.1f} mL")
    print()
    print(f"Fluid already due by hour {args.hours_since_injury}:  {results['fluid_already_due_mL']:.1f} mL")
    print(f"Remaining for first 8h period:   {results['remaining_first_8h_volume_mL']:.1f} mL")
    print(f"Time remaining in first 8h:     {results['remaining_time_first_8h_hours']:.1f} hours")
    print()
    print(f"CATCH-UP INFUSION RATE (first 8h period): {results['catch_up_rate_mL_per_hour']:.1f} mL/hour")
    print(f"NEXT 16-HOUR INFUSION RATE:               {results['next_16h_rate_mL_per_hour']:.1f} mL/hour")
    print()
    print("Note: Titrate to maintain urine output 0.5-1.0 mL/kg/hour.")
    print("      Use lactated Ringer's solution for resuscitation.")


if __name__ == "__main__":
    asyncio.run(main())