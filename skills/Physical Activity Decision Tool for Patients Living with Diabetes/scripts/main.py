#!/usr/bin/env python3
"""
Physical Activity Decision Tool for Patients Living with Diabetes

Based on the 2018 Diabetes Canada Clinical Practice Guidelines.
Assesses a patient's physical ability and readiness to start and/or progress
through a physical activity program.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from the EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query diagnostic records for angina/ASCVD
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_code
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                AND is_valid = true
                """
            }
        )

        # Query examination reports for relevant findings
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_item_name, exam_findings, exam_conclusion, medical_history
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND is_valid = true
                """
            }
        )

        # Query visit info
        visit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT major_diagnosis
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}'
                AND is_valid = true
                """
            }
        )

        # Parse results - handle various MCP response formats
        def parse_mcp_result(result):
            if isinstance(result, list):
                return result
            if isinstance(result, dict):
                if "result" in result:
                    inner = result["result"]
                    if isinstance(inner, list):
                        return inner
                    if isinstance(inner, str):
                        try:
                            parsed = json.loads(inner)
                            if isinstance(parsed, list):
                                return parsed
                            if isinstance(parsed, dict) and "result" in parsed:
                                return parsed["result"] if isinstance(parsed["result"], list) else []
                        except (json.JSONDecodeError, TypeError):
                            return []
                return []
            if isinstance(result, str):
                try:
                    parsed = json.loads(result)
                    if isinstance(parsed, list):
                        return parsed
                    if isinstance(parsed, dict) and "result" in parsed:
                        return parsed["result"] if isinstance(parsed["result"], list) else []
                except (json.JSONDecodeError, TypeError):
                    return []
            return []

        return {
            "diagnostic_records": parse_mcp_result(diag_result),
            "examination_reports": parse_mcp_result(exam_result),
            "visit_info": parse_mcp_result(visit_result)
        }

    finally:
        await manager.cleanup()


def assess_angina(patient_data: dict) -> bool:
    """Assess whether the patient has symptoms of angina based on diagnostic records."""
    angina_keywords = ['angina', 'chest pain', 'ischemic heart disease', 'coronary artery',
                       'I25', 'I20', 'I21', 'I22', 'I23', 'I24']

    # Check diagnostic records
    for record in patient_data.get("diagnostic_records", []):
        diag_name = str(record.get("diagnosis_name", "")).lower()
        diag_code = str(record.get("diagnosis_code", ""))
        for keyword in angina_keywords:
            if keyword.lower() in diag_name or keyword in diag_code:
                return True

    # Check examination reports for angina mentions
    for report in patient_data.get("examination_reports", []):
        findings = str(report.get("exam_findings", "")).lower()
        conclusion = str(report.get("exam_conclusion", "")).lower()
        history = str(report.get("medical_history", "")).lower()
        for keyword in angina_keywords:
            if keyword.lower() in findings or keyword.lower() in conclusion:
                return True
            # Exclude negative mentions in history

    return False


