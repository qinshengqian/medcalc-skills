#!/usr/bin/env python3
"""
Modified Marshall Score Calculator for Acute Pancreatitis

Calculates organ failure severity using the Modified Marshall Scoring System
(Revised Atlanta Classification 2012) across respiratory, renal, and
cardiovascular systems.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


# ---------------------------------------------------------------------------
# Modified Marshall Score thresholds
# ---------------------------------------------------------------------------

def respiratory_score(pao2_fio2_ratio: float) -> int:
    """Return respiratory subscore based on PaO2/FiO2 ratio."""
    if pao2_fio2_ratio > 400:
        return 0
    elif pao2_fio2_ratio > 300:
        return 1
    elif pao2_fio2_ratio > 200:
        return 2
    elif pao2_fio2_ratio > 100:
        return 3
    else:
        return 4


def renal_score(creatinine: float) -> int:
    """Return renal subscore based on serum creatinine (mg/dL)."""
    if creatinine <= 1.0:
        return 0
    elif creatinine <= 1.9:
        return 1
    elif creatinine <= 3.4:
        return 2
    elif creatinine <= 4.9:
        return 3
    else:
        return 4


def cardiovascular_score(systolic_bp: float, vasopressor_info: str = None) -> int:
    """Return cardiovascular subscore based on SBP and vasopressor use.

    In the Modified Marshall system the cardiovascular score is primarily
    driven by vasopressor requirements.  When no vasopressor data is
    available we use a simplified rule:
        - SBP >= 90 and no vasopressors -> 0
        - SBP < 90 -> at least 1 (requires clinical correlation)
    """
    if vasopressor_info and vasopressor_info.lower() not in ["none", "", "no"]:
        if systolic_bp < 90:
            return 2  # conservative estimate
        return 1
    if systolic_bp < 90:
        return 1
    return 0


# ---------------------------------------------------------------------------
# FiO2 estimation
# ---------------------------------------------------------------------------

FIO2_MAP = {
    "room air": 0.21,
    "2 l/min": 0.25,
    "2l/min": 0.25,
    "4 l/min": 0.30,
    "4l/min": 0.30,
    "6 l/min": 0.40,
    "6l/min": 0.40,
    "8 l/min": 0.40,
    "8l/min": 0.40,
    "6-8 l/min": 0.40,
    "9 l/min": 0.50,
    "9l/min": 0.50,
    "10 l/min": 0.50,
    "10l/min": 0.50,
    "9-10 l/min": 0.50,
}


def estimate_fio2(comment: str) -> float:
    """Estimate FiO2 from ABG comment field."""
    if not comment:
        return 0.21  # default room air
    comment_lower = comment.lower().strip()
    for key, val in FIO2_MAP.items():
        if key in comment_lower:
            return val
    if "room air" in comment_lower or "ra" in comment_lower:
        return 0.21
    # Check for nasal cannula patterns
    if "nasal" in comment_lower or "nc" in comment_lower:
        # Try to extract flow rate
        import re
        match = re.search(r'(\d+)\s*l', comment_lower)
        if match:
            liters = int(match.group(1))
            # Standard approximation: FiO2 = 0.21 + 0.04 * liters
            return min(0.21 + 0.04 * liters, 0.50)
    return 0.21  # default to room air if unknown


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def _parse_sql_result(raw_result) -> list:
    """Parse the result from run_read_only_sql into a list of row dicts."""
    data = raw_result
    if isinstance(data, str):
        data = json.loads(data)
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            # Handle case where result is a string
            if isinstance(inner, str):
                return []
            if isinstance(inner, list):
                return inner
            return []
        # Already a list of row dicts
        return data
    return []


async def query_admission_time(manager: MCPManager, patient_id: str) -> str:
    """Query the admission time for a given patient."""
    query = f"""
        SELECT admission_time
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        ORDER BY admission_time DESC
        LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    rows = _parse_sql_result(result)
    if rows and len(rows) > 0:
        return rows[0].get("admission_time")
    return None


async def query_lab_result(manager: MCPManager, patient_id: str, test_name: str,
                           admission_time: str = None) -> dict:
    """Query the earliest lab result within 24h of admission for a given test item name."""
    time_filter = ""
    if admission_time:
        time_filter = f"""AND report_time >= '{admission_time}'
          AND report_time <= '{admission_time}'::timestamp + interval '24 hours'"""
    base_query = f"""
        SELECT test_item_name, test_result, unit, comment, report_time,
               abnormal_flag, reference_range
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND test_item_name = '{test_name}'
          AND (is_valid IS NULL OR is_valid = true)
          {time_filter}
        ORDER BY report_time ASC
        LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": base_query}
    )
    rows = _parse_sql_result(result)
    if rows and len(rows) > 0:
        return rows[0]
    return None


async def query_vital_signs(manager: MCPManager, patient_id: str,
                            admission_time: str = None) -> dict:
    """Query the earliest vital signs within 24h of admission."""
    time_filter = ""
    if admission_time:
        time_filter = f"""AND measure_time >= '{admission_time}'
          AND measure_time <= '{admission_time}'::timestamp + interval '24 hours'"""
    query = f"""
        SELECT systolic_pressure, diastolic_pressure, heart_rate,
               breathe, temperature, measure_time
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
          AND systolic_pressure IS NOT NULL
          AND (is_valid IS NULL OR is_valid = true)
          {time_filter}
        ORDER BY measure_time ASC
        LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    rows = _parse_sql_result(result)
    if rows and len(rows) > 0:
        return rows[0]
    return None


