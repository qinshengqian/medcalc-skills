#!/usr/bin/env python3
"""
IMPROVE Bleeding Risk Score Calculator

Evaluates bleeding risk at hospital admission for acutely ill medical patients.
Calculates the probability of major and clinically important bleeding
from hospital admission to 14 days after admission.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime, date
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL result from MCP manager into a list of row dicts."""
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_result

    # Handle format: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        # Already a list of row dicts
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for all data needed to compute the IMPROVE Bleeding Risk Score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id}

    # 1. Demographics & Admission Info
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.gender, pi.birth_date,
                   vi.patient_age, vi.patient_age_unit,
                   vi.admission_time, vi.admission_dept_name, vi.admission_ward_name
            FROM patient_information pi
            LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            """
        }
    )
    demo_rows = parse_sql_result(demo_result)
    if demo_rows and len(demo_rows) > 0:
        row = demo_rows[0]
        data["gender"] = row.get("gender")
        data["birth_date"] = row.get("birth_date")
        data["patient_age"] = row.get("patient_age")
        data["patient_age_unit"] = row.get("patient_age_unit")
        data["admission_time"] = str(row.get("admission_time", ""))
        data["admission_dept_name"] = row.get("admission_dept_name", "")
        data["admission_ward_name"] = row.get("admission_ward_name", "")

    # 2. Admission Lab Results: Platelet count, INR, eGFR, Creatinine
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%platelet%'
                   OR test_item_name ILIKE '%PLT%'
                   OR test_item_name ILIKE '%INR%'
                   OR test_item_name ILIKE '%eGFR%'
                   OR test_item_name ILIKE '%GFR%'
                   OR test_item_name ILIKE '%creatinine%'
                   OR test_item_name ILIKE '%Cr%')
            ORDER BY report_time ASC
            """
        }
    )
    data["lab_results"] = parse_sql_result(lab_result)

    # 3. Diagnostic Records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )
    data["diagnoses"] = parse_sql_result(diag_result)

    # 4. Admission Record (past medical history, etc.)
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, present_illness, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )
    adm_rows = parse_sql_result(adm_result)
    if adm_rows and len(adm_rows) > 0:
        data["past_medical_history"] = adm_rows[0].get("past_medical_history", "")
        data["present_illness"] = adm_rows[0].get("present_illness", "")
        data["admission_diagnosis"] = adm_rows[0].get("admission_diagnosis", "")
    else:
        data["past_medical_history"] = ""
        data["present_illness"] = ""
        data["admission_diagnosis"] = ""

    # 5. Orders for CVC / Port
    cvc_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, dept_name, ward_name, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND (order_name ILIKE '%catheter%'
                   OR order_name ILIKE '%central venous%'
                   OR order_name ILIKE '%CVC%'
                   OR order_name ILIKE '%PICC%'
                   OR order_name ILIKE '%port%'
                   OR order_name ILIKE '%venous access%')
            ORDER BY order_begin_time DESC
            """
        }
    )
    data["cvc_orders"] = parse_sql_result(cvc_result)

    # 6. Examination reports for CVC/Port mentions
    exam_cvc_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_findings ILIKE '%port%'
                   OR exam_conclusion ILIKE '%port%'
                   OR exam_findings ILIKE '%catheter%'
                   OR exam_conclusion ILIKE '%catheter%'
                   OR exam_findings ILIKE '%central venous%'
                   OR exam_conclusion ILIKE '%central venous%'
                   OR exam_findings ILIKE '%CVC%'
                   OR exam_conclusion ILIKE '%CVC%'
                   OR exam_findings ILIKE '%PICC%'
                   OR exam_conclusion ILIKE '%PICC%')
            ORDER BY report_time DESC
            """
        }
    )
    data["exam_cvc"] = parse_sql_result(exam_cvc_result)

    await manager.cleanup()
    return data