def assess_physical_activity(patient_data: dict) -> dict:
    """
    Assess current physical activity levels.
    Since structured activity data is rarely documented in EHR,
    returns conservative defaults (inactive) unless evidence suggests otherwise.
    Tries to parse specific frequency/duration patterns from clinical text first.
    """
    import re

    # Default: inactive (conservative assumption when data is undocumented)
    mvpa_days_per_week = 0
    mvpa_minutes_per_day = 0
    resistance_days_per_week = 0

    # Collect all relevant text fields
    all_text = ""
    for report in patient_data.get("examination_reports", []):
        all_text += " " + str(report.get("exam_findings", ""))
        all_text += " " + str(report.get("medical_history", ""))
    for record in patient_data.get("diagnostic_records", []):
        all_text += " " + str(record.get("diagnosis_name", ""))
    all_text_lower = all_text.lower()

    # Try to parse specific numeric patterns for activity frequency
    # Patterns like "2 days per week", "3 days/week", "twice a week"
    day_patterns = [
        (r'(\d+)\s*days?\s*(?:per|a|/)\s*week', int),
        (r'(\d+)\s*days?/wk', int),
        (r'(?:about|approximately|around|~)\s*(\d+)\s*(?:times|days?)\s*(?:per|a|/)\s*week', int),
    ]
    for pattern, converter in day_patterns:
        match = re.search(pattern, all_text_lower)
        if match:
            mvpa_days_per_week = converter(match.group(1))
            break

    # Try to parse duration patterns: "20 minutes", "30 min"
    duration_patterns = [
        (r'(\d+)\s*(?:minutes?|mins?)\s*(?:per|a|/)?\s*(?:day|each|every|session)?', int),
        (r'(?:about|approximately|around|~)\s*(\d+)\s*(?:minutes?|mins?)', int),
    ]
    for pattern, converter in duration_patterns:
        match = re.search(pattern, all_text_lower)
        if match:
            mvpa_minutes_per_day = converter(match.group(1))
            break

    # Fallback: keyword-based assessment if no numeric patterns found
    if mvpa_days_per_week == 0 and mvpa_minutes_per_day == 0:
        activity_keywords_high = ['regular exercise', 'active lifestyle', 'meets guidelines',
                                  '150 minutes', '5 days', '3-5 days']
        activity_keywords_moderate = ['some activity', 'occasional', 'walking regularly',
                                      '1-2 days', 'limited activity']

        for kw in activity_keywords_high:
            if kw.lower() in all_text_lower:
                mvpa_days_per_week = 3
                mvpa_minutes_per_day = 30
                break

        for kw in activity_keywords_moderate:
            if kw.lower() in all_text_lower:
                mvpa_days_per_week = 1
                mvpa_minutes_per_day = 20
                break

    # Check for resistance training keywords
    resistance_keywords = ['resistance training', 'strength training', 'weight training',
                           'weightlifting', 'resistance exercise']
    for kw in resistance_keywords:
        if kw.lower() in all_text_lower:
            resistance_days_per_week = 2
            break

    return {
        "mvpa_days_per_week": mvpa_days_per_week,
        "mvpa_minutes_per_day": mvpa_minutes_per_day,
        "resistance_days_per_week": resistance_days_per_week
    }


def physical_activity_decision_tool(angina: bool, mvpa_days_per_week: int,
                                     mvpa_minutes_per_day: int,
                                     resistance_days_per_week: int) -> dict:
    """
    Apply the Physical Activity Decision Tool logic.

    Parameters:
    - angina: Whether the patient has angina symptoms limiting activity
    - mvpa_days_per_week: Days/week of moderate-to-vigorous physical activity
    - mvpa_minutes_per_day: Minutes/day of MVPA on active days
    - resistance_days_per_week: Days/week of resistance training

    Returns:
    - Dictionary with recommendation and activity assessment details
    """

    # Step 1: Angina screening
    if angina:
        return {
            "angina_present": True,
            "meets_aerobic_guideline": False,
            "meets_resistance_guideline": False,
            "recommendation": (
                "Refer to physician for exercise stress test before "
                "initiating or increasing physical activity."
            ),
            "activity_level": "Contraindicated pending cardiac clearance"
        }

    # Step 2: Assess aerobic activity against guideline
    meets_aerobic_guideline = (mvpa_days_per_week >= 3) and (mvpa_minutes_per_day >= 30)

    # Step 3: Assess resistance training against guideline
    meets_resistance_guideline = (resistance_days_per_week >= 2)

    # Step 4: Generate recommendation
    if meets_aerobic_guideline and meets_resistance_guideline:
        recommendation = (
            "Patient meets current physical activity guidelines. "
            "Encourage maintenance and progression as tolerated. "
            "Aim for ≥150 min/week MVPA over ≥3 days, plus resistance training 2-3x/week."
        )
        activity_level = "Meets guidelines"
    elif meets_aerobic_guideline and not meets_resistance_guideline:
        recommendation = (
            "Encourage initiation of resistance training at least 2 days per week "
            "(non-consecutive days), 1-3 sets of 8-12 repetitions for major muscle groups. "
            "Continue current aerobic activity."
        )
        activity_level = "Aerobic guideline met; resistance training needed"
    elif not meets_aerobic_guideline and resistance_days_per_week == 0:
        recommendation = (
            "Initiate aerobic activity: start with 3 days/week, 10-minute bouts, "
            "gradually build to 30 min/day. Add resistance training 2-3 days/week "
            "when able (non-consecutive days, 1-3 sets of 8-12 reps for major muscle groups)."
        )
        activity_level = "Sedentary - initiation phase"
    elif not meets_aerobic_guideline and resistance_days_per_week > 0:
        recommendation = (
            "Focus on increasing aerobic activity: aim for ≥3 days/week, "
            "gradually build to 30 min/day of moderate-to-vigorous activity. "
            "Maintain current resistance training regimen."
        )
        activity_level = "Partial activity - aerobic progression needed"
    else:
        recommendation = "Individualized counseling needed based on barriers and readiness."
        activity_level = "Requires individualized assessment"

    return {
        "angina_present": False,
        "mvpa_days_per_week": mvpa_days_per_week,
        "mvpa_minutes_per_day": mvpa_minutes_per_day,
        "resistance_days_per_week": resistance_days_per_week,
        "meets_aerobic_guideline": meets_aerobic_guideline,
        "meets_resistance_guideline": meets_resistance_guideline,
        "recommendation": recommendation,
        "activity_level": activity_level
    }


