#!/usr/bin/env python3
"""
Harmless Acute Pancreatitis Score (HAPS) Calculator

Identifies patients who do not require intensive care for their first episode
of acute pancreatitis.

Scoring Criteria:
- Peritonitis (rebound tenderness/guarding): Present = 1, Absent = 0
- Creatinine >= 2 mg/dL: Yes = 1, No = 0
- Hematocrit >= 43% (male) or >= 39.6% (female): Yes = 1, No = 0

Score of 0 = Non-severe (harmless) pancreatitis
Score >= 1 = Not classified as harmless; further risk stratification warranted
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch required data from EHR database for HAPS calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient gender
        gender_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT gender
                FROM patient_information
                WHERE patient_id = '{patient_id}'
                LIMIT 1
                """
            }
        )
        gender_data = json.loads(gender_result) if isinstance(gender_result, str) else gender_result
        gender = None
        if gender_data and len(gender_data) > 0 and 'result' in gender_data[0]:
            rows = gender_data[0]['result']
            if rows and len(rows) > 0:
                gender = rows[0].get('gender')

        # Fetch initial hematocrit (from CBC, not follow-up)
        hct_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_result, test_report_name
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND test_item_name = 'Hematocrit'
                  AND (test_report_name NOT LIKE '%Follow-up%' OR test_report_name IS NULL)
                ORDER BY report_time ASC
                LIMIT 1
                """
            }
        )
        hct_data = json.loads(hct_result) if isinstance(hct_result, str) else hct_result
        hematocrit = None
        if hct_data and len(hct_data) > 0 and 'result' in hct_data[0]:
            rows = hct_data[0]['result']
            if rows and len(rows) > 0:
                try:
                    hematocrit = float(rows[0].get('test_result'))
                except (ValueError, TypeError):
                    hematocrit = None

        # Fetch serum creatinine
        cr_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND test_item_name = 'Creatinine'
                  AND (test_report_name NOT LIKE '%Follow-up%' OR test_report_name IS NULL)
                ORDER BY report_time ASC
                LIMIT 1
                """
            }
        )
        cr_data = json.loads(cr_result) if isinstance(cr_result, str) else cr_result
        creatinine = None
        if cr_data and len(cr_data) > 0 and 'result' in cr_data[0]:
            rows = cr_data[0]['result']
            if rows and len(rows) > 0:
                try:
                    creatinine = float(rows[0].get('test_result'))
                except (ValueError, TypeError):
                    creatinine = None

        # Fetch examination reports for peritonitis signs
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, exam_conclusion, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                """
            }
        )
        exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
        peritonitis = False
        peritonitis_keywords = ['rebound tenderness', 'guarding', 'peritonitis']
        if exam_data and len(exam_data) > 0 and 'result' in exam_data[0]:
            rows = exam_data[0]['result']
            for row in rows:
                for field in ['exam_findings', 'exam_conclusion', 'intact_exam_report']:
                    text = row.get(field, '') or ''
                    if any(kw.lower() in text.lower() for kw in peritonitis_keywords):
                        peritonitis = True
                        break
                if peritonitis:
                    break

        return {
            'gender': gender,
            'hematocrit': hematocrit,
            'creatinine': creatinine,
            'peritonitis': peritonitis
        }

    finally:
        await manager.cleanup()


def calculate_haps(data: dict) -> dict:
    """Calculate the HAPS score from patient data."""
    score = 0
    details = []

    # 1. Peritonitis (rebound tenderness/guarding)
    if data.get('peritonitis', False):
        score += 1
        details.append("Peritonitis (rebound tenderness/guarding): Present (+1)")
    else:
        details.append("Peritonitis (rebound tenderness/guarding): Absent (0)")

    # 2. Creatinine >= 2 mg/dL
    creatinine = data.get('creatinine')
    if creatinine is not None:
        if creatinine >= 2.0:
            score += 1
            details.append(f"Creatinine: {creatinine} mg/dL (>=2.0) (+1)")
        else:
            details.append(f"Creatinine: {creatinine} mg/dL (<2.0) (0)")
    else:
        details.append("Creatinine: Data not available")

    # 3. Hematocrit threshold based on gender
    hematocrit = data.get('hematocrit')
    gender = data.get('gender', '')
    if hematocrit is not None:
        if gender == 'Male':
            threshold = 43.0
            if hematocrit >= threshold:
                score += 1
                details.append(f"Hematocrit: {hematocrit}% (male, >={threshold}%) (+1)")
            else:
                details.append(f"Hematocrit: {hematocrit}% (male, <{threshold}%) (0)")
        elif gender == 'Female':
            threshold = 39.6
            if hematocrit >= threshold:
                score += 1
                details.append(f"Hematocrit: {hematocrit}% (female, >={threshold}%) (+1)")
            else:
                details.append(f"Hematocrit: {hematocrit}% (female, <{threshold}%) (0)")
        else:
            details.append(f"Hematocrit: {hematocrit}% (gender unknown, cannot apply threshold)")
    else:
        details.append("Hematocrit: Data not available")

    # Interpretation
    if score == 0:
        interpretation = "Non-severe pancreatitis. A score of 0 suggests no pancreatic necrosis, need for dialysis, artificial ventilation, or fatal outcome."
    else:
        interpretation = "Not classified as harmless; further risk stratification and closer monitoring may be warranted."

    return {
        'haps_score': score,
        'interpretation': interpretation,
        'details': details
    }


async def main():
    parser = argparse.ArgumentParser(
        description='Calculate the Harmless Acute Pancreatitis Score (HAPS)'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Calculate HAPS score
    result = calculate_haps(data)

    # Output results
    print("=" * 60)
    print("Harmless Acute Pancreatitis Score (HAPS)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Gender: {data.get('gender', 'Unknown')}")
    print(f"Hematocrit: {data.get('hematocrit', 'N/A')}%")
    print(f"Creatinine: {data.get('creatinine', 'N/A')} mg/dL")
    print(f"Peritonitis signs: {'Present' if data.get('peritonitis') else 'Absent'}")
    print("-" * 60)
    for detail in result['details']:
        print(f"  {detail}")
    print("-" * 60)
    print(f"HAPS Score: {result['haps_score']}")
    print(f"Interpretation: {result['interpretation']}")
    print("=" * 60)


if __name__ == '__main__':
    asyncio.run(main())