#!/usr/bin/env python3
"""
ROX Index Calculator

Predicts the risk of intubation in patients receiving high-flow nasal cannula (HFNC)
or noninvasive ventilation by combining SpO2/FiO2 ratio with respiratory rate.

Formula: ROX Index = (SpO2 / FiO2_fraction) / Respiratory_Rate

Where:
  - SpO2: peripheral oxygen saturation (%)
  - FiO2_fraction: fraction of inspired oxygen (FiO2% / 100)
  - Respiratory_Rate: breaths per minute

Risk Categories:
  - ROX >= 4.88: Low risk of intubation
  - ROX 3.85-4.87: Intermediate risk
  - ROX < 3.85: High risk of intubation
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve SpO2, FiO2, and Respiratory Rate from EHR database."""

    data = {"spo2": None, "fio2": None, "respiratory_rate": None}

    # Query vital signs for respiratory rate
    vs_query = f"""
    SELECT breathe, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC
    LIMIT 1
    """
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )
    vs_rows = json.loads(vs_result) if isinstance(vs_result, str) else vs_result
    if vs_rows and len(vs_rows) > 0:
        row = vs_rows[0]
        if "result" in row:
            inner = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            if isinstance(inner, list) and len(inner) > 0:
                rr_val = inner[0].get("breathe")
                if rr_val is not None:
                    try:
                        data["respiratory_rate"] = float(rr_val)
                    except (ValueError, TypeError):
                        pass

    # Query laboratory results for FiO2
    lab_query = f"""
    SELECT test_item_name, test_result, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND test_item_name ILIKE '%FiO2%'
    ORDER BY report_time DESC
    LIMIT 1
    """
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )
    lab_rows = json.loads(lab_result) if isinstance(lab_result, str) else lab_result
    if lab_rows and len(lab_rows) > 0:
        row = lab_rows[0]
        if "result" in row:
            inner = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            if isinstance(inner, list) and len(inner) > 0:
                fio2_val = inner[0].get("test_result")
                if fio2_val is not None:
                    try:
                        data["fio2"] = float(fio2_val)
                    except (ValueError, TypeError):
                        pass

    # Query admission record physical examination for SpO2
    adm_query = f"""
    SELECT physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 1
    """
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": adm_query}
    )
    adm_rows = json.loads(adm_result) if isinstance(adm_result, str) else adm_result
    if adm_rows and len(adm_rows) > 0:
        row = adm_rows[0]
        if "result" in row:
            inner = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            if isinstance(inner, list) and len(inner) > 0:
                phys_exam = inner[0].get("physical_examination", "")
                if phys_exam:
                    # Try to extract SpO2 from text like "SpO2 90%"
                    spo2_match = re.search(r'SpO2\s*(\d+(?:\.\d+)?)\s*%?', phys_exam)
                    if spo2_match:
                        data["spo2"] = float(spo2_match.group(1))

    # If SpO2 not found in admission record, try laboratory results
    if data["spo2"] is None:
        spo2_lab_query = f"""
        SELECT test_item_name, test_result, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}' AND is_valid = true
          AND (test_item_name ILIKE '%SpO2%' OR test_item_name ILIKE '%SaO2%'
               OR test_item_name ILIKE '%oxygen saturation%')
        ORDER BY report_time DESC
        LIMIT 1
        """
        spo2_lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": spo2_lab_query}
        )
        spo2_lab_rows = json.loads(spo2_lab_result) if isinstance(spo2_lab_result, str) else spo2_lab_result
        if spo2_lab_rows and len(spo2_lab_rows) > 0:
            row = spo2_lab_rows[0]
            if "result" in row:
                inner = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
                if isinstance(inner, list) and len(inner) > 0:
                    spo2_val = inner[0].get("test_result")
                    if spo2_val is not None:
                        try:
                            data["spo2"] = float(spo2_val)
                        except (ValueError, TypeError):
                            pass

    return data


def calculate_rox_index(spo2: float, fio2_percent: float, respiratory_rate: float) -> dict:
    """
    Calculate the ROX Index.

    Parameters:
        spo2: SpO2 in percent (e.g., 90)
        fio2_percent: FiO2 in percent (e.g., 60)
        respiratory_rate: Respiratory rate in breaths per minute

    Returns:
        Dictionary with ROX index value and risk category
    """
    fio2_fraction = fio2_percent / 100.0
    sf_ratio = spo2 / fio2_fraction
    rox_index = sf_ratio / respiratory_rate

    # Determine risk category
    if rox_index >= 4.88:
        risk_category = "Low"
        interpretation = "Low risk of intubation; continue current support with close monitoring"
    elif rox_index >= 3.85:
        risk_category = "Intermediate"
        interpretation = "Intermediate risk; repeat ROX assessment in 1-2 hours and monitor closely"
    else:
        risk_category = "High"
        interpretation = "High risk of intubation; consider escalation to intubation and mechanical ventilation"

    return {
        "rox_index": round(rox_index, 2),
        "sf_ratio": round(sf_ratio, 1),
        "fio2_fraction": round(fio2_fraction, 2),
        "risk_category": risk_category,
        "interpretation": interpretation
    }


async def main(patient_id: str):
    """Main function to calculate ROX Index for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(patient_id, manager)

        # Validate required data
        missing = []
        if data["spo2"] is None:
            missing.append("SpO2")
        if data["fio2"] is None:
            missing.append("FiO2")
        if data["respiratory_rate"] is None:
            missing.append("Respiratory Rate")

        if missing:
            print(f"ERROR: Missing required data for ROX Index calculation: {', '.join(missing)}")
            print(f"Available data: {data}")
            return

        # Calculate ROX Index
        result = calculate_rox_index(
            spo2=data["spo2"],
            fio2_percent=data["fio2"],
            respiratory_rate=data["respiratory_rate"]
        )

        # Output results
        print("=" * 60)
        print("ROX INDEX CALCULATION")
        print("=" * 60)
        print(f"Patient ID:         {patient_id}")
        print(f"SpO2:               {data['spo2']}%")
        print(f"FiO2:               {data['fio2']}% (fraction: {result['fio2_fraction']})")
        print(f"Respiratory Rate:   {data['respiratory_rate']} breaths/min")
        print("-" * 60)
        print(f"SpO2/FiO2 Ratio:    {result['sf_ratio']}")
        print(f"ROX Index:          {result['rox_index']}")
        print("-" * 60)
        print(f"Risk Category:      {result['risk_category']}")
        print(f"Interpretation:     {result['interpretation']}")
        print("=" * 60)
        print()
        print("Reference Ranges:")
        print("  ROX >= 4.88:      Low risk - continue current support")
        print("  ROX 3.85-4.87:    Intermediate risk - reassess in 1-2 hours")
        print("  ROX < 3.85:       High risk - consider intubation")
        print()
        print("Note: Serial measurements are more informative than a single value.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate ROX Index for a patient")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
