#!/usr/bin/env python3
"""
Maddrey's Discriminant Function for Alcoholic Hepatitis Calculator

Calculates Maddrey's DF to assess severity of alcoholic hepatitis.
DF = 4.6 × (Patient PT - Control PT) + Total Bilirubin (mg/dL)

DF >= 32 indicates severe alcoholic hepatitis where corticosteroids may be indicated.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


async def fetch_lab_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch Total Bilirubin and PT lab values for the patient."""
    
    # Query for Total Bilirubin
    bilirubin_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '%total bilirubin%'
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 1
    """
    
    bilirubin_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": bilirubin_query}
    )
    
    # Query for Prothrombin Time
    pt_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%prothrombin time%' OR test_item_name ILIKE '%PT%')
      AND test_item_name NOT ILIKE '%ptt%'
      AND test_item_name NOT ILIKE '%aptt%'
      AND test_item_name NOT ILIKE '%partial%'
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 1
    """
    
    pt_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": pt_query}
    )
    
    return {
        "bilirubin_raw": bilirubin_result,
        "pt_raw": pt_result
    }


def parse_lab_results(raw_data: dict) -> dict:
    """Parse the raw SQL results into structured data."""
    parsed = {
        "total_bilirubin": None,
        "total_bilirubin_unit": None,
        "total_bilirubin_time": None,
        "patient_pt": None,
        "patient_pt_unit": None,
        "patient_pt_time": None,
        "control_pt": None
    }
    
    # Parse bilirubin result
    bilirubin_raw = raw_data.get("bilirubin_raw", "")
    if bilirubin_raw:
        try:
            bilirubin_rows = json.loads(bilirubin_raw)
            if bilirubin_rows and len(bilirubin_rows) > 0:
                row = bilirubin_rows[0]
                result_data = row.get("result", row)
                if isinstance(result_data, str):
                    result_data = json.loads(result_data)
                if isinstance(result_data, list) and len(result_data) > 0:
                    item = result_data[0]
                elif isinstance(result_data, dict):
                    item = result_data
                else:
                    item = {}
                
                parsed["total_bilirubin"] = float(item.get("test_result", 0))
                parsed["total_bilirubin_unit"] = item.get("unit", "")
                parsed["total_bilirubin_time"] = item.get("report_time", "")
        except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
            print(f"Warning: Could not parse bilirubin result: {e}", file=sys.stderr)
    
    # Parse PT result
    pt_raw = raw_data.get("pt_raw", "")
    if pt_raw:
        try:
            pt_rows = json.loads(pt_raw)
            if pt_rows and len(pt_rows) > 0:
                row = pt_rows[0]
                result_data = row.get("result", row)
                if isinstance(result_data, str):
                    result_data = json.loads(result_data)
                if isinstance(result_data, list) and len(result_data) > 0:
                    item = result_data[0]
                elif isinstance(result_data, dict):
                    item = result_data
                else:
                    item = {}
                
                parsed["patient_pt"] = float(item.get("test_result", 0))
                parsed["patient_pt_unit"] = item.get("unit", "")
                parsed["patient_pt_time"] = item.get("report_time", "")
                
                # Calculate control PT as midpoint of normal range
                normal_low = item.get("normal_low")
                normal_high = item.get("normal_high")
                if normal_low is not None and normal_high is not None:
                    parsed["control_pt"] = (float(normal_low) + float(normal_high)) / 2.0
        except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
            print(f"Warning: Could not parse PT result: {e}", file=sys.stderr)
    
    return parsed


