import os
import asyncio
import argparse
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description='Ganzoni Equation for Iron Deficiency Anemia')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    parser.add_argument('--target_hb', type=float, default=None, help='Target hemoglobin in g/dL (overrides gender-based default)')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient gender
    gender_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true) LIMIT 1;"
        }
    )

    # Parse gender
    gender_data = eval(gender_result)
    gender = gender_data[0]["result"][0]["gender"]
    print(f"Patient ID: {patient_id}")
    print(f"Gender: {gender}")

    # Determine target hemoglobin based on gender (or use custom override)
    if args.target_hb is not None:
        target_hb = args.target_hb
        target_source = f"custom target"
    elif gender.lower() == "female":
        target_hb = 14.0
        target_source = f"{gender} default"
    else:
        target_hb = 15.0
        target_source = f"{gender} default"
    print(f"Target Hemoglobin: {target_hb} g/dL ({target_source})")

    # Query patient weight from vital signs
    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT weight FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL AND (is_valid IS NULL OR is_valid = true) ORDER BY measure_time DESC LIMIT 1;"
        }
    )

    weight_data = eval(weight_result)
    weight_str = weight_data[0]["result"][0]["weight"]
    weight_kg = float(str(weight_str).replace('kg', '').strip())
    print(f"Weight: {weight_kg} kg")

    # Query hemoglobin from laboratory results
    hb_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT test_item_name, test_result FROM laboratory_result WHERE patient_id = '{patient_id}' AND test_item_name = 'Hemoglobin' AND unit = 'g/dL' AND (is_valid IS NULL OR is_valid = true) ORDER BY report_time DESC LIMIT 1;"
        }
    )

    hb_data = eval(hb_result)
    actual_hb = float(hb_data[0]["result"][0]["test_result"])
    print(f"Actual Hemoglobin: {actual_hb} g/dL")

    # Ganzoni Equation Calculation
    hb_deficit = target_hb - actual_hb
    iron_for_hb_repletion = weight_kg * hb_deficit * 2.4
    iron_stores = 500  # mg for iron store replenishment
    total_iron_deficit = iron_for_hb_repletion + iron_stores

    print()
    print("=" * 50)
    print("Ganzoni Equation for Iron Deficiency Anemia")
    print("=" * 50)
    print(f"Weight: {weight_kg} kg")
    print(f"Actual Hemoglobin: {actual_hb} g/dL")
    print(f"Target Hemoglobin: {target_hb} g/dL ({target_source})")
    print(f"Hemoglobin Deficit: {hb_deficit:.1f} g/dL")
    print()
    print(f"Iron for Hb Repletion: {weight_kg} kg × {hb_deficit:.1f} g/dL × 2.4 = {iron_for_hb_repletion:.1f} mg")
    print(f"Iron Stores Replenishment: {iron_stores} mg")
    print(f"Total Iron Deficit: {iron_for_hb_repletion:.1f} + {iron_stores} = {total_iron_deficit:.1f} mg")
    print("=" * 50)
    print(f"\n>>> Total Iron Deficit: {total_iron_deficit:.0f} mg <<<")

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())