# ---------------------------------------------------------------------------
# Main calculation
# ---------------------------------------------------------------------------

async def calculate_modified_marshall(patient_id: str) -> dict:
    """Calculate the Modified Marshall Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # --- Get admission time ---
        admission_time = await query_admission_time(manager, patient_id)

        # --- Fetch PaO2 ---
        pao2_row = await query_lab_result(manager, patient_id, "PaO2", admission_time)
        pao2 = float(pao2_row["test_result"]) if pao2_row else None
        pao2_comment = pao2_row.get("comment", "") if pao2_row else ""

        # --- Fetch FiO2 from lab result if available ---
        fio2_row = await query_lab_result(manager, patient_id, "FiO2", admission_time)
        fio2_from_db = float(fio2_row["test_result"]) if fio2_row else None
        fio2_comment = fio2_row.get("comment", "") if fio2_row else ""

        # --- Fetch Creatinine ---
        cr_row = await query_lab_result(manager, patient_id, "Creatinine", admission_time)
        creatinine = float(cr_row["test_result"]) if cr_row else None

        # --- Fetch Vital Signs (SBP) ---
        vs_row = await query_vital_signs(manager, patient_id, admission_time)
        systolic_bp = float(vs_row["systolic_pressure"]) if vs_row and vs_row.get("systolic_pressure") else None

        # --- Calculate subscores ---
        # Respiratory
        if pao2 is not None:
            # Use FiO2 from database if available, otherwise estimate from comment
            if fio2_from_db is not None:
                # FiO2 may be stored as percentage (e.g. 21) or fraction (e.g. 0.21)
                fio2 = fio2_from_db / 100.0 if fio2_from_db > 1.0 else fio2_from_db
            elif fio2_comment:
                fio2 = estimate_fio2(fio2_comment)
            else:
                fio2 = estimate_fio2(pao2_comment)
            pao2_fio2 = pao2 / fio2
            resp_score = respiratory_score(pao2_fio2)
        else:
            fio2 = None
            pao2_fio2 = None
            resp_score = None

        # Renal
        if creatinine is not None:
            ren_score = renal_score(creatinine)
        else:
            ren_score = None

        # Cardiovascular
        if systolic_bp is not None:
            cv_score = cardiovascular_score(systolic_bp)
        else:
            cv_score = None

        # --- Aggregate ---
        valid_scores = [s for s in [resp_score, ren_score, cv_score] if s is not None]
        mm_score = max(valid_scores) if valid_scores else None
        organ_failure = mm_score >= 2 if mm_score is not None else None

        # Count number of organ systems with failure
        organs_with_failure = sum(1 for s in [resp_score, ren_score, cv_score] if s is not None and s >= 2)

        result = {
            "patient_id": patient_id,
            "admission_time": admission_time,
            "inputs": {
                "PaO2": pao2,
                "PaO2_comment": pao2_comment,
                "FiO2": fio2,
                "PaO2_FiO2_ratio": round(pao2_fio2, 1) if pao2_fio2 else None,
                "creatinine_mg_dL": creatinine,
                "systolic_bp_mmHg": systolic_bp,
            },
            "subscores": {
                "respiratory_score": resp_score,
                "renal_score": ren_score,
                "cardiovascular_score": cv_score,
            },
            "modified_marshall_score": mm_score,
            "organ_failure_present": organ_failure,
            "organs_with_failure": organs_with_failure,
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Modified Marshall Score Calculator for Acute Pancreatitis"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_modified_marshall(args.patient_id))

    print("=" * 60)
    print("Modified Marshall Score — Acute Pancreatitis Organ Failure")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    if result.get('admission_time'):
        print(f"Admission Time: {result['admission_time']}")
    print("-" * 60)
    print("Inputs:")
    for k, v in result["inputs"].items():
        print(f"  {k}: {v}")
    print("-" * 60)
    print("Subscores:")
    for k, v in result["subscores"].items():
        print(f"  {k}: {v}")
    print("-" * 60)
    print(f"Modified Marshall Score: {result['modified_marshall_score']}")
    print(f"Organ Failure Present (score >= 2): {result['organ_failure_present']}")
    print(f"Number of Organ Systems with Failure: {result['organs_with_failure']}")
    print("=" * 60)

    if result['organ_failure_present']:
        if result['organs_with_failure'] >= 2:
            print("\n⚠  MULTIPLE ORGAN FAILURE detected — highest mortality risk.")
            print("   ICU admission strongly recommended. Monitor for persistent organ failure >48h.")
        else:
            print("\n⚠  Organ failure detected — indicates SEVERE acute pancreatitis if persistent >48h.")
            print("   Close monitoring recommended; ICU admission should be considered.")
    elif result['modified_marshall_score'] == 1:
        print("\nℹ  Organ dysfunction present but not yet failure. Close monitoring recommended.")
    else:
        print("\n✓  No organ dysfunction detected.")


if __name__ == "__main__":
    main()
