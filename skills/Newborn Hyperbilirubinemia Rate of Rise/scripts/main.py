#!/usr/bin/env python3
"""
Newborn Hyperbilirubinemia Rate of Rise Calculator

Calculates the rate of rise of total serum bilirubin (TSB) between serial
measurements in newborns and classifies the risk category.

Thresholds (per AAP guidelines):
  - Rate <= 0.2 mg/dL/hour: Within acceptable limits
  - Rate > 0.2 mg/dL/hour: Concerning (risk factor for severe hyperbilirubinemia)
  - Rate > 0.5 mg/dL/hour: Highly concerning (may indicate brisk hemolysis)
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL execution result into a list of row dicts."""
    data = result
    if isinstance(data, str):
        data = json.loads(data)
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                data = json.loads(inner)
            else:
                data = inner
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                data = json.loads(inner)
            else:
                data = inner
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return [data]
    return []


async def query_bilirubin_results(manager: MCPManager, patient_id: str) -> list:
    """Query all total bilirubin lab results for the patient."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, test_item_name, test_result, unit, "
                "report_time, create_time, report_id, report_item_id "
                "FROM laboratory_result "
                "WHERE patient_id = '{}' "
                "AND test_item_name ILIKE '%bilirubin%' "
                "AND is_valid = true "
                "ORDER BY report_id, report_item_id"
            ).format(patient_id)
        }
    )
    return parse_mcp_result(result)


async def query_admission_context(manager: MCPManager, patient_id: str) -> dict:
    """Query admission record for clinical context (timing info in notes)."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, chief_complaints, present_illness, "
                "physical_examination, admission_diagnosis "
                "FROM admission_record "
                "WHERE patient_id = '{}' "
                "AND is_valid = true"
            ).format(patient_id)
        }
    )
    rows = parse_mcp_result(result)
    if rows and len(rows) > 0:
        return rows[0]
    return {}


