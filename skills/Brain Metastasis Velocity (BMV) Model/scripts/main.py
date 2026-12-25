#!/usr/bin/env python3
"""
Brain Metastasis Velocity (BMV) Model Calculator

Calculates the rate of distant brain failure (new brain metastases per year)
after stereotactic radiosurgery (SRS) for brain metastases.

BMV = Number of new brain metastases / Time interval (years) since initial SRS

Risk Categories:
  - Low: BMV < 4 (favorable; localized therapy appropriate)
  - Intermediate: BMV 4-13 (moderate; focal therapy with close surveillance)
  - High: BMV > 13 (poor; increased risk of needing WBRT)
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of row dicts."""
    rows = []
    if result is None:
        return rows

    obj = result
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except (json.JSONDecodeError, TypeError):
            return rows

    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict) and "result" in item and "sql_id" in item:
                inner = item["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        continue
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, dict):
                    rows.append(inner)
            elif isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        rows.append(item)
                        continue
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, dict):
                    rows.append(inner)
                else:
                    rows.append(item)
            else:
                rows.append(item)
    elif isinstance(obj, dict):
        if "result" in obj and ("sql_id" in obj or isinstance(obj["result"], (list, str))):
            inner = obj["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    rows.append(obj)
                    return rows
            if isinstance(inner, list):
                rows.extend(inner)
            elif isinstance(inner, dict):
                rows.append(inner)
            else:
                rows.append(obj)
        else:
            rows.append(obj)

    return rows


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for brain imaging and SRS-related data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports for brain imaging findings
    exam_query = f"""
    SELECT
        report_id, exam_item_name, exam_site, exam_findings,
        exam_conclusion, medical_history, summary_note,
        radiology_note, intact_exam_report, exam_time, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (LOWER(exam_site) LIKE '%brain%'
           OR LOWER(exam_item_name) LIKE '%brain%'
           OR LOWER(exam_findings) LIKE '%brain%'
           OR LOWER(exam_findings) LIKE '%metastas%'
           OR LOWER(exam_conclusion) LIKE '%brain%'
           OR LOWER(exam_conclusion) LIKE '%metastas%'
           OR LOWER(medical_history) LIKE '%radiosurgery%'
           OR LOWER(medical_history) LIKE '%srs%'
           OR LOWER(intact_exam_report) LIKE '%radiosurgery%'
           OR LOWER(intact_exam_report) LIKE '%srs%')
      AND is_valid IS NOT FALSE
    ORDER BY exam_time DESC;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )
    exam_rows = parse_mcp_result(result)

    # Query diagnostic records for brain metastasis diagnoses
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_code, diagnosis_source, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (LOWER(diagnosis_name) LIKE '%brain%'
           OR LOWER(diagnosis_name) LIKE '%metastas%'
           OR LOWER(diagnosis_code) LIKE 'C79.3%')
      AND is_valid IS NOT FALSE
    ORDER BY diagnosis_time DESC;
    """

    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )
    diag_rows = parse_mcp_result(result2)

    # Query admission records for SRS timing and clinical narrative
    admit_query = f"""
    SELECT visit_id, admission_time, document_content, past_medical_history,
           present_illness, accessory_examination, chief_complaints
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY admission_time DESC;
    """

    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )
    admit_rows = parse_mcp_result(result3)

    # Query order_inpatient for SRS/radiosurgery procedure dates
    order_query = f"""
    SELECT order_name, procedure_name, order_type,
           order_begin_time, execution_time, submit_time
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND (LOWER(order_name) LIKE '%radio%'
           OR LOWER(order_name) LIKE '%srs%'
           OR LOWER(order_name) LIKE '%stereotactic%'
           OR LOWER(procedure_name) LIKE '%radio%'
           OR LOWER(procedure_name) LIKE '%srs%'
           OR LOWER(procedure_name) LIKE '%stereotactic%')
      AND is_valid IS NOT FALSE
    ORDER BY order_begin_time DESC;
    """

    result4 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": order_query}
    )
    order_rows = parse_mcp_result(result4)

    await manager.cleanup()

    return {
        "exams": exam_rows,
        "diagnoses": diag_rows,
        "admissions": admit_rows,
        "srs_orders": order_rows,
    }


