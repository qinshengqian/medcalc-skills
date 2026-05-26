import os
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="Calculate LDL Cholesterol using Friedewald formula")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query lipid panel results from laboratory_result table
    sql_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%cholesterol%'
        OR test_item_name ILIKE '%HDL%'
        OR test_item_name ILIKE '%triglyceride%'
        OR test_item_name ILIKE '%LDL%'
      )
    ORDER BY report_time DESC
    LIMIT 20
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    await manager.cleanup()

    # Parse results - MCP returns JSON string with structure: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # Extract rows from the nested structure
    rows = []
    if isinstance(parsed, list) and len(parsed) > 0:
        first_result = parsed[0]
        if isinstance(first_result, dict) and "result" in first_result:
            rows = first_result["result"]
        else:
            rows = parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        rows = parsed["result"]

    # Extract most recent values for each lipid component
    total_cholesterol = None
    hdl_cholesterol = None
    triglycerides = None

    for row in rows:
        item_name = row["test_item_name"].lower() if row.get("test_item_name") else ""
        test_result = row["test_result"]
        unit = row.get("unit", "")

        if "total cholesterol" in item_name or "cholesterol, total" in item_name or item_name == "cholesterol":
            if total_cholesterol is None:
                total_cholesterol = float(test_result)
        elif "hdl" in item_name:
            if hdl_cholesterol is None:
                hdl_cholesterol = float(test_result)
        elif "triglyceride" in item_name:
            if triglycerides is None:
                triglycerides = float(test_result)

    # Validate inputs
    if total_cholesterol is None or hdl_cholesterol is None or triglycerides is None:
        missing = []
        if total_cholesterol is None:
            missing.append("Total Cholesterol")
        if hdl_cholesterol is None:
            missing.append("HDL Cholesterol")
        if triglycerides is None:
            missing.append("Triglycerides")
        print(f"ERROR: Missing required lipid values: {', '.join(missing)}")
        print("Cannot calculate LDL.")
        return

    print(f"=== Lipid Panel for Patient {patient_id} ===")
    print(f"Total Cholesterol: {total_cholesterol} mg/dL")
    print(f"HDL Cholesterol:   {hdl_cholesterol} mg/dL")
    print(f"Triglycerides:     {triglycerides} mg/dL")
    print()

    # Check Friedewald formula validity
    if triglycerides >= 400:
        print(f"WARNING: Triglycerides = {triglycerides} mg/dL (>= 400 mg/dL)")
        print("The Friedewald formula is NOT valid when Triglycerides >= 400 mg/dL.")
        print("Direct LDL measurement is required.")
        return

    # Calculate LDL using Friedewald formula
    ldl_calculated = total_cholesterol - hdl_cholesterol - (triglycerides / 5.0)

    print(f"=== LDL Calculation (Friedewald Formula) ===")
    print(f"LDL = Total Cholesterol - HDL Cholesterol - Triglycerides/5")
    print(f"LDL = {total_cholesterol} - {hdl_cholesterol} - {triglycerides}/5")
    print(f"LDL = {total_cholesterol} - {hdl_cholesterol} - {triglycerides / 5.0}")
    print(f"LDL = {ldl_calculated:.1f} mg/dL")
    print()

    # Interpretation
    print(f"=== Interpretation ===")
    if ldl_calculated < 100:
        category = "Optimal"
    elif ldl_calculated < 130:
        category = "Near/Above Optimal"
    elif ldl_calculated < 160:
        category = "Borderline High"
    elif ldl_calculated < 190:
        category = "High"
    else:
        category = "Very High"

    print(f"LDL Category: {category}")
    print(f"Note: For patients with diabetes + additional risk factors, guidelines generally recommend LDL < 70 mg/dL.")


if __name__ == "__main__":
    asyncio.run(main())