import os
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


def extract_rows(raw_result):
    """Extract the list of row dicts from the MCP execute result.
    
    Expected structure: [{"sql_id": 0, "result": [{"col": "val", ...}]}]
    """
    data = raw_result
    # If it's a string, try to parse as JSON
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    # Handle the sql_id/result wrapper structure
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                return inner

    # Drill into nested "result" keys for dict structures
    for _ in range(5):
        if isinstance(data, dict) and "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner
        else:
            break

    if isinstance(data, list):
        return data
    return []


async def main():
    parser = argparse.ArgumentParser(description="Osteoporosis Self Assessment Tool (OST)")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get age from visit_inpatient (most reliable source for age)
    age_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_age, patient_age_unit FROM visit_inpatient
                     WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
                     ORDER BY admission_time DESC NULLS LAST LIMIT 1"""
        }
    )

    # Get weight from vital_signs (most recent)
    weight_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT weight FROM vital_signs
                     WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true) AND weight IS NOT NULL
                     ORDER BY measure_time DESC NULLS LAST LIMIT 1"""
        }
    )

    await manager.cleanup()

    # Parse age
    age = None
    age_rows = extract_rows(age_raw)
    if age_rows:
        row = age_rows[0]
        if isinstance(row, dict):
            age = row.get("patient_age")
    if age is None:
        print("ERROR: Could not determine patient age from database.")
        return
    age = int(age)

    # Parse weight
    weight = None
    weight_rows = extract_rows(weight_raw)
    if weight_rows:
        row = weight_rows[0]
        if isinstance(row, dict):
            w = row.get("weight")
            if w is not None:
                weight = float(w)
    if weight is None:
        print("ERROR: Could not determine patient weight from database.")
        return

    # Calculate OST score
    ost_score = weight / (age - 40)

    # Determine risk category
    # Standard OST risk categories:
    #   OST > 6.0   -> Low risk
    #   2.0 <= OST <= 6.0 -> Intermediate risk
    #   OST < 2.0   -> High risk
    if ost_score > 6.0:
        risk_category = "Low"
    elif ost_score >= 2.0:
        risk_category = "Intermediate"
    else:
        risk_category = "High"

    # Output results
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age} years")
    print(f"Weight: {weight} kg")
    print(f"OST Score: {ost_score:.1f}")
    print(f"Risk Category: {risk_category}")
    print(f"\nInterpretation:")
    if risk_category == "Low":
        print("Low osteoporosis risk (OST > 6.0). Routine screening may not be urgently needed, but clinical judgment should prevail.")
    elif risk_category == "Intermediate":
        print("Intermediate probability of osteoporosis. Consider BMD testing to further evaluate.")
    else:
        print("High probability of osteoporosis. BMD testing is strongly recommended.")


if __name__ == "__main__":
    asyncio.run(main())