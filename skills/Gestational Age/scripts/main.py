#!/usr/bin/env python3
"""
Gestational Age Calculator

Calculates current gestational age for pregnant patients based on reconciled EDD
and visit date. Also supports neonatal gestational age at birth calculation
with corrected age for prematurity assessment.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
from datetime import date, datetime, timedelta

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the SQL result from MCP manager into a list of row dicts."""
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except (json.JSONDecodeError, ValueError):
            return []
    else:
        data = raw_result

    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, str):
                try:
                    rows = json.loads(rows)
                except (json.JSONDecodeError, ValueError):
                    return []
            return rows if isinstance(rows, list) else []
        return data
    elif isinstance(data, dict) and "result" in data:
        rows = data["result"]
        if isinstance(rows, str):
            try:
                rows = json.loads(rows)
            except (json.JSONDecodeError, ValueError):
                return []
        return rows if isinstance(rows, list) else []
    return []


def extract_edd_from_text(text: str) -> date:
    """Extract EDD from clinical text."""
    if not text:
        return None

    edd_patterns = [
        # YYYY-MM-DD or YYYY/MM/DD after EDD keyword with flexible separator
        r'(?:EDD|estimated due date|expected due date|due date|reconciled EDD|reconciled due date)[:\s)]+(\d{4}[-/]\d{1,2}[-/]\d{1,2})',
        # MM/DD/YYYY after EDD keyword with flexible separator
        r'(?:EDD|estimated due date|expected due date|due date|reconciled EDD|reconciled due date)[:\s)]+(\d{1,2}[-/]\d{1,2}[-/]\d{4})',
        # EDD assigned/confirmed/set YYYY-MM-DD
        r'(?:EDD|estimated due date|expected due date|due date)[:\s]+(?:assigned|confirmed|set|determined|calculated)[:\s]+(\d{4}[-/]\d{1,2}[-/]\d{1,2})',
        r'(?:EDD|estimated due date|expected due date|due date)[:\s]+(?:assigned|confirmed|set|determined|calculated)[:\s]+(\d{1,2}[-/]\d{1,2}[-/]\d{4})',
        # Month DD, YYYY after EDD keyword
        r'(?:EDD|estimated due date|expected due date|due date|reconciled EDD)[:\s)]+(\w+ \d{1,2},? \d{4})',
        r'Reported expected due date (\d{4}[-/]\d{1,2}[-/]\d{1,2})',
        r'\(EDD\s+(\d{4}[-/]\d{1,2}[-/]\d{1,2})\)',
        r'due date of (\d{4}[-/]\d{1,2}[-/]\d{1,2})',
    ]
    for pattern in edd_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            edd_str = match.group(1)
            for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%m-%d-%Y",
                        "%B %d, %Y", "%B %d %Y"]:
                try:
                    return datetime.strptime(edd_str, fmt).date()
                except ValueError:
                    continue
    return None


def extract_gestational_age_from_text(text: str) -> int:
    """Extract gestational age in weeks from clinical text."""
    if not text:
        return None

    # Pattern: "XXwYd" or "XX weeks Y days" or "XX+Y"
    ga_match = re.search(r'(\d+)w(\d+)d', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1)) + int(ga_match.group(2)) / 7.0

    ga_match = re.search(r'(\d+)\s*weeks?\s*[+\s]\s*(\d+)\s*days?', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1)) + int(ga_match.group(2)) / 7.0
    
    ga_match = re.search(r'(\d+)\+(\d+)\s*weeks?', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1)) + int(ga_match.group(2)) / 7.0

    # Pattern: "born at XX+Y weeks" or "XX+Y weeks gestation"
    ga_match = re.search(r'(?:born at |preterm birth at |delivered at |premature birth at )?(\d+)\+(\d+)\s*weeks', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1))

    # Pattern: "XX weeks' gestation" or "XX weeks gestation"
    ga_match = re.search(r'(\d+)\s*weeks?\s*[\'\u2019\u2018]?(?:s)?\s*(?:gestation|gestational)', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1))

    # Pattern: "prematurity (XX weeks)"
    ga_match = re.search(r'prematur\w+\s*\(?(\d+)\s*weeks?\)?', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1))

    # Pattern: (XX weeks) near prematurity
    ga_match = re.search(r'(?:preterm|prematur\w+).{0,30}?(\d+)\s*weeks?', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1))

    # Pattern: "(XX weeks)" standalone
    ga_match = re.search(r'\((\d+)\s*weeks?\)', text, re.IGNORECASE)
    if ga_match:
        return int(ga_match.group(1))

    return None


