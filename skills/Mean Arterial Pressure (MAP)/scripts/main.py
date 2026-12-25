import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_numeric(value):
    """Extract numeric value from a string that may include units (e.g., '86 mmHg')."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r'[\d.]+', value)
        if match:
            return float(match.group())
    raise ValueError(f"Cannot parse numeric value from: {value}")


async def calculate_map(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query the most recent vital signs with blood pressure data
        sql = f"""
        SELECT patient_id, measure_time, systolic_pressure, diastolic_pressure
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
          AND systolic_pressure IS NOT NULL
          AND systolic_pressure != ''
          AND diastolic_pressure IS NOT NULL
          AND diastolic_pressure != ''
          AND is_valid = true
        ORDER BY measure_time DESC
        LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )

        # Parse the result
        if isinstance(result, str):
            data = json.loads(result)
        else:
            data = result

        # Handle nested structure: [{"sql_id": 0, "result": [...]}]
        if isinstance(data, list) and len(data) > 0:
            first_item = data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
            else:
                rows = data
        elif isinstance(data, dict) and "result" in data:
            rows = data["result"]
        else:
            rows = []

        if not rows:
            print(f"No blood pressure data found for patient {patient_id}")
            return

        # Use the most recent reading
        latest = rows[0]
        systolic = parse_numeric(latest["systolic_pressure"])
        diastolic = parse_numeric(latest["diastolic_pressure"])
        measure_time = latest["measure_time"]

        # Calculate MAP: Diastolic + 1/3 * (Systolic - Diastolic)
        map_value = diastolic + (1.0 / 3.0) * (systolic - diastolic)

        # Determine perfusion status
        if map_value >= 65:
            perfusion_status = "Adequate (MAP >= 65 mmHg) - generally sufficient for organ perfusion"
        elif map_value >= 60:
            perfusion_status = "Borderline (MAP 60-65 mmHg) - may be insufficient for patients with chronic hypertension or existing organ injury"
        elif map_value >= 55:
            perfusion_status = "Inadequate (MAP 55-60 mmHg) - high risk of organ ischemia, particularly renal"
        else:
            perfusion_status = "Critical hypoperfusion (MAP < 55 mmHg) - urgent intervention required"

        print("=" * 60)
        print("MEAN ARTERIAL PRESSURE (MAP) CALCULATION")
        print("=" * 60)
        print(f"Patient ID:       {patient_id}")
        print(f"Measurement Time: {measure_time}")
        print(f"Systolic BP:      {systolic} mmHg")
        print(f"Diastolic BP:     {diastolic} mmHg")
        print(f"-" * 60)
        print(f"Formula: MAP = Diastolic + 1/3 × (Systolic - Diastolic)")
        print(f"MAP = {diastolic} + 1/3 × ({systolic} - {diastolic})")
        print(f"MAP = {diastolic} + {1.0/3.0 * (systolic - diastolic):.2f}")
        print(f"-" * 60)
        print(f"MAP:              {map_value:.2f} mmHg")
        print(f"Perfusion Status: {perfusion_status}")
        print("=" * 60)

        # AKI context
        if map_value < 65:
            print("\n⚠️  CLINICAL ALERT:")
            print(f"   MAP of {map_value:.2f} mmHg is below the 65 mmHg threshold for adequate")
            print("   organ perfusion. This level of hypotension is consistent with")
            print("   pre-renal azotemia and may be contributing to acute kidney injury.")
            print("   Sustained MAP < 65 mmHg can cause progression from pre-renal AKI")
            print("   to intrinsic renal damage (acute tubular necrosis).")
            if map_value < 55:
                print("\n   🚨 CRITICAL: MAP below 55 mmHg indicates severe hypoperfusion.")
                print("   Autoregulation of renal blood flow is lost, and ischemic injury")
                print("   is likely progressing rapidly. Urgent hemodynamic support needed.")

        return {
            "patient_id": patient_id,
            "measure_time": measure_time,
            "systolic": systolic,
            "diastolic": diastolic,
            "map": round(map_value, 2),
            "perfusion_status": perfusion_status
        }

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Mean Arterial Pressure (MAP)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(calculate_map(args.patient_id))