def compute_improve_bleeding_score(data: dict) -> dict:
    """Compute the IMPROVE Bleeding Risk Score from extracted patient data."""
    details = {}
    total_score = 0.0

    # --- 1. Age ---
    age = data.get("patient_age")
    if age is not None:
        try:
            age = int(age)
        except (ValueError, TypeError):
            age = None
    if age is None:
        birth_date_str = data.get("birth_date")
        if birth_date_str:
            try:
                birth_date = datetime.strptime(str(birth_date_str), "%Y-%m-%d").date()
                admission_time_str = data.get("admission_time", "")
                if admission_time_str and admission_time_str != "None" and len(admission_time_str) >= 10:
                    adm_date = datetime.strptime(admission_time_str[:10], "%Y-%m-%d").date()
                else:
                    adm_date = date.today()
                age = (adm_date - birth_date).days // 365
            except ValueError:
                age = None

    if age is not None:
        if age < 40:
            age_points = 0
        elif age <= 84:
            age_points = 1.5
        else:
            age_points = 3.5
    else:
        age_points = 0
    details["age"] = {"value": age, "points": age_points}
    total_score += age_points

    # --- 2. Gender ---
    gender = data.get("gender", "") or ""
    if gender.lower() == "male":
        gender_points = 1
    else:
        gender_points = 0
    details["gender"] = {"value": gender, "points": gender_points}
    total_score += gender_points

    # --- 3. Renal Function (GFR) ---
    # Find eGFR closest to admission; prefer the first (earliest) value
    eGFR_value = None
    for lab in data.get("lab_results", []):
        test_name = (lab.get("test_item_name") or "").upper()
        if "EGFR" in test_name or ("GFR" in test_name and "CREATININE" not in test_name):
            try:
                eGFR_value = float(lab.get("test_result"))
            except (ValueError, TypeError):
                pass
            break

    if eGFR_value is not None:
        if eGFR_value >= 60:
            renal_points = 0
        elif eGFR_value >= 30:
            renal_points = 1
        else:
            renal_points = 2.5
    else:
        renal_points = 0
    details["renal_function_gfr"] = {"value": eGFR_value, "points": renal_points}
    total_score += renal_points

    # --- 4. Current Cancer ---
    cancer_keywords = ["cancer", "malignancy", "malignant", "carcinoma", "lymphoma", "leukemia", "metasta", "tumor", "neoplasm"]
    has_cancer = False
    pmh = (data.get("past_medical_history") or "").lower()
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for kw in cancer_keywords:
            if kw in diag_name:
                has_cancer = True
                break
        if has_cancer:
            break
    if not has_cancer:
        for kw in cancer_keywords:
            if kw in pmh:
                idx = pmh.find(kw)
                preceding_text = pmh[max(0, idx - 200):idx]
                if "no " not in preceding_text and "no known" not in preceding_text and "no active" not in preceding_text:
                    has_cancer = True
                break

    cancer_points = 2 if has_cancer else 0
    details["current_cancer"] = {"value": has_cancer, "points": cancer_points}
    total_score += cancer_points

    # --- 5. Rheumatic Disease ---
    rheumatic_keywords = ["rheumatoid", "rheumatic", "lupus", "sle", "systemic lupus", "sjogren", "scleroderma", "vasculitis", "dermatomyositis", "polymyositis"]
    has_rheumatic = False
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for kw in rheumatic_keywords:
            if kw in diag_name:
                has_rheumatic = True
                break
        if has_rheumatic:
            break
    if not has_rheumatic:
        for kw in rheumatic_keywords:
            if kw in pmh:
                idx = pmh.find(kw)
                preceding_text = pmh[max(0, idx - 200):idx]
                if "no " not in preceding_text and "no known" not in preceding_text:
                    has_rheumatic = True
                break

    rheumatic_points = 2 if has_rheumatic else 0
    details["rheumatic_disease"] = {"value": has_rheumatic, "points": rheumatic_points}
    total_score += rheumatic_points

    # --- 6. Central Venous Catheter ---
    cvc_orders = data.get("cvc_orders", [])
    has_cvc = isinstance(cvc_orders, list) and len(cvc_orders) > 0

    # Also check examination reports for CVC/port mentions
    if not has_cvc:
        exam_cvc = data.get("exam_cvc", [])
        has_cvc = isinstance(exam_cvc, list) and len(exam_cvc) > 0

    # Also check text fields (past medical history, present illness, admission diagnosis)
    if not has_cvc:
        cvc_text_keywords = ["port-a-cath", "port a cath", "portacath", "port ",
                             "central venous catheter", "central line", "cvc",
                             "picc", "peripherally inserted", "venous port",
                             "implanted port", "infusion port"]
        combined_text = ((data.get("past_medical_history") or "") + " " +
                         (data.get("present_illness") or "") + " " +
                         (data.get("admission_diagnosis") or "")).lower()
        for kw in cvc_text_keywords:
            if kw in combined_text:
                has_cvc = True
                break

    cvc_points = 2 if has_cvc else 0
    details["central_venous_catheter"] = {"value": has_cvc, "points": cvc_points}
    total_score += cvc_points

    # --- 7. ICU/CCU Admission ---
    dept_name = (data.get("admission_dept_name") or "").upper()
    ward_name = (data.get("admission_ward_name") or "").upper()
    is_icu = any(kw in dept_name or kw in ward_name for kw in ["ICU", "INTENSIVE", "CCU", "CRITICAL"])
    icu_points = 2.5 if is_icu else 0
    details["icu_ccu_admission"] = {"value": is_icu, "points": icu_points}
    total_score += icu_points

    # --- 8. Hepatic Failure (INR > 1.5) ---
    # Use INR closest to admission (earliest)
    inr_value = None
    for lab in data.get("lab_results", []):
        test_name = (lab.get("test_item_name") or "").upper()
        if "INR" in test_name:
            try:
                inr_value = float(lab.get("test_result"))
            except (ValueError, TypeError):
                pass
            break

    hepatic_failure = inr_value is not None and inr_value > 1.5
    hepatic_points = 2.5 if hepatic_failure else 0
    details["hepatic_failure_inr"] = {"value": inr_value, "points": hepatic_points}
    total_score += hepatic_points

    # --- 9. Platelet Count ---
    # Use platelet count closest to admission (earliest)
    plt_value = None
    for lab in data.get("lab_results", []):
        test_name = (lab.get("test_item_name") or "").upper()
        if "PLATELET" in test_name or "PLT" in test_name:
            try:
                plt_value = float(lab.get("test_result"))
            except (ValueError, TypeError):
                pass
            break

    if plt_value is not None:
        if plt_value < 50:
            plt_points = 4
        else:
            plt_points = 0
    else:
        plt_points = 0
    details["platelet_count"] = {"value": plt_value, "points": plt_points}
    total_score += plt_points

    # --- 10. Bleeding in 3 months before admission ---
    bleeding_keywords = ["bleeding", "hemorrhage", "haemorrhage", "hematemesis", "melena", "hematochezia", "epistaxis", "hematuria"]
    has_bleeding_history = False
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for kw in bleeding_keywords:
            if kw in diag_name:
                has_bleeding_history = True
                break
        if has_bleeding_history:
            break
    if not has_bleeding_history:
        combined_text = pmh + " " + (data.get("present_illness") or "").lower()
        for kw in bleeding_keywords:
            if kw in combined_text:
                idx = combined_text.find(kw)
                preceding_text = combined_text[max(0, idx - 200):idx]
                if "no " not in preceding_text and "without" not in preceding_text and "no known" not in preceding_text:
                    has_bleeding_history = True
                break

    bleeding_points = 4 if has_bleeding_history else 0
    details["bleeding_3_months"] = {"value": has_bleeding_history, "points": bleeding_points}
    total_score += bleeding_points

    # --- 11. Active Gastroduodenal Ulcer ---
    ulcer_keywords = ["ulcer", "peptic ulcer", "gastric ulcer", "duodenal ulcer", "gastroduodenal ulcer"]
    has_ulcer = False
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for kw in ulcer_keywords:
            if kw in diag_name:
                has_ulcer = True
                break
        if has_ulcer:
            break
    if not has_ulcer:
        combined_text = pmh + " " + (data.get("present_illness") or "").lower()
        for kw in ulcer_keywords:
            if kw in combined_text:
                idx = combined_text.find(kw)
                preceding_text = combined_text[max(0, idx - 200):idx]
                if "no " not in preceding_text and "no known" not in preceding_text:
                    has_ulcer = True
                break

    ulcer_points = 4.5 if has_ulcer else 0
    details["active_gastroduodenal_ulcer"] = {"value": has_ulcer, "points": ulcer_points}
    total_score += ulcer_points

    # --- Risk Category ---
    if total_score < 7:
        risk_category = "Low risk"
        bleeding_probability = "~1.5% risk of major and clinically relevant bleeding"
    else:
        risk_category = "High risk"
        bleeding_probability = "Significantly higher bleeding risk (approximately 4-10%+)"

    return {
        "score": total_score,
        "risk_category": risk_category,
        "bleeding_probability": bleeding_probability,
        "component_details": details
    }


async def main_async(patient_id: str):
    """Main async entry point."""
    data = await get_patient_data(patient_id)
    result = compute_improve_bleeding_score(data)

    print("=" * 60)
    print("IMPROVE BLEEDING RISK SCORE")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("COMPONENT BREAKDOWN:")
    print("-" * 40)
    for component, info in result["component_details"].items():
        print(f"  {component}: value={info['value']}, points=+{info['points']}")
    print("-" * 40)
    print(f"  TOTAL SCORE: {result['score']}")
    print()
    print(f"RISK CATEGORY: {result['risk_category']}")
    print(f"BLEEDING PROBABILITY: {result['bleeding_probability']}")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(description="IMPROVE Bleeding Risk Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
