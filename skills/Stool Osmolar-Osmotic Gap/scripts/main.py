import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_stool_labs(patient_id: str, manager: MCPManager) -> dict:
    """Query stool electrolyte data from the laboratory_result table."""
    query = f"""
    SELECT test_item_name, test_result, unit, sample_name, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND sample_name ILIKE '%stool%'
      AND (test_item_name ILIKE '%sodium%' OR test_item_name ILIKE '%potassium%' OR test_item_name ILIKE '%osmol%')
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse the result - handle different possible formats from MCP SQL executor
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # The MCP SQL executor may return: [{"sql_id": 0, "result": [...rows...]}]
    # Or a dict with 'result' key, or directly the rows
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
        rows_raw = parsed[0]["result"]
    elif isinstance(parsed, dict) and "result" in parsed:
        rows_raw = json.loads(parsed["result"]) if isinstance(parsed["result"], str) else parsed["result"]
    elif isinstance(parsed, list):
        rows_raw = parsed
    else:
        rows_raw = parsed

    # Handle if rows_raw is a list of dicts or list of lists
    stool_data = {}
    for row in rows_raw:
        if isinstance(row, dict):
            item_name = row.get("test_item_name", "").lower()
            test_result = row.get("test_result", "")
            unit = row.get("unit", "")
        elif isinstance(row, (list, tuple)):
            # Assuming order: test_item_name, test_result, unit, sample_name, report_time
            item_name = str(row[0]).lower()
            test_result = row[1]
            unit = row[2]
        else:
            continue

        if "sodium" in item_name and "stool_sodium" not in stool_data:
            stool_data["stool_sodium"] = float(test_result)
            stool_data["stool_sodium_unit"] = unit
        elif "potassium" in item_name and "stool_potassium" not in stool_data:
            stool_data["stool_potassium"] = float(test_result)
            stool_data["stool_potassium_unit"] = unit
        elif "osmol" in item_name and "stool_osmolality" not in stool_data:
            stool_data["stool_osmolality"] = float(test_result)
            stool_data["stool_osmolality_unit"] = unit

    return stool_data


def calculate_stool_osmotic_gap(stool_sodium: float, stool_potassium: float, stool_osmolality: float) -> dict:
    """Calculate the stool osmotic gap and provide interpretation."""
    electrolyte_contribution = 2 * (stool_sodium + stool_potassium)
    osmotic_gap = stool_osmolality - electrolyte_contribution

    if osmotic_gap < 50:
        interpretation = "Secretory diarrhea - the stool osmolality is largely accounted for by electrolytes, suggesting active ion secretion (e.g., inflammatory bowel disease, VIPoma, cholera, bile acid malabsorption)"
    elif osmotic_gap <= 100:
        interpretation = "Mixed/indeterminate diarrhea - both osmotic and secretory components may be contributing"
    else:
        interpretation = "Osmotic diarrhea - unmeasured solutes are contributing significantly to stool osmolality (e.g., lactose intolerance, magnesium laxatives, carbohydrate malabsorption, osmotic laxatives)"

    return {
        "stool_sodium_mEq_L": stool_sodium,
        "stool_potassium_mEq_L": stool_potassium,
        "stool_osmolality_mOsm_kg": stool_osmolality,
        "electrolyte_contribution": electrolyte_contribution,
        "stool_osmotic_gap_mOsm_kg": round(osmotic_gap, 1),
        "interpretation": interpretation
    }


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get stool lab data
        stool_data = await get_stool_labs(patient_id, manager)

        if not all(k in stool_data for k in ["stool_sodium", "stool_potassium", "stool_osmolality"]):
            missing = [k for k in ["stool_sodium", "stool_potassium", "stool_osmolality"] if k not in stool_data]
            print(f"ERROR: Missing required stool lab data: {', '.join(missing)}")
            return

        # Calculate stool osmotic gap
        result = calculate_stool_osmotic_gap(
            stool_sodium=stool_data["stool_sodium"],
            stool_potassium=stool_data["stool_potassium"],
            stool_osmolality=stool_data["stool_osmolality"]
        )

        print("=" * 60)
        print("STOOL OSMOLAR/OSMOTIC GAP CALCULATION")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("INPUT VALUES:")
        print(f"  Stool Sodium:      {result['stool_sodium_mEq_L']} mEq/L")
        print(f"  Stool Potassium:   {result['stool_potassium_mEq_L']} mEq/L")
        print(f"  Stool Osmolality:  {result['stool_osmolality_mOsm_kg']} mOsm/kg")
        print()
        print("CALCULATION:")
        print(f"  Electrolyte Contribution = 2 × (Na + K)")
        print(f"                         = 2 × ({result['stool_sodium_mEq_L']} + {result['stool_potassium_mEq_L']})")
        print(f"                         = {result['electrolyte_contribution']} mOsm/kg")
        print()
        print(f"  Stool Osmotic Gap = Osmolality - 2 × (Na + K)")
        print(f"                    = {result['stool_osmolality_mOsm_kg']} - {result['electrolyte_contribution']}")
        print(f"                    = {result['stool_osmotic_gap_mOsm_kg']} mOsm/kg")
        print()
        print("INTERPRETATION:")
        print(f"  {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Stool Osmotic Gap")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
