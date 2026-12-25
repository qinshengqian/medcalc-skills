#!/usr/bin/env python3
"""
Due Date by Ultrasound Calculator

Calculates estimated due date (EDD) and current gestational age
based on first-trimester dating ultrasound measurements.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import os
import asyncio
import json
import re
from datetime import datetime, timedelta
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the result from run_read_only_sql which returns [{"sql_id": 0, "result": [...]}]."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result

    # Handle the nested structure from run_read_only_sql
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        else:
            return data
    return []


async def run_sql(manager, query):
    """Execute a SQL query and return parsed results."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    return parse_sql_result(result)


async def get_ultrasound_data(manager, patient_id):
    """Query the examination_report table for dating ultrasound records."""
    query = """
    SELECT report_id, exam_type, exam_item_name, exam_time, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '%s'
      AND (exam_type ILIKE '%%ultra%%' OR exam_item_name ILIKE '%%ultra%%')
      AND (exam_item_name ILIKE '%%dating%%' OR exam_item_name ILIKE '%%first%%'
           OR exam_conclusion ILIKE '%%EDD%%' OR exam_conclusion ILIKE '%%due date%%'
           OR exam_conclusion ILIKE '%%estimated due%%')
    ORDER BY exam_time
    """ % patient_id

    results = await run_sql(manager, query)

    if not results:
        # Fallback: broader search for any obstetric ultrasound
        query = """
        SELECT report_id, exam_type, exam_item_name, exam_time, exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '%s'
          AND (exam_type ILIKE '%%ultra%%' OR exam_item_name ILIKE '%%ultra%%')
        ORDER BY exam_time
        """ % patient_id
        results = await run_sql(manager, query)

    return results


async def get_admission_record(manager, patient_id):
    """Query the admission_record table for early ultrasound dating info embedded in clinical notes."""
    query = """
    SELECT present_illness, document_content
    FROM admission_record
    WHERE patient_id = '%s'
    ORDER BY admission_time DESC
    LIMIT 1
    """ % patient_id

    results = await run_sql(manager, query)
    return results[0] if results else None