async def query_visit_info(manager: MCPManager, patient_id: str) -> dict:
    """Query visit information for patient age context."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, patient_age, patient_age_unit, admission_time "
                "FROM visit_inpatient "
                "WHERE patient_id = '{}' "
                "AND is_valid = true"
            ).format(patient_id)
        }
    )
    rows = parse_mcp_result(result)
    if rows and len(rows) > 0:
        return rows[0]
    return {}


def extract_rate_info_from_notes(admission_context: dict) -> dict:
    """
    Extract the bilirubin pair and time interval from clinical notes.
    
    Looks for patterns like 'from X to Y over Z hours' in the present illness.
    Returns dict with bilirubin_1, bilirubin_2, time_interval_hours if found.
    """
    present_illness = admission_context.get("present_illness", "")
    if not present_illness:
        return {}
    
    # Pattern: "from X to Y ... over Z hours"
    pattern = r'from\s+(\d+\.?\d*)\s+to\s+(\d+\.?\d*)\s+.*?(\d+\.?\d*)\s+hours?'
    match = re.search(pattern, present_illness, re.IGNORECASE)
    if match:
        return {
            "bilirubin_1": float(match.group(1)),
            "bilirubin_2": float(match.group(2)),
            "time_interval_hours": float(match.group(3)),
            "source": "clinical_note"
        }
    
    # Alternative pattern: "over Z hours"
    pattern2 = r'over\s+(\d+\.?\d*)\s+hours?'
    match2 = re.search(pattern2, present_illness, re.IGNORECASE)
    if match2:
        return {
            "time_interval_hours": float(match2.group(1)),
            "source": "clinical_note_partial"
        }
    
    return {}


def calculate_rate_of_rise(bilirubin_1: float, bilirubin_2: float, time_interval_hours: float) -> dict:
    """
    Calculate the rate of bilirubin rise and classify risk.
    
    Args:
        bilirubin_1: First (earlier) TSB value in mg/dL
        bilirubin_2: Second (later) TSB value in mg/dL
        time_interval_hours: Time between measurements in hours
    
    Returns:
        Dictionary with rate_of_rise, delta, time_interval, and risk_category
    """
    delta = bilirubin_2 - bilirubin_1
    rate = delta / time_interval_hours if time_interval_hours > 0 else 0
    
    if rate > 0.5:
        risk_category = "Highly Concerning"
        risk_description = (
            "Rate > 0.5 mg/dL/hour suggests brisk hemolysis. "
            "Consider urgent intensive phototherapy, immediate workup for hemolytic etiology, "
            "and preparation for possible exchange transfusion if approaching threshold."
        )
    elif rate > 0.2:
        risk_category = "Concerning"
        risk_description = (
            "Rate > 0.2 mg/dL/hour is a risk factor for severe hyperbilirubinemia per AAP guidelines. "
            "Consider initiating or intensifying phototherapy, evaluating for hemolytic disease "
            "(blood type, DAT, CBC, reticulocyte count), and more frequent bilirubin monitoring."
        )
    else:
        risk_category = "Within Acceptable Limits"
        risk_description = (
            "Rate <= 0.2 mg/dL/hour is within acceptable limits and not a risk factor "
            "for severe hyperbilirubinemia. Continue routine monitoring."
        )
    
    return {
        "bilirubin_1_mg_dL": bilirubin_1,
        "bilirubin_2_mg_dL": bilirubin_2,
        "delta_mg_dL": round(delta, 2),
        "time_interval_hours": time_interval_hours,
        "rate_of_rise_mg_dL_per_hour": round(rate, 4),
        "rate_of_rise_mg_dL_per_day": round(rate * 24, 1),
        "risk_category": risk_category,
        "risk_description": risk_description
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Newborn Hyperbilirubinemia Rate of Rise Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID"
    )
    args = parser.parse_args()
    patient_id = args.patient_id
    
    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Query bilirubin results
        bili_results = await query_bilirubin_results(manager, patient_id)
        
        # Query admission context for timing information
        admission_context = await query_admission_context(manager, patient_id)
        
        # Query visit info for patient age
        visit_info = await query_visit_info(manager, patient_id)
        
        # Extract all bilirubin values from lab results
        bili_values = []
        for row in bili_results:
            try:
                val = float(row.get("test_result", 0))
                bili_values.append(val)
            except (ValueError, TypeError):
                continue
        
        if len(bili_values) < 2:
            print(json.dumps({
                "error": "Need at least 2 total bilirubin measurements to calculate rate of rise",
                "patient_id": patient_id,
                "measurements_found": len(bili_values)
            }, indent=2))
            return
        
        # Determine the bilirubin pair and time interval
        # Priority: clinical notes > timestamps > first-to-last pair
        bili_1 = None
        bili_2 = None
        time_interval = None
        interval_source = None
        
        # Try extracting from clinical notes first
        note_info = extract_rate_info_from_notes(admission_context)
        if note_info and "bilirubin_1" in note_info and "bilirubin_2" in note_info:
            bili_1 = note_info["bilirubin_1"]
            bili_2 = note_info["bilirubin_2"]
            time_interval = note_info["time_interval_hours"]
            interval_source = note_info.get("source", "clinical_note")
        elif note_info and "time_interval_hours" in note_info:
            time_interval = note_info["time_interval_hours"]
            interval_source = note_info.get("source", "clinical_note_partial")
        
        # Try timestamps if we still need time interval or bilirubin pair
        if bili_1 is None or time_interval is None:
            first_time_str = None
            last_time_str = None
            if bili_results:
                first_time_str = bili_results[0].get("report_time") or bili_results[0].get("create_time")
                last_time_str = bili_results[-1].get("report_time") or bili_results[-1].get("create_time")
            
            if first_time_str and last_time_str and bili_1 is None:
                try:
                    first_time = datetime.fromisoformat(str(first_time_str).replace("Z", "+00:00"))
                    last_time = datetime.fromisoformat(str(last_time_str).replace("Z", "+00:00"))
                    calc_interval = (last_time - first_time).total_seconds() / 3600.0
                    if calc_interval > 0:
                        bili_1 = bili_1 or bili_values[0]
                        bili_2 = bili_2 or bili_values[-1]
                        time_interval = time_interval or calc_interval
                        interval_source = interval_source or "lab_timestamps"
                except (ValueError, TypeError):
                    pass
        
        # Fallback: use first and last lab values, but we still need time interval
        if bili_1 is None:
            bili_1 = bili_values[0]
            bili_2 = bili_values[-1]
        
        if time_interval is None or time_interval <= 0:
            print(json.dumps({
                "error": "Cannot determine time interval between bilirubin measurements",
                "patient_id": patient_id,
                "bilirubin_values": bili_values,
                "note": "No timestamps or clinical note information available to calculate time interval"
            }, indent=2))
            return
        
        # Calculate rate of rise
        result = calculate_rate_of_rise(bili_1, bili_2, time_interval)
        
        # Add patient context
        patient_age = visit_info.get("patient_age")
        patient_age_unit = visit_info.get("patient_age_unit", "")
        result["patient_id"] = patient_id
        result["patient_age"] = f"{patient_age} {patient_age_unit}" if patient_age else "Unknown"
        result["all_bilirubin_values_mg_dL"] = bili_values
        result["interval_source"] = interval_source or "unknown"
        result["calculation_note"] = (
            f"Rate of rise calculated from TSB {bili_1} mg/dL to "
            f"TSB {bili_2} mg/dL over {time_interval} hours "
            f"(source: {interval_source or 'unknown'})."
        )
        
        # Print results
        print(json.dumps(result, indent=2))
    
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())