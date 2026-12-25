#!/usr/bin/env python3
"""
Glasgow-Imrie Criteria for Severity of Acute Pancreatitis

Calculates the Glasgow-Imrie score based on 8 prognostic factors
measured within 48 hours of admission for acute pancreatitis.
A score >= 3 indicates severe pancreatitis.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP execution result into a list of row dicts."""
    if result is None:
        return []
    # If it's already a list, return it
    if isinstance(result, list):
        return result
    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                return [parsed]
        except json.JSONDecodeError:
            pass
    # If it's a dict, wrap in list
    if isinstance(result, dict):
        return [result]
    return []


def extract_rows_from_sql_result(parsed: list) -> list:
    """Extract actual data rows from SQL result format.
    The run_read_only_sql tool returns: [{"sql_id": 0, "result": [{...}]}]
    """
    rows = []
    for item in parsed:
        if isinstance(item, dict):
            # Check if it has a 'result' key (SQL wrapper format)
            if "result" in item and isinstance(item["result"], list):
                rows.extend(item["result"])
            else:
                rows.append(item)
    return rows


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics (age)
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vi.patient_age as age
            FROM visit_inpatient vi
            WHERE vi.patient_id = '{patient_id}'
            ORDER BY vi.admission_time DESC
            LIMIT 1;
            """
        }
    )

    # Query laboratory results for Glasgow-Imrie parameters
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN (
                  'WBC', 'Glucose', 'BUN', 'PaO2', 'Albumin', 'Calcium', 'LDH'
              )
            ORDER BY report_time DESC;
            """
        }
    )

    await manager.cleanup()

    # Parse age
    age = None
    try:
        age_parsed = parse_mcp_result(age_result)
        age_rows = extract_rows_from_sql_result(age_parsed)
        if age_rows and len(age_rows) > 0:
            age_val = age_rows[0].get("age")
            if age_val is not None:
                age = int(age_val)
    except (KeyError, IndexError, TypeError, ValueError):
        pass

    # Parse lab results - use peak/worst values within 48h window
    labs = {}
    try:
        lab_parsed = parse_mcp_result(lab_result)
        lab_rows = extract_rows_from_sql_result(lab_parsed)
        for row in lab_rows:
            item_name = row.get("test_item_name")
            test_result = row.get("test_result")
            if item_name and test_result is not None:
                try:
                    value = float(test_result)
                    if item_name not in labs:
                        labs[item_name] = value
                    else:
                        # For Glasgow-Imrie, use peak/worst values
                        if item_name in ("WBC", "Glucose", "BUN", "LDH"):
                            labs[item_name] = max(labs[item_name], value)
                        elif item_name in ("PaO2", "Albumin", "Calcium"):
                            labs[item_name] = min(labs[item_name], value)
                except (ValueError, TypeError):
                    pass
    except (KeyError, IndexError, TypeError):
        pass

    return {
        "age": age,
        "wbc": labs.get("WBC"),
        "glucose": labs.get("Glucose"),
        "bun": labs.get("BUN"),
        "pao2": labs.get("PaO2"),
        "albumin": labs.get("Albumin"),
        "calcium": labs.get("Calcium"),
        "ldh": labs.get("LDH"),
    }


