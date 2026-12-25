#!/usr/bin/env python3
"""
Pregnancy Due Dates Calculator

Calculates estimated due date (EDD) and gestational age based on
last menstrual period (LMP), cycle length, and/or first-trimester
ultrasound dating using ACOG guidelines.

When a first-trimester ultrasound is available and LMP is uncertain,
ultrasound dating takes precedence per ACOG Practice Bulletin No. 700.
"""

import argparse
import asyncio
import json
import re
import os
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result, all_rows=False):
    """Parse MCP tool result into a usable format."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return [] if all_rows else {}
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        parsed = raw_result

    # Handle nested result structures
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict):
            if "result" in inner:
                rows = inner["result"]
                if isinstance(rows, str):
                    try:
                        rows = json.loads(rows)
                    except json.JSONDecodeError:
                        return [] if all_rows else {}
                if isinstance(rows, list) and len(rows) > 0:
                    if all_rows:
                        return rows
                    else:
                        return rows[0]
            else:
                if all_rows:
                    return parsed
                else:
                    return inner
    return [] if all_rows else {}


def parse_mcp_result_all(raw_result):
    """Parse MCP tool result returning all rows."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        parsed = raw_result

    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict):
            if "result" in inner:
                rows = inner["result"]
                if isinstance(rows, str):
                    try:
                        rows = json.loads(rows)
                    except json.JSONDecodeError:
                        return []
                if isinstance(rows, list):
                    return rows
            else:
                return parsed
    return []


def parse_gestational_age_text(text):
    """Parse gestational age from text like '13w1d', '13 weeks 1 day', etc."""
    if not text:
        return None, None

    # Pattern: "13w1d" or "13w 1d"
    match = re.search(r'(\d+)\s*w\s*(\d+)\s*d', text, re.IGNORECASE)
    if match:
        return int(match.group(1)), int(match.group(2))

    # Pattern: "13 weeks 1 day" or "13 weeks and 1 day"
    match = re.search(r'(\d+)\s*weeks?\s+(?:and\s+)?(\d+)\s*days?', text, re.IGNORECASE)
    if match:
        return int(match.group(1)), int(match.group(2))

    # Pattern: just weeks "13 weeks"
    match = re.search(r'(\d+)\s*weeks?', text, re.IGNORECASE)
    if match:
        return int(match.group(1)), 0

    return None, None


def parse_edd_from_text(text):
    """Parse EDD date from text."""
    if not text:
        return None

    # Pattern: EDD 2025-12-23
    match = re.search(r'EDD\s+(\d{4}-\d{2}-\d{2})', text, re.IGNORECASE)
    if match:
        try:
            return datetime.strptime(match.group(1), "%Y-%m-%d")
        except ValueError:
            pass

    # Pattern: EDD December 23, 2025
    match = re.search(r'EDD\s+(\w+ \d{1,2},? \d{4})', text, re.IGNORECASE)
    if match:
        for fmt in ["%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y"]:
            try:
                return datetime.strptime(match.group(1), fmt)
            except ValueError:
                continue

    # Pattern: due date 2025-12-23
    match = re.search(r'(?:due\s+date|estimated\s+due\s+date)\s*:?\s*(\d{4}-\d{2}-\d{2})', text, re.IGNORECASE)
    if match:
        try:
            return datetime.strptime(match.group(1), "%Y-%m-%d")
        except ValueError:
            pass

    return None


