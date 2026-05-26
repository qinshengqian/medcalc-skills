#!/usr/bin/env python3
"""
TICI Score Calculator

Thrombolysis in Cerebral Infarction (TICI) grading system to assess
angiographic reperfusion after endovascular therapy for acute ischemic stroke.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# TICI grade definitions
TICI_GRADES = {
    "0": {
        "label": "TICI 0",
        "description": "No perfusion — No antegrade flow beyond the occlusion site",
        "interpretation": "Unsuccessful reperfusion; poor prognosis; consider additional intervention if feasible",
        "successful": False,
    },
    "1": {
        "label": "TICI 1",
        "description": "Penetration with minimal perfusion — Contrast penetrates past the occlusion but fails to opacify the entire vascular bed distal to the occlusion",
        "interpretation": "Unsuccessful reperfusion; poor prognosis; consider additional intervention if feasible",
        "successful": False,
    },
    "2a": {
        "label": "TICI 2a",
        "description": "Partial perfusion — Less than two-thirds of the ischemic territory is perfused",
        "interpretation": "Suboptimal reperfusion; close monitoring for deterioration; consider additional intervention",
        "successful": False,
    },
    "2b": {
        "label": "TICI 2b",
        "description": "Partial perfusion — Two-thirds or more of the ischemic territory is perfused",
        "interpretation": "Successful reperfusion; favorable prognosis; standard post-thrombectomy monitoring",
        "successful": True,
    },
    "2c": {
        "label": "TICI 2c",
        "description": "Near-complete perfusion — Near-complete reperfusion except for minimal residual distal branch occlusions; all major branches opacified",
        "interpretation": "Near-complete reperfusion; excellent outcome; prognosis comparable to TICI 3; standard monitoring",
        "successful": True,
    },
    "3": {
        "label": "TICI 3",
        "description": "Complete perfusion — Complete antegrade flow with full opacification of the entire vascular territory",
        "interpretation": "Optimal reperfusion; best prognosis; standard monitoring",
        "successful": True,
    },
}

# Keyword patterns for assigning TICI grades from procedure report text
# Ordered from highest specificity (grade 3) to lowest (grade 0)
TICI_PATTERNS = [
    (
        "3",
        [
            r"complete\s+reperfusion",
            r"complete\s+perfussion",
            r"complete\s+restoration\s+of\s+flow",
            r"full\s+reperfusion",
            r"full\s+restoration",
            r"full\s+opacification",
            r"complete\s+flow\s+restoration",
            r"tici\s*3",
            r"100%\s+reperfusion",
            r"entire\s+vascular\s+territory.*perfused",
        ],
    ),
    (
        "2c",
        [
            r"near[-\s]?complete\s+reperfusion",
            r"near[-\s]?complete\s+perfussion",
            r"near[-\s]?complete\s+recanalization",
            r"minimal\s+residual\s+distal\s+branch",
            r"small\s+residual\s+distal\s+branch",
            r"tici\s*2c",
            r"all\s+major\s+branches.*opacified",
            r"near[-\s]?complete\s+flow\s+restoration",
        ],
    ),
    (
        "2b",
        [
            r"substantial\s+reperfusion",
            r"substantial\s+restoration\s+of\s+flow",
            r"greater\s+than\s+50%",
            r"exceeding\s+50%",
            r">50%",
            r"two[-\s]?thirds\s+or\s+more",
            r"≥\s*2/3",
            r"at\s+least\s+two[-\s]?thirds",
            r"majority\s+of\s+the.*territory.*perfused",
            r"tici\s*2b",
            r"marked\s+improvement.*antegrade\s+flow",
        ],
    ),
    (
        "2a",
        [
            r"partial\s+reperfusion",
            r"partial\s+restoration",
            r"less\s+than\s+two[-\s]?thirds",
            r"<2/3",
            r"<\s*50%",
            r"less\s+than\s+50%",
            r"tici\s*2a",
            r"limited\s+reperfusion",
        ],
    ),
    (
        "1",
        [
            r"minimal\s+perfusion",
            r"penetration.*without\s+perfussion",
            r"penetration\s+with\s+minimal",
            r"tici\s*1\b",
            r"minimal\s+flow",
            r"trace\s+flow",
        ],
    ),
    (
        "0",
        [
            r"no\s+perfusion",
            r"no\s+flow",
            r"persistent\s+occlusion",
            r"no\s+antegrade\s+flow",
            r"no\s+reperfusion",
            r"tici\s*0\b",
            r"failed\s+recanalization",
        ],
    ),
]


def assign_tici_grade(text: str) -> str | None:
    """
    Assign TICI grade based on text descriptions in the angiographic report.
    Searches for keyword patterns and returns the highest matching grade.
    """
    text_lower = text.lower()

    for grade, patterns in TICI_PATTERNS:
        for pattern in patterns:
            if re.search(pattern, text_lower):
                return grade

    return None


async def main():
    parser = argparse.ArgumentParser(
        description="TICI Score Calculator for angiographic reperfusion assessment"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for interventional radiology / angiography examination reports
    sql_query = """
    SELECT
        report_id,
        exam_type,
        exam_item_name,
        exam_findings,
        exam_conclusion,
        intact_exam_report,
        summary_note,
        exam_time
    FROM examination_report
    WHERE patient_id = '%s'
      AND (
        exam_item_name ILIKE '%%angio%%'
        OR exam_item_name ILIKE '%%thromb%%'
        OR exam_item_name ILIKE '%%intervention%%'
        OR exam_item_name ILIKE '%%DSA%%'
        OR exam_item_name ILIKE '%%arteri%%'
        OR exam_item_name ILIKE '%%cerebr%%'
        OR exam_type ILIKE '%%Interventional%%'
        OR exam_type ILIKE '%%Angio%%'
      )
    ORDER BY exam_time DESC
    """ % patient_id

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query},
    )

    # Parse the SQL result
    reports = []
    if result:
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                for row in parsed:
                    if isinstance(row, dict) and "result" in row:
                        inner = row["result"]
                        if isinstance(inner, list):
                            reports = inner
                            break
                        elif isinstance(inner, str):
                            inner_parsed = json.loads(inner)
                            if isinstance(inner_parsed, list):
                                reports = inner_parsed
                                break
        except (json.JSONDecodeError, TypeError):
            reports = []

    if not reports:
        print(f"No angiographic/interventional examination reports found for patient {patient_id}.")
        await manager.cleanup()
        sys.exit(1)

    # Analyze the most recent procedural report for TICI grade
    tici_grade = None
    source_text = ""
    source_field = ""
    report_info = None

    for report in reports:
        # Combine all text fields for pattern matching
        combined_text = " ".join(
            [
                str(report.get("exam_findings", "") or ""),
                str(report.get("exam_conclusion", "") or ""),
                str(report.get("intact_exam_report", "") or ""),
                str(report.get("summary_note", "") or ""),
            ]
        )

        if combined_text.strip():
            tici_grade = assign_tici_grade(combined_text)
            if tici_grade:
                source_text = combined_text
                report_info = report
                break

    if not tici_grade:
        print(f"Unable to determine TICI grade from available angiographic reports for patient {patient_id}.")
        print("The report text does not contain sufficient descriptors for TICI classification.")
        await manager.cleanup()
        sys.exit(1)

    # Output the result
    grade_info = TICI_GRADES[tici_grade]

    output = {
        "patient_id": patient_id,
        "tici_grade": tici_grade,
        "tici_label": grade_info["label"],
        "description": grade_info["description"],
        "interpretation": grade_info["interpretation"],
        "successful_reperfusion": grade_info["successful"],
        "procedure_date": str(report_info.get("exam_time", "N/A")),
        "procedure_name": report_info.get("exam_item_name", "N/A"),
    }

    print(json.dumps(output, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())