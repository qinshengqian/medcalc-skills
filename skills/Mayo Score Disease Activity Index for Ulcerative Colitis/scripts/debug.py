import os
import asyncio
import json
from mymcp.manager import MCPManager

async def test():
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()
    
    # Test admission data
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": "SELECT chief_complaints, present_illness FROM admission_record WHERE patient_id = 'P000535_1c620569' AND is_valid = true ORDER BY admission_time DESC LIMIT 1"}
    )
    print("ADMISSION TYPE:", type(result))
    print("ADMISSION RESULT:", json.dumps(result, indent=2, default=str) if not isinstance(result, str) else result[:2000])
    
    # Test vital signs
    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": "SELECT defecate_frequency, temperature, pulse, measure_time FROM vital_signs WHERE patient_id = 'P000535_1c620569' AND is_valid = true ORDER BY measure_time DESC LIMIT 10"}
    )
    print("\nVITALS TYPE:", type(result2))
    print("VITALS RESULT:", json.dumps(result2, indent=2, default=str) if not isinstance(result2, str) else result2[:2000])
    
    # Test exam reports
    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": "SELECT exam_type, exam_item_name, exam_findings, exam_conclusion FROM examination_report WHERE patient_id = 'P000535_1c620569' AND is_valid = true ORDER BY exam_time DESC LIMIT 10"}
    )
    print("\nEXAM TYPE:", type(result3))
    print("EXAM RESULT:", json.dumps(result3, indent=2, default=str) if not isinstance(result3, str) else result3[:2000])
    
    await manager.cleanup()

asyncio.run(test())