def build_ultrasound_data(us_date, us_weeks, us_days, us_edd=None):
    """Build ultrasound_data dict from parsed components."""
    us_total_days = us_weeks * 7 + us_days
    us_lmp = us_date - timedelta(days=us_total_days)
    us_calculated_edd = us_lmp + timedelta(days=280)
    final_us_edd = us_edd if us_edd else us_calculated_edd

    return {
        "us_date": us_date,
        "us_weeks": us_weeks,
        "us_days": us_days,
        "us_total_days": us_total_days,
        "us_effective_lmp": us_lmp,
        "us_reported_edd": us_edd,
        "us_calculated_edd": us_calculated_edd,
        "us_final_edd": final_us_edd,
        "is_first_trimester": us_weeks <= 13 and us_days <= 6,
        "exam_item_name": "",
    }


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve LMP, cycle length, and ultrasound data from the EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get admission record
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, visit_id, marital_obstetrical_history,
                       chief_complaints, present_illness, admission_time,
                       accessory_examination, document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                LIMIT 5
                """
            },
        )

        record = parse_mcp_result(result, all_rows=False)

        if not record:
            raise ValueError(f"No admission record found for patient {patient_id}")

        # Extract LMP and cycle length from present_illness or marital_obstetrical_history
        present_illness = record.get("present_illness", "") or ""
        obstetrical_history = record.get("marital_obstetrical_history", "") or ""
        accessory_examination = record.get("accessory_examination", "") or ""
        document_content = record.get("document_content", "") or ""
        combined_text = present_illness + " " + obstetrical_history + " " + accessory_examination + " " + document_content

        # Parse LMP date
        lmp = None
        lmp_match = re.search(r'LMP\s+(\d{4}-\d{2}-\d{2})', combined_text)
        if lmp_match:
            lmp = datetime.strptime(lmp_match.group(1), "%Y-%m-%d")
        else:
            lmp_match = re.search(r'LMP\s+(\w+ \d{1,2},? \d{4})', combined_text)
            if lmp_match:
                for fmt in ["%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y"]:
                    try:
                        lmp = datetime.strptime(lmp_match.group(1), fmt)
                        break
                    except ValueError:
                        continue

        # Parse cycle length
        cycle_length = 28  # default
        cycle_match = re.search(r'(\d+)-day\s+cycle', combined_text)
        if cycle_match:
            cycle_length = int(cycle_match.group(1))
        else:
            cycle_match = re.search(r'cycle\s+length\s+(?:of\s+)?(\d+)', combined_text, re.IGNORECASE)
            if cycle_match:
                cycle_length = int(cycle_match.group(1))
            else:
                cycle_match = re.search(r'cycles?\s+(?:are\s+)?(?:about\s+)?(\d+)\s+days?', combined_text, re.IGNORECASE)
                if cycle_match:
                    cycle_length = int(cycle_match.group(1))

        # Check if cycles are irregular
        cycles_irregular = bool(re.search(r'irregular', combined_text, re.IGNORECASE))

        # Parse admission time for reference date
        admission_time = record.get("admission_time")
        if admission_time:
            if isinstance(admission_time, str):
                reference_date = datetime.strptime(admission_time[:10], "%Y-%m-%d")
            else:
                reference_date = admission_time
        else:
            reference_date = datetime.now()

        # Get ultrasound data from examination_report
        us_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, visit_id, exam_type, exam_item_name, exam_time,
                       exam_findings, exam_conclusion, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                  AND (exam_type ILIKE '%ultra%'
                       OR exam_item_name ILIKE '%dating%'
                       OR exam_item_name ILIKE '%ultra%')
                ORDER BY exam_time
                """
            },
        )

        us_records = parse_mcp_result_all(us_result)

        # Find dating ultrasound (first or second trimester only)
        # Per ACOG guidelines, third-trimester US should NOT be used for dating
        ultrasound_data = None
        for us in us_records:
            exam_type = us.get("exam_type", "") or ""
            exam_item = us.get("exam_item_name", "") or ""

            # Skip third-trimester/fetal well-being ultrasounds - not for dating
            skip_keywords = ['third trimester', 'fetal well-being', 'well being',
                             'well-being', 'biophysical', 'growth']
            if any(kw in exam_type.lower() or kw in exam_item.lower() for kw in skip_keywords):
                continue

            us_text = " ".join([
                us.get("exam_findings", "") or "",
                us.get("exam_conclusion", "") or "",
                us.get("intact_exam_report", "") or "",
                exam_item
            ])

            # Parse GA from ultrasound
            us_weeks, us_days = parse_gestational_age_text(us_text)
            us_edd = parse_edd_from_text(us_text)
            us_date = us.get("exam_time")
            if us_date:
                if isinstance(us_date, str):
                    us_date = datetime.strptime(us_date[:10], "%Y-%m-%d")

            if us_weeks is not None and us_date is not None:
                # Only use first or second trimester ultrasounds for dating (<=27 6/7 weeks)
                if us_weeks > 27:
                    continue

                ultrasound_data = build_ultrasound_data(us_date, us_weeks, us_days, us_edd)
                ultrasound_data["exam_item_name"] = exam_item
                break  # Use the earliest dating ultrasound with GA data

        # If no dating ultrasound found from examination_report, try parsing from
        # admission record's document_content (e.g., 'first-trimester ultrasound on 2025-06-13 (11w2d)')
        if ultrasound_data is None:
            # Pattern: 'ultrasound on YYYY-MM-DD (NNwNd)' or 'ultrasound on MONTH DD, YYYY (NNwNd)'
            us_from_doc = re.search(
                r'(?:first[- ]trimester|dating|early|1st[- ]trimester)?\s*ultrasound\s+on\s+(\d{4}-\d{2}-\d{2})\s*\((\d+w\d+d)\)',
                combined_text, re.IGNORECASE
            )
            if not us_from_doc:
                # Try pattern: 'US on YYYY-MM-DD showing NNwNd' or 'ultrasound YYYY-MM-DD (NNwNd)'
                us_from_doc = re.search(
                    r'ultrasound\s+(?:on\s+)?(\d{4}-\d{2}-\d{2})\s*\((\d+w\d+d)\)',
                    combined_text, re.IGNORECASE
                )
            if not us_from_doc:
                # Try pattern: 'ultrasound on YYYY-MM-DD at NNwNd' (e.g., 'early ultrasound on 2024-08-15 at 9w0d')
                us_from_doc = re.search(
                    r'(?:first[- ]trimester|dating|early|1st[- ]trimester)?\s*ultrasound\s+on\s+(\d{4}-\d{2}-\d{2})\s+at\s+(\d+w\d+d)',
                    combined_text, re.IGNORECASE
                )
            if not us_from_doc:
                # Try pattern: 'ultrasound on YYYY-MM-DD showing NNwNd'
                us_from_doc = re.search(
                    r'(?:first[- ]trimester|dating|early|1st[- ]trimester)?\s*ultrasound\s+on\s+(\d{4}-\d{2}-\d{2})\s+(?:showing|measuring|measured\s+at)\s+(\d+w\d+d)',
                    combined_text, re.IGNORECASE
                )
            if us_from_doc:
                try:
                    us_date_parsed = datetime.strptime(us_from_doc.group(1), "%Y-%m-%d")
                    us_weeks_parsed, us_days_parsed = parse_gestational_age_text(us_from_doc.group(2))
                    # Also try to parse EDD from the same text context
                    us_edd_parsed = parse_edd_from_text(combined_text)
                    if us_weeks_parsed is not None and us_weeks_parsed <= 27:
                        ultrasound_data = build_ultrasound_data(us_date_parsed, us_weeks_parsed, us_days_parsed, us_edd_parsed)
                        ultrasound_data["exam_item_name"] = "Dating ultrasound from admission record"
                except ValueError:
                    pass

        return {
            "lmp": lmp,
            "cycle_length": cycle_length,
            "cycles_irregular": cycles_irregular,
            "reference_date": reference_date,
            "present_illness": present_illness,
            "obstetrical_history": obstetrical_history,
            "ultrasound_data": ultrasound_data,
        }

    finally:
        await manager.cleanup()


