import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_patient_weight(patient_id: str) -> float:
    """Query patient weight from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND weight IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the result
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    # Handle nested MCP result format: [{"sql_id": 0, "result": [{"weight": "84.8"}]}]
    if isinstance(data, list) and len(data) > 0:
        first_item = data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            rows = first_item["result"]
        elif isinstance(first_item, dict):
            rows = data
        else:
            rows = data
    elif isinstance(data, dict) and "result" in data:
        rows = data["result"]
    else:
        rows = data

    if not rows:
        raise ValueError(f"No weight found for patient {patient_id}")

    weight_str = rows[0].get("weight") if isinstance(rows[0], dict) else rows[0][0]
    return float(weight_str)


def calculate_tpa_dose(weight_kg: float) -> dict:
    """
    Calculate tPA (Alteplase) dosing for acute ischemic stroke.

    Standard dosing: 0.9 mg/kg (max 90 mg total)
    - 10% as IV bolus over 1 minute
    - 90% as continuous IV infusion over 60 minutes
    """
    max_total_dose_mg = 90.0
    dose_per_kg = 0.9

    # Calculate weight-based dose
    calculated_total = weight_kg * dose_per_kg

    # Apply maximum dose cap
    dose_capped = calculated_total > max_total_dose_mg
    total_dose = min(calculated_total, max_total_dose_mg)

    # Calculate bolus (10%) and infusion (90%)
    bolus_dose = round(total_dose * 0.10, 1)
    infusion_dose = round(total_dose * 0.90, 1)

    # Recalculate total from rounded components for consistency
    total_dose = round(total_dose, 1)

    return {
        "weight_kg": weight_kg,
        "total_dose_mg": total_dose,
        "bolus_dose_mg": bolus_dose,
        "infusion_dose_mg": infusion_dose,
        "dose_capped": dose_capped,
        "dosing_protocol": "0.9 mg/kg (max 90 mg); 10% bolus over 1 min, 90% infusion over 60 min"
    }


async def main():
    parser = argparse.ArgumentParser(description="tPA (Alteplase) Dosing for Ischemic Stroke")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Get patient weight from EHR
    weight_kg = await get_patient_weight(args.patient_id)
    print(f"Patient Weight: {weight_kg} kg")

    # Calculate tPA dosing
    result = calculate_tpa_dose(weight_kg)

    print(f"\n=== tPA (Alteplase) Dosing for Ischemic Stroke ===")
    print(f"Weight: {result['weight_kg']} kg")
    print(f"Total Dose: {result['total_dose_mg']} mg (0.9 mg/kg)")
    print(f"Dose Capped at 90 mg: {result['dose_capped']}")
    print(f"Bolus Dose (10%): {result['bolus_dose_mg']} mg IV push over 1 minute")
    print(f"Infusion Dose (90%): {result['infusion_dose_mg']} mg IV over 60 minutes")
    print(f"Protocol: {result['dosing_protocol']}")


if __name__ == "__main__":
    asyncio.run(main())