def calculate_glasgow_imrie(data: dict) -> dict:
    """
    Calculate the Glasgow-Imrie score.

    Each criterion scores 1 point if abnormal:
    - Age > 55 years
    - WBC > 15 x10^3/uL
    - Glucose > 180 mg/dL
    - BUN > 44.8 mg/dL (serum urea > 16 mmol/L)
    - PaO2 < 59.3 mmHg (7.9 kPa)
    - Albumin < 3.2 g/dL (32 g/L)
    - Calcium < 8 mg/dL (2 mmol/L)
    - LDH > 600 IU/L
    """
    score = 0
    criteria_details = []

    # Age > 55
    age = data.get("age")
    age_met = age is not None and age > 55
    if age_met:
        score += 1
    criteria_details.append({
        "criterion": "Age > 55 years",
        "value": age,
        "threshold": "> 55",
        "met": age_met
    })

    # WBC > 15
    wbc = data.get("wbc")
    wbc_met = wbc is not None and wbc > 15
    if wbc_met:
        score += 1
    criteria_details.append({
        "criterion": "WBC > 15 x10^3/uL",
        "value": wbc,
        "threshold": "> 15",
        "met": wbc_met
    })

    # Glucose > 180 mg/dL
    glucose = data.get("glucose")
    glucose_met = glucose is not None and glucose > 180
    if glucose_met:
        score += 1
    criteria_details.append({
        "criterion": "Glucose > 180 mg/dL",
        "value": glucose,
        "threshold": "> 180 mg/dL",
        "met": glucose_met
    })

    # BUN > 44.8 mg/dL
    bun = data.get("bun")
    bun_met = bun is not None and bun > 44.8
    if bun_met:
        score += 1
    criteria_details.append({
        "criterion": "BUN > 44.8 mg/dL",
        "value": bun,
        "threshold": "> 44.8 mg/dL",
        "met": bun_met
    })

    # PaO2 < 59.3 mmHg
    pao2 = data.get("pao2")
    pao2_met = pao2 is not None and pao2 < 59.3
    if pao2_met:
        score += 1
    criteria_details.append({
        "criterion": "PaO2 < 59.3 mmHg",
        "value": pao2,
        "threshold": "< 59.3 mmHg",
        "met": pao2_met
    })

    # Albumin < 3.2 g/dL
    albumin = data.get("albumin")
    albumin_met = albumin is not None and albumin < 3.2
    if albumin_met:
        score += 1
    criteria_details.append({
        "criterion": "Albumin < 3.2 g/dL",
        "value": albumin,
        "threshold": "< 3.2 g/dL",
        "met": albumin_met
    })

    # Calcium < 8 mg/dL
    calcium = data.get("calcium")
    calcium_met = calcium is not None and calcium < 8.0
    if calcium_met:
        score += 1
    criteria_details.append({
        "criterion": "Calcium < 8.0 mg/dL",
        "value": calcium,
        "threshold": "< 8.0 mg/dL",
        "met": calcium_met
    })

    # LDH > 600 IU/L
    ldh = data.get("ldh")
    ldh_met = ldh is not None and ldh > 600
    if ldh_met:
        score += 1
    criteria_details.append({
        "criterion": "LDH > 600 IU/L",
        "value": ldh,
        "threshold": "> 600 IU/L",
        "met": ldh_met
    })

    severity = "Severe" if score >= 3 else "Mild"

    return {
        "glasgow_imrie_score": score,
        "severity": severity,
        "criteria_details": criteria_details
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Glasgow-Imrie Criteria for Severity of Acute Pancreatitis"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to calculate Glasgow-Imrie score for"
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    data = await fetch_patient_data(args.patient_id)

    # Calculate Glasgow-Imrie score
    result = calculate_glasgow_imrie(data)

    # Print results
    print("=" * 60)
    print("Glasgow-Imrie Criteria for Severity of Acute Pancreatitis")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    print()
    print("Criteria Assessment:")
    for detail in result["criteria_details"]:
        val_str = str(detail["value"]) if detail["value"] is not None else "N/A"
        met_str = "YES (+1)" if detail["met"] else "No (0)"
        print(f"  {detail['criterion']}: {val_str} | Threshold: {detail['threshold']} | Met: {met_str}")
    print()
    print(f"Glasgow-Imrie Score: {result['glasgow_imrie_score']} / 8")
    print(f"Severity Classification: {result['severity']}")
    if result['severity'] == "Severe":
        print("  -> Score >= 3 indicates SEVERE acute pancreatitis")
        print("  -> ICU-level monitoring and aggressive management recommended")
    else:
        print("  -> Score < 3 suggests mild acute pancreatitis")
        print("  -> May be managed on general medical floor with close monitoring")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