def _extract_time_from_text(all_text: str, time_interval_years, srs_reference) -> tuple:
    """Extract SRS timing references from combined text."""
    srs_time_patterns = [
        # "radiosurgery ... X months ago"
        r'radiosurgery[^.]*?~?(\d+(?:\.\d+)?)\s+months?\s+ago',
        # "X months ago" near radiosurgery/SRS
        r'~?(\d+(?:\.\d+)?)\s+months?\s+ago[^.]*(?:radiosurgery|srs)',
        # "prior SRS/treatment ... X months"
        r'prior\s+(?:study|treatment|srs|radiosurgery)[^.]*?~?(\d+(?:\.\d+)?)\s+months?',
        # "comparison ... X months"
        r'comparison[^.]*?~?(\d+(?:\.\d+)?)\s+months?',
        # "radiosurgery ~X months"
        r'radiosurgery\s+~?(\d+(?:\.\d+)?)\s+months?',
        # General: prior treatment with months
        r'prior\s+\w+\s+(?:mri|scan|study|treatment)[^.]*?~?(\d+(?:\.\d+)?)\s+months?',
        # "approximately X-Y months ago" range format
        r'(?:approximately|approx\.?|~)\s*(\d+(?:\.\d+)?)\s*[\u2013\-]\s*(\d+(?:\.\d+)?)\s+months?\s+ago',
        # "X-Y months ago" range format
        r'(\d+(?:\.\d+)?)\s*[\u2013\-]\s*(\d+(?:\.\d+)?)\s+months?\s+ago',
        # "therapy ... X months ago"
        r'therapy[^.]*?~?(\d+(?:\.\d+)?)\s+months?\s+ago',
        # "radiosurgery ... X weeks ago"
        r'radiosurgery[^.]*?~?(\d+(?:\.\d+)?)\s+weeks?\s+ago',
        # "radiosurgery ... X years ago"
        r'radiosurgery[^.]*?~?(\d+(?:\.\d+)?)\s+years?\s+ago',
        # "treated X months/weeks/years ago"
        r'treated[^.]*?~?(\d+(?:\.\d+)?)\s+(months?|weeks?|years?)\s+ago',
        # "previously treated ... X months/years prior"
        r'previously\s+treated[^.]*?~?(\d+(?:\.\d+)?)\s+(months?|weeks?|years?)\s+(?:ago|prior)',
        # SRS with a date: "SRS in January 2024"
        r'(?:radiosurgery|srs)[^.]*?(?:in|on)\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{4})',
        # SRS with year only: "SRS in 2023"
        r'(?:radiosurgery|srs)[^.]*?(?:in|on)\s+(\d{4})',
        # "several weeks/months" - approximate temporal indicators near SRS
        r'(?:radiosurgery|srs|lesions?\s+treated)[^.]*?(?:several|few)\s+(weeks|months|years)\s+(?:ago|prior|before)',
        # "weeks/months of [symptom]" indicating time since SRS
        r'(?:over|during\s+the\s+past|for)\s+(?:the\s+)?(?:past\s+)?(several|few)?\s*~?(\d+(?:\.\d+)?)\s+(weeks|months|years)',
        # "no [event] in past X months" - provides minimum bound for SRS interval
        r'no\s+\w+\s+in\s+past\s+(\d+(?:\.\d+)?)\s+(months?|weeks?|years?)',
    ]

    for pattern in srs_time_patterns:
        match = re.search(pattern, all_text)
        if match and time_interval_years is None:
            group1 = match.group(1)
            # Named month pattern
            if group1.lower() in ['january','february','march','april','may','june',
                                    'july','august','september','october','november','december']:
                month_map = {'january':1,'february':2,'march':3,'april':4,'may':5,'june':6,
                             'july':7,'august':8,'september':9,'october':10,'november':11,'december':12}
                month_num = month_map[group1.lower()]
                year = int(match.group(2))
                try:
                    srs_date = datetime(year, month_num, 1)
                    now = datetime.now()
                    delta_days = (now - srs_date).days
                    if 0 < delta_days <= 3650:
                        time_interval_years = delta_days / 365.25
                        srs_reference = f"SRS date {group1.capitalize()} {year} (from clinical notes)"
                except ValueError:
                    pass
                break
            # "several weeks/months/years" - use approx values
            elif group1.lower() in ['weeks', 'months', 'years']:
                # "several" ~= 3-4; use 3.5 as approximation
                approx_val = 3.5
                if group1.lower() == 'weeks':
                    time_interval_years = (approx_val * 7) / 365.25
                    srs_reference = f"~{approx_val:.1f} weeks (approximate, from clinical notes)"
                elif group1.lower() == 'months':
                    time_interval_years = approx_val / 12.0
                    srs_reference = f"~{approx_val:.1f} months (approximate, from clinical notes)"
                else:
                    time_interval_years = approx_val
                    srs_reference = f"~{approx_val:.1f} years (approximate, from clinical notes)"
                break
            elif group1.lower() in ['several', 'few']:
                # e.g., "several weeks/months"
                group2 = match.group(2) if match.lastindex >= 2 else 'months'
                approx_val = 3.5  # "several" ~= 3-4
                if isinstance(group2, str) and 'week' in group2.lower():
                    time_interval_years = (approx_val * 7) / 365.25
                    srs_reference = f"~{approx_val:.1f} weeks (approximate, from clinical notes)"
                elif isinstance(group2, str) and 'year' in group2.lower():
                    time_interval_years = approx_val
                    srs_reference = f"~{approx_val:.1f} years (approximate, from clinical notes)"
                elif isinstance(group2, str) and 'month' in group2.lower():
                    time_interval_years = approx_val / 12.0
                    srs_reference = f"~{approx_val:.1f} months (approximate, from clinical notes)"
                else:
                    # Try numeric group2
                    try:
                        num_val = float(group2)
                        time_interval_years = num_val / 12.0
                        srs_reference = f"~{num_val} months (from clinical notes)"
                    except (ValueError, TypeError):
                        pass
                break
            elif group1.isdigit() and len(group1) == 4:
                # Year-only format
                year = int(group1)
                now = datetime.now()
                delta_days = (now - datetime(year, 1, 1)).days
                if 0 < delta_days <= 3650:
                    time_interval_years = delta_days / 365.25
                    srs_reference = f"SRS in {year} (from clinical notes)"
                break
            else:
                try:
                    num_val = float(group1)
                except (ValueError, TypeError):
                    continue

                # Check if next group is a time unit (weeks/years)
                if match.lastindex >= 2:
                    unit = match.group(2).lower() if isinstance(match.group(2), str) else ''
                    if 'week' in unit:
                        time_interval_years = (num_val * 7) / 365.25
                        srs_reference = f"{num_val} weeks (from clinical notes)"
                        break
                    elif 'year' in unit:
                        time_interval_years = num_val
                        srs_reference = f"{num_val} years (from clinical notes)"
                        break

                if num_val > 0 and num_val <= 120:
                    time_interval_years = num_val / 12.0
                    srs_reference = f"{num_val} months (from clinical notes)"
                    break

    return time_interval_years, srs_reference


