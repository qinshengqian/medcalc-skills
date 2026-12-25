#!/usr/bin/env python3
"""
Asthma Impairment and Risk Questionnaire (AIRQ) Calculator

A 10-item, equally weighted, yes/no composite asthma control questionnaire
that includes 7 impairment items (past 2 weeks) and 3 risk items (past 12 months).
Scores range from 0-10; higher scores indicate worse control.

Categories:
  0-1:  Well-controlled
  2-4:  Not well-controlled
  5-10: Very poorly controlled
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(raw):
    """Parse SQL result from run_read_only_sql.

    Results come as: [{"sql_id": 0, "result": [...rows...]}]
    or sometimes as a list of row dicts directly.
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []

    if isinstance(raw, list):
        if len(raw) > 0 and isinstance(raw[0], dict):
            # Check for [{"sql_id": 0, "result": [...]}] format
            if "result" in raw[0]:
                result_val = raw[0]["result"]
                # Handle case where result is a string (e.g., "Query executed successfully. No results returned.")
                if isinstance(result_val, str):
                    return []
                if isinstance(result_val, list):
                    return result_val
                return []
            # Already row dicts
            return raw
        return raw

    if isinstance(raw, dict) and "result" in raw:
        result_val = raw["result"]
        if isinstance(result_val, str):
            return []
        if isinstance(result_val, list):
            return result_val
        return []

    return []


async def query_ehr(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant EHR tables for AIRQ calculation."""

    # 1) admission_record – primary source of clinical narrative
    adm_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, document_content, past_medical_history,
                   present_illness, chief_complaints, admission_diagnosis,
                   initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            """
        },
    )
    admissions = parse_sql_result(adm_raw)

    # 2) diagnostic_record
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name,
                   diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        },
    )
    diagnoses = parse_sql_result(diag_raw)

    # 3) visit_inpatient – ER visits, hospitalizations
    vis_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, visit_type, admission_time, discharge_time,
                   admission_way, admission_dept_name, major_diagnosis
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            """
        },
    )
    visits = parse_sql_result(vis_raw)

    # 4) order_inpatient – steroid / rescue medication orders
    ord_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, order_name, order_type, drug_flag, frequency,
                   usage, order_begin_time, order_end_time, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY order_begin_time DESC
            """
        },
    )
    orders = parse_sql_result(ord_raw)

    # 5) examination_report – spirometry, clinical findings
    ex_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT report_id, exam_type, exam_item_name, exam_findings,
                   exam_conclusion, medical_history, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        },
    )
    exams = parse_sql_result(ex_raw)

    # 6) patient_information
    pat_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    patients = parse_sql_result(pat_raw)
    patient = patients[0] if patients else {}

    return {
        "admissions": admissions,
        "diagnoses": diagnoses,
        "visits": visits,
        "orders": orders,
        "exams": exams,
        "patient": patient,
    }