def calculate_edd_from_lmp(lmp: datetime, cycle_length: int) -> dict:
    """
    Calculate EDD using Naegele's rule with cycle length adjustment.

    Standard Naegele's rule: EDD = LMP + 280 days (assumes 28-day cycle)
    Adjusted: EDD = LMP + 280 + (cycle_length - 28) days
    """
    edd_standard = lmp + timedelta(days=280)
    cycle_adjustment = cycle_length - 28
    edd_adjusted = lmp + timedelta(days=280 + cycle_adjustment)

    return {
        "edd_standard": edd_standard,
        "edd_adjusted": edd_adjusted,
        "cycle_adjustment_days": cycle_adjustment,
    }


def calculate_gestational_age(effective_lmp: datetime, reference_date: datetime) -> dict:
    """
    Calculate gestational age from an effective LMP to the reference date.
    """
    total_days = (reference_date - effective_lmp).days
    weeks = total_days // 7
    days = total_days % 7

    return {
        "effective_lmp": effective_lmp,
        "total_days": total_days,
        "weeks": weeks,
        "remaining_days": days,
        "formatted": f"{weeks}w{days}d",
    }


def determine_best_dating(lmp, cycle_length, cycles_irregular, ultrasound_data):
    """
    Determine the best dating method per ACOG guidelines.

    ACOG Practice Bulletin No. 700:
    - First-trimester ultrasound (<=13 6/7 weeks) re-dates if
      discrepancy from LMP-based EDD is > 7 days
    - If LMP is uncertain, ultrasound dating is used regardless
    - Second-trimester ultrasound (13 6/7 to 27 6/7 weeks) re-dates if
      discrepancy is > 14 days
    """
    dating_method = "lmp"
    reason = ""
    best_edd = None
    best_effective_lmp = None

    # If no ultrasound data, use LMP
    if not ultrasound_data:
        if lmp:
            dating_method = "lmp"
            reason = "No dating ultrasound data available; using LMP-based dating."
            cycle_adjustment = cycle_length - 28
            best_effective_lmp = lmp + timedelta(days=cycle_adjustment) if cycle_adjustment != 0 else lmp
            best_edd = best_effective_lmp + timedelta(days=280)
        else:
            dating_method = "unknown"
            reason = "No LMP or ultrasound data available for dating."
        return dating_method, reason, best_edd, best_effective_lmp

    # If no LMP, use ultrasound
    if not lmp:
        dating_method = "ultrasound"
        reason = "No LMP available; using ultrasound-based dating."
        best_edd = ultrasound_data["us_final_edd"]
        best_effective_lmp = ultrasound_data["us_effective_lmp"]
        return dating_method, reason, best_edd, best_effective_lmp

    # Both LMP and ultrasound available
    cycle_adjustment = cycle_length - 28
    lmp_edd_adjusted = lmp + timedelta(days=280 + cycle_adjustment)
    lmp_edd = lmp_edd_adjusted  # Use adjusted for comparison

    us_edd = ultrasound_data["us_final_edd"]
    discrepancy = abs((us_edd - lmp_edd).days)

    if cycles_irregular:
        # Irregular cycles -> LMP unreliable -> use ultrasound
        dating_method = "ultrasound"
        reason = (f"LMP unreliable due to irregular cycles; "
                  f"using ultrasound dating. "
                  f"(LMP-based EDD: {lmp_edd.strftime('%Y-%m-%d')}, "
                  f"US-based EDD: {us_edd.strftime('%Y-%m-%d')}, "
                  f"discrepancy: {discrepancy} days)")
        best_edd = us_edd
        best_effective_lmp = ultrasound_data["us_effective_lmp"]
    elif ultrasound_data["is_first_trimester"]:
        if discrepancy > 7:
            dating_method = "ultrasound"
            reason = (f"First-trimester US differs from LMP-based EDD by >7 days "
                      f"({discrepancy} days); using ultrasound dating per ACOG guidelines. "
                      f"(LMP EDD: {lmp_edd.strftime('%Y-%m-%d')}, US EDD: {us_edd.strftime('%Y-%m-%d')})")
            best_edd = us_edd
            best_effective_lmp = ultrasound_data["us_effective_lmp"]
        else:
            dating_method = "lmp"
            reason = (f"First-trimester US within 7 days of LMP-based EDD "
                      f"({discrepancy} days); LMP confirmed by US, using LMP-based dating per ACOG guidelines. "
                      f"(LMP EDD: {lmp_edd.strftime('%Y-%m-%d')}, US EDD: {us_edd.strftime('%Y-%m-%d')})")
            best_edd = lmp_edd
            best_effective_lmp = lmp + timedelta(days=cycle_adjustment) if cycle_adjustment != 0 else lmp
    else:
        # Second trimester ultrasound
        if discrepancy > 14:
            dating_method = "ultrasound"
            reason = (f"Second-trimester US differs from LMP-based EDD by >14 days; "
                      f"using ultrasound dating per ACOG guidelines.")
            best_edd = us_edd
            best_effective_lmp = ultrasound_data["us_effective_lmp"]
        else:
            dating_method = "lmp"
            reason = (f"Second-trimester US within 14 days of LMP-based EDD; "
                      f"using LMP-based dating.")
            best_edd = lmp_edd
            best_effective_lmp = lmp + timedelta(days=cycle_adjustment) if cycle_adjustment != 0 else lmp

    return dating_method, reason, best_edd, best_effective_lmp


