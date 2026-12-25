import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="Calculate Mentzer Index for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP Manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query MCV from laboratory_result
    mcv_query = f"""
        SELECT test_result, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (test_item_name ILIKE '%MCV%' OR test_item_name ILIKE '%mean corpuscular volume%')
          AND is_valid = true
        ORDER BY report_time DESC
        LIMIT 1
    """

    rbc_query = f"""
        SELECT test_result, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (test_item_name ILIKE '%RBC%' OR test_item_name ILIKE '%red blood cell count%')
          AND is_valid = true
        ORDER BY report_time DESC
        LIMIT 1
    """

    mcv_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": mcv_query}
    )

    rbc_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": rbc_query}
    )

    await manager.cleanup()

    # Parse results
    mcv_data = json.loads(mcv_result)
    rbc_data = json.loads(rbc_result)

    if not mcv_data or not mcv_data.get("result"):
        print("ERROR: Could not find MCV value for this patient.")
        return

    if not rbc_data or not rbc_data.get("result"):
        print("ERROR: Could not find RBC count for this patient.")
        return

    # Extract the result rows
    mcv_rows = json.loads(mcv_data["result"]) if isinstance(mcv_data["result"], str) else mcv_data["result"]
    rbc_rows = json.loads(rbc_data["result"]) if isinstance(rbc_data["result"], str) else rbc_data["result"]

    # Handle the result format - it's a list with sql_id and result
    if isinstance(mcv_rows, list) and len(mcv_rows) > 0 and "result" in mcv_rows[0]:
        mcv_rows = json.loads(mcv_rows[0]["result"])

    if isinstance(rbc_rows, list) and len(rbc_rows) > 0 and "result" in rbc_rows[0]:
        rbc_rows = json.loads(rbc_rows[0]["result"])

    if not mcv_rows or len(mcv_rows) == 0:
        print("ERROR: No MCV data found.")
        return

    if not rbc_rows or len(rbc_rows) == 0:
        print("ERROR: No RBC data found.")
        return

    mcv_value = float(mcv_rows[0]["test_result"])
    rbc_value = float(rbc_rows[0]["test_result"])

    # Calculate Mentzer Index
    mentzer_index = mcv_value / rbc_value

    # Interpretation
    if mentzer_index < 13:
        interpretation = "Suggests beta-thalassemia trait (Mentzer Index < 13)"
    elif mentzer_index > 13:
        interpretation = "Suggests iron deficiency anemia (Mentzer Index > 13)"
    else:
        interpretation = "Indeterminate - further workup needed (Mentzer Index = 13)"

    print(f"Patient ID: {patient_id}")
    print(f"MCV: {mcv_value} fL")
    print(f"RBC: {rbc_value} x10^6/µL")
    print(f"Mentzer Index: {mentzer_index:.1f}")
    print(f"Interpretation: {interpretation}")


if __name__ == "__main__":
    asyncio.run(main())