def extract_bmv_inputs(exam_data: list, diag_data: list,
                       admit_data: list = None, srs_orders: list = None) -> dict:
    """
    Extract BMV calculation inputs from EHR data.

    Seeks:
    - Number of new brain metastases since initial SRS
    - Time interval between initial SRS and new lesion detection
    """
    new_metastases = None
    time_interval_years = None
    srs_reference = None

    word_to_num = {
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
        'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10
    }

    # --- Pass 1: Search examination reports ---
    for exam in exam_data:
        findings = (exam.get("exam_findings") or "").lower()
        conclusion = (exam.get("exam_conclusion") or "").lower()
        summary = (exam.get("summary_note") or "").lower()
        med_hist = (exam.get("medical_history") or "").lower()
        full_report = (exam.get("intact_exam_report") or "").lower()
        radiology_note = (exam.get("radiology_note") or "").lower()

        all_text = f"{findings} {conclusion} {summary} {med_hist} {full_report} {radiology_note}"

        # Look for number of new metastases
        new_lesion_patterns = [
            r'(\d+)\s+new\s+.*?(?:lesion|metasta|intracranial)',
            r'(one|two|three|four|five|six|seven|eight|nine|ten)\s+new\s+.*?(?:lesion|metasta|intracranial)',
            r'new\s+(?:\w+\s+)?(?:lesion|metasta)',
            r'(\d+)\s+new\s+.*since',
            r'(one|two|three|four|five|six|seven|eight|nine|ten)\s+new\s+.*since',
        ]

        for pattern in new_lesion_patterns:
            match = re.search(pattern, all_text)
            if match and new_metastases is None:
                group1 = match.group(1) if match.lastindex and match.lastindex >= 1 else None
                if group1 and group1.isdigit():
                    new_metastases = int(group1)
                elif group1 and group1.lower() in word_to_num:
                    new_metastases = word_to_num[group1.lower()]
                else:
                    new_metastases = 1
                break

        # Look for SRS timing references
        time_interval_years, srs_reference = _extract_time_from_text(
            all_text, time_interval_years, srs_reference)

    # --- Pass 2: Search admission records ---
    if admit_data:
        for admit in admit_data:
            doc_content = (admit.get("document_content") or "").lower()
            past_hist = (admit.get("past_medical_history") or "").lower()
            present_illness = (admit.get("present_illness") or "").lower()
            accessory = (admit.get("accessory_examination") or "").lower()
            chief = (admit.get("chief_complaints") or "").lower()

            admit_text = f"{doc_content} {past_hist} {present_illness} {accessory} {chief}"

            # Extract time interval from admission notes
            time_interval_years, srs_reference = _extract_time_from_text(
                admit_text, time_interval_years, srs_reference)

            # If still no time interval but document mentions SRS/radiosurgery,
            # search for general temporal expressions in the full document
            if time_interval_years is None and ('radiosurgery' in admit_text or 'srs' in admit_text):
                # Look for "over/past X weeks/months" as a proxy for interval
                general_time_patterns = [
                    # "over several weeks/months"
                    r'over\s+(?:the\s+)?(?:past\s+)?(several|few)\s+(weeks|months|years)',
                    # "past X weeks/months"
                    r'(?:over\s+the\s+)?(?:past\s+)(several|few)\s+(weeks|months|years)',
                    # "X weeks/months of [symptom/treatment]"
                    r'(\d+(?:\.\d+)?)\s+(weeks|months|years)\s+of',
                    # "for X weeks/months"
                    r'for\s+(\d+(?:\.\d+)?)\s+(weeks|months|years)',
                    # "within X weeks/months"
                    r'within\s+(\d+(?:\.\d+)?)\s+(weeks|months|years)',
                ]
                for pattern in general_time_patterns:
                    match = re.search(pattern, admit_text)
                    if match and time_interval_years is None:
                        group1 = match.group(1)
                        group2 = match.group(2).lower() if match.lastindex >= 2 else 'months'
                        if group1.lower() in ['several', 'few']:
                            approx_val = 3.5  # "several" ~= 3-4
                            unit = group2.lower()
                        else:
                            try:
                                approx_val = float(group1)
                                unit = group2.lower()
                            except (ValueError, TypeError):
                                continue

                        if 'week' in unit:
                            time_interval_years = (approx_val * 7) / 365.25
                            srs_reference = f"~{approx_val:.1f} weeks (approximate; inferred from symptom duration near SRS mention)"
                        elif 'year' in unit:
                            time_interval_years = approx_val
                            srs_reference = f"~{approx_val:.1f} years (approximate; inferred from clinical narrative near SRS mention)"
                        else:  # months
                            time_interval_years = approx_val / 12.0
                            srs_reference = f"~{approx_val:.1f} months (approximate; inferred from clinical narrative near SRS mention)"
                        break

            # Also look for new metastases count if not found yet
            if new_metastases is None:
                new_lesion_patterns = [
                    r'(\d+)\s+new\s+.*?(?:lesion|metasta|intracranial)',
                    r'(one|two|three|four|five|six|seven|eight|nine|ten)\s+new\s+.*?(?:lesion|metasta|intracranial)',
                    r'new\s+(?:\w+\s+)?(?:lesion|metasta)',
                ]
                for pattern in new_lesion_patterns:
                    match = re.search(pattern, admit_text)
                    if match and new_metastases is None:
                        group1 = match.group(1) if match.lastindex and match.lastindex >= 1 else None
                        if group1 and group1.isdigit():
                            new_metastases = int(group1)
                        elif group1 and group1.lower() in word_to_num:
                            new_metastases = word_to_num[group1.lower()]
                        else:
                            new_metastases = 1
                        break

    # --- Pass 3: Check SRS order dates ---
    if srs_orders and time_interval_years is None:
        for order in srs_orders:
            order_begin = order.get("order_begin_time")
            execution = order.get("execution_time")
            submit = order.get("submit_time")
            srs_date = order_begin or execution or submit
            if srs_date:
                if isinstance(srs_date, str):
                    srs_date = datetime.fromisoformat(srs_date.replace("Z", "+00:00"))
                now = datetime.now()
                delta_days = (now - srs_date).days
                if 0 < delta_days <= 3650:
                    time_interval_years = delta_days / 365.25
                    srs_reference = f"{delta_days} days (from SRS order date)"
                    break

    # --- Pass 4: Try to infer from exam dates ---
    if new_metastases is not None and time_interval_years is None:
        brain_exams = []
        for exam in exam_data:
            site = (exam.get("exam_site") or "").lower()
            item = (exam.get("exam_item_name") or "").lower()
            if "brain" in site or "brain" in item:
                exam_time = exam.get("exam_time")
                if exam_time:
                    brain_exams.append(exam_time)

        if len(brain_exams) >= 2:
            earliest = min(brain_exams)
            latest = max(brain_exams)
            if isinstance(earliest, str):
                earliest = datetime.fromisoformat(earliest.replace("Z", "+00:00"))
            if isinstance(latest, str):
                latest = datetime.fromisoformat(latest.replace("Z", "+00:00"))
            delta_days = (latest - earliest).days
            time_interval_years = delta_days / 365.25
            srs_reference = f"{delta_days} days (inferred from exam dates)"

    # Default
    if new_metastases is None:
        new_metastases = 0

    return {
        "new_metastases": new_metastases,
        "time_interval_years": time_interval_years,
        "srs_reference": srs_reference
    }