async def main(patient_id: str, lmp_override: str = None,
               cycle_length_override: int = None,
               reference_date_override: str = None,
               us_date_override: str = None,
               us_ga_override: str = None):
    """Main function to calculate pregnancy due dates for a patient."""
    # Step 1: Get patient data from EHR
    patient_data = await get_patient_data(patient_id)

    # Use override values if provided, otherwise use EHR values
    if lmp_override:
        lmp = datetime.strptime(lmp_override, "%Y-%m-%d")
    else:
        lmp = patient_data["lmp"]

    if cycle_length_override is not None:
        cycle_length = cycle_length_override
    else:
        cycle_length = patient_data["cycle_length"]

    cycles_irregular = patient_data["cycles_irregular"]

    if reference_date_override:
        reference_date = datetime.strptime(reference_date_override, "%Y-%m-%d")
    else:
        reference_date = patient_data["reference_date"]

    ultrasound_data = patient_data["ultrasound_data"]

    # If user provided ultrasound dating data via CLI, use it (overrides EHR)
    if us_date_override and us_ga_override:
        us_date = datetime.strptime(us_date_override, "%Y-%m-%d")
        us_weeks, us_days = parse_gestational_age_text(us_ga_override)
        if us_weeks is not None:
            ultrasound_data = build_ultrasound_data(us_date, us_weeks, us_days)
            ultrasound_data["exam_item_name"] = "User-provided dating ultrasound"

    # Step 2: Determine best dating method per ACOG guidelines
    dating_method, dating_reason, best_edd, best_effective_lmp = determine_best_dating(
        lmp, cycle_length, cycles_irregular, ultrasound_data
    )

    # Step 3: Calculate LMP-based EDD (if LMP available)
    lmp_results = None
    if lmp:
        edd_results = calculate_edd_from_lmp(lmp, cycle_length)
        ga_lmp_results = calculate_gestational_age(
            lmp + timedelta(days=cycle_length - 28), reference_date
        )
        lmp_results = {
            "lmp": lmp.strftime("%Y-%m-%d"),
            "cycle_length": cycle_length,
            "edd_standard_28day": edd_results["edd_standard"].strftime("%Y-%m-%d"),
            "edd_adjusted": edd_results["edd_adjusted"].strftime("%Y-%m-%d"),
            "cycle_adjustment_days": edd_results["cycle_adjustment_days"],
            "adjusted_lmp": (lmp + timedelta(days=cycle_length - 28)).strftime("%Y-%m-%d"),
            "gestational_age_days": ga_lmp_results["total_days"],
            "gestational_age_weeks_days": ga_lmp_results["formatted"],
        }

    # Step 4: Calculate ultrasound-based results (if available)
    us_results = None
    if ultrasound_data:
        us_ga = calculate_gestational_age(ultrasound_data["us_effective_lmp"], reference_date)
        us_results = {
            "us_date": ultrasound_data["us_date"].strftime("%Y-%m-%d"),
            "us_ga_at_exam": f"{ultrasound_data['us_weeks']}w{ultrasound_data['us_days']}d",
            "us_effective_lmp": ultrasound_data["us_effective_lmp"].strftime("%Y-%m-%d"),
            "us_calculated_edd": ultrasound_data["us_calculated_edd"].strftime("%Y-%m-%d"),
            "us_reported_edd": ultrasound_data["us_reported_edd"].strftime("%Y-%m-%d") if ultrasound_data["us_reported_edd"] else None,
            "us_final_edd": ultrasound_data["us_final_edd"].strftime("%Y-%m-%d"),
            "is_first_trimester": ultrasound_data["is_first_trimester"],
            "gestational_age_days": us_ga["total_days"],
            "gestational_age_weeks_days": us_ga["formatted"],
        }

    # Step 5: Calculate final gestational age using best dating
    if best_effective_lmp and best_edd:
        final_ga = calculate_gestational_age(best_effective_lmp, reference_date)
        final_results = {
            "dating_method": dating_method,
            "dating_reason": dating_reason,
            "effective_lmp": best_effective_lmp.strftime("%Y-%m-%d"),
            "edd": best_edd.strftime("%Y-%m-%d"),
            "gestational_age_days": final_ga["total_days"],
            "gestational_age_weeks_days": final_ga["formatted"],
            "gestational_age_weeks": final_ga["weeks"],
            "gestational_age_remaining_days": final_ga["remaining_days"],
        }
    else:
        final_results = {
            "dating_method": "unknown",
            "dating_reason": dating_reason,
            "effective_lmp": None,
            "edd": None,
            "gestational_age_days": None,
            "gestational_age_weeks_days": None,
            "gestational_age_weeks": None,
            "gestational_age_remaining_days": None,
        }

    # Step 6: Format and display results
    print("=" * 70)
    print("Pregnancy Due Dates Calculator Results")
    print("=" * 70)
    print(f"Patient ID:                {patient_id}")
    print(f"Reference Date:            {reference_date.strftime('%Y-%m-%d')}")
    print()

    if lmp_results:
        print("--- LMP-Based Dating ---")
        print(f"Last Menstrual Period:     {lmp_results['lmp']}")
        print(f"Cycle Length:              {lmp_results['cycle_length']} days")
        print(f"Cycle Adjustment:          +{lmp_results['cycle_adjustment_days']} days")
        print(f"Adjusted LMP:              {lmp_results['adjusted_lmp']}")
        print(f"EDD (standard 28-day):     {lmp_results['edd_standard_28day']}")
        print(f"EDD (adjusted):            {lmp_results['edd_adjusted']}")
        print(f"GA by LMP:                 {lmp_results['gestational_age_weeks_days']} ({lmp_results['gestational_age_days']} days)")
        print()

    if us_results:
        print("--- Ultrasound-Based Dating ---")
        print(f"US Date:                   {us_results['us_date']}")
        print(f"GA at US:                  {us_results['us_ga_at_exam']}")
        print(f"First Trimester:           {us_results['is_first_trimester']}")
        print(f"Effective LMP (from US):   {us_results['us_effective_lmp']}")
        print(f"US Calculated EDD:         {us_results['us_calculated_edd']}")
        if us_results['us_reported_edd']:
            print(f"US Reported EDD:           {us_results['us_reported_edd']}")
        print(f"US Final EDD:              {us_results['us_final_edd']}")
        print(f"GA by US:                  {us_results['gestational_age_weeks_days']} ({us_results['gestational_age_days']} days)")
        print()

    print("=" * 70)
    print("FINAL DATING (ACOG Guidelines)")
    print("=" * 70)
    print(f"Dating Method:             {final_results['dating_method'].upper()}")
    print(f"Reason:                    {final_results['dating_reason']}")
    print(f"Effective LMP:             {final_results['effective_lmp']}")
    print(f"EDD:                       {final_results['edd']}")
    print(f"Gestational Age:           {final_results['gestational_age_weeks_days']} ({final_results['gestational_age_days']} days)")
    print(f"                           ({final_results['gestational_age_weeks']} weeks and {final_results['gestational_age_remaining_days']} days)")
    print("=" * 70)

    # Also output JSON for programmatic use
    results = {
        "patient_id": patient_id,
        "reference_date": reference_date.strftime("%Y-%m-%d"),
        "lmp_dating": lmp_results,
        "ultrasound_dating": us_results,
        "final_dating": final_results,
    }

    print("\nJSON Output:")
    print(json.dumps(results, indent=2))

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pregnancy Due Dates Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--lmp", type=str, required=False, default=None, help="Last menstrual period date (YYYY-MM-DD), overrides EHR")
    parser.add_argument("--cycle_length", type=int, required=False, default=None, help="Menstrual cycle length in days, overrides EHR")
    parser.add_argument("--reference_date", type=str, required=False, default=None, help="Reference date for gestational age calculation (YYYY-MM-DD)")
    parser.add_argument("--us_date", type=str, required=False, default=None, help="Ultrasound date (YYYY-MM-DD), provides dating US not in EHR")
    parser.add_argument("--us_ga", type=str, required=False, default=None, help="Gestational age at ultrasound (e.g., '11w2d' or '11 weeks 2 days')")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id, lmp_override=args.lmp, cycle_length_override=args.cycle_length,
                     reference_date_override=args.reference_date,
                     us_date_override=args.us_date, us_ga_override=args.us_ga))