def parse_early_ultrasound_from_admission(text):
    """Parse early ultrasound date and gestational age from admission note text.

    Looks for patterns like:
    - 'Early ultrasound on 2025-05-16 measured 10w0d'
    - 'Early ultrasound on 2025-05-16 measured 10 weeks 0 days'
    - 'dating ultrasound on 2025-05-16 at 10+0'
    """
    if not text:
        return None, None, None

    # Pattern: ultrasound date + GA measurement
    patterns = [
        r'(?:early|dating|first[\s-]trimester)\s+ultrasound\s+on\s+(\d{4}-\d{2}-\d{2})\s+measured?\s+(\d+)\s*w(?:eeks?)?\s*(\d+)\s*d(?:ays?)?',
        r'(?:early|dating|first[\s-]trimester)\s+ultrasound\s+on\s+(\d{4}-\d{2}-\d{2})\s+measured?\s+(\d+)\s*\+\s*(\d+)',
        r'ultrasound\s+(?:on|dated?)\s+(\d{4}-\d{2}-\d{2})\s+(?:measured|showing|at)\s+(\d+)\s*w(?:eeks?)?\s*(\d+)\s*d(?:ays?)?',
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                us_date = datetime.strptime(match.group(1), "%Y-%m-%d")
                ga_weeks = int(match.group(2))
                ga_days = int(match.group(3))
                if 0 <= ga_weeks <= 14 and 0 <= ga_days <= 6:  # First trimester
                    return us_date, ga_weeks, ga_days
            except ValueError:
                continue

    return None, None, None


async def get_admission_date(manager, patient_id):
    """Query the visit_inpatient table for the current admission date."""
    query = """
    SELECT visit_id, admission_time, discharge_time, admission_dept_name
    FROM visit_inpatient
    WHERE patient_id = '%s'
    ORDER BY admission_time DESC
    LIMIT 1
    """ % patient_id

    results = await run_sql(manager, query)
    return results[0] if results else None


def parse_gestational_age_from_text(text):
    """Parse gestational age in weeks and days from ultrasound report text.

    Looks for patterns like '12 weeks 2 days', '12w2d', '12+2', etc.
    """
    if not text:
        return None, None

    # Patterns ordered by specificity
    patterns = [
        r'(\d+)\s*weeks?\s+(\d+)\s*days?',       # "12 weeks 2 days"
        r'(\d+)\s*w(?:eeks?)?\s*(\d+)\s*d(?:ays?)?',  # "12w2d" or "12w 2d"
        r'(\d+)\+(\d+)',                          # "12+2"
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            weeks = int(match.group(1))
            days = int(match.group(2))
            if 0 <= weeks <= 42 and 0 <= days <= 6:  # Sanity check
                return weeks, days

    return None, None


def parse_edd_from_text(text):
    """Parse EDD from text in format YYYY-MM-DD, specifically looking for EDD-related patterns."""
    if not text:
        return None
    # Look specifically for EDD-related date patterns first
    edd_patterns = [
        r'(?:estimated\s+)?due\s+date\s+(\d{4}-\d{2}-\d{2})',
        r'EDD\s*:?\s*(\d{4}-\d{2}-\d{2})',
        r'due\s+(\d{4}-\d{2}-\d{2})',
    ]
    for pattern in edd_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return datetime.strptime(match.group(1), "%Y-%m-%d")
            except ValueError:
                continue
    return None


def calculate_edd(ultrasound_date, ga_weeks, ga_days):
    """Calculate EDD based on ultrasound date and gestational age at ultrasound.

    EDD = ultrasound_date + (280 days - GA_in_days)
    """
    ga_total_days = ga_weeks * 7 + ga_days
    days_remaining = 280 - ga_total_days
    edd = ultrasound_date + timedelta(days=days_remaining)
    return edd


def calculate_current_ga(ultrasound_date, ga_weeks, ga_days, reference_date):
    """Calculate current gestational age based on reference date.

    Current GA = GA at ultrasound + (reference_date - ultrasound_date)
    """
    ga_total_days_at_us = ga_weeks * 7 + ga_days
    days_elapsed = (reference_date - ultrasound_date).days
    current_ga_days = ga_total_days_at_us + days_elapsed

    current_weeks = current_ga_days // 7
    remaining_days = current_ga_days % 7

    return current_weeks, remaining_days, current_ga_days


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        ultrasound_date = None
        ga_weeks = None
        ga_days = None
        source = None

        # First, try to get early dating ultrasound from admission_record notes
        adm_data = await get_admission_record(manager, patient_id)
        if adm_data:
            combined_adm_text = (adm_data.get("present_illness", "") or "") + " " + (adm_data.get("document_content", "") or "")
            early_us_date, early_ga_w, early_ga_d = parse_early_ultrasound_from_admission(combined_adm_text)
            if early_us_date is not None:
                ultrasound_date = early_us_date
                ga_weeks = early_ga_w
                ga_days = early_ga_d
                source = "Early dating ultrasound (from admission note)"

        # If no early US found in admission notes, fall back to examination_report
        if ultrasound_date is None:
            us_records = await get_ultrasound_data(manager, patient_id)

            if not us_records or len(us_records) == 0:
                print(f"No ultrasound records found for patient {patient_id}")
                return

            # Find the dating ultrasound (first trimester)
            dating_us = None
            for record in us_records:
                combined_text = (record.get("exam_findings", "") or "") + " " + (record.get("exam_conclusion", "") or "")
                ga_w, ga_d = parse_gestational_age_from_text(combined_text)
                if ga_w is not None and ga_w <= 14:  # First trimester
                    dating_us = record
                    break

            # If no first-trimester US found with GA, use the first one
            if dating_us is None:
                dating_us = us_records[0]

            # Parse ultrasound date
            ultrasound_date = dating_us.get("exam_time")
            if isinstance(ultrasound_date, str):
                ultrasound_date = datetime.strptime(ultrasound_date, "%Y-%m-%d %H:%M:%S")

            # Parse GA from findings and conclusion
            combined_text = (dating_us.get("exam_findings", "") or "") + " " + (dating_us.get("exam_conclusion", "") or "")
            ga_weeks, ga_days = parse_gestational_age_from_text(combined_text)
            source = f"Ultrasound report ({dating_us.get('exam_item_name', 'unknown')})"

        if ga_weeks is None:
            print(f"Could not parse gestational age from ultrasound records for patient {patient_id}")
            return

        # Calculate EDD from ultrasound dating
        edd_us = calculate_edd(ultrasound_date, ga_weeks, ga_days)

        # Also check if EDD is explicitly stated in report text
        edd_from_report = None
        if adm_data:
            combined_adm_text = (adm_data.get("present_illness", "") or "") + " " + (adm_data.get("document_content", "") or "")
            edd_from_report = parse_edd_from_text(combined_adm_text)
        if edd_from_report is None and us_records:
            for record in us_records:
                combined_text = (record.get("exam_findings", "") or "") + " " + (record.get("exam_conclusion", "") or "")
                edd_from_report = parse_edd_from_text(combined_text)
                if edd_from_report:
                    break

        # Get admission date as reference
        adm_record = await get_admission_date(manager, patient_id)

        if adm_record:
            reference_date = adm_record.get("admission_time")
            if isinstance(reference_date, str):
                reference_date = datetime.strptime(reference_date, "%Y-%m-%d %H:%M:%S")
        else:
            reference_date = datetime.now()

        # Calculate current gestational age
        current_weeks, current_days, current_total_days = calculate_current_ga(
            ultrasound_date, ga_weeks, ga_days, reference_date
        )

        # Output results
        print("=" * 60)
        print("DUE DATE BY ULTRASOUND CALCULATOR")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("--- Ultrasound Dating Information ---")
        print(f"Data Source: {source}")
        print(f"Ultrasound Date: {ultrasound_date.strftime('%Y-%m-%d')}")
        print(f"Gestational Age at Ultrasound: {ga_weeks} weeks {ga_days} days")
        print(f"EDD by Ultrasound: {edd_us.strftime('%Y-%m-%d')}")
        if edd_from_report:
            print(f"EDD Stated in Records: {edd_from_report.strftime('%Y-%m-%d')}")
        print()
        print("--- Current Gestational Age ---")
        print(f"Reference Date: {reference_date.strftime('%Y-%m-%d')}")
        print(f"Current Gestational Age: {current_weeks} weeks {current_days} days")
        print(f"Total Gestational Days: {current_total_days}")
        print()

        # Clinical context
        if current_weeks >= 42:
            print("Clinical Note: Patient is postterm (≥42 weeks).")
        elif current_weeks >= 37:
            print("Clinical Note: Patient is at term (≥37 weeks).")
        elif current_weeks >= 34:
            print("Clinical Note: Patient is late preterm (34-36+6 weeks).")
        elif current_weeks >= 28:
            print("Clinical Note: Patient is in the third trimester.")
        elif current_weeks >= 24:
            print("Clinical Note: Patient is in the second trimester.")
        elif current_weeks >= 14:
            print("Clinical Note: Patient is in the second trimester.")
        else:
            print("Clinical Note: Patient is in the first trimester.")

        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Due Date by Ultrasound Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient identifier")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
