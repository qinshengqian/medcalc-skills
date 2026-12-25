#!/usr/bin/env python3
import asyncio
import json
import os
from mymcp.manager import MCPManager

async def main():
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    lab_query = """
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = 'P000522_b309097f'
      AND test_item_name IN ('Bilirubin, Total', 'ALT (SGPT)')
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """

    lab_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': lab_query}
    )

    print('Type:', type(lab_result))
    print('Repr:', repr(lab_result)[:2000])
    
    if isinstance(lab_result, dict):
        print('Dict keys:', list(lab_result.keys()))
        for k, v in lab_result.items():
            print(f'  {k}: {type(v).__name__} = {repr(v)[:500]}')
    elif isinstance(lab_result, list):
        print('List length:', len(lab_result))
        for i, item in enumerate(lab_result[:5]):
            print(f'  [{i}]: {type(item).__name__} = {repr(item)[:500]}')
    elif isinstance(lab_result, str):
        print('String value:', lab_result[:2000])
        try:
            parsed = json.loads(lab_result)
            print('Parsed type:', type(parsed))
            print('Parsed:', json.dumps(parsed, indent=2, default=str)[:2000])
        except:
            pass

    await manager.cleanup()

asyncio.run(main())
