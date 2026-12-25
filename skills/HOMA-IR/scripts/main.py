import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP tool result into a list of row dicts."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    if isinstance(parsed, list):
        if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
            return parsed[0]["result"]
        return parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"]
    return [parsed]


async def main(patient_id: str):
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query fasting glucose and fasting insulin from laboratory_result
    sql_query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE ANY (ARRAY['%Glucose%fasting%', '%Insulin%fasting%'])
      AND is_valid = true
    ORDER BY COALESCE(report_time, '1970-01-01'::timestamp) DESC
    """

    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': sql_query}
    )

    rows = parse_mcp_result(result)

    # Debug: log parsed rows
    import sys
    print(f'DEBUG: rows type={type(rows)}, len={len(rows) if isinstance(rows, list) else "N/A"}', file=sys.stderr)
    if isinstance(rows, list) and len(rows) > 0:
        print(f'DEBUG: first row={rows[0]}', file=sys.stderr)

    fasting_glucose = None
    fasting_insulin = None
    glucose_unit = None
    insulin_unit = None

    for row in rows:
        if isinstance(row, dict):
            item_name = str(row.get('test_item_name', ''))
            test_val = row.get('test_result', '')
            unit = str(row.get('unit', ''))
        else:
            continue

        if 'glucose' in item_name.lower() and 'fasting' in item_name.lower() and fasting_glucose is None:
            try:
                fasting_glucose = float(test_val)
                glucose_unit = unit
            except (ValueError, TypeError):
                pass
        elif 'insulin' in item_name.lower() and 'fasting' in item_name.lower() and fasting_insulin is None:
            try:
                fasting_insulin = float(test_val)
                insulin_unit = unit
            except (ValueError, TypeError):
                pass

    if fasting_glucose is None or fasting_insulin is None:
        print(json.dumps({
            'error': 'Missing required laboratory values',
            'fasting_glucose_mg_dL': fasting_glucose,
            'fasting_insulin_uIU_mL': fasting_insulin
        }))
        await manager.cleanup()
        return

    # Convert glucose to mg/dL if in mmol/L
    if glucose_unit and 'mmol' in glucose_unit.lower():
        fasting_glucose_mg_dL = fasting_glucose * 18.015
    else:
        fasting_glucose_mg_dL = fasting_glucose

    # Calculate HOMA-IR
    # Formula: HOMA-IR = (Fasting Glucose [mg/dL] x Fasting Insulin [uIU/mL]) / 405
    homa_ir = (fasting_glucose_mg_dL * fasting_insulin) / 405.0

    # Interpretation
    if homa_ir < 1.0:
        interpretation = 'Optimal insulin sensitivity'
    elif homa_ir < 2.5:
        interpretation = 'Normal insulin sensitivity'
    elif homa_ir < 5.0:
        interpretation = 'Insulin resistance'
    else:
        interpretation = 'Significant/severe insulin resistance'

    output = {
        'patient_id': patient_id,
        'fasting_glucose_mg_dL': fasting_glucose_mg_dL,
        'fasting_insulin_uIU_mL': fasting_insulin,
        'homa_ir': round(homa_ir, 2),
        'interpretation': interpretation
    }

    print(json.dumps(output, indent=2))

    await manager.cleanup()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='HOMA-IR Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))