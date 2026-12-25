#!/usr/bin/env python3
"""
CLIF-C ACLF (Acute-on-Chronic Liver Failure) Score Calculator

Predicts mortality in acute-on-chronic liver failure by assessing organ failure
severity across 6 organ systems (liver, kidney, brain, coagulation, circulatory,
respiratory) plus WBC count as a marker of systemic inflammation.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the SQL result from MCP executor into a list of row dicts."""
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = raw_result

    # Handle wrapper: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            if isinstance(rows, str):
                try:
                    return json.loads(rows)
                except (json.JSONDecodeError, TypeError):
                    return []
        return parsed  # Already list of dicts
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Patient demographics
        patient_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, patient_name, gender, birth_date
                FROM patient_information
                WHERE patient_id = '{patient_id}'
                """
            }
        )
        patient_data = parse_sql_result(patient_result)

        # Laboratory results
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, report_time, sample_name,
                       normal_low, normal_high, abnormal_flag, comment
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND is_valid IS DISTINCT FROM FALSE
                ORDER BY report_time DESC
                """
            }
        )
        lab_data = parse_sql_result(lab_result)

        # Vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, measure_time, systolic_pressure, diastolic_pressure,
                       pulse, heart_rate, temperature, breathe
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND is_valid IS DISTINCT FROM FALSE
                ORDER BY measure_time DESC
                LIMIT 5
                """
            }
        )
        vitals_data = parse_sql_result(vitals_result)

        # Examination reports
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, patient_age, patient_age_unit, exam_findings,
                       exam_conclusion, medical_history, clinic_diag_name, report_time
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                  AND is_valid IS DISTINCT FROM FALSE
                ORDER BY report_time DESC
                """
            }
        )
        exam_data = parse_sql_result(exam_result)

        # Diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                  AND is_valid IS DISTINCT FROM FALSE
                ORDER BY diagnosis_time DESC
                """
            }
        )
        diag_data = parse_sql_result(diag_result)

        # Inpatient medication orders (for vasopressor / renal replacement detection)
        orders_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, order_type, order_state_name,
                       order_begin_time, order_end_time
                FROM order_inpatient
                WHERE patient_id = '{patient_id}'
                  AND is_valid IS DISTINCT FROM FALSE
                ORDER BY order_begin_time DESC
                """
            }
        )
        orders_data = parse_sql_result(orders_result)

        # Admission record (for FiO2 and clinical context)
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT present_illness, accessory_examination, physical_examination,
                       special_examination, admission_diagnosis, initial_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                  AND is_valid IS DISTINCT FROM FALSE
                ORDER BY create_time DESC
                LIMIT 1
                """
            }
        )
        admission_data = parse_sql_result(admission_result)

        return {
            "patient": patient_data,
            "labs": lab_data,
            "vitals": vitals_data,
            "exams": exam_data,
            "diagnoses": diag_data,
            "orders": orders_data,
            "admission": admission_data
        }

    finally:
        await manager.cleanup()


def extract_lab_value(lab_rows: list, item_name: str) -> tuple:
    """
    Extract the most recent lab value for a given test_item_name.
    Uses case-insensitive matching after stripping whitespace.
    Returns (value_as_float, unit, report_time) or (None, None, None).
    """
    if not lab_rows:
        return None, None, None

    for row in lab_rows:
        if not isinstance(row, dict):
            continue
        if row.get("test_item_name", "").strip().lower() == item_name.strip().lower():
            try:
                val = float(row.get("test_result", ""))
            except (ValueError, TypeError):
                continue
            return val, row.get("unit"), row.get("report_time")
    return None, None, None


def extract_fio2_from_text(admission_rows: list, exam_rows: list = None) -> float:
    """
    Extract FiO2 from clinical text fields in admission_record or exam reports.
    Searches for patterns like 'FiO2 50%', 'FiO2 0.5', 'FIO2 50%'.
    Returns FiO2 as a decimal (e.g., 0.5 for 50%), or None.
    """
    texts = []
    for row in (admission_rows or []):
        if not isinstance(row, dict):
            continue
        for field in ["present_illness", "accessory_examination",
                      "physical_examination", "special_examination"]:
            val = row.get(field, "") or ""
            if val:
                texts.append(val)
    for row in (exam_rows or []):
        if not isinstance(row, dict):
            continue
        for field in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = row.get(field, "") or ""
            if val:
                texts.append(val)

    for text in texts:
        # Match patterns: FiO2 50%, FiO2 of 50%, FiO2=50%, FiO2 0.5
        matches = re.findall(r'FiO2\s*(?:of|=)?\s*(\d+(?:\.\d+)?)\s*%?',
                             text, re.IGNORECASE)
        for m in reversed(matches):  # Use last match (most recent)
            val = float(m)
            if val > 1.0:
                return val / 100.0  # Convert percentage to decimal
            elif val > 0:
                return val  # Already decimal
    return None


def extract_lab_value_substring(lab_rows: list, item_substring: str) -> tuple:
    """
    Extract the most recent lab value where test_item_name contains the substring.
    Uses case-insensitive substring matching.
    Returns (value_as_float, unit, report_time) or (None, None, None).
    """
    if not lab_rows:
        return None, None, None

    sub = item_substring.strip().lower()
    for row in lab_rows:
        if not isinstance(row, dict):
            continue
        name = row.get("test_item_name", "").strip().lower()
        if sub in name:
            try:
                val = float(row.get("test_result", ""))
            except (ValueError, TypeError):
                continue
            return val, row.get("unit"), row.get("report_time")
    return None, None, None


def extract_vitals(vital_rows: list) -> dict:
    """Extract the most recent vital signs and compute MAP."""
    if not vital_rows:
        return {}
    row = vital_rows[0] if isinstance(vital_rows[0], dict) else {}
    try:
        sbp = float(row.get("systolic_pressure", 0) or 0)
    except (ValueError, TypeError):
        sbp = 0
    try:
        dbp = float(row.get("diastolic_pressure", 0) or 0)
    except (ValueError, TypeError):
        dbp = 0
    return {
        "systolic": sbp,
        "diastolic": dbp,
        "map": (sbp + 2 * dbp) / 3 if sbp and dbp else None,
        "measure_time": row.get("measure_time")
    }


def assess_encephalopathy(diagnoses: list, exams: list, orders: list = None,
                         diag_for_intubation: list = None) -> int:
    """
    Assess hepatic encephalopathy grade from diagnoses, exam findings,
    and clinical context (intubation status).
    Returns West-Haven grade (0-4).

    Per CLIF-SOFA: patients intubated due to hepatic encephalopathy
    (not solely respiratory failure) are classified as Grade 3-4.
    """
    has_he = False
    he_severity = None  # None=unspecified, 'mild'=1-2, 'moderate'=2, 'severe'=3-4

    # Check diagnoses
    for row in diagnoses:
        if not isinstance(row, dict):
            continue
        diag_name = row.get("diagnosis_name", "").lower()
        if "encephalopathy" in diag_name and "hepatic" in diag_name:
            has_he = True
            # Check for specific grades
            for grade_val, patterns in [
                (4, ["grade 4", "coma"]),
                (3, ["grade 3", "severe"]),
            ]:
                for p in patterns:
                    if p in diag_name:
                        he_severity = grade_val
                        return grade_val
            # Grade 1-2 (with any dash type)
            if re.search(r'grade\s*1\s*[\u2013\u2014\-]\s*2', diag_name):
                he_severity = 2
                return 2
            if "grade 1" in diag_name or "mild" in diag_name:
                he_severity = 1
                return 1
            if "grade 2" in diag_name or "moderate" in diag_name:
                he_severity = 2

    # Check exam reports
    for row in exams:
        if not isinstance(row, dict):
            continue
        combined = " ".join([
            row.get("exam_findings", "") or "",
            row.get("exam_conclusion", "") or "",
            row.get("medical_history", "") or ""
        ]).lower()
        if "encephalopathy" in combined and "hepatic" in combined:
            has_he = True
            for grade_val, patterns in [
                (4, ["grade 4", "coma"]),
                (3, ["grade 3", "severe"]),
            ]:
                for p in patterns:
                    if p in combined:
                        he_severity = grade_val
                        return grade_val
            if re.search(r'grade\s*1\s*[\u2013\u2014\-]\s*2', combined):
                he_severity = 2
                return 2
            if "grade 1" in combined or "mild" in combined:
                he_severity = 1
                return 1
            if "grade 2" in combined or "moderate" in combined:
                he_severity = 2

    # If HE is present and patient is intubated, upgrade to Grade 3-4
    # Per CLIF-SOFA: intubation due to HE = Grade 3-4 (brain score 3)
    # Even if intubation also has a respiratory component, HE requiring
    # intubation for airway protection indicates severe encephalopathy
    if has_he and orders is not None:
        intub_keywords = ["mechanical ventilation", "ventilator", "intubat"]
        for row in orders:
            if not isinstance(row, dict):
                continue
            order_name = row.get("order_name", "").lower()
            if any(kw in order_name for kw in intub_keywords):
                return 3  # Intubated + HE = severe (Grade 3-4)

    # Return detected severity or default
    if has_he:
        if he_severity is not None:
            return he_severity
        return 2  # HE present but grade unspecified

    return 0


def check_renal_replacement(diagnoses: list, orders: list = None) -> bool:
    """Check if patient is on renal replacement therapy (from diagnoses or active orders)."""
    for row in diagnoses:
        if not isinstance(row, dict):
            continue
        diag_name = row.get("diagnosis_name", "").lower()
        if any(kw in diag_name for kw in ["renal replacement", "dialysis", "hemodialysis", "cvvh", "crrt"]):
            return True
    if orders:
        rrt_keywords = ["renal replacement", "dialysis", "hemodialysis", "cvvh", "crrt",
                        "hemofiltration", "continuous renal"]
        for row in orders:
            if not isinstance(row, dict):
                continue
            order_name = row.get("order_name", "").lower()
            if any(kw in order_name for kw in rrt_keywords):
                return True
    return False


def check_vasopressors(diagnoses: list, orders: list = None) -> bool:
    """Check if patient is on vasopressors (from diagnoses or active medication orders)."""
    # Check diagnostic records
    for row in diagnoses:
        if not isinstance(row, dict):
            continue
        diag_name = row.get("diagnosis_name", "").lower()
        if any(kw in diag_name for kw in ["shock", "vasopressor", "norepinephrine", "vasopressin", "dopamine"]):
            return True
    # Check medication orders
    if orders:
        vasopressor_keywords = ["norepinephrine", "vasopressin", "dopamine", "epinephrine",
                                "phenylephrine", "levophed", "pressor", "vasopressor"]
        for row in orders:
            if not isinstance(row, dict):
                continue
            order_name = row.get("order_name", "").lower()
            order_state = row.get("order_state_name", "").lower()
            if any(kw in order_name for kw in vasopressor_keywords):
                # Consider active or recently active orders
                if order_state in ["active", "executing", "confirmed", ""]:
                    return True
    return False


def check_intubated_resp_failure(diagnoses: list, orders: list = None) -> bool:
    """Check if patient is intubated for respiratory failure."""
    for row in diagnoses:
        if not isinstance(row, dict):
            continue
        diag_name = row.get("diagnosis_name", "").lower()
        if "mechanical ventilation" in diag_name:
            return True
        if "respiratory failure" in diag_name and ("intubat" in diag_name or "ventilat" in diag_name):
            return True
    # Check orders for ventilation
    if orders:
        vent_keywords = ["mechanical ventilation", "ventilator", "intubat"]
        for row in orders:
            if not isinstance(row, dict):
                continue
            order_name = row.get("order_name", "").lower()
            if any(kw in order_name for kw in vent_keywords):
                return True
    return False


def calculate_clif_c_aclf(
    bilirubin: float,
    creatinine: float,
    he_grade: int,
    inr: float,
    map_val: float,
    pao2_fio2: float,
    wbc: float,
    on_vasopressors: bool,
    intubated_for_resp_failure: bool,
    on_renal_replacement: bool
) -> dict:
    """
    Calculate the CLIF-C ACLF score and ACLF grade.

    Scoring per CLIF-SOFA / CLIF-C ACLF:
    - 6 organ systems scored 1-3 (no failure, moderate, severe)
    - WBC scored 0 or 1
    - Total range: 6 (all normal, low WBC) to 19 (all severely failed, high WBC)
    - Organ failure = component score >= 2
    """

    # 1. Liver (Bilirubin, mg/dL)
    if bilirubin < 6:
        liver_score = 1
    elif bilirubin < 12:
        liver_score = 2
    else:
        liver_score = 3

    # 2. Kidney (Creatinine, mg/dL)
    if on_renal_replacement:
        kidney_score = 3
    elif creatinine < 2:
        kidney_score = 1
    elif creatinine < 3.5:
        kidney_score = 2
    else:
        kidney_score = 3

    # 3. Brain (West-Haven Hepatic Encephalopathy Grade)
    if he_grade == 0:
        brain_score = 1
    elif 1 <= he_grade <= 2:
        brain_score = 2
    elif he_grade >= 3:
        brain_score = 3
    else:
        brain_score = 1  # default if unknown

    # 4. Coagulation (INR)
    if inr < 2.0:
        coag_score = 1
    elif inr < 2.5:
        coag_score = 2
    else:
        coag_score = 3

    # 5. Circulatory (MAP and vasopressors)
    if on_vasopressors:
        circ_score = 3
    elif map_val < 70:
        circ_score = 2
    else:
        circ_score = 1

    # 6. Respiratory (PaO2/FiO2 ratio)
    if intubated_for_resp_failure:
        resp_score = 3
    elif pao2_fio2 > 300:
        resp_score = 1
    elif pao2_fio2 > 200:
        resp_score = 2
    else:
        resp_score = 3

    # WBC Score (marker of systemic inflammation)
    wbc_score = 1 if wbc >= 18 else 0

    # Total CLIF-C ACLF Score
    total_score = (
        liver_score + kidney_score + brain_score +
        coag_score + circ_score + resp_score + wbc_score
    )

    # Determine ACLF Grade
    # An organ is "failed" if its score >= 2
    organ_failures = []
    if liver_score >= 2:
        organ_failures.append("liver")
    if kidney_score >= 2:
        organ_failures.append("kidney")
    if brain_score >= 2:
        organ_failures.append("brain")
    if coag_score >= 2:
        organ_failures.append("coagulation")
    if circ_score >= 2:
        organ_failures.append("circulatory")
    if resp_score >= 2:
        organ_failures.append("respiratory")

    num_organ_failures = len(organ_failures)
    if num_organ_failures == 0:
        aclf_grade = 0
    elif num_organ_failures == 1:
        aclf_grade = 1
    elif num_organ_failures == 2:
        aclf_grade = 2
    else:
        aclf_grade = 3

    # Mortality risk based on ACLF grade
    mortality_map = {
        0: "Low (~5% 28-day, ~12% 90-day mortality)",
        1: "Moderate (~22% 28-day, ~32% 90-day mortality)",
        2: "High (~32% 28-day, ~45% 90-day mortality)",
        3: "Very High (~77% 28-day, ~85% 90-day mortality)",
    }
    mortality_risk = mortality_map.get(aclf_grade, "Unknown")

    return {
        "organ_scores": {
            "liver (bilirubin)": liver_score,
            "kidney (creatinine)": kidney_score,
            "brain (HE grade)": brain_score,
            "coagulation (INR)": coag_score,
            "circulatory (MAP)": circ_score,
            "respiratory (PaO2/FiO2)": resp_score,
        },
        "wbc_score": wbc_score,
        "total_clif_c_aclf_score": total_score,
        "aclf_grade": aclf_grade,
        "organ_failures": organ_failures,
        "num_organ_failures": num_organ_failures,
        "mortality_risk": mortality_risk
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate CLIF-C ACLF Score for Acute-on-Chronic Liver Failure"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Fetch data
    data = await fetch_patient_data(patient_id)

    labs = data.get("labs", [])
    vitals_data = data.get("vitals", [])
    exam_rows = data.get("exams", [])
    diag_rows = data.get("diagnoses", [])
    order_rows = data.get("orders", [])
    admission_rows = data.get("admission", [])

    # Extract lab values using correct database test_item_names
    bilirubin, bilirubin_unit, _ = extract_lab_value(labs, "Bilirubin, Total")
    if bilirubin is None:
        bilirubin, bilirubin_unit, _ = extract_lab_value(labs, "Total Bilirubin")
    creatinine, creatinine_unit, _ = extract_lab_value(labs, "Creatinine")
    inr, inr_unit, _ = extract_lab_value(labs, "INR")
    wbc, wbc_unit, _ = extract_lab_value(labs, "WBC")
    if wbc is None:
        wbc, wbc_unit, _ = extract_lab_value(labs, "White blood cell count")
    # Try direct PaO2/FiO2 ratio first
    pao2_fio2_direct, _, _ = extract_lab_value(labs, "PaO2/FiO2 Ratio")
    # Try multiple PaO2 naming conventions (exact match first, then substring)
    pao2, _, _ = extract_lab_value(labs, "PaO2")
    if pao2 is None:
        pao2, _, _ = extract_lab_value(labs, "pO2")
    if pao2 is None:
        pao2, _, _ = extract_lab_value(labs, "PaO2 (arterial)")
    if pao2 is None:
        pao2, _, _ = extract_lab_value_substring(labs, "pO2")
    # Try multiple FiO2 naming conventions
    fio2, fio2_unit, _ = extract_lab_value(labs, "FiO2")
    if fio2 is None:
        fio2, fio2_unit, _ = extract_lab_value(labs, "FIO2")
    if fio2 is None:
        fio2, fio2_unit, _ = extract_lab_value(labs, "FiO2 (%)")
    if fio2 is None:
        fio2, fio2_unit, _ = extract_lab_value_substring(labs, "FiO2")
    if fio2 is None:
        fio2, fio2_unit, _ = extract_lab_value_substring(labs, "FIO2")
    # Fallback: extract FiO2 from admission record clinical text
    if fio2 is None:
        fio2_from_text = extract_fio2_from_text(admission_rows, exam_rows)
        if fio2_from_text is not None:
            fio2 = fio2_from_text * 100.0  # Store as percentage for consistent logic
            fio2_unit = "%"

    # Calculate PaO2/FiO2: use direct ratio if available, otherwise compute
    pao2_fio2 = None
    if pao2_fio2_direct is not None:
        pao2_fio2 = pao2_fio2_direct
    elif pao2 is not None and fio2 is not None and fio2 > 0:
        # FiO2 may be stored as percentage (e.g., 80 for 80%) or decimal (e.g., 0.8)
        fio2_decimal = fio2 / 100.0 if fio2 > 1.0 else fio2
        pao2_fio2 = pao2 / fio2_decimal

    # Extract vitals for MAP
    vitals = extract_vitals(vitals_data)
    map_val = vitals.get("map")

    # Assess hepatic encephalopathy
    he_grade = assess_encephalopathy(diag_rows, exam_rows, order_rows, diag_rows)

    # Check clinical status flags
    on_vasopressors = check_vasopressors(diag_rows, order_rows)
    intubated_for_resp = check_intubated_resp_failure(diag_rows, order_rows)
    on_renal_replacement = check_renal_replacement(diag_rows, order_rows)

    # Track missing values
    missing = []
    if bilirubin is None:
        missing.append("Bilirubin, Total")
        bilirubin = 0
    if creatinine is None:
        missing.append("Creatinine")
        creatinine = 0
    if inr is None:
        missing.append("INR")
        inr = 1.0
    if wbc is None:
        missing.append("WBC")
        wbc = 0
    if map_val is None:
        missing.append("MAP (from vital signs)")
        map_val = 70.0
    if pao2_fio2 is None:
        missing.append("PaO2/FiO2 ratio")
        # Default to 500.0 (>300 = no respiratory failure) assuming normal
        # oxygenation on room air when ABG data is unavailable and not intubated.
        # A value of exactly 300.0 would incorrectly score as failure (score 2)
        # since the threshold is >300 for score 1 (no failure).
        pao2_fio2 = 500.0

    # Calculate CLIF-C ACLF score
    result = calculate_clif_c_aclf(
        bilirubin=bilirubin,
        creatinine=creatinine,
        he_grade=he_grade,
        inr=inr,
        map_val=map_val,
        pao2_fio2=pao2_fio2,
        wbc=wbc,
        on_vasopressors=on_vasopressors,
        intubated_for_resp_failure=intubated_for_resp,
        on_renal_replacement=on_renal_replacement
    )

    # Output
    print("=" * 60)
    print("CLIF-C ACLF (Acute-on-Chronic Liver Failure) Score")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()

    if missing:
        print(f"WARNING: Missing lab values (using defaults): {', '.join(missing)}")
        print()

    print("--- Input Parameters ---")
    print(f"  Total Bilirubin:          {bilirubin} mg/dL")
    print(f"  Creatinine:               {creatinine} mg/dL")
    print(f"  Hepatic Encephalopathy Grade: {he_grade}")
    print(f"  INR:                      {inr}")
    print(f"  MAP:                      {map_val:.1f} mmHg")
    print(f"  PaO2/FiO2 Ratio:          {pao2_fio2:.1f}")
    print(f"  WBC:                      {wbc} x10^3/uL")
    print(f"  On Vasopressors:          {'Yes' if on_vasopressors else 'No'}")
    print(f"  Intubated for Resp Failure: {'Yes' if intubated_for_resp else 'No'}")
    print(f"  On Renal Replacement:     {'Yes' if on_renal_replacement else 'No'}")
    print()

    print("--- Organ Failure Scores ---")
    for organ, score in result["organ_scores"].items():
        status = "(FAILURE)" if score >= 2 else ""
        print(f"  {organ:30s}: {score} {status}")
    print(f"  {'WBC Score':30s}: {result['wbc_score']}")
    print()

    print("--- Results ---")
    print(f"  Total CLIF-C ACLF Score:  {result['total_clif_c_aclf_score']}")
    print(f"  ACLF Grade:               {result['aclf_grade']}")
    failures = result['organ_failures']
    print(f"  Organ Failures ({result['num_organ_failures']}):    {', '.join(failures) if failures else 'None'}")
    print(f"  Mortality Risk:           {result['mortality_risk']}")
    print()
    print("--- Clinical Notes ---")
    print("  - Recalculate at 48 hours to assess treatment response.")
    print("  - Score >= 70 at 48h ICU may indicate futility threshold.")
    print("  - Consider ICU escalation and expedited transplant referral")
    print("    for ACLF Grade 2-3.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
