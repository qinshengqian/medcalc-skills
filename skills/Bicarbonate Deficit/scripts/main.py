import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description='Bicarbonate Deficit Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Step 1: Get patient weight from vital_signs
    weight_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT weight FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL ORDER BY measure_time DESC LIMIT 1;"
        }
    )
    weight_data = json.loads(weight_result)
    weight_str = str(weight_data[0]['result'][0]['weight'])
    weight_kg = float(''.join(c for c in weight_str if c.isdigit() or c == '.'))

    # Step 2: Get measured bicarbonate from laboratory_result
    hco3_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT test_item_name, test_result, unit FROM laboratory_result WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%bicarbonate%' OR test_item_name ILIKE '%HCO3%') ORDER BY report_time DESC LIMIT 1;"
        }
    )
    hco3_data = json.loads(hco3_result)
    hco3_str = str(hco3_data[0]['result'][0]['test_result'])
    measured_hco3 = float(''.join(c for c in hco3_str if c.isdigit() or c == '.'))

    # Step 3: Calculate bicarbonate deficit
    normal_hco3 = 24.0  # mEq/L
    bicarbonate_deficit = 0.4 * weight_kg * (normal_hco3 - measured_hco3)

    # Step 4: Output results
    result = {
        'patient_id': patient_id,
        'weight_kg': weight_kg,
        'measured_hco3_mEq_L': measured_hco3,
        'normal_hco3_mEq_L': normal_hco3,
        'hco3_deficit_mEq_L': normal_hco3 - measured_hco3,
        'volume_of_distribution_factor': 0.4,
        'bicarbonate_deficit_mEq': round(bicarbonate_deficit, 1),
        'clinical_note': 'Give 50% of deficit initially, then reassess. Bicarbonate is a bridge; treat underlying cause.'
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == '__main__':
    asyncio.run(main())