def calculate_bmv(new_metastases: int, time_interval_years: float) -> dict:
    """Calculate Brain Metastasis Velocity and risk category."""
    if time_interval_years is None or time_interval_years <= 0:
        return {
            "error": "Cannot calculate BMV: time interval since initial SRS is unknown or zero.",
            "bmv_score": None,
            "risk_category": "Unknown"
        }

    bmv_score = new_metastases / time_interval_years

    if bmv_score < 4:
        risk_category = "Low (BMV < 4)"
        clinical_implication = (
            "Favorable prognosis. Localized therapy (e.g., repeat SRS) is most appropriate. "
            "Median OS ~17.7 months; 1-year freedom from WBRT ~79%."
        )
    elif bmv_score <= 13:
        risk_category = "Intermediate (BMV 4-13)"
        clinical_implication = (
            "Moderate prognosis. Consider focal therapy with close surveillance. "
            "Median OS ~8.8 months; 1-year freedom from WBRT ~48%."
        )
    else:
        risk_category = "High (BMV > 13)"
        clinical_implication = (
            "Poor prognosis. Increased risk of needing WBRT. Counsel about likely need for "
            "additional therapies. Median OS ~4.2 months; 1-year freedom from WBRT ~14%."
        )

    return {
        "bmv_score": round(bmv_score, 2),
        "new_metastases": new_metastases,
        "time_interval_years": round(time_interval_years, 4),
        "risk_category": risk_category,
        "clinical_implication": clinical_implication
    }


async def main(patient_id: str):
    """Main function to calculate BMV for a given patient."""
    print(f"=" * 60)
    print(f"Brain Metastasis Velocity (BMV) Model Calculator")
    print(f"=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    # Step 1: Query EHR for relevant data
    print("[1] Querying EHR for brain imaging and SRS data...")
    data = await query_patient_data(patient_id)
    exam_data = data.get("exams", [])
    diag_data = data.get("diagnoses", [])
    admit_data = data.get("admissions", [])
    srs_orders = data.get("srs_orders", [])

    print(f"    Found {len(exam_data)} relevant brain imaging report(s)")
    print(f"    Found {len(diag_data)} relevant brain metastasis diagnosis record(s)")
    print(f"    Found {len(admit_data)} admission record(s)")
    print(f"    Found {len(srs_orders)} SRS-related order(s)")
    print()

    # Step 2: Extract BMV inputs from clinical text
    print("[2] Extracting BMV inputs from clinical reports...")
    inputs = extract_bmv_inputs(exam_data, diag_data, admit_data, srs_orders)

    new_met = inputs["new_metastases"]
    time_yrs = inputs["time_interval_years"]
    srs_ref = inputs["srs_reference"]

    print(f"    New brain metastases since initial SRS: {new_met}")
    if srs_ref:
        print(f"    SRS timing reference: {srs_ref}")
    if time_yrs is not None:
        print(f"    Time interval since initial SRS: {time_yrs:.4f} years ({time_yrs * 12:.1f} months)")
    else:
        print(f"    Time interval since initial SRS: NOT FOUND")
    print()

    # Step 3: Calculate BMV
    print("[3] Calculating Brain Metastasis Velocity...")
    result = calculate_bmv(new_met, time_yrs)

    if result.get("error"):
        print(f"    ERROR: {result['error']}")
    else:
        print(f"    BMV Score: {result['bmv_score']}")
        print(f"    Risk Category: {result['risk_category']}")
        print(f"    Clinical Implication: {result['clinical_implication']}")
    print()

    # Step 4: Output summary
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Formula: BMV = New Metastases / Time (years)")
    print(f"         BMV = {new_met} / {time_yrs if time_yrs else 'N/A'}")
    if result.get("bmv_score") is not None:
        print(f"Result: BMV = {result['bmv_score']}")
        print(f"Risk Category: {result['risk_category']}")
        if srs_ref and ('approximate' in (srs_ref or '').lower() or 'clinical notes' in (srs_ref or '').lower() or 'inferred' in (srs_ref or '').lower()):
            print()
            print("CLINICAL CAVEAT:")
            print("  The time interval used is approximate and derived from symptom duration")
            print("  or clinical narrative, not from an explicitly documented SRS date.")
            print("  The BMV model requires the time from initial SRS to new lesion detection.")
            print("  If the actual SRS-to-detection interval is longer than estimated,")
            print("  the true BMV would be LOWER (more favorable).")
            print("  Recommend verifying SRS date from treatment records before final")
            print("  management decisions.")
    else:
        print(f"Result: Unable to calculate BMV")
    print("=" * 60)

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Brain Metastasis Velocity (BMV) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate BMV for"
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
