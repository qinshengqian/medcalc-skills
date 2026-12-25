import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="Tenecteplase (TNK) Dosing for Ischemic Stroke")
    parser.add_argument("--patient_id", required=True, help="Patient ID to look up")
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP manager to query the database
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient weight from vital_signs table
    sql_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND weight IS NOT NULL
            ORDER BY create_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Parse the SQL result - handle various formats
    if isinstance(sql_result, str):
        sql_data = json.loads(sql_result)
    else:
        sql_data = sql_result

    # The result can be a list of dicts with "result" key, or a direct list
    rows = None
    if isinstance(sql_data, list):
        if len(sql_data) > 0 and isinstance(sql_data[0], dict) and "result" in sql_data[0]:
            rows = sql_data[0]["result"]
        elif len(sql_data) > 0 and isinstance(sql_data[0], dict) and "weight" in sql_data[0]:
            rows = sql_data
        else:
            rows = sql_data
    elif isinstance(sql_data, dict) and "result" in sql_data:
        rows = sql_data["result"]

    if not rows:
        print(json.dumps({"error": f"No weight data found for patient {patient_id}"}))
        await manager.cleanup()
        return

    weight_str = rows[0]["weight"]
    try:
        weight_kg = float(weight_str)
    except (ValueError, TypeError):
        print(json.dumps({"error": f"Invalid weight value: {weight_str}"}))
        await manager.cleanup()
        return

    # Tenecteplase dosing parameters for acute ischemic stroke
    dose_per_kg = 0.25  # mg/kg for stroke indication
    maximum_dose_mg = 25.0  # maximum single dose cap

    # Calculate dose
    calculated_dose_mg = weight_kg * dose_per_kg
    administered_dose_mg = min(calculated_dose_mg, maximum_dose_mg)
    dose_capped = calculated_dose_mg > maximum_dose_mg

    # Build result
    output = {
        "patient_id": patient_id,
        "weight_kg": weight_kg,
        "indication": "Acute Ischemic Stroke",
        "drug": "Tenecteplase (TNK-tPA)",
        "dose_per_kg": dose_per_kg,
        "calculated_dose_mg": round(calculated_dose_mg, 2),
        "maximum_dose_mg": maximum_dose_mg,
        "administered_dose_mg": round(administered_dose_mg, 2),
        "dose_capped_at_maximum": dose_capped,
        "administration": "Single IV bolus over approximately 5 seconds",
        "note": (
            f"Dose capped at {maximum_dose_mg} mg maximum" if dose_capped
            else f"Weight-based dose of {round(administered_dose_mg, 2)} mg (0.25 mg/kg × {weight_kg} kg)"
        )
    }

    print(json.dumps(output, indent=2))
    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())