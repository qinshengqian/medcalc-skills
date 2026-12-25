#!/usr/bin/env python3
"""
Nasal Cannula FiO2 Estimation Calculator

Estimates the fraction of inspired oxygen (FiO2) delivered via standard nasal cannula
based on oxygen flow rate using the widely accepted rule:
    FiO2 = 0.21 + (flow_rate_L/min × 0.04)

This is applicable for standard nasal cannula at flow rates of 1-6 L/min.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def _parse_sql_result(result):
    """Parse SQL result from MCP executor into a list of row dicts."""
    rows = []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                inner = parsed[0].get("result", [])
                if isinstance(inner, list):
                    rows = inner
                elif isinstance(inner, str):
                    # "Query executed successfully. No results returned." etc.
                    rows = []
            else:
                rows = []
        except json.JSONDecodeError:
            rows = []
    elif isinstance(result, list):
        inner = result[0].get("result", []) if result else []
        if isinstance(inner, list):
            rows = inner
        elif isinstance(inner, str):
            rows = []
    return rows


async def get_patient_oxygen_data(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for oxygen therapy orders for the patient."""

    # Query order_inpatient for standard nasal cannula oxygen orders (exclude HFNC)
    query = f"""
    SELECT order_name, specification, once_dose, dose_unit, usage, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (order_name ILIKE '%nasal cannula%'
           OR order_name ILIKE '%nasal%oxygen%'
           OR order_name ILIKE '%oxygen%nasal%'
           OR order_name ILIKE '%鼻导管%'
           OR (order_name ILIKE '%oxygen%' AND order_name ILIKE '%cannula%'))
      AND order_name NOT ILIKE '%high-flow%'
      AND order_name NOT ILIKE '%high flow%'
      AND order_name NOT ILIKE '%HFNC%'
      AND specification NOT ILIKE '%high-flow%'
      AND specification NOT ILIKE '%high flow%'
    ORDER BY order_begin_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = _parse_sql_result(result)

    # Extract flow rate from order details
    # Prioritize standard nasal cannula over HFNC
    flow_rate = None
    order_info = None

    # First pass: look for standard nasal cannula (not high-flow)
    for row in rows:
        if not isinstance(row, dict):
            continue
        order_name = row.get("order_name", "")
        # Skip high-flow nasal cannula orders
        if re.search(r'high.flow|hfnc', order_name, re.IGNORECASE):
            continue
        specification = row.get("specification", "") or ""
        once_dose = row.get("once_dose")
        dose_unit = row.get("dose_unit", "") or ""
        usage = row.get("usage", "") or ""

        # Try to extract flow rate from specification field
        spec_text = f"{specification} {once_dose} {dose_unit}"

        # Pattern: number followed by L/min or L
        match = re.search(r'(\d+(?:\.\d+)?)\s*L[/\s]*min', spec_text)
        if not match:
            match = re.search(r'(\d+(?:\.\d+)?)\s*L\b', spec_text)
        if not match:
            # Try once_dose field
            if once_dose is not None:
                try:
                    potential_rate = float(once_dose)
                    if 0 < potential_rate <= 6:  # Standard nasal cannula range
                        flow_rate = potential_rate
                        order_info = row
                        break
                except (ValueError, TypeError):
                    pass

        if match:
            parsed_rate = float(match.group(1))
            if parsed_rate <= 6:  # Standard nasal cannula range
                flow_rate = parsed_rate
                order_info = row
                break

    # Second pass: if no standard NC found, use first available (may be HFNC)
    if flow_rate is None:
        for row in rows:
            if not isinstance(row, dict):
                continue
            order_name = row.get("order_name", "")
            specification = row.get("specification", "") or ""
            once_dose = row.get("once_dose")
            dose_unit = row.get("dose_unit", "") or ""
            spec_text = f"{specification} {once_dose} {dose_unit}"
            match = re.search(r'(\d+(?:\.\d+)?)\s*L[/\s]*min', spec_text)
            if not match:
                match = re.search(r'(\d+(?:\.\d+)?)\s*L\b', spec_text)
            if match:
                flow_rate = float(match.group(1))
                order_info = row
                break

    # Also get vital signs for context
    vs_query = f"""
    SELECT breathe, pulse, heart_rate, temperature, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY measure_time DESC
    LIMIT 1
    """

    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )

    vs_rows = _parse_sql_result(vs_result)
    vital_signs = vs_rows[0] if vs_rows and isinstance(vs_rows[0], dict) else None

    # Get ABG data if available
    lab_query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (test_item_name ILIKE '%PaO2%' OR test_item_name ILIKE '%pO2%' OR test_item_name ILIKE '%SpO2%')
    ORDER BY report_time DESC
    LIMIT 5
    """

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    lab_rows = _parse_sql_result(lab_result)
    lab_data = {}
    for row in lab_rows:
        if not isinstance(row, dict):
            continue
        item_name = row.get("test_item_name", "")
        try:
            lab_data[item_name] = float(row.get("test_result", 0))
        except (ValueError, TypeError):
            lab_data[item_name] = row.get("test_result", "")

    return {
        "flow_rate": flow_rate,
        "order_info": order_info,
        "vital_signs": vital_signs,
        "lab_data": lab_data
    }


