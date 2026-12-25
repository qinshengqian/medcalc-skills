#!/usr/bin/env python3
"""
MDS Specific Frailty Scale (FS-15) Calculator

Calculates the revised 15-item MDS-specific frailty score for patients
with myelodysplastic syndromes based on laboratory values, BMI, cancer
history, IADL, fatigue, and gait speed.

Reference: Wan BA, Nazha A, Starkman R, et al. Revised 15-item MDS-specific
frailty scale maintains prognostic potential. Leukemia. 2020;34:3434-3438.
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of dictionaries."""
    # Handle various result formats from MCP
    raw = None
    if isinstance(result, dict):
        raw = result.get("result", None)
    elif isinstance(result, str):
        raw = result
    elif isinstance(result, list):
        return result
    else:
        return []

    if raw is None:
        return []

    if isinstance(raw, list):
        # Check if it's the [{"sql_id": 0, "result": [...]}] format
        if len(raw) > 0 and isinstance(raw[0], dict) and "result" in raw[0]:
            inner = raw[0]["result"]
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, str):
                try:
                    return json.loads(inner)
                except:
                    return []
        return raw

    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
        if isinstance(parsed, list):
            # Check for nested sql_id format
            if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                inner = parsed[0]["result"]
                if isinstance(inner, list):
                    return inner
                elif isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except:
                        return []
            return parsed
        elif isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, str):
                try:
                    return json.loads(inner)
                except:
                    return []
        return []

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id}

    # Get laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high,
                   abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )
    data["lab_results"] = parse_mcp_result(lab_result)

    # Get vital signs for BMI
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 10
            """
        }
    )
    data["vital_signs"] = parse_mcp_result(vs_result)

    # Get admission record for clinical context (IADL, fatigue, etc.)
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   physical_examination, intact_physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1
            """
        }
    )
    data["admission"] = parse_mcp_result(admit_result)

    # Get diagnostic records for cancer history
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_seq
            """
        }
    )
    data["diagnoses"] = parse_mcp_result(diag_result)

    # Get examination reports for gait speed / walk test data
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC
            """
        }
    )
    data["exams"] = parse_mcp_result(exam_result)

    # Get patient demographics + age from visit
    pt_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.patient_name, p.gender, p.birth_date, v.patient_age
            FROM patient_information p
            LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}' AND p.is_valid = true
            ORDER BY v.admission_time DESC LIMIT 1
            """
        }
    )
    data["patient_info"] = parse_mcp_result(pt_result)

    await manager.cleanup()
    return data


def extract_lab_value(lab_results: list, item_name: str) -> dict:
    """Extract the most recent specific lab test value and its reference range."""
    for item in lab_results:
        if item_name.upper() in item.get("test_item_name", "").upper():
            try:
                value = float(item["test_result"])
            except (ValueError, TypeError):
                value = None
            return {
                "value": value,
                "unit": item.get("unit", ""),
                "normal_low": item.get("normal_low"),
                "normal_high": item.get("normal_high"),
                "abnormal_flag": item.get("abnormal_flag", ""),
                "test_item_name": item.get("test_item_name", "")
            }
    return {"value": None, "unit": "", "normal_low": None, "normal_high": None, "abnormal_flag": "", "test_item_name": item_name}


def calculate_crcl(age: int, weight_kg: float, creatinine_mgdl: float, is_male: bool) -> float:
    """Calculate creatinine clearance using Cockcroft-Gault formula."""
    if is_male:
        crcl = ((140 - age) * weight_kg) / (72 * creatinine_mgdl)
    else:
        crcl = ((140 - age) * weight_kg) / (72 * creatinine_mgdl) * 0.85
    return crcl


def extract_walk_time_from_exams(exams: list) -> float:
    """Extract 4-meter walk time from examination reports."""
    for exam in exams:
        findings = exam.get("exam_findings", "")
        conclusion = exam.get("exam_conclusion", "")
        text = findings + " " + conclusion

        # Look for "4-meter walk: X s" or "4m walk: X s" pattern
        match = re.search(r'4[- ]?meter\s+walk[:\s]+([\d.]+)\s*s', text, re.IGNORECASE)
        if match:
            return float(match.group(1))

        # Look for gait speed and calculate walk time
        match = re.search(r'gait\s+speed[:\s]+([\d.]+)\s*m/s', text, re.IGNORECASE)
        if match:
            gait_speed = float(match.group(1))
            if gait_speed > 0:
                return 4.0 / gait_speed

    return None


def extract_fatigue_from_clinical(admission: list) -> float:
    """Extract fatigue score from clinical notes. Returns None if not found."""
    for adm in admission:
        full_text = " ".join([
            adm.get("chief_complaints", ""),
            adm.get("present_illness", ""),
            adm.get("physical_examination", "")
        ])

        # Look for fatigue score pattern
        match = re.search(r'fatigue\s+(?:score\s+)?(\d+)/10', full_text, re.IGNORECASE)
        if match:
            return float(match.group(1))

        # Look for FACIT-F or other fatigue scale
        match = re.search(r'fatigue[:\s]+(\d+)(?:/10)?', full_text, re.IGNORECASE)
        if match:
            return float(match.group(1))

    return None


def assess_iadl_cooking_deficit(admission: list) -> bool:
    """Assess IADL cooking deficit from clinical notes."""
    for adm in admission:
        full_text = " ".join([
            adm.get("chief_complaints", ""),
            adm.get("present_illness", ""),
            adm.get("physical_examination", ""),
            adm.get("intact_physical_examination", "")
        ]).lower()

        cooking_keywords = [
            "cannot independently plan", "cannot independently prepare",
            "cannot independently cook", "unable to cook", "unable to prepare meals",
            "needs help with meal prep", "requires assistance with meal",
            "assistance with meal prep", "help with meal prep",
            "help with shopping", "assistance with shopping",
            "requires help with shopping", "needs help with shopping",
            "cannot plan/prepare/serve meals", "cannot independently"
        ]
        if any(kw in full_text for kw in cooking_keywords):
            return True

    return False


def calculate_fs15(data: dict) -> dict:
    """Calculate the FS-15 score from patient data."""
    lab_results = data.get("lab_results", [])
    diagnoses = data.get("diagnoses", [])
    admission = data.get("admission", [])
    vital_signs = data.get("vital_signs", [])
    patient_info = data.get("patient_info", [])
    exams = data.get("exams", [])

    # Determine gender and age
    is_male = True
    age = None
    if patient_info:
        gender = patient_info[0].get("gender", "Male")
        is_male = gender.upper() in ["MALE", "M"]
        birth_date = patient_info[0].get("birth_date")
        if birth_date:
            from datetime import datetime, date
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            age = (date.today() - birth_date).days // 365
        # Fallback to patient_age from visit
        if age is None:
            age = patient_info[0].get("patient_age")
    if age is None:
        age = 80

    # Extract lab values
    rdw = extract_lab_value(lab_results, "RDW")
    ldh = extract_lab_value(lab_results, "LDH")
    wbc = extract_lab_value(lab_results, "WBC")
    mcv = extract_lab_value(lab_results, "MCV")
    ferritin = extract_lab_value(lab_results, "Ferritin")
    retic = extract_lab_value(lab_results, "Reticulocyte")
    alp = extract_lab_value(lab_results, "ALP")
    alt = extract_lab_value(lab_results, "ALT")
    tbil = extract_lab_value(lab_results, "Total Bilirubin")
    creatinine = extract_lab_value(lab_results, "Creatinine")

    # Get BMI from vital signs
    bmi = None
    weight_kg = None
    height_m = None
    for vs in vital_signs:
        if vs.get("weight") and str(vs["weight"]).strip():
            try:
                weight_kg = float(vs["weight"])
            except ValueError:
                pass
        if vs.get("height") and str(vs["height"]).strip():
            try:
                h = float(vs["height"])
                if h > 2.5:
                    height_m = h / 100
                else:
                    height_m = h
            except ValueError:
                pass

    if weight_kg is not None and height_m is not None:
        bmi = weight_kg / (height_m ** 2)
    elif admission:
        full_text = " ".join([
            admission[0].get("physical_examination", ""),
            admission[0].get("intact_physical_examination", "")
        ])
        bmi_match = re.search(r'BMI\s+([\d.]+)', full_text)
        if bmi_match:
            bmi = float(bmi_match.group(1))

    # Check cancer history (malignancy other than MDS)
    cancer_history = False
    cancer_keywords = ["cancer", "carcinoma", "malignancy", "melanoma", "lymphoma",
                       "leukemia", "tumor", "neoplasm", "sarcoma"]
    mds_keywords = ["myelodysplastic", "mds", "myelodysplasia"]
    for diag in diagnoses:
        diag_name = diag.get("diagnosis_name", "").lower()
        if any(kw in diag_name for kw in cancer_keywords):
            if not any(kw in diag_name for kw in mds_keywords):
                cancer_history = True
                break

    # Check IADL cooking ability
    iadl_cooking_deficit = assess_iadl_cooking_deficit(admission)

    # Extract fatigue score
    fatigue_score = extract_fatigue_from_clinical(admission)

    # Extract walk time from exams
    walk_time_4m = extract_walk_time_from_exams(exams)

    # Calculate each FS-15 item
    deficits = {}
    total_deficit = 0
    total_max = 0
    items_available = 0
    items_missing = 0

    def add_item(name, deficit_val, max_val, reason, available=True):
        nonlocal total_deficit, total_max, items_available, items_missing
        deficits[name] = {"deficit": deficit_val, "max": max_val, "reason": reason}
        if available:
            items_available += 1
            total_max += max_val
            total_deficit += deficit_val
        else:
            items_missing += 1

    # 1. RDW (weight 2)
    if rdw["value"] is not None and rdw["normal_high"] is not None:
        if rdw["value"] < rdw["normal_low"] or rdw["value"] > rdw["normal_high"]:
            add_item("RDW", 2, 2, f'{rdw["value"]} {rdw["unit"]} outside {rdw["normal_low"]}-{rdw["normal_high"]}')
        else:
            add_item("RDW", 0, 2, f'{rdw["value"]} {rdw["unit"]} within normal range')
    else:
        add_item("RDW", 0, 0, "Not available", available=False)

    # 2. LDH (weight 2)
    if ldh["value"] is not None and ldh["normal_high"] is not None:
        if ldh["value"] < ldh["normal_low"] or ldh["value"] > ldh["normal_high"]:
            add_item("LDH", 2, 2, f'{ldh["value"]} {ldh["unit"]} outside {ldh["normal_low"]}-{ldh["normal_high"]}')
        else:
            add_item("LDH", 0, 2, f'{ldh["value"]} {ldh["unit"]} within normal range')
    else:
        add_item("LDH", 0, 0, "Not available", available=False)

    # 3. WBC (weight 1)
    if wbc["value"] is not None and wbc["normal_high"] is not None:
        if wbc["value"] < wbc["normal_low"] or wbc["value"] > wbc["normal_high"]:
            add_item("WBC", 1, 1, f'{wbc["value"]} {wbc["unit"]} outside {wbc["normal_low"]}-{wbc["normal_high"]}')
        else:
            add_item("WBC", 0, 1, f'{wbc["value"]} {wbc["unit"]} within normal range')
    else:
        add_item("WBC", 0, 0, "Not available", available=False)

    # 4. MCV (weight 1)
    if mcv["value"] is not None and mcv["normal_high"] is not None:
        if mcv["value"] < mcv["normal_low"] or mcv["value"] > mcv["normal_high"]:
            add_item("MCV", 1, 1, f'{mcv["value"]} {mcv["unit"]} outside {mcv["normal_low"]}-{mcv["normal_high"]}')
        else:
            add_item("MCV", 0, 1, f'{mcv["value"]} {mcv["unit"]} within normal range')
    else:
        add_item("MCV", 0, 0, "Not available", available=False)

    # 5. Ferritin (weight 1)
    if ferritin["value"] is not None and ferritin["normal_high"] is not None:
        if ferritin["value"] < ferritin["normal_low"] or ferritin["value"] > ferritin["normal_high"]:
            add_item("Ferritin", 1, 1, f'{ferritin["value"]} {ferritin["unit"]} outside {ferritin["normal_low"]}-{ferritin["normal_high"]}')
        else:
            add_item("Ferritin", 0, 1, f'{ferritin["value"]} {ferritin["unit"]} within normal range')
    else:
        add_item("Ferritin", 0, 0, "Not available", available=False)

    # 6. Reticulocyte count (weight 1)
    if retic["value"] is not None and retic["normal_high"] is not None:
        if retic["value"] < retic["normal_low"] or retic["value"] > retic["normal_high"]:
            add_item("Reticulocyte", 1, 1, f'{retic["value"]} {retic["unit"]} outside {retic["normal_low"]}-{retic["normal_high"]}')
        else:
            add_item("Reticulocyte", 0, 1, f'{retic["value"]} {retic["unit"]} within normal range')
    else:
        add_item("Reticulocyte", 0, 0, "Not available", available=False)

    # 7. ALP (weight 1)
    if alp["value"] is not None and alp["normal_high"] is not None:
        if alp["value"] < alp["normal_low"] or alp["value"] > alp["normal_high"]:
            add_item("ALP", 1, 1, f'{alp["value"]} {alp["unit"]} outside {alp["normal_low"]}-{alp["normal_high"]}')
        else:
            add_item("ALP", 0, 1, f'{alp["value"]} {alp["unit"]} within normal range')
    else:
        add_item("ALP", 0, 0, "Not available", available=False)

    # 8. ALT (weight 1)
    if alt["value"] is not None and alt["normal_high"] is not None:
        if alt["value"] < alt["normal_low"] or alt["value"] > alt["normal_high"]:
            add_item("ALT", 1, 1, f'{alt["value"]} {alt["unit"]} outside {alt["normal_low"]}-{alt["normal_high"]}')
        else:
            add_item("ALT", 0, 1, f'{alt["value"]} {alt["unit"]} within normal range')
    else:
        add_item("ALT", 0, 0, "Not available", available=False)

    # 9. Total Bilirubin (weight 1, deficit if >1.5x ULN)
    if tbil["value"] is not None and tbil["normal_high"] is not None:
        uln = tbil["normal_high"]
        if tbil["value"] > 1.5 * uln:
            add_item("TBIL", 1, 1, f'{tbil["value"]} {tbil["unit"]} > 1.5x ULN ({1.5 * uln:.1f})')
        else:
            add_item("TBIL", 0, 1, f'{tbil["value"]} {tbil["unit"]} ≤ 1.5x ULN ({1.5 * uln:.1f})')
    else:
        add_item("TBIL", 0, 0, "Not available", available=False)

    # 10. Creatinine Clearance (weight 1)
    crcl_value = None
    if creatinine["value"] is not None and weight_kg is not None and age is not None:
        crcl_value = calculate_crcl(age, weight_kg, creatinine["value"], is_male)
        if crcl_value < 30:
            add_item("CrCl", 1, 1, f'{crcl_value:.1f} mL/min < 30')
        elif crcl_value < 60:
            add_item("CrCl", 0.5, 1, f'{crcl_value:.1f} mL/min (30-59)')
        else:
            add_item("CrCl", 0, 1, f'{crcl_value:.1f} mL/min ≥ 60')
    else:
        add_item("CrCl", 0, 0, "Insufficient data", available=False)

    # 11. BMI (weight 1)
    if bmi is not None:
        if bmi < 18.5 or bmi >= 30:
            add_item("BMI", 1, 1, f'BMI {bmi:.1f} (underweight or obese)')
        elif 25 <= bmi < 30:
            add_item("BMI", 0.5, 1, f'BMI {bmi:.1f} (overweight)')
        else:
            add_item("BMI", 0, 1, f'BMI {bmi:.1f} (normal)')
    else:
        add_item("BMI", 0, 0, "Not available", available=False)

    # 12. Cancer History (weight 1)
    if cancer_history:
        add_item("Cancer_History", 1, 1, "Current or prior malignancy (other than MDS)")
    else:
        add_item("Cancer_History", 0, 1, "No malignancy other than MDS")

    # 13. IADL Cooking (weight 1)
    if iadl_cooking_deficit:
        add_item("IADL_Cooking", 1, 1, "Cannot independently plan/prepare/serve meals")
    else:
        add_item("IADL_Cooking", 0, 1, "Independent meal preparation")

    # 14. Fatigue Score (weight 1)
    if fatigue_score is not None:
        if fatigue_score >= 7:
            add_item("Fatigue", 1, 1, f'Fatigue score {fatigue_score}/10 ≥ 7')
        elif fatigue_score >= 4:
            add_item("Fatigue", 0.5, 1, f'Fatigue score {fatigue_score}/10 (4-6)')
        else:
            add_item("Fatigue", 0, 1, f'Fatigue score {fatigue_score}/10 < 4')
    else:
        # Infer from clinical context
        has_fatigue_complaint = False
        for adm in admission:
            cc = adm.get("chief_complaints", "").lower()
            pi = adm.get("present_illness", "").lower()
            if "fatigue" in cc or "fatigue" in pi:
                has_fatigue_complaint = True
                break
        if has_fatigue_complaint:
            fatigue_score = 5
            add_item("Fatigue", 0.5, 1, f'Fatigue score inferred {fatigue_score}/10 (4-6) from clinical presentation')
        else:
            add_item("Fatigue", 0, 1, "No fatigue documented")

    # 15. 4-m Walk Test (weight 1)
    gait_speed = None
    if walk_time_4m is not None:
        gait_speed = round(4.0 / walk_time_4m, 2)
        if walk_time_4m > 6.67:
            add_item("Walk_Test", 1, 1, f'4m walk {walk_time_4m:.2f}s > 6.67s (gait speed {gait_speed} m/s)')
        elif walk_time_4m >= 4.0:
            add_item("Walk_Test", 0.5, 1, f'4m walk {walk_time_4m:.2f}s (4-6.67s, gait speed {gait_speed} m/s)')
        else:
            add_item("Walk_Test", 0, 1, f'4m walk {walk_time_4m:.2f}s < 4s (gait speed {gait_speed} m/s)')
    else:
        add_item("Walk_Test", 0, 0, "Walk test data not available", available=False)

    # Calculate FS-15 score
    missing_ratio = items_missing / 15
    if missing_ratio > 0.2:
        fs15_score = None
        category = "Cannot calculate - too many missing items"
        survival_note = "N/A"
    elif total_max > 0:
        fs15_score = total_deficit / total_max
        if fs15_score <= 0.2:
            category = "Robust"
            survival_note = "Best prognosis"
        elif fs15_score <= 0.4:
            category = "Intermediate"
            survival_note = "~37 months predicted actuarial survival"
        else:
            category = "Most Frail"
            survival_note = "~18 months predicted actuarial survival"
    else:
        fs15_score = 0
        category = "Unknown"
        survival_note = "N/A"

    return {
        "fs15_score": round(fs15_score, 3) if fs15_score is not None else None,
        "category": category,
        "predicted_survival": survival_note,
        "total_deficit": total_deficit,
        "total_max": total_max,
        "items_available": items_available,
        "items_missing": items_missing,
        "items": deficits,
        "patient_data_summary": {
            "age": age,
            "gender": "Male" if is_male else "Female",
            "bmi": round(bmi, 1) if bmi else None,
            "crcl_ml_min": round(crcl_value, 1) if crcl_value else None,
            "cancer_history": cancer_history,
            "gait_speed_ms": gait_speed,
            "walk_time_4m": walk_time_4m,
            "fatigue_score": fatigue_score,
            "iadl_cooking_deficit": iadl_cooking_deficit
        }
    }


def format_output(result: dict) -> str:
    """Format the calculation results for display."""
    lines = []
    lines.append("=" * 60)
    lines.append("MDS SPECIFIC FRAILTY SCALE (FS-15) RESULTS")
    lines.append("=" * 60)

    ps = result["patient_data_summary"]
    lines.append(f"\nPatient Summary:")
    lines.append(f"  Age: {ps['age']} | Gender: {ps['gender']}")
    lines.append(f"  BMI: {ps['bmi']:.1f} kg/m²" if ps['bmi'] else "  BMI: N/A")
    lines.append(f"  CrCl: {ps['crcl_ml_min']:.1f} mL/min" if ps['crcl_ml_min'] else "  CrCl: N/A")
    lines.append(f"  Gait Speed: {ps['gait_speed_ms']} m/s" if ps['gait_speed_ms'] else "  Gait Speed: N/A")
    lines.append(f"  4m Walk Time: {ps['walk_time_4m']:.2f}s" if ps['walk_time_4m'] else "  4m Walk Time: N/A")
    lines.append(f"  Fatigue: {ps['fatigue_score']}/10" if ps['fatigue_score'] else "  Fatigue: N/A")
    lines.append(f"  Cancer History (non-MDS): {'Yes' if ps['cancer_history'] else 'No'}")
    lines.append(f"  IADL Cooking Deficit: {'Yes' if ps['iadl_cooking_deficit'] else 'No'}")

    lines.append(f"\n{'─' * 60}")
    lines.append("FS-15 Item Details:")
    lines.append(f"{'─' * 60}")
    for item_name, val in result["items"].items():
        status = "DEFICIT" if val["deficit"] > 0 else "Normal"
        max_str = str(val['max']) if val['max'] > 0 else "N/A"
        lines.append(f"  {item_name}: {val['reason']} [{status}, score={val['deficit']}/{max_str}]")

    lines.append(f"\n{'═' * 60}")
    if result["fs15_score"] is not None:
        lines.append(f"FS-15 SCORE: {result['fs15_score']:.3f}")
        lines.append(f"  (Deficit sum: {result['total_deficit']:.1f} / Max possible: {result['total_max']})")
        lines.append(f"  (Items available: {result['items_available']}/15, Missing: {result['items_missing']})")
        lines.append(f"\nCATEGORY: {result['category']}")
        lines.append(f"PREDICTED SURVIVAL: {result['predicted_survival']}")
    else:
        lines.append(f"FS-15 SCORE: Cannot calculate")
        lines.append(f"  Too many missing items ({result['items_missing']}/15)")
    lines.append(f"\n{'═' * 60}")

    lines.append("\nInterpretation:")
    if result["fs15_score"] is not None:
        if result["fs15_score"] > 0.4:
            lines.append("  • Patient is classified as MOST FRAIL")
            lines.append("  • Higher risk of treatment-related adverse events")
            lines.append("  • Lower response rates to hypomethylating agents expected")
            lines.append("  • Consider supportive care focus with transfusion support")
            lines.append("  • If disease-modifying therapy pursued, dose adjustments and")
            lines.append("    close monitoring for toxicity are essential")
        elif result["fs15_score"] > 0.2:
            lines.append("  • Patient has INTERMEDIATE frailty")
            lines.append("  • May tolerate therapy with dose adjustments")
            lines.append("  • Monitor closely for treatment toxicity")
        else:
            lines.append("  • Patient is ROBUST")
            lines.append("  • Likely to tolerate disease-modifying therapy")
    lines.append("=" * 60)

    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(description="MDS Specific Frailty Scale (FS-15) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in EHR database")
    args = parser.parse_args()

    data = await get_patient_data(args.patient_id)
    result = calculate_fs15(data)
    print(format_output(result))


if __name__ == "__main__":
    asyncio.run(main())
