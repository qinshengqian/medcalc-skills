#!/usr/bin/env python3
"""
Serum Osmolality (Calculated) Calculator

Calculates estimated serum osmolality using the standard formula:
    Serum Osmolality = 2 × [Na+] + [Glucose]/18 + [BUN]/2.8

Uses MCP to query the EHR database for patient lab values.
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the SQL result from MCP executor, handling various formats."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result
    if isinstance(data, list) and len(data) > 0:
        result = data[0].get('result', data[0])
    else:
        result = data
    # If result is a string (e.g. 'Query executed successfully. No results returned.'), return None
    if isinstance(result, str):
        return None
    return result


async def get_lab_value(manager: MCPManager, patient_id: str, item_pattern: str, exclude_pattern: str = None) -> dict:
    """Query the database for a single lab value."""
    exclude_clause = f"AND test_item_name NOT ILIKE '{exclude_pattern}'" if exclude_pattern else ""
    query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '{item_pattern}'
      {exclude_clause}
      AND is_valid = true
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """
    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': query}
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0:
        return {
            'test_item_name': rows[0].get('test_item_name'),
            'test_result': rows[0].get('test_result'),
            'unit': rows[0].get('unit')
        }
    return None


def calculate_osmolality(sodium: float, glucose: float, bun: float) -> float:
    """
    Calculate serum osmolality using the standard formula:
    Osmolality = 2 × [Na+] + [Glucose]/18 + [BUN]/2.8

    Args:
        sodium: Serum sodium in mEq/L
        glucose: Serum glucose in mg/dL
        bun: Blood urea nitrogen in mg/dL

    Returns:
        Calculated serum osmolality in mOsm/kg
    """
    return 2 * sodium + glucose / 18 + bun / 2.8


def interpret_osmolality(osmolality: float) -> str:
    """Provide interpretation of the calculated osmolality."""
    if osmolality < 275:
        return "Hypo-osmolar (water excess or solute depletion)"
    elif osmolality > 295:
        return "Hyper-osmolar (water deficit or solute excess)"
    else:
        return "Within normal range (275-295 mOsm/kg)"


async def main():
    """Main function to calculate serum osmolality for a given patient."""
    parser = argparse.ArgumentParser(description='Serum Osmolality (Calculated) Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get sodium (exclude urine sodium)
        sodium_row = await get_lab_value(manager, patient_id, '%Sodium%', '%urine%')
        # Fallback to Chinese name
        if not sodium_row:
            sodium_row = await get_lab_value(manager, patient_id, '%钠%', '%尿%')

        # Get glucose
        glucose_row = await get_lab_value(manager, patient_id, '%Glucose%')
        if not glucose_row:
            glucose_row = await get_lab_value(manager, patient_id, '%葡萄糖%')
        if not glucose_row:
            glucose_row = await get_lab_value(manager, patient_id, '%血糖%')

        # Get BUN
        bun_row = await get_lab_value(manager, patient_id, '%BUN%')
        if not bun_row:
            bun_row = await get_lab_value(manager, patient_id, '%urea nitrogen%')
        if not bun_row:
            bun_row = await get_lab_value(manager, patient_id, '%尿素氮%')

        # Validate we have all required values
        missing = []
        if not sodium_row:
            missing.append('sodium')
        if not glucose_row:
            missing.append('glucose')
        if not bun_row:
            missing.append('BUN')

        if missing:
            print(f'ERROR: Missing required lab values: {", ".join(missing)}')
            await manager.cleanup()
            return

        sodium = float(sodium_row['test_result'])
        glucose = float(glucose_row['test_result'])
        bun = float(bun_row['test_result'])

        # Calculate osmolality
        osmolality = calculate_osmolality(sodium, glucose, bun)

        # Output results
        print('=' * 60)
        print('  SERUM OSMOLALITY (CALCULATED)')
        print('=' * 60)
        print(f'  Patient ID:     {patient_id}')
        print()
        print(f'  Input Values:')
        print(f'    Sodium:        {sodium} {sodium_row.get("unit", "mEq/L")}')
        print(f'    Glucose:       {glucose} {glucose_row.get("unit", "mg/dL")}')
        print(f'    BUN:           {bun} {bun_row.get("unit", "mg/dL")}')
        print()
        print(f'  Formula: 2 x [Na] + [Glucose]/18 + [BUN]/2.8')
        print(f'  Calculation: 2 x {sodium} + {glucose}/18 + {bun}/2.8')
        print(f'             = {2*sodium} + {glucose/18:.2f} + {bun/2.8:.2f}')
        print()
        print(f'  Serum Osmolality = {osmolality:.2f} mOsm/kg')
        print()
        print(f'  Interpretation: {interpret_osmolality(osmolality)}')
        print(f'  Normal range:   275 - 295 mOsm/kg')
        print()
        print('=' * 60)

    finally:
        await manager.cleanup()


if __name__ == '__main__':
    asyncio.run(main())
