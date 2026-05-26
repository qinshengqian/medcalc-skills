import os
import asyncio
from mymcp.manager import MCPManager

async def debug():
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT exam_type, exam_findings FROM examination_report WHERE patient_id = 'P000474_70fd3e2e' LIMIT 2"
        }
    )

    print("TYPE:", type(result))
    print("REPR:", repr(result)[:3000])

    await manager.cleanup()

asyncio.run(debug())
