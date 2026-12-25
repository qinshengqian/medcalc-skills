import os, asyncio, json
from mymcp.manager import MCPManager

async def test():
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": "SELECT patient_id, admission_way FROM visit_inpatient WHERE patient_id = 'P000972_0d6126b2' AND is_valid = true;"}
    )
    print("TYPE:", type(result))
    print("RAW:", repr(result)[:2000])
    try:
        parsed = json.loads(result) if isinstance(result, str) else result
        print("PARSED:", parsed)
    except Exception as e:
        print("PARSE ERROR:", e)
    await manager.cleanup()

asyncio.run(test())