def estimate_fio2(flow_rate_lpm: float) -> dict:
    """
    Estimate FiO2 from nasal cannula flow rate.

    Formula: FiO2 = 0.21 + (flow_rate_L/min × 0.04)

    This applies to standard nasal cannula at 1-6 L/min.
    """
    if flow_rate_lpm < 0:
        note = "Invalid flow rate."
    elif flow_rate_lpm > 6:
        note = "Flow rate > 6 L/min exceeds typical nasal cannula range. Consider high-flow nasal cannula (HFNC) for more precise FiO2 delivery. The estimate may not be accurate."
    else:
        note = "Standard nasal cannula estimation applicable."

    estimated_fio2 = 0.21 + (flow_rate_lpm * 0.04)
    estimated_fio2_percent = estimated_fio2 * 100

    return {
        "flow_rate_lpm": flow_rate_lpm,
        "estimated_fio2": round(estimated_fio2, 2),
        "estimated_fio2_percent": round(estimated_fio2_percent, 1),
        "formula": f"FiO2 = 0.21 + ({flow_rate_lpm} × 0.04) = {estimated_fio2:.2f} ({estimated_fio2_percent:.1f}%)",
        "note": note
    }


async def main():
    parser = argparse.ArgumentParser(description="Nasal Cannula FiO2 Estimation Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID to calculate FiO2 for")
    parser.add_argument("--flow_rate", type=float, default=None, help="Oxygen flow rate in L/min (override if not found in EHR)")
    args = parser.parse_args()

    patient_id = args.patient_id
    manual_flow_rate = args.flow_rate

    # Initialize MCP manager for database access
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        patient_data = await get_patient_oxygen_data(patient_id, manager)

        flow_rate = patient_data.get("flow_rate")

        # Use manual flow rate if provided (overrides EHR value)
        if manual_flow_rate is not None:
            flow_rate = manual_flow_rate

        if flow_rate is None:
            print(json.dumps({
                "error": "Could not determine nasal cannula flow rate from EHR data.",
                "patient_id": patient_id,
                "suggestion": "Please provide the oxygen flow rate using --flow_rate argument."
            }, indent=2))
            return

        # Calculate FiO2
        fio2_result = estimate_fio2(flow_rate)

        # Build comprehensive result
        result = {
            "patient_id": patient_id,
            "oxygen_delivery": "Nasal Cannula",
            "flow_rate_lpm": flow_rate,
            "estimated_fio2": fio2_result["estimated_fio2"],
            "estimated_fio2_percent": fio2_result["estimated_fio2_percent"],
            "formula": fio2_result["formula"],
            "note": fio2_result["note"],
        }

        # Add vital signs context if available
        vs = patient_data.get("vital_signs")
        if vs:
            result["vital_signs"] = {
                "respiratory_rate": vs.get("breathe"),
                "heart_rate": vs.get("pulse") or vs.get("heart_rate"),
                "temperature": vs.get("temperature"),
            }

        # Calculate PaO2/FiO2 ratio if PaO2 is available
        lab_data = patient_data.get("lab_data", {})
        pao2 = None
        for key in ["PaO2", "pO2 (arterial)", "pO2"]:
            if key in lab_data:
                try:
                    pao2 = float(lab_data[key])
                    break
                except (ValueError, TypeError):
                    pass

        if pao2 is not None:
            pf_ratio = pao2 / fio2_result["estimated_fio2"]
            result["pao2"] = pao2
            result["pf_ratio"] = round(pf_ratio, 1)
            result["pf_ratio_interpretation"] = (
                "Severe ARDS (P/F < 100)" if pf_ratio < 100 else
                "Moderate ARDS (P/F 100-200)" if pf_ratio < 200 else
                "Mild ARDS (P/F 200-300)" if pf_ratio < 300 else
                "Normal or mild impairment (P/F > 300)"
            )

        # Tachypnea note
        if vs:
            try:
                rr_str = vs.get("breathe", "")
                rr = float(re.search(r'(\d+)', rr_str).group(1)) if re.search(r'(\d+)', rr_str) else None
                if rr and rr > 20:
                    result["clinical_note"] = (
                        f"Patient is tachypneic (RR={rr}/min). "
                        "The actual FiO2 may be lower than estimated due to entrainment of room air "
                        "with rapid breathing. Consider this when interpreting the PaO2/FiO2 ratio."
                    )
            except (ValueError, TypeError, AttributeError):
                pass

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
