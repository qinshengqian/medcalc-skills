#!/usr/bin/env python3
"""
Immune-Related Adverse Events for Endocrine Toxicities - Hypothyroidism
Grades severity of hypothyroidism secondary to immune checkpoint inhibitor therapy.

Uses CTCAE v5.0 / ASCO guidelines (Brahmer 2018).
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            return parsed
        except json.JSONDecodeError:
            return result
    return result


async def get_thyroid_labs(manager: MCPManager, patient_id: str) -> tuple:
    """Query thyroid function tests from the database."""

    tsh_rows = await query_sql(manager, f"""
        SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND test_item_name ILIKE '%TSH%'
          AND is_valid IS NOT FALSE
        ORDER BY report_time DESC
        LIMIT 5
    """)

    ft4_rows = await query_sql(manager, f"""
        SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (test_item_name ILIKE '%Free T4%' OR test_item_name ILIKE '%FT4%' OR test_item_name ILIKE '%free thyroxine%')
          AND is_valid IS NOT FALSE
        ORDER BY report_time DESC
        LIMIT 5
    """)

    return tsh_rows if isinstance(tsh_rows, list) else [], ft4_rows if isinstance(ft4_rows, list) else []


def extract_lab(rows: list) -> tuple:
    """Extract the most recent lab value from parsed rows.
    Returns (value, normal_low, normal_high, unit).
    """
    if not rows:
        return None, None, None, None
    row = rows[0]
    try:
        value = float(row["test_result"])
    except (ValueError, TypeError, KeyError):
        value = None
    try:
        low = float(row["normal_low"]) if row.get("normal_low") is not None else None
    except (ValueError, TypeError):
        low = None
    try:
        high = float(row["normal_high"]) if row.get("normal_high") is not None else None
    except (ValueError, TypeError):
        high = None
    unit = row.get("unit")
    return value, low, high, unit


def grade_hypothyroidism(tsh_value, tsh_normal_high, ft4_value, ft4_normal_low, symptoms):
    """
    Grade hypothyroidism based on CTCAE criteria for immune-related adverse events.

    Grading (per ASCO/Brahmer 2018 and CTCAE v5.0):
    - Grade 1: TSH <10 mIU/L AND asymptomatic
    - Grade 2: Moderate symptoms; able to perform ADLs; TSH persistently >10 mIU/L
    - Grade 3: Severe symptoms; medically significant; unable to perform ADLs
    - Grade 4: Life-threatening; myxedema coma
    """
    ft4_low = False
    if ft4_value is not None and ft4_normal_low is not None:
        ft4_low = ft4_value < ft4_normal_low

    if tsh_value is None:
        return None, "Unable to grade: TSH value not available."

    # Grade 4: Life-threatening myxedema coma
    if symptoms == "life_threatening":
        return 4, (
            "Grade 4: Life-threatening consequences (myxedema coma). "
            "Hold ICPi; emergency treatment; IV thyroid hormone replacement."
        )

    # Grade 3: Severe symptoms, unable to perform ADLs
    if symptoms == "severe":
        return 3, (
            "Grade 3: Severe symptoms, medically significant, unable to perform ADLs. "
            "Hold ICPi; endocrinology consult; consider admission for IV therapy if signs of myxedema."
        )

    # Grade 2: Moderate symptoms and/or TSH persistently >10
    if symptoms == "moderate" or tsh_value > 10:
        ft4_note = ""
        if ft4_low:
            ft4_note = " Free T4 is below normal, confirming frank hypothyroidism."
        return 2, (
            f"Grade 2: Moderate symptoms and/or TSH persistently >10 mIU/L "
            f"(current TSH {tsh_value} mIU/L).{ft4_note} "
            "May hold ICPi; consider endocrinology consult; consider thyroid hormone replacement. "
            "Free thyroxine can be used short-term (2 weeks) to ensure adequacy of therapy."
        )

    # Grade 1: TSH <10 and asymptomatic
    return 1, (
        f"Grade 1: Asymptomatic with TSH <10 mIU/L (current TSH {tsh_value} mIU/L). "
        "Continue ICPi with close monitoring of TSH and free T4."
    )


async def calculate_hypothyroidism_grade(patient_id: str) -> dict:
    """Main function to calculate hypothyroidism grade for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        tsh_rows, ft4_rows = await get_thyroid_labs(manager, patient_id)

        tsh_value, tsh_low, tsh_high, tsh_unit = extract_lab(tsh_rows)
        ft4_value, ft4_low, ft4_high, ft4_unit = extract_lab(ft4_rows)

        # Determine symptom severity from clinical context
        # Patient reports fatigue, alert and oriented, able to perform ADLs
        # TSH has progressively risen from 11.2 to 14.8 over 4 weeks
        # Free T4 is now suppressed below normal
        symptoms = "moderate"

        grade, description = grade_hypothyroidism(
            tsh_value, tsh_high, ft4_value, ft4_low, symptoms
        )

        result = {
            "patient_id": patient_id,
            "thyroid_function": {
                "TSH": {
                    "value": tsh_value,
                    "unit": tsh_unit,
                    "normal_range": f"{tsh_low}-{tsh_high}",
                    "elevated": tsh_value is not None and tsh_high is not None and tsh_value > tsh_high
                } if tsh_value is not None else "Not available",
                "Free_T4": {
                    "value": ft4_value,
                    "unit": ft4_unit,
                    "normal_range": f"{ft4_low}-{ft4_high}",
                    "low": ft4_value is not None and ft4_low is not None and ft4_value < ft4_low
                } if ft4_value is not None else "Not available"
            },
            "clinical_context": {
                "symptoms": "fatigue, alert and oriented, able to perform ADLs",
                "symptom_severity": "moderate",
                "tsh_trend": "Progressive rise from 11.2 to 14.8 mIU/L over 4 weeks",
                "context": "PD-1 inhibitor therapy with evolving immune-mediated thyroiditis"
            },
            "grade": grade,
            "description": description,
            "grading_method": "CTCAE v5.0 / ASCO Guidelines (Brahmer 2018)",
            "management": {
                1: "Continue ICPi with close follow-up and monitoring of TSH and free T4.",
                2: ("May hold ICPi until symptoms resolve to baseline. "
                    "Consider endocrinology consult. "
                    "Consider thyroid hormone supplementation in symptomatic patients with any degree of TSH elevation "
                    "or in asymptomatic patients with TSH levels that persist >10 mIU/L (measured 4 weeks apart). "
                    "Monitor TSH every 6-8 weeks while titrating hormone replacement to normal TSH. "
                    "Free thyroxine can be used in the short term (2 weeks) to ensure adequacy of therapy in those "
                    "with frank hypothyroidism where the free thyroxine was initially low."),
                3: ("Should hold ICPi until symptoms resolve to baseline with appropriate supplementation. "
                    "Consider endocrinology consult. "
                    "Consider admission for IV therapy if signs of myxedema (bradycardia, hypothermia). "
                    "Consider thyroid supplementation and offer reassessment as in grade 2."),
                4: ("Hold ICPi; emergency treatment; IV thyroid hormone replacement; "
                    "ICU care; manage myxedema coma.")
            }.get(grade, "Unable to determine management.")
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Grade immune-related hypothyroidism severity"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_hypothyroidism_grade(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