async def main_async(patient_id: str):
    """Main async function to run the Physical Activity Decision Tool."""
    print(f"=" * 60)
    print(f"Physical Activity Decision Tool for Patients Living with Diabetes")
    print(f"=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Step 1: Retrieve patient data from EHR
    print("Retrieving patient data from EHR...")
    patient_data = await get_patient_data(patient_id)

    # Step 2: Assess angina status
    angina = assess_angina(patient_data)
    print(f"Angina symptoms limiting activity: {'Yes' if angina else 'No'}")

    # Step 3: Assess current physical activity
    activity = assess_physical_activity(patient_data)
    mvpa_days = activity["mvpa_days_per_week"]
    mvpa_mins = activity["mvpa_minutes_per_day"]
    resistance_days = activity["resistance_days_per_week"]
    print(f"MVPA: {mvpa_days} days/week, {mvpa_mins} min/day")
    print(f"Resistance training: {resistance_days} days/week")
    print()

    # Step 4: Apply decision tool
    result = physical_activity_decision_tool(
        angina=angina,
        mvpa_days_per_week=mvpa_days,
        mvpa_minutes_per_day=mvpa_mins,
        resistance_days_per_week=resistance_days
    )

    # Step 5: Display results
    print("-" * 60)
    print("RESULTS")
    print("-" * 60)
    print(f"Activity Level: {result['activity_level']}")
    print(f"Meets Aerobic Guideline (≥3 days/week, ≥30 min/day): {result['meets_aerobic_guideline']}")
    print(f"Meets Resistance Guideline (≥2 days/week): {result['meets_resistance_guideline']}")
    print()
    print(f"RECOMMENDATION:")
    print(f"{result['recommendation']}")
    print()

    # Additional guidance for patients with diabetes
    print("-" * 60)
    print("ADDITIONAL CONSIDERATIONS FOR PATIENTS WITH DIABETES")
    print("-" * 60)
    if not angina:
        print("• Monitor blood glucose before and after exercise")
        print("• Carry fast-acting carbohydrate for hypoglycemia")
        print("• Avoid exercise if glucose < 5.0 mmol/L (90 mg/dL) without snack")
        print("• Wear proper footwear; inspect feet after exercise")
        print("• No more than 2 consecutive days without aerobic activity")
        print("• Progress gradually to avoid injury and hypoglycemia")

    print()
    print("Reference: Sigal RJ, et al. Can J Diabetes 2018;42 Suppl 1:S54-S63")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Physical Activity Decision Tool for Patients Living with Diabetes"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient identifier in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
