import os, asyncio, json
from mymcp.manager import MCPManager

async def test():
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()
    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': "SELECT patient_id, gender, patient_age AS age FROM examination_report WHERE patient_id = 'P000473_20574af2' LIMIT 1"
        }
    )
    print('TYPE:', type(result))
    print('RESULT:', repr(result)[:2000])
    await manager.cleanup()

asyncio.run(test())
