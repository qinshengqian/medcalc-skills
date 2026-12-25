#!/usr/bin/env python3
"""
QTc (Fridericia) Calculator

Calculates the corrected QT interval using the Fridericia formula:
QTc = QT / RR^(1/3)

where QT is in milliseconds and RR = 60/HR in seconds.

Retrieves QT interval from ECG examination reports and heart rate
from vital signs in the EHR database.
"""

import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_sql_result(result):
    """Parse the MCP SQL result into a list of row dicts."""
    # MCP returns: [{"sql_id": 0, "result": [...rows...]}]
    # or sometimes just the inner result
    data = result
    if isinstance(result, str):
        data = json.loads(result)

    # If it's a list with sql_id/result structure, unwrap
    if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
        if "result" in data[0] and "sql_id" in data[0]:
            return data[0]["result"]
        # Already a list of row dicts
        return data

    # If it's a dict with result key
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, str):
            inner = json.loads(inner)
        if isinstance(inner, list) and len(inner) > 0 and isinstance(inner[0], dict):
            if "result" in inner[0] and "sql_id" in inner[0]:
                return inner[0]["result"]
            return inner

    return []


async def get_heart_rate(manager, patient_id):
    """Retrieve the most recent heart rate from vital_signs."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT heart_rate, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND heart_rate IS NOT NULL
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 5;
            """
        }
    )
    rows = parse_mcp_sql_result(result)
    for row in rows:
        hr = row.get("heart_rate")
        if hr is not None:
            return float(hr)
    return None


async def get_qt_interval(manager, patient_id):
    """Retrieve the QT interval from the most recent ECG examination report."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_type ILIKE '%Cardiolog%'
                   OR exam_item_name ILIKE '%ECG%'
                   OR exam_item_name ILIKE '%electro%'
                   OR exam_item_name ILIKE '%Electrocardio%')
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5;
            """
        }
    )
    rows = parse_mcp_sql_result(result)
    if not rows:
        return None

    # Search for QT interval in the report text fields
    # Pattern matches: "QT 400 ms", "QT interval 400 ms", "QT: 400 ms", etc.
    qt_pattern = re.compile(r'QT\s*(?:interval)?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*ms', re.IGNORECASE)
    for row in rows:
        for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
            text = row.get(field, "") or ""
            match = qt_pattern.search(text)
            if match:
                return float(match.group(1))
    return None


async def calculate_qtc_fridericia(patient_id):
    """Main calculation function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch data from EHR
        heart_rate = await get_heart_rate(manager, patient_id)
        qt_interval = await get_qt_interval(manager, patient_id)

        # Validate inputs
        if heart_rate is None:
            print(f"ERROR: Could not retrieve heart rate for patient {patient_id}")
            return
        if qt_interval is None:
            print(f"ERROR: Could not retrieve QT interval for patient {patient_id}")
            return

        # Calculate RR interval in seconds
        rr_interval = 60.0 / heart_rate

        # Fridericia formula: QTc = QT / RR^(1/3)
        qtc_fridericia = qt_interval / (rr_interval ** (1.0 / 3.0))

        # Also compute Bazett for reference
        qtc_bazett = qt_interval / math.sqrt(rr_interval)

        # Interpretation (male thresholds as default)
        if qtc_fridericia >= 500:
            risk_level = "HIGH RISK for torsades de pointes - immediate intervention required"
        elif qtc_fridericia >= 450:
            risk_level = "PROLONGED QTc - significant arrhythmia risk"
        elif qtc_fridericia >= 430:
            risk_level = "BORDERLINE prolonged QTc"
        else:
            risk_level = "Normal QTc"

        # Output results
        print("=" * 60)
        print("QTc (Fridericia) Calculation Results")
        print("=" * 60)
        print(f"Patient ID:           {patient_id}")
        print(f"Heart Rate:           {heart_rate:.0f} bpm")
        print(f"QT Interval:          {qt_interval:.0f} ms")
        print(f"RR Interval:          {rr_interval:.4f} s")
        print("-" * 60)
        print(f"QTc (Fridericia):     {qtc_fridericia:.1f} ms")
        print(f"QTc (Bazett):         {qtc_bazett:.1f} ms  [reference]")
        print("-" * 60)
        print(f"Interpretation:       {risk_level}")
        print("=" * 60)
        print()
        print("Formula: QTc = QT / RR^(1/3), where RR = 60/HR (seconds)")
        print()
        print("Reference ranges (males):")
        print("  Normal:    < 430 ms")
        print("  Borderline: 430-450 ms")
        print("  Prolonged: > 450 ms")
        print("  Markedly prolonged: > 500 ms (high torsades risk)")
        print()
        print("NOTE: Fridericia correction is preferred at HR > 80 bpm.")

        # Return structured result
        return {
            "patient_id": patient_id,
            "heart_rate_bpm": heart_rate,
            "qt_interval_ms": qt_interval,
            "rr_interval_s": round(rr_interval, 4),
            "qtc_fridericia_ms": round(qtc_fridericia, 1),
            "qtc_bazett_ms": round(qtc_bazett, 1),
            "risk_level": risk_level
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate QTc using the Fridericia correction formula"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(calculate_qtc_fridericia(args.patient_id))


if __name__ == "__main__":
    main()
