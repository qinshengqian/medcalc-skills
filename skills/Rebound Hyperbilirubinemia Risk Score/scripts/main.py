#!/usr/bin/env python3
"""
Rebound Hyperbilirubinemia Risk Score Calculator

Estimates the risk of rebound hyperbilirubinemia after inpatient phototherapy
in neonates >= 35 weeks gestational age.

Based on: Chang PW, et al. Pediatrics. 2017;139(3):e20162896.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_sql_result(raw):
    """Parse the nested MCP SQL result format into a flat list of row dicts.

    Expected format: [{"sql_id": 0, "result": [{col: val, ...}, ...]}]
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(raw, dict):
        # Could be the outer wrapper or a single row
        if "result" in raw and isinstance(raw["result"], list):
            return raw["result"]
        if "sql_id" in raw:
            inner = raw.get("result", [])
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            return inner if isinstance(inner, list) else []
        # It's a single row dict
        return [raw]
    if isinstance(raw, list):
        rows = []
        for item in raw:
            if isinstance(item, dict) and "sql_id" in item:
                inner = item.get("result", [])
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        continue
                if isinstance(inner, list):
                    rows.extend(inner)
            elif isinstance(item, dict):
                rows.append(item)
        return rows
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for gestational age and clinical context
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT present_illness, supplementary_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY create_time DESC
            LIMIT 1
            """
        }
    )

    # Query laboratory results for bilirubin values
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, comment, report_item_id, sort_no
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name ILIKE '%%bilirubin%%total%%'
            ORDER BY sort_no ASC
            """
        }
    )

    # Query orders for phototherapy details
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, procedure_name, frequency, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND order_name ILIKE '%%phototherapy%%'
            ORDER BY order_begin_time ASC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    admissions = parse_mcp_sql_result(admission_result)
    labs = parse_mcp_sql_result(lab_result)
    orders = parse_mcp_sql_result(order_result)

    return {
        "admissions": admissions,
        "labs": labs,
        "orders": orders
    }


