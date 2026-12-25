import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_numeric(value):
    """Extract the numeric portion from a string that may include units (e.g., '175 cm' -> 175.0)."""
    if value is None:
        raise ValueError("Cannot parse None value")
    if isinstance(value, (int, float)):
        return float(value)
    match = re.match(r'^\s*([\d.]+)', str(value))
    if match:
        return float(match.group(1))
    raise ValueError(f"Cannot parse numeric value from: {value}")


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient demographics and anthropometric data from the EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics and vital signs
    query = f"""
    SELECT pi.patient_id, pi.gender, vi.patient_age, vs.height, vs.weight
    FROM patient_information pi
    JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
    LEFT JOIN vital_signs vs ON pi.patient_id = vs.patient_id
    WHERE pi.patient_id = '{patient_id}'
      AND vs.height IS NOT NULL AND vs.weight IS NOT NULL
    ORDER BY vs.measure_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the result - handle nested MCP response format
    # Expected format: [{"sql_id": 0, "result": [{...row...}]}]
    raw = result
    if isinstance(result, dict) and "result" in result:
        raw = result["result"]
    if isinstance(raw, str):
        raw = json.loads(raw)
    # Now raw should be a list like [{"sql_id": 0, "result": [...]}]
    if isinstance(raw, list) and len(raw) > 0 and isinstance(raw[0], dict) and "result" in raw[0]:
        data = raw[0]["result"]
    elif isinstance(raw, list):
        data = raw
    else:
        data = raw

    if not data or len(data) == 0:
        raise ValueError(f"No patient data found for patient_id: {patient_id}")

    return data[0]


def calculate_tbw_watson(age: int, gender: str, height_cm: float, weight_kg: float) -> dict:
    """
    Calculate Total Body Water using the Watson formula.

    Male formula:   TBW = 2.447 - 0.09156 * Age + 0.1074 * Height + 0.3362 * Weight
    Female formula: TBW = -2.097 + 0.1069 * Height + 0.2466 * Weight

    Args:
        age: Patient age in years
        gender: 'Male' or 'Female'
        height_cm: Height in centimeters
        weight_kg: Weight in kilograms

    Returns:
        Dictionary with TBW in liters and as percentage of body weight
    """
    gender_lower = gender.strip().lower()

    if gender_lower == 'male':
        tbw_liters = 2.447 - (0.09156 * age) + (0.1074 * height_cm) + (0.3362 * weight_kg)
    elif gender_lower == 'female':
        tbw_liters = -2.097 + (0.1069 * height_cm) + (0.2466 * weight_kg)
    else:
        raise ValueError(f"Unknown gender: {gender}")

    tbw_percentage = (tbw_liters / weight_kg) * 100

    return {
        "age": age,
        "gender": gender,
        "height_cm": round(height_cm, 1),
        "weight_kg": round(weight_kg, 1),
        "tbw_liters": round(tbw_liters, 2),
        "tbw_percentage": round(tbw_percentage, 1)
    }


async def main(patient_id: str):
    """Main function to calculate TBW for a given patient."""
    # Get patient data from EHR
    patient_data = await get_patient_data(patient_id)

    # Extract values
    age = int(parse_numeric(patient_data["patient_age"]))
    gender = patient_data["gender"]
    height_cm = parse_numeric(patient_data["height"])
    weight_kg = parse_numeric(patient_data["weight"])

    # Calculate TBW
    results = calculate_tbw_watson(age, gender, height_cm, weight_kg)

    # Print results
    print("=" * 60)
    print("Total Body Water (Watson Formula) Calculation Results")
    print("=" * 60)
    print(f"Patient ID:    {patient_id}")
    print(f"Age:           {results['age']} years")
    print(f"Gender:        {results['gender']}")
    print(f"Height:        {results['height_cm']} cm")
    print(f"Weight:        {results['weight_kg']} kg")
    print("-" * 60)
    print(f"TBW:           {results['tbw_liters']} L")
    print(f"TBW (% BW):    {results['tbw_percentage']}%")
    print("=" * 60)

    # Clinical interpretation
    if results["gender"].lower() == "male":
        normal_range = "55-60%"
        if results["tbw_percentage"] < 55:
            interpretation = "Below normal for adult males. Consistent with increased adipose tissue relative to lean body mass. Supports the use of adjusted body weight (rather than actual body weight) for dosing hydrophilic drugs."
        else:
            interpretation = "Within normal range for adult males."
    else:
        normal_range = "50-55%"
        if results["tbw_percentage"] < 50:
            interpretation = "Below normal for adult females. Consistent with increased adipose tissue relative to lean body mass. Supports the use of adjusted body weight (rather than actual body weight) for dosing hydrophilic drugs."
        else:
            interpretation = "Within normal range for adult females."

    print(f"\nNormal TBW range for {results['gender'].lower()} adults: {normal_range}")
    print(f"Clinical Note: {interpretation}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Total Body Water using Watson Formula")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))