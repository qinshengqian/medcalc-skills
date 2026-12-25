#!/usr/bin/env python3
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager

def parse_sql_result(raw_result):
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and 'result' in parsed[0]:
            return parsed[0]['result']
    return parsed if isinstance(parsed, list) else []

async def debug():
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    patient_id = 'P000031_d008be83'

    # Get examination reports
    exam_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT report_id, exam_type, exam_method, exam_item_name, exam_findings, exam_conclusion, summary_note, intact_exam_report, medical_history, patient_age, patient_age_unit, gender FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY report_time DESC"
        }
    )
    exam_rows = parse_sql_result(exam_result)

    negation_patterns = [
        r'no\s+acute\s+intracranial\s+or\s+intraventricular\s+hemorrhage',
        r'no\s+(acute\s+)?intracranial\s+hemorrhage',
        r'no\s+(acute\s+)?intraventricular\s+hemorrhage',
        r'no\s+hemorrhage',
        r'no\s+evidence\s+of\s+(intracranial\s+)?hemorrhage',
        r'no\s+intracerebral\s+hemorrhage',
        r'no\s+bleed',
        r'no\s+blood',
        r'without\s+hemorrhage',
        r'absence\s+of\s+hemorrhage',
        r'negative\s+for\s+hemorrhage',
        r'no\s+acute\s+hemorrhage',
    ]

    affirmative_patterns = [
        r'intracerebral\s+hemorrhage',
        r'intracranial\s+hemorrhage',
        r'intraventricular\s+hemorrhage',
        r'parenchymal\s+hemorrhage',
        r'intraparenchymal\s+hemorrhage',
        r'hematoma',
        r'hemorrhage\s+(identified|noted|present|seen|found)',
        r'(acute|large|spontaneous)\s+hemorrhage',
    ]

    for i, exam in enumerate(exam_rows):
        findings = str(exam.get('exam_findings', '') or '')
        conclusion = str(exam.get('exam_conclusion', '') or '')
        summary = str(exam.get('summary_note', '') or '')
        intact = str(exam.get('intact_exam_report', '') or '')
        combined = f'{findings} {conclusion} {summary} {intact}'.lower()

        print(f'=== Exam {i}: {exam.get("exam_item_name", "")} ===')
        print(f'Combined text length: {len(combined)}')
        print(f'First 200 chars: {combined[:200]}')
        print()

        # Check negation
        has_negation = False
        for p in negation_patterns:
            m = re.search(p, combined)
            if m:
                print(f'  Negation match: pattern={p}, match={repr(m.group())}')
                has_negation = True
        print(f'  has_negation: {has_negation}')
        print()

        # Clean text
        cleaned = combined
        for p in negation_patterns:
            cleaned = re.sub(p, ' ', cleaned, flags=re.IGNORECASE)

        # Check for remaining hemorrhage mentions
        if 'hemorrhage' in cleaned:
            idx = cleaned.index('hemorrhage')
            print(f'  WARNING: hemorrhage still in cleaned text at pos {idx}')
            print(f'  Context: ...{cleaned[max(0,idx-30):idx+40]}...')
        else:
            print(f'  No hemorrhage in cleaned text (good)')

        # Check affirmative
        has_affirmative = False
        for p in affirmative_patterns:
            m = re.search(p, cleaned)
            if m:
                print(f'  Affirmative match in cleaned: pattern={p}, match={repr(m.group())}')
                has_affirmative = True
        print(f'  has_affirmative: {has_affirmative}')
        print()

    await manager.cleanup()

asyncio.run(debug())
