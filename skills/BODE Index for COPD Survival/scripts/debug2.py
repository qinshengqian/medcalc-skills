#!/usr/bin/env python3
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager

async def test():
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Search for mMRC in all admission record fields
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT chief_complaints, present_illness, past_medical_history, physical_examination, accessory_examination, intact_physical_examination FROM admission_record WHERE patient_id = 'P000596_3149d7b6' LIMIT 1"
        },
    )
    parsed = json.loads(result)
    actual_rows = parsed[0]["result"]
    print('All admission fields:')
    for key, val in actual_rows[0].items():
        print(f'  {key}: {val}')
        # Search for mMRC pattern
        if val:
            mmrc_match = re.search(r"mMRC[^0-9]*(\d)", str(val), re.IGNORECASE)
            if mmrc_match:
                print(f'    >>> FOUND mMRC: {mmrc_match.group(1)}')

    # Search examination reports
    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, summary_note, comment FROM examination_report WHERE patient_id = 'P000596_3149d7b6' LIMIT 10"
        },
    )
    parsed2 = json.loads(result2)
    actual_rows2 = parsed2[0]["result"]
    print('\nAll exam reports:')
    for row in actual_rows2:
        for key, val in row.items():
            if val:
                print(f'  {key}: {val}')
                mmrc_match = re.search(r"mMRC[^0-9]*(\d)", str(val), re.IGNORECASE)
                if mmrc_match:
                    print(f'    >>> FOUND mMRC: {mmrc_match.group(1)}')

    # Search for dyspnea assessment in examination_report with different terms
    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT exam_type, exam_item_name, exam_findings, exam_conclusion FROM examination_report WHERE patient_id = 'P000596_3149d7b6' AND (exam_item_name ILIKE '%dyspnea%' OR exam_item_name ILIKE '%mMRC%' OR exam_item_name ILIKE '%MMRC%' OR exam_item_name ILIKE '%breathless%' OR exam_item_name ILIKE '%scale%' OR exam_item_name ILIKE '%assessment%') LIMIT 10"
        },
    )
    parsed3 = json.loads(result3)
    actual_rows3 = parsed3[0]["result"]
    print('\nDyspnea-specific exam reports:', len(actual_rows3))
    for row in actual_rows3:
        print(f'  {row}')

    # Also check the document_content field
    result4 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT record_title, document_content FROM admission_record WHERE patient_id = 'P000596_3149d7b6' AND document_content IS NOT NULL LIMIT 1"
        },
    )
    parsed4 = json.loads(result4)
    actual_rows4 = parsed4[0]["result"]
    print('\nDocument content:', len(actual_rows4))
    for row in actual_rows4:
        for key, val in row.items():
            if val:
                print(f'  {key}: {str(val)[:500]}')

    # Search for mMRC in ALL text fields in any table
    result5 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT test_item_name, test_result, comment FROM laboratory_result WHERE patient_id = 'P000596_3149d7b6' LIMIT 50"
        },
    )
    parsed5 = json.loads(result5)
    actual_rows5 = parsed5[0]["result"]
    print('\nLab results (first 50):', len(actual_rows5))
    for row in actual_rows5:
        for key, val in row.items():
            if val and re.search(r'mMRC|dyspnea|MMRC|breathless', str(val), re.IGNORECASE):
                print(f'  {key}: {val}')

    await manager.cleanup()

asyncio.run(test())