def extract_gestational_age(text: str) -> int:
    """Extract gestational age in weeks from clinical text."""
    if not text:
        return None
    patterns = [
        r'gestational age\s+(\d+)\s+weeks?',
        r'GA\s+(\d+)\s+weeks?',
        r'(\d+)\s+weeks?\s+gestational',
        r'(\d+)\s+weeks?\s+GA',
        r'term.*?(\d+)\s+weeks?',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            ga = int(match.group(1))
            if 35 <= ga <= 44:
                return ga
    return None


def extract_age_at_phototherapy(lab_comments: list, admission_text: str) -> int:
    """Extract age at phototherapy initiation in hours from clinical text."""
    all_text = " ".join(lab_comments) + " " + (admission_text or "")

    patterns = [
        r'(\d+)\s+hours?\s+of\s+life',
        r'at\s+(?:approximately\s+)?(\d+)\s+hours?',
        r'~?(\d+)\s+hours?',
    ]

    hours_found = []
    for pattern in patterns:
        matches = re.finditer(pattern, all_text, re.IGNORECASE)
        for match in matches:
            h = int(match.group(1))
            if 0 < h <= 168:
                hours_found.append(h)

    if hours_found:
        return max(hours_found)
    return None


def extract_tsb_values(lab_rows: list) -> list:
    """Extract all TSB values from lab result rows."""
    tsb_values = []
    for row in lab_rows:
        if not isinstance(row, dict):
            continue
        test_name = row.get("test_item_name", "") or ""
        if "bilirubin" in test_name.lower() and "total" in test_name.lower():
            try:
                tsb_values.append(float(row.get("test_result", 0)))
            except (ValueError, TypeError):
                pass
    return tsb_values


def calculate_rebound_risk(ga_weeks: int, age_at_start_hours: int, tsb_at_initiation: float) -> dict:
    """
    Calculate the Rebound Hyperbilirubinemia Risk Score.

    Based on: Chang PW, et al. Pediatrics 2017;139(3):e20162896
    """
    if ga_weeks >= 38:
        if tsb_at_initiation < 13 and age_at_start_hours >= 36:
            risk_category = "Low"
            risk_rationale = (
                f"GA >=38 weeks, TSB at initiation {tsb_at_initiation} mg/dL <13 mg/dL, "
                f"and age at phototherapy start {age_at_start_hours} hours >=36 hours"
            )
        else:
            risk_category = "Higher"
            reasons = []
            if tsb_at_initiation >= 13:
                reasons.append(f"TSB at initiation {tsb_at_initiation} mg/dL >=13 mg/dL")
            if age_at_start_hours < 36:
                reasons.append(f"age at phototherapy start {age_at_start_hours} hours <36 hours")
            risk_rationale = f"GA >=38 weeks; " + "; ".join(reasons)
    else:
        if tsb_at_initiation < 15 and age_at_start_hours >= 72:
            risk_category = "Low"
            risk_rationale = (
                f"GA <38 weeks, TSB at initiation {tsb_at_initiation} mg/dL <15 mg/dL, "
                f"and age at phototherapy start {age_at_start_hours} hours >=72 hours"
            )
        else:
            risk_category = "Higher"
            reasons = []
            if tsb_at_initiation >= 15:
                reasons.append(f"TSB at initiation {tsb_at_initiation} mg/dL >=15 mg/dL")
            if age_at_start_hours < 72:
                reasons.append(f"age at phototherapy start {age_at_start_hours} hours <72 hours")
            risk_rationale = f"GA <38 weeks; " + "; ".join(reasons)

    return {
        "risk_category": risk_category,
        "risk_rationale": risk_rationale
    }


async def main_async(patient_id: str):
    """Main async function to compute the Rebound Hyperbilirubinemia Risk Score."""
    data = await fetch_patient_data(patient_id)

    admissions = data.get("admissions", [])
    labs = data.get("labs", [])
    orders = data.get("orders", [])

    # Extract gestational age from admission text fields
    admission_text = ""
    for row in admissions:
        if isinstance(row, dict):
            for field in ["present_illness", "supplementary_diagnosis", "document_content"]:
                val = row.get(field) or ""
                if val:
                    admission_text += " " + str(val)

    ga_weeks = extract_gestational_age(admission_text)
    if ga_weeks is None:
        print("ERROR: Could not determine gestational age from patient records.")
        return

    # Extract TSB values; the peak pre-treatment value = TSB at initiation
    tsb_values = extract_tsb_values(labs)
    if not tsb_values:
        print("ERROR: Could not determine TSB from lab records.")
        return
    tsb_at_initiation = max(tsb_values)  # Peak value triggered phototherapy

    # Extract age at phototherapy initiation from lab comments + admission text
    lab_comments = []
    for row in labs:
        if isinstance(row, dict):
            comment = row.get("comment") or ""
            if comment:
                lab_comments.append(str(comment))

    age_at_start = extract_age_at_phototherapy(lab_comments, admission_text)
    if age_at_start is None:
        print("ERROR: Could not determine age at phototherapy initiation from records.")
        return

    # Calculate rebound risk
    result = calculate_rebound_risk(ga_weeks, age_at_start, tsb_at_initiation)

    # Output
    print("=" * 60)
    print("Rebound Hyperbilirubinemia Risk Score")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Gestational Age: {ga_weeks} weeks")
    print(f"Age at Phototherapy Initiation: {age_at_start} hours")
    print(f"TSB at Initiation: {tsb_at_initiation} mg/dL")
    print("-" * 60)
    print(f"Risk Category: {result['risk_category']}")
    print(f"Risk Rationale: {result['risk_rationale']}")
    print("=" * 60)

    if result['risk_category'] == "Low":
        print("\nClinical Implication:")
        print("  Low risk (<4%) of rebound hyperbilirubinemia.")
        print("  Phototherapy may be discontinued with routine follow-up.")
        print("  Recommend repeat TSB 6-12 hours after stopping phototherapy")
        print("  and again at 24-48 hours post-discharge.")
    else:
        print("\nClinical Implication:")
        print("  Higher risk (>4%) of rebound hyperbilirubinemia.")
        print("  Consider continuing phototherapy longer, or if discontinued,")
        print("  check TSB 4-6 hours after stopping and ensure close follow-up.")
        print("  Repeat TSB at 24-48 hours post-discharge is essential.")


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Rebound Hyperbilirubinemia Risk Score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
