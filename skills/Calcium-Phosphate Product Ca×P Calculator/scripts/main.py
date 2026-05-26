import argparse
import os
import asyncio
import json
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="Calcium-Phosphate Product (Ca×P) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for corrected calcium and phosphate lab results
    sql_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%calcium%' OR test_item_name ILIKE '%phosph%' OR test_item_name ILIKE '%albumin%')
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
    corrected_calcium = None
    total_calcium = None
    serum_albumin = None
    phosphate = None
    report_time = None

    for row in lab_data:
        test_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result")
        r_time = row.get("report_time")

        if "corrected" in test_name and "calcium" in test_name:
            if corrected_calcium is None:
                corrected_calcium = float(test_result)
                report_time = r_time
        elif "total" in test_name and "calcium" in test_name and "urine" not in test_name:
            if total_calcium is None:
                total_calcium = float(test_result)
        elif "calcium" in test_name and "corrected" not in test_name and "total" not in test_name and "urine" not in test_name:
            if total_calcium is None:
                total_calcium = float(test_result)
        elif "albumin" in test_name and "urine" not in test_name:
            if serum_albumin is None:
                serum_albumin = float(test_result)
        elif "phosph" in test_name and "urine" not in test_name:
            if phosphate is None:
                phosphate = float(test_result)

    await manager.cleanup()

    # If corrected calcium not found, calculate from total calcium and albumin
    if corrected_calcium is None and total_calcium is not None and serum_albumin is not None:
        normal_albumin = 4.0  # g/dL
        corrected_calcium = total_calcium + 0.8 * (normal_albumin - serum_albumin)

    if corrected_calcium is None or phosphate is None:
        missing = []
        if corrected_calcium is None:
            missing.append("corrected calcium")
        if phosphate is None:
            missing.append("phosphate")
        print(json.dumps({
            "error": "Missing required lab values",
            "corrected_calcium": corrected_calcium,
            "phosphate": phosphate
        }, indent=2))
        return

    # Calculate Ca×P product
    ca_p_product = corrected_calcium * phosphate

    # Interpretation
    if ca_p_product < 55:
        interpretation = "Below 55 mg²/dL²: Generally acceptable; lower risk of extraskeletal calcification"
    else:
        interpretation = "≥55 mg²/dL²: Elevated; significantly increased risk of extraskeletal calcification, especially in CKD patients"

    output = {
        "patient_id": patient_id,
        "report_time": report_time,
        "corrected_calcium_mg_dL": round(corrected_calcium, 2),
        "phosphate_mg_dL": round(phosphate, 2),
        "ca_p_product_mg2_dL2": round(ca_p_product, 2),
        "threshold": 55,
        "interpretation": interpretation,
        "formula": "Ca×P = Corrected Calcium × Phosphate"
    }

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())