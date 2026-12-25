#!/usr/bin/env python3
"""
Pittsburgh Response to Endovascular therapy (PRE) Score Calculator

Calculates the PRE Score based on patient age, NIHSS, and ASPECTS.
PRE Score = (0.3 × Age) + (1.2 × NIHSS) + [3 × (10 - ASPECTS)]

Interpretation:
  -24 to +49: Likely to derive maximum benefit from endovascular therapy
  ≥50: Least likely to benefit from endovascular therapy
"""

import os
import re
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the nested SQL result format: [{"sql_id": 0, "result": [...]}]"""
    data = json.loads(raw_result)
    if isinstance(data, list) and len(data) > 0:
        if isinstance(data[0], dict) and 'result' in data[0]:
            return data[0]['result']
    return data


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient age, NIHSS, and ASPECTS from EHR."""

    # Get patient age from examination_report
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age as age, patient_age_unit as age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )

    age_rows = parse_sql_result(age_result)
    age = None
    if age_rows and len(age_rows) > 0:
        age = int(age_rows[0].get('age', 0))

    if age is None:
        # Fallback: try visit_inpatient
        age_result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_age as age, patient_age_unit as age_unit
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}'
                LIMIT 1
                """
            }
        )
        age_rows = parse_sql_result(age_result2)
        if age_rows and len(age_rows) > 0:
            age = int(age_rows[0].get('age', 0))

    if age is None:
        raise ValueError(f"Could not find age for patient {patient_id}")

    # Get NIHSS from admission_record - search multiple text fields
    nihss_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, physical_examination, accessory_examination,
                   special_examination, present_illness, chief_complaints,
                   intact_physical_examination, admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )

    nihss_rows = parse_sql_result(nihss_result)
    nihss = None

    nihss_patterns = [
        r'NIHSS\s+(\d+)',
        r'NIHSS[:\s]+(\d+)',
        r'NIHSS score[:\s]+(\d+)',
        r'NIH Stroke Scale[:\s]+(\d+)',
    ]

    if nihss_rows and len(nihss_rows) > 0:
        search_fields = [
            'document_content', 'physical_examination', 'accessory_examination',
            'special_examination', 'present_illness', 'chief_complaints',
            'intact_physical_examination', 'admission_diagnosis', 'initial_diagnosis'
        ]
        for field in search_fields:
            content = nihss_rows[0].get(field, '')
            if content:
                for pattern in nihss_patterns:
                    match = re.search(pattern, content, re.IGNORECASE)
                    if match:
                        nihss = int(match.group(1))
                        break
            if nihss is not None:
                break

    # Get ASPECTS from examination_report (CT findings) - search multiple text fields
    aspects_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report,
                   radiology_note, summary_note, comment
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%head%')
            LIMIT 1
            """
        }
    )

    aspects_rows = parse_sql_result(aspects_result)
    aspects = None

    aspects_search_fields = [
        'exam_findings', 'exam_conclusion', 'intact_exam_report',
        'radiology_note', 'summary_note', 'comment'
    ]

    if aspects_rows:
        for record in aspects_rows:
            for field in aspects_search_fields:
                content = record.get(field, '')
                if content:
                    match = re.search(r'ASPECTS\s+(\d+)', content, re.IGNORECASE)
                    if match:
                        aspects = int(match.group(1))
                        break
            if aspects is not None:
                break

    return {
        'age': age,
        'nihss': nihss,
        'aspects': aspects
    }


def calculate_pre_score(age: int, nihss: int, aspects: int) -> dict:
    """Calculate the PRE Score using the validated weighted formula."""
    age_component = 0.3 * age
    nihss_component = 1.2 * nihss
    aspects_component = 3 * (10 - aspects)
    pre_score = age_component + nihss_component + aspects_component

    if pre_score < 50:
        interpretation = (
            "PRE Score {:.1f} (range -24 to +49): Patient is likely to derive maximum benefit "
            "from endovascular reperfusion therapy if successful revascularization "
            "(TICI 2b/3) is achieved."
        ).format(pre_score)
    else:
        interpretation = (
            "PRE Score {:.1f} (≥50): Patient is least likely to benefit from endovascular therapy. "
            "Rate of good outcome (mRS 0-2) or final infarct size was not affected by "
            "TICI 2b/3 reperfusion in this group."
        ).format(pre_score)

    return {
        'age': age,
        'nihss': nihss,
        'aspects': aspects,
        'age_component': round(age_component, 1),
        'nihss_component': round(nihss_component, 1),
        'aspects_component': round(aspects_component, 1),
        'pre_score': round(pre_score, 1),
        'interpretation': interpretation
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Pittsburgh Response to Endovascular therapy (PRE) Score"
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The patient identifier in the EHR system'
    )
    parser.add_argument(
        '--nihss',
        type=int,
        default=None,
        help='NIHSS score (fallback if not found in database)'
    )
    parser.add_argument(
        '--aspects',
        type=int,
        default=None,
        help='ASPECTS score (fallback if not found in database)'
    )
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        patient_data = await get_patient_data(args.patient_id, manager)

        # Use fallback values if database didn't provide them
        nihss = patient_data.get('nihss') or args.nihss
        aspects = patient_data.get('aspects') or args.aspects

        if nihss is None:
            raise ValueError(f"Could not find NIHSS score for patient {args.patient_id}. Please provide --nihss argument.")
        if aspects is None:
            raise ValueError(f"Could not find ASPECTS score for patient {args.patient_id}. Please provide --aspects argument.")

        # Calculate PRE Score
        result = calculate_pre_score(
            age=patient_data['age'],
            nihss=nihss,
            aspects=aspects
        )

        # Print results
        print("=" * 60)
        print("Pittsburgh Response to Endovascular therapy (PRE) Score")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print(f"Age: {result['age']} years")
        print(f"NIHSS: {result['nihss']}")
        print(f"ASPECTS: {result['aspects']}")
        print(f"Age Component (0.3 × Age): {result['age_component']}")
        print(f"NIHSS Component (1.2 × NIHSS): {result['nihss_component']}")
        print(f"ASPECTS Component (3 × (10 - ASPECTS)): {result['aspects_component']}")
        print("-" * 60)
        print(f"PRE Score = (0.3 × Age) + (1.2 × NIHSS) + [3 × (10 - ASPECTS)]")
        print(f"PRE Score = {result['age_component']} + {result['nihss_component']} + {result['aspects_component']}")
        print(f"PRE Score = {result['pre_score']}")
        print("-" * 60)
        print(f"Interpretation: {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())