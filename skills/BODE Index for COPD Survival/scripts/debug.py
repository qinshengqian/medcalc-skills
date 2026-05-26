#!/usr/bin/env python3
import asyncio
import json
import os
from mymcp.manager import MCPManager

async def test():
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Test 1: vital signs
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT height, weight FROM vital_signs WHERE patient_id = 'P000596_3149d7b6' AND height IS NOT NULL AND height != '' AND weight IS NOT NULL AND weight != '' LIMIT 1"
        },
    )
    print('=== Vital Signs ===')
    print('Type:', type(result))
    print('Result:', repr(result)[:2000])
    try:
        parsed = json.loads(result)
        print('Parsed:', parsed)
    except Exception as e:
        print('Parse error:', e)

    # Test 2: admission record
    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT past_medical_history, intact_physical_examination FROM admission_record WHERE patient_id = 'P000596_3149d7b6' LIMIT 1"
        },
    )
    print('\n=== Admission Record ===')
    print('Type:', type(result2))
    print('Result:', repr(result2)[:2000])
    try:
        parsed2 = json.loads(result2)
        print('Parsed:', parsed2)
    except Exception as e:
        print('Parse error:', e)

    # Test 3: exam report
    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT exam_findings, exam_conclusion FROM examination_report WHERE patient_id = 'P000596_3149d7b6' AND exam_item_name ILIKE '%6-Minute%' LIMIT 1"
        },
    )
    print('\n=== Exam Report ===')
    print('Result:', repr(result3)[:2000])
    try:
        parsed3 = json.loads(result3)
        print('Parsed:', parsed3)
    except Exception as e:
        print('Parse error:', e)

    await manager.cleanup()

asyncio.run(test())