def calculate_maddrey_df(total_bilirubin: float, patient_pt: float, control_pt: float) -> dict:
    """Calculate Maddrey's Discriminant Function."""
    
    pt_difference = patient_pt - control_pt
    df_score = 4.6 * pt_difference + total_bilirubin
    
    if df_score >= 32:
        severity = "severe"
        interpretation = (
            "Severe alcoholic hepatitis (DF >= 32). "
            "Corticosteroid therapy (prednisolone 40 mg/day for up to 28 days) should be considered. "
            "Short-term mortality risk is significant (~30-35% at 28 days without treatment). "
            "Assess for contraindications to steroids (GI bleeding, active infection, renal failure). "
            "If steroids initiated, calculate Lille Score at day 7 to assess response. "
            "Consider early addiction medicine consultation for comprehensive discharge planning."
        )
    else:
        severity = "non-severe"
        interpretation = (
            "Non-severe alcoholic hepatitis (DF < 32). "
            "Corticosteroids are generally not indicated. "
            "Supportive care with nutritional supplementation is the mainstay of therapy. "
            "Monitor for clinical deterioration and reassess DF if condition worsens. "
            "Addiction medicine referral still recommended for long-term alcohol use disorder management."
        )
    
    return {
        "df_score": round(df_score, 1),
        "severity": severity,
        "interpretation": interpretation,
        "total_bilirubin": total_bilirubin,
        "patient_pt": patient_pt,
        "control_pt": control_pt,
        "pt_difference": round(pt_difference, 1),
        "calculation_details": {
            "formula": "4.6 × (PT - Control PT) + Total Bilirubin",
            "pt_difference": f"{patient_pt} - {control_pt} = {pt_difference}",
            "df_calculation": f"4.6 × {pt_difference} + {total_bilirubin} = {round(df_score, 1)}"
        }
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Maddrey's Discriminant Function for Alcoholic Hepatitis"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    
    patient_id = args.patient_id
    
    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Fetch lab data
        raw_data = await fetch_lab_data(patient_id, manager)
        
        # Parse lab results
        parsed = parse_lab_results(raw_data)
        
        # Validate required values
        missing = []
        if parsed["total_bilirubin"] is None:
            missing.append("Total Bilirubin")
        if parsed["patient_pt"] is None:
            missing.append("Prothrombin Time (PT)")
        if parsed["control_pt"] is None:
            missing.append("Control PT (from lab reference range)")
        
        if missing:
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            print(f"Cannot calculate Maddrey's DF for patient {patient_id}")
            sys.exit(1)
        
        # Calculate Maddrey's DF
        result = calculate_maddrey_df(
            total_bilirubin=parsed["total_bilirubin"],
            patient_pt=parsed["patient_pt"],
            control_pt=parsed["control_pt"]
        )
        
        # Add patient and lab info
        result["patient_id"] = patient_id
        result["total_bilirubin_unit"] = parsed["total_bilirubin_unit"]
        result["patient_pt_unit"] = parsed["patient_pt_unit"]
        result["total_bilirubin_time"] = parsed["total_bilirubin_time"]
        result["patient_pt_time"] = parsed["patient_pt_time"]
        
        # Output results
        print("=" * 70)
        print("MADDREY'S DISCRIMINANT FUNCTION FOR ALCOHOLIC HEPATITIS")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print()
        print("INPUT VALUES:")
        print(f"  Total Bilirubin: {result['total_bilirubin']} {result['total_bilirubin_unit']} (reported: {result['total_bilirubin_time']})")
        print(f"  Patient PT:      {result['patient_pt']} {result['patient_pt_unit']} (reported: {result['patient_pt_time']})")
        print(f"  Control PT:      {result['control_pt']} sec (midpoint of lab reference range)")
        print(f"  PT Difference:   {result['pt_difference']} sec")
        print()
        print("CALCULATION:")
        print(f"  Formula: {result['calculation_details']['formula']}")
        print(f"  Step 1: {result['calculation_details']['pt_difference']}")
        print(f"  Step 2: {result['calculation_details']['df_calculation']}")
        print()
        print("RESULT:")
        print(f"  Maddrey's DF Score: {result['df_score']}")
        print(f"  Severity:           {result['severity'].upper()}")
        print()
        print("INTERPRETATION:")
        print(f"  {result['interpretation']}")
        print("=" * 70)
        
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())