def classify_gestational_age(ga_weeks: float) -> str:
    """Classify gestational age for pregnant patients."""
    if ga_weeks < 24:
        return "Previable"
    elif ga_weeks < 28:
        return "Extremely preterm"
    elif ga_weeks < 32:
        return "Very preterm"
    elif ga_weeks < 34:
        return "Moderately preterm"
    elif ga_weeks < 37:
        return "Late preterm"
    elif ga_weeks < 39:
        return "Early term"
    elif ga_weeks < 41:
        return "Full term"
    elif ga_weeks < 42:
        return "Late term"
    else:
        return "Post term"


def classify_prematurity(ga_weeks: float) -> str:
    """Classify prematurity for neonatal patients."""
    if ga_weeks < 28:
        return "Extremely preterm"
    elif ga_weeks < 32:
        return "Very preterm"
    elif ga_weeks < 34:
        return "Moderately preterm"
    elif ga_weeks < 37:
        return "Late preterm"
    else:
        return "Term"


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient data from EHR to determine if pregnant or neonatal."""

    # Query patient information
    birth_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )

    rows = parse_sql_result(birth_result)
    if not rows:
        raise ValueError(f"No patient found with ID: {patient_id}")

    patient_row = rows[0]
    birth_date = None
    birth_date_str = patient_row.get("birth_date", "")
    if isinstance(birth_date_str, str) and birth_date_str:
        birth_date = datetime.strptime(birth_date_str, "%Y-%m-%d").date()

    # Query most recent visit/admission date
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT admission_time, discharge_time, patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1"
        }
    )

    visit_rows = parse_sql_result(visit_result)
    visit_date = None
    discharge_date = None
    patient_age = None
    patient_age_unit = None
    if visit_rows:
        adm_time_str = visit_rows[0].get("admission_time", "")
        if adm_time_str:
            adm_time_str = str(adm_time_str).split(" ")[0]
            visit_date = datetime.strptime(adm_time_str, "%Y-%m-%d").date()
        discharge_str = visit_rows[0].get("discharge_time", "")
        if discharge_str:
            discharge_str = str(discharge_str).split(" ")[0]
            discharge_date = datetime.strptime(discharge_str, "%Y-%m-%d").date()
        patient_age = visit_rows[0].get("patient_age")
        patient_age_unit = str(visit_rows[0].get("patient_age_unit", "") or "").lower()

    if not visit_date:
        visit_date = date.today()

    # Query admission records for EDD and clinical info
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT present_illness, past_medical_history, document_content FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 5"
        }
    )

    adm_rows = parse_sql_result(admission_result)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name, diagnosis_code FROM diagnostic_record WHERE patient_id = '{patient_id}' LIMIT 10"
        }
    )

    diag_rows = parse_sql_result(diag_result)

    # Query examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT medical_history, exam_findings, exam_conclusion, intact_exam_report FROM examination_report WHERE patient_id = '{patient_id}' LIMIT 5"
        }
    )

    exam_rows = parse_sql_result(exam_result)

    # Collect all text fields to search for EDD and GA
    texts_to_search = []
    for row in adm_rows:
        for field in ["present_illness", "past_medical_history", "document_content"]:
            val = row.get(field, "") or ""
            texts_to_search.append(val)

    for row in exam_rows:
        for field in ["medical_history", "exam_findings", "exam_conclusion", "intact_exam_report"]:
            val = row.get(field, "") or ""
            texts_to_search.append(val)

    # Try to extract EDD from clinical text
    estimated_due_date = None
    for text in texts_to_search:
        edd = extract_edd_from_text(text)
        if edd:
            estimated_due_date = edd
            break

    # Try to extract GA from diagnostic records and clinical texts
    ga_from_records = None
    for row in diag_rows:
        diag_name = row.get("diagnosis_name", "") or ""
        ga = extract_gestational_age_from_text(diag_name)
        if ga and 20 <= ga <= 44:
            ga_from_records = ga
            break

    if ga_from_records is None:
        for text in texts_to_search:
            ga = extract_gestational_age_from_text(text)
            if ga and 20 <= ga <= 44:
                ga_from_records = ga
                break

    # Check if this is a pregnant patient (has pregnancy-related diagnoses or EDD in context of current pregnancy)
    is_pregnant = False
    pregnancy_keywords = ["pregnant", "pregnancy", "gestation", "gestational", "fetal", "fetus",
                          "antenatal", "prenatal", "obstetric", "cesarean", "caesarean",
                          "c-section", "labour", "labor", "delivery", "preeclampsia",
                          "eclampsia", "maternal", "amniotic", "uterus", "uterine",
                          "placenta", "membrane", "gravida", "para"]

    all_text = " ".join(texts_to_search).lower()
    for keyword in pregnancy_keywords:
        if keyword in all_text:
            is_pregnant = True
            break

    # Also check diagnostic records for pregnancy indicators
    if not is_pregnant:
        for row in diag_rows:
            diag_name = (row.get("diagnosis_name", "") or "").lower()
            for keyword in pregnancy_keywords:
                if keyword in diag_name:
                    is_pregnant = True
                    break
            if is_pregnant:
                break

    # Determine patient type
    # Pregnant patient: has EDD and pregnancy indicators, birth_date is mother's DOB
    # Neonatal patient: has birth_date as baby's DOB, no pregnancy indicators
    patient_type = "unknown"
    if is_pregnant and estimated_due_date:
        patient_type = "pregnant"
    elif is_pregnant and not estimated_due_date:
        patient_type = "pregnant"  # Still pregnant, but EDD not found in records
    elif birth_date and not is_pregnant:
        patient_type = "neonatal"

    return {
        "birth_date": birth_date,
        "visit_date": visit_date,
        "discharge_date": discharge_date,
        "estimated_due_date": estimated_due_date,
        "ga_from_records": ga_from_records,
        "patient_name": patient_row.get("patient_name", ""),
        "gender": patient_row.get("gender", ""),
        "patient_type": patient_type,
        "patient_age": patient_age,
        "patient_age_unit": patient_age_unit,
    }


def calculate_current_gestational_age(
    visit_date: date,
    estimated_due_date: date = None,
    ga_from_records: float = None,
) -> dict:
    """Calculate current gestational age for a pregnant patient."""

    ga_source = None
    gestational_age_weeks = None
    reconciled_edd = None

    if estimated_due_date:
        # Calculate GA from EDD: GA = 280 days - (EDD - visit_date) days
        days_to_edd = (estimated_due_date - visit_date).days
        ga_days = 280 - days_to_edd
        gestational_age_weeks = ga_days / 7.0
        ga_source = "reconciled_edd"
        reconciled_edd = estimated_due_date

        # Validate GA is reasonable
        if gestational_age_weeks < 4 or gestational_age_weeks > 44:
            # EDD-derived GA is unreasonable; try records
            if ga_from_records and 4 <= ga_from_records <= 44:
                gestational_age_weeks = ga_from_records
                ga_source = "clinical_record"
                reconciled_edd = visit_date + timedelta(days=280 - int(ga_from_records * 7))
            else:
                return {"error": f"Gestational age from EDD ({gestational_age_weeks:.1f} weeks) is outside reasonable range. No valid GA from records either."}

    elif ga_from_records and 4 <= ga_from_records <= 44:
        gestational_age_weeks = ga_from_records
        ga_source = "clinical_record"
        reconciled_edd = visit_date + timedelta(days=280 - int(ga_from_records * 7))

    else:
        return {"error": "Cannot determine gestational age: no valid EDD or GA from clinical records found."}

    # Express GA as weeks + days
    weeks = int(gestational_age_weeks)
    days_part = round((gestational_age_weeks - weeks) * 7)
    if days_part >= 7:
        weeks += 1
        days_part -= 7

    # Classify gestational age
    classification = classify_gestational_age(gestational_age_weeks)

    # Days remaining to EDD
    days_remaining = (estimated_due_date - visit_date).days if estimated_due_date else None

    # Determine term status
    is_term = gestational_age_weeks >= 37
    is_preterm = gestational_age_weeks < 37

    result = {
        "patient_type": "pregnant",
        "calculation_date": visit_date.isoformat(),
        "gestational_age_weeks": round(gestational_age_weeks, 1),
        "gestational_age_weeks_and_days": f"{weeks} weeks + {days_part} days",
        "gestational_age_classification": classification,
        "is_term": is_term,
        "is_preterm": is_preterm,
        "days_remaining_to_edd": days_remaining,
        "reconciled_edd": reconciled_edd.isoformat() if reconciled_edd else None,
        "ga_source": ga_source,
    }

    return result


def calculate_neonatal_gestational_age(
    birth_date: date,
    visit_date: date,
    estimated_due_date: date = None,
    ga_from_records: float = None,
    patient_age=None,
    patient_age_unit: str = None,
) -> dict:
    """Calculate gestational age at birth for a neonatal patient."""

    ga_from_edd = None
    edd_consistent = True
    computed_edd = None

    if estimated_due_date:
        diff_days_edd = (estimated_due_date - birth_date).days
        ga_from_edd = 40 - (diff_days_edd / 7)

        if ga_from_edd < 20 or ga_from_edd > 44:
            edd_consistent = False
        if diff_days_edd < 0 or diff_days_edd > 140:
            edd_consistent = False

    if ga_from_records and ga_from_records > 0:
        gestational_age_weeks = float(ga_from_records)
        ga_source = "diagnostic_record"
        weeks_early = 40 - gestational_age_weeks
        days_early = round(weeks_early * 7)
        computed_edd = birth_date + timedelta(days=days_early)

        if estimated_due_date and not edd_consistent:
            edd_note = (
                f"Stated EDD ({estimated_due_date.isoformat()}) is inconsistent with "
                f"birth date ({birth_date.isoformat()}) and recorded GA ({ga_from_records} weeks). "
                f"Computed EDD from GA: {computed_edd.isoformat()}. Using GA from diagnostic record."
            )
        elif estimated_due_date and edd_consistent:
            edd_note = f"Stated EDD ({estimated_due_date.isoformat()}) is consistent with recorded GA."
        else:
            edd_note = f"EDD computed from diagnostic record GA: {computed_edd.isoformat()}"

    elif estimated_due_date and edd_consistent:
        gestational_age_weeks = ga_from_edd
        ga_source = "estimated_due_date"
        computed_edd = estimated_due_date
        edd_note = f"GA calculated from stated EDD: {estimated_due_date.isoformat()}"

    else:
        chronological_age_days = (visit_date - birth_date).days
        chronological_age_years = chronological_age_days / 365.25

        if chronological_age_years >= 1.0:
            gestational_age_weeks = 40.0
            ga_source = "assumed_term"
            computed_edd = birth_date
            edd_note = (
                f"No EDD or gestational age documented in records. "
                f"Patient is {chronological_age_years:.1f} years old with no prematurity history; "
                f"assuming term birth (40 weeks GA)."
            )
        else:
            return {
                "error": "Cannot determine gestational age: no valid EDD or GA from records found, and patient is too young to assume term birth"
            }

    # Express GA as weeks + days
    weeks = int(gestational_age_weeks)
    days_part = round((gestational_age_weeks - weeks) * 7)
    if days_part >= 7:
        weeks += 1
        days_part -= 7

    # Classify prematurity
    classification = classify_prematurity(gestational_age_weeks)

    # Calculate chronological and corrected ages
    chronological_age_days = (visit_date - birth_date).days
    chronological_age_months = chronological_age_days / 30.44

    weeks_preterm = 40 - gestational_age_weeks
    days_preterm = round(weeks_preterm * 7)

    corrected_age_days = chronological_age_days - days_preterm
    corrected_age_months = corrected_age_days / 30.44

    chrono_months = int(chronological_age_months)
    chrono_remaining_days = round(chronological_age_days - chrono_months * 30.44)

    corr_months = int(corrected_age_months)
    corr_remaining_days = round(corrected_age_days - corr_months * 30.44)

    corrected_age_years = corrected_age_days / 365.25

    if gestational_age_weeks >= 37:
        correction_guidance = (
            "Infant born at term (>=37 weeks). No age correction needed; "
            "use chronological age for growth assessment."
        )
    elif corrected_age_years <= 2:
        correction_guidance = (
            f"Corrected age is recommended for growth assessment. "
            f"Subtract {days_preterm} days ({weeks_preterm:.1f} weeks) from chronological age "
            f"when plotting on growth charts."
        )
    elif corrected_age_years <= 3:
        correction_guidance = (
            f"Consider phasing out age correction for growth assessment. "
            f"The correction is {days_preterm} days ({weeks_preterm:.1f} weeks)."
        )
    else:
        correction_guidance = (
            "At >3 years corrected age, age correction for growth assessment "
            "is generally NO LONGER recommended. Use chronological age for growth chart plotting."
        )

    result = {
        "patient_type": "neonatal",
        "birth_date": birth_date.isoformat(),
        "visit_date": visit_date.isoformat(),
        "gestational_age_weeks": round(gestational_age_weeks, 1),
        "gestational_age_weeks_and_days": f"{weeks} weeks + {days_part} days",
        "ga_source": ga_source,
        "prematurity_classification": classification,
        "estimated_due_date": computed_edd.isoformat() if computed_edd else None,
        "edd_note": edd_note,
        "weeks_preterm": round(weeks_preterm, 1),
        "days_preterm": days_preterm,
        "chronological_age_days": chronological_age_days,
        "chronological_age_months": round(chronological_age_months, 2),
        "chronological_age_formatted": f"{chrono_months} months and {chrono_remaining_days} days",
        "corrected_age_days": corrected_age_days,
        "corrected_age_months": round(corrected_age_months, 2),
        "corrected_age_formatted": f"{corr_months} months and {corr_remaining_days} days",
        "age_correction_guidance": correction_guidance,
    }

    return result


async def main():
    parser = argparse.ArgumentParser(description="Calculate Gestational Age")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        patient_data = await get_patient_data(args.patient_id, manager)

        visit_date = patient_data["visit_date"]
        estimated_due_date = patient_data["estimated_due_date"]
        ga_from_records = patient_data.get("ga_from_records")
        patient_type = patient_data["patient_type"]

        if patient_type == "pregnant":
            result = calculate_current_gestational_age(
                visit_date=visit_date,
                estimated_due_date=estimated_due_date,
                ga_from_records=ga_from_records,
            )
        elif patient_type == "neonatal":
            birth_date = patient_data["birth_date"]
            if birth_date is None and patient_data.get("patient_age"):
                # Derive birth date from patient age
                age_val = float(patient_data["patient_age"])
                age_unit = patient_data.get("patient_age_unit", "")
                if "year" in age_unit:
                    age_days = age_val * 365.25
                elif "month" in age_unit:
                    age_days = age_val * 30.44
                elif "day" in age_unit:
                    age_days = age_val
                elif "week" in age_unit:
                    age_days = age_val * 7
                else:
                    age_days = age_val * 30.44
                birth_date = visit_date - timedelta(days=age_days)
                if isinstance(birth_date, datetime):
                    birth_date = birth_date.date()

            if birth_date is None:
                result = {"error": f"Birth date not found and cannot be derived for patient: {args.patient_id}"}
            else:
                result = calculate_neonatal_gestational_age(
                    birth_date=birth_date,
                    visit_date=visit_date,
                    estimated_due_date=estimated_due_date,
                    ga_from_records=ga_from_records,
                    patient_age=patient_data.get("patient_age"),
                    patient_age_unit=patient_data.get("patient_age_unit"),
                )
        else:
            result = {"error": "Cannot determine patient type (pregnant vs neonatal) from available records."}

        if "error" in result:
            print(json.dumps(result, indent=2))
            return

        result["patient_id"] = args.patient_id
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())