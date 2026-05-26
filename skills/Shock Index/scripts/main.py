import argparse
import asyncio
import json
import re
import os
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="Shock Index Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query the most recent vital signs with valid heart_rate and systolic_pressure for the patient
    sql_query = f"""
    SELECT patient_id, patient_name, measure_time, heart_rate, systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND heart_rate IS NOT NULL AND systolic_pressure IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    await manager.cleanup()

    # Parse the SQL result - handle multiple levels of JSON encoding
    parsed = result
    # Iteratively decode JSON strings until we get a non-string object
    while isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except (json.JSONDecodeError, TypeError):
            break

    # Navigate the nested MCP result structure
    # Possible structures:
    #   [{"sql_id": 0, "result": [{...}]}]  (MCP wrapper)
    #   {"result": [{...}]}                  (dict wrapper)
    #   [{...}]                               (direct list)
    rows = []
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and "result" in parsed[0]:
            rows = parsed[0]["result"]
        else:
            rows = parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            while isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    break
            if isinstance(inner, list) and len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                rows = inner[0]["result"]
            elif isinstance(inner, list):
                rows = inner
            else:
                rows = []

    if not rows:
        print(json.dumps({"error": f"No vital signs found for patient {patient_id}"}))
        return

    row = rows[0]

    # Extract heart rate and systolic pressure, parsing numeric values from strings like "98 /min" or "112 mmHg"
    hr_raw = row.get("heart_rate", "")
    sbp_raw = row.get("systolic_pressure", "")

    def extract_number(s):
        if s is None:
            return None
        match = re.search(r'(\d+\.?\d*)', str(s))
        return float(match.group(1)) if match else None

    heart_rate = extract_number(hr_raw)
    systolic_pressure = extract_number(sbp_raw)

    if heart_rate is None or systolic_pressure is None:
        print(json.dumps({"error": "Could not parse heart rate or systolic pressure values"}))
        return

    if systolic_pressure == 0:
        print(json.dumps({"error": "Systolic pressure is zero; cannot calculate Shock Index"}))
        return

    # Calculate Shock Index
    shock_index = heart_rate / systolic_pressure

    # Interpretation
    if shock_index < 0.7:
        interpretation = "Normal hemodynamic status"
    elif shock_index < 1.0:
        interpretation = "Mildly elevated; consider occult hypoperfusion / early compensatory response"
    elif shock_index < 1.5:
        interpretation = "Significantly elevated; likely hemodynamic compromise; high risk"
    else:
        interpretation = "Severely elevated; indicates overt shock; high mortality risk"

    output = {
        "patient_id": patient_id,
        "patient_name": row.get("patient_name", ""),
        "measure_time": str(row.get("measure_time", "")),
        "heart_rate": heart_rate,
        "systolic_pressure": systolic_pressure,
        "shock_index": round(shock_index, 3),
        "interpretation": interpretation
    }

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())