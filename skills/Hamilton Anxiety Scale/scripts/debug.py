#!/usr/bin/env python3
import asyncio
import os
import json
from mymcp.manager import MCPManager

async def debug():
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()
    
    # Query admission record
    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': "SELECT chief_complaints, present_illness FROM admission_record WHERE patient_id = 'P000836_b61930e1' AND is_valid = true ORDER BY create_time DESC LIMIT 1"
        }
    )
    print('Type:', type(result))
    print('Result repr:', repr(result)[:2000])
    
    # Try parsing
    try:
        parsed = json.loads(result) if isinstance(result, str) else result
        print('Parsed type:', type(parsed))
        print('Parsed:', json.dumps(parsed, indent=2)[:2000])
    except Exception as e:
        print('Parse error:', e)
    
    await manager.cleanup()

asyncio.run(debug())