def extract_airq_from_text(text: str) -> dict:
    """Parse a block of clinical text for AIRQ item evidence.

    Returns a dict mapping item keys to True/False/None.
    """
    t = text.lower()

    items = {
        # Impairment (past 2 weeks)
        "daytime_symptoms_gt4_days": None,
        "nighttime_awakening_gt1": None,
        "activity_limitation_daily": None,
        "rescue_inhaler_use_daily": None,
        "social_activity_limitation": None,
        "exercise_limitation": None,
        "perceived_difficulty_controlling": None,
        # Risk (past 12 months)
        "systemic_steroid_use": None,
        "er_or_unplanned_visit": None,
        "hospitalization_overnight": None,
    }

    # ---- Impairment Items ----

    # Q1: Daytime symptoms >4 days
    if re.search(r"daytime symptoms.*?(>|more than|≥).*?4 days", t):
        items["daytime_symptoms_gt4_days"] = True
    elif re.search(r"daytime symptoms.*(less|fewer)", t):
        items["daytime_symptoms_gt4_days"] = False

    # Q2: Nighttime awakening >1 time
    if re.search(r"(≥|>=?|more than 1|at least 1).*night.*(wak|awak)|night.*(wak|awak).*(≥|>=?|more than 1|at least 1)", t):
        items["nighttime_awakening_gt1"] = True
    elif re.search(r"no night.*(wak|awak)|sleep.*through.*night|no nocturnal", t):
        items["nighttime_awakening_gt1"] = False

    # Q3: Activity limitation daily (every day)
    # Check negation first
    if re.search(r"(daily|daily[/ ]social) activities? not limited|activities not limited every day|no daily activity limitation", t):
        items["activity_limitation_daily"] = False
    elif re.search(r"activit.*(limit|restrict).*(every day|daily|daily activities limited)", t):
        items["activity_limitation_daily"] = True
    # Check positive pattern even if negation wasn't found
    if items["activity_limitation_daily"] is None:
        if re.search(r"activit.*(limit|restrict).*(every day|daily)", t):
            items["activity_limitation_daily"] = True

    # Q4: Rescue inhaler use daily
    if re.search(r"(daily|every day).*(rescue|reliever|albuterol|salbutamol|saba|bronchodilator)|rescue.*(daily|every day|2.?4 times/?day)|daily rescue use|rescue inhaler.*daily|reliever.*(daily|every day)", t):
        items["rescue_inhaler_use_daily"] = True
    elif re.search(r"(rescue|reliever).*(not daily|not every day)", t):
        items["rescue_inhaler_use_daily"] = False

    # Q5: Social activity limitation
    # Check negation first - handles 'daily/social activities not limited'
    if re.search(r"social activit.*not (limit|restrict)|no social.*(limit|restrict)|(daily[/ ]social) activities? not limited", t):
        items["social_activity_limitation"] = False
    elif re.search(r"social activit.*(limit|restrict)", t):
        items["social_activity_limitation"] = True

    # Q6: Exercise limitation
    if re.search(r"exercise.*(limit|restrict)|limit.*exercise|unable to exercise", t):
        items["exercise_limitation"] = True
    elif re.search(r"no exercise.*(limit|restrict)|exercise not limit", t):
        items["exercise_limitation"] = False

    # Q7: Perceived difficulty controlling asthma
    if re.search(r"difficult.*control|control.*difficult|hard to control", t):
        items["perceived_difficulty_controlling"] = True
    elif re.search(r"no difficulty.*control|control.*not difficult", t):
        items["perceived_difficulty_controlling"] = False

    # ---- Risk Items ----

    # Q8: Systemic steroid use (past 12 months)
    if re.search(r"systemic steroid|steroid.*(course|pill|shot)|prednisone|prednisolone|oral steroid", t):
        # Check for explicit negation nearby
        if re.search(r"no.*(systemic steroid|steroid course|prednisone|oral steroid)", t):
            items["systemic_steroid_use"] = False
        else:
            items["systemic_steroid_use"] = True

    # Q9: ER or unplanned visit (past 12 months)
    if re.search(r"emergency.*(visit|room|dept)|er visit|unscheduled visit|unplanned visit|urgent care visit", t):
        if re.search(r"no.*(emergency|er visit|unplanned|unscheduled)", t):
            items["er_or_unplanned_visit"] = False
        else:
            items["er_or_unplanned_visit"] = True

    # Q10: Hospitalization overnight (past 12 months)
    if re.search(r"hospitaliz|stayed.*hospital overnight|overnight.*hospital|inpatient.*admission", t):
        if re.search(r"no.*hospitaliz|no overnight|not hospitalized", t):
            items["hospitalization_overnight"] = False
        else:
            items["hospitalization_overnight"] = True
    elif re.search(r"no overnight hospitalization|no hospitalization", t):
        items["hospitalization_overnight"] = False

    return items


def calculate_airq(data: dict) -> dict:
    """Calculate the AIRQ score from parsed EHR data."""

    # Merge evidence from all text sources
    combined_items = {
        "daytime_symptoms_gt4_days": None,
        "nighttime_awakening_gt1": None,
        "activity_limitation_daily": None,
        "rescue_inhaler_use_daily": None,
        "social_activity_limitation": None,
        "exercise_limitation": None,
        "perceived_difficulty_controlling": None,
        "systemic_steroid_use": None,
        "er_or_unplanned_visit": None,
        "hospitalization_overnight": None,
    }

    # Gather all text fields from admission records
    texts = []
    for adm in data.get("admissions", []):
        for field in ["document_content", "past_medical_history", "present_illness",
                      "chief_complaints", "admission_diagnosis", "initial_diagnosis"]:
            val = adm.get(field, "") or ""
            if val:
                texts.append(val)

    # Also check exam medical_history and findings
    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = exam.get(field, "") or ""
            if val:
                texts.append(val)

    # Parse all text blocks and merge (True wins over None, False wins over None,
    # but if one source says True and another False, True wins as it's positive evidence)
    for text in texts:
        parsed = extract_airq_from_text(text)
        for key, val in parsed.items():
            if val is True:
                combined_items[key] = True
            elif val is False and combined_items[key] is None:
                combined_items[key] = False

    # Cross-reference with structured visit data for risk items
    for visit in data.get("visits", []):
        visit_type = (visit.get("visit_type", "") or "").lower()
        dept = (visit.get("admission_dept_name", "") or "").lower()
        if "emergency" in visit_type or "urgent" in dept:
            combined_items["er_or_unplanned_visit"] = True

    # Cross-reference with medication orders for steroid use
    for order in data.get("orders", []):
        order_name = (order.get("order_name", "") or "").lower()
        if any(kw in order_name for kw in ["prednisone", "prednisolone", "dexamethasone",
                                            "methylprednisolone", "systemic steroid"]):
            combined_items["systemic_steroid_use"] = True

    # Build item details with labels
    item_labels = [
        ("1. Daytime symptoms >4 days (past 2 weeks)", "daytime_symptoms_gt4_days"),
        ("2. Nighttime awakening >1 time (past 2 weeks)", "nighttime_awakening_gt1"),
        ("3. Activity limitation daily (past 2 weeks)", "activity_limitation_daily"),
        ("4. Rescue inhaler use daily (past 2 weeks)", "rescue_inhaler_use_daily"),
        ("5. Social activity limitation (past 2 weeks)", "social_activity_limitation"),
        ("6. Exercise limitation (past 2 weeks)", "exercise_limitation"),
        ("7. Perceived difficulty controlling asthma (past 2 weeks)", "perceived_difficulty_controlling"),
        ("8. Systemic steroid use (past 12 months)", "systemic_steroid_use"),
        ("9. ER or unplanned visit (past 12 months)", "er_or_unplanned_visit"),
        ("10. Hospitalization overnight (past 12 months)", "hospitalization_overnight"),
    ]

    item_details = []
    impairment_score = 0
    risk_score = 0
    total_score = 0

    for i, (label, key) in enumerate(item_labels):
        val = combined_items.get(key)
        if val is True:
            score = 1
            status = "Yes (1 point)"
        elif val is False:
            score = 0
            status = "No (0 points)"
        else:
            score = 0  # Default to No if not documented
            status = "No (not documented, defaulting to 0)"

        item_details.append({
            "item": label,
            "key": key,
            "status": status,
            "score": score,
        })

        if i < 7:
            impairment_score += score
        else:
            risk_score += score
        total_score += score

    # Control category
    if total_score <= 1:
        category = "Well-controlled"
    elif total_score <= 4:
        category = "Not well-controlled"
    else:
        category = "Very poorly controlled"

    return {
        "item_details": item_details,
        "impairment_score": impairment_score,
        "risk_score": risk_score,
        "total_score": total_score,
        "control_category": category,
    }


async def main(patient_id: str):
    """Main entry point for AIRQ calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await query_ehr(manager, patient_id)

        patient = data.get("patient", {})
        patient_name = patient.get("patient_name", "Unknown")

        result = calculate_airq(data)

        # Print output
        print("=" * 60)
        print("ASTHMA IMPAIRMENT AND RISK QUESTIONNAIRE (AIRQ)")
        print("=" * 60)
        print(f"Patient ID:   {patient_id}")
        print(f"Patient Name: {patient_name}")
        print()
        print("--- IMPAIRMENT ITEMS (Past 2 Weeks) ---")
        for detail in result["item_details"][:7]:
            print(f"  {detail['item']}: {detail['status']}")
        print()
        print("--- RISK ITEMS (Past 12 Months) ---")
        for detail in result["item_details"][7:]:
            print(f"  {detail['item']}: {detail['status']}")
        print()
        print("--- SCORES ---")
        print(f"  Impairment Score (0-7):  {result['impairment_score']}")
        print(f"  Risk Score (0-3):        {result['risk_score']}")
        print(f"  Total AIRQ Score (0-10): {result['total_score']}")
        print()
        print("--- INTERPRETATION ---")
        print(f"  Control Category: {result['control_category']}")
        print()
        print("  Categories:")
        print("    0-1:  Well-controlled")
        print("    2-4:  Not well-controlled")
        print("    5-10: Very poorly controlled")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate AIRQ score from EHR data"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
