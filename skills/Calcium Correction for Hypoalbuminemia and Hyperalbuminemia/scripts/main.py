import argparse
import os
import asyncio
import json
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="Calcium Correction for Hypoalbuminemia and Hyperalbuminemia")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for calcium and albumin lab results
    sql_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%calcium%' OR test_item_name ILIKE '%albumin%')
      AND is_valid = true
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    # Parse the result
    if isinstance(result, str):
        lab_data = json.loads(result)
    else:
        lab_data = result

    # Handle nested result structures from MCP SQL executor
    # The result format is: [{"sql_id": 0, "result": [...actual rows...]}]
    if isinstance(lab_data, list) and len(lab_data) > 0:
        first_item = lab_data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            lab_data = first_item["result"]

    # Extract the most recent values
    measured_calcium = None
    serum_albumin = None
    calcium_unit = None
    albumin_unit = None
    calcium_normal_low = None
    calcium_normal_high = None
    report_time = None

    for row in lab_data:
        test_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result")
        unit = row.get("unit", "")
        normal_low = row.get("normal_low")
        normal_high = row.get("normal_high")
        r_time = row.get("report_time")

        if "calcium" in test_name and "corrected" not in test_name and "urine" not in test_name:
            if measured_calcium is None:
                measured_calcium = float(test_result)
                calcium_unit = unit
                calcium_normal_low = normal_low
                calcium_normal_high = normal_high
                report_time = r_time
        elif "albumin" in test_name:
            if serum_albumin is None:
                serum_albumin = float(test_result)
                albumin_unit = unit

    await manager.cleanup()

    if measured_calcium is None or serum_albumin is None:
        print(json.dumps({
            "error": "Missing required lab values",
            "measured_calcium": measured_calcium,
            "serum_albumin": serum_albumin
        }, indent=2))
        return

    # Calculate corrected calcium
    # Formula: Corrected Calcium = Measured Calcium + 0.8 × (4.0 - Serum Albumin)
    normal_albumin = 4.0  # g/dL
    albumin_deficit = normal_albumin - serum_albumin
    correction_factor = 0.8 * albumin_deficit
    corrected_calcium = measured_calcium + correction_factor

    # Determine interpretation
    if corrected_calcium < 8.6:
        interpretation = "Hypocalcemia"
    elif corrected_calcium > 10.2:
        interpretation = "Hypercalcemia"
    else:
        interpretation = "Normal"

    output = {
        "patient_id": patient_id,
        "report_time": report_time,
        "measured_calcium_mg_dL": measured_calcium,
        "calcium_reference_range": f"{calcium_normal_low} - {calcium_normal_high} mg/dL",
        "serum_albumin_g_dL": serum_albumin,
        "normal_albumin_g_dL": normal_albumin,
        "albumin_deficit_g_dL": round(albumin_deficit, 2),
        "correction_factor": round(correction_factor, 2),
        "corrected_calcium_mg_dL": round(corrected_calcium, 2),
        "interpretation": interpretation,
        "formula": "Corrected Calcium = Measured Calcium + 0.8 × (4.0 - Serum Albumin)"
    }

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())