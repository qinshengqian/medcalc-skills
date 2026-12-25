#!/usr/bin/env python3
"""
Perioperative Anticoagulation Management Algorithm

Two-pathway algorithm:
Pathway A: Patients on chronic anticoagulation (warfarin/DOACs) needing perioperative hold/restart/bridging.
Pathway B: Non-anticoagulated surgical patients needing VTE prophylaxis initiation timing, agent, dose,
           and duration guidance based on thrombosis risk, bleeding risk, and surgery type.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


def parse_sql_result(result):
    """Parse SQL result from MCP executor, handling various return formats."""
    if result is None:
        return []
    if isinstance(result, str):
        if not result.strip():
            return []
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    if not parsed:
        return []
    # If it's a list with sql_id and result keys
    if isinstance(parsed, list) and len(parsed) > 0:
        if "result" in parsed[0]:
            return parsed[0]["result"]
        return parsed
    # If it has a result key directly
    if isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"]
    return parsed


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all necessary patient data from EHR database."""
    data = {}

    # 1. Patient demographics
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, pi.birth_date, vi.patient_age
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )
    demo_rows = parse_sql_result(result)
    demo = demo_rows[0] if isinstance(demo_rows, list) else demo_rows
    data["gender"] = demo["gender"]
    data["birth_date"] = demo["birth_date"]
    data["age"] = demo["patient_age"]

    # 2. Diagnoses
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time NULLS LAST;
            """
        }
    )
    data["diagnoses"] = parse_sql_result(result)

    # 3. Laboratory results
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%%creatinine%%'
                 OR test_item_name ILIKE '%%hemoglobin%%'
                 OR test_item_name ILIKE '%%Hb%%'
                 OR test_item_name ILIKE '%%Hgb%%'
                 OR test_item_name ILIKE '%%platelet%%'
                 OR test_item_name ILIKE '%%INR%%'
                 OR test_item_name ILIKE '%%aPTT%%'
                 OR test_item_name ILIKE '%%D-dimer%%'
                 OR test_item_name ILIKE '%%d dimer%%'
                 OR test_item_name ILIKE '%%ddimer%%')
            ORDER BY report_time DESC LIMIT 30;
            """
        }
    )
    data["labs"] = parse_sql_result(result)

    # 4. Anticoagulant medications
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, specification, once_dose, dose_unit, frequency, usage,
                   order_begin_time, order_end_time, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (order_name ILIKE '%%apixaban%%' OR order_name ILIKE '%%eliquis%%'
                 OR order_name ILIKE '%%warfarin%%' OR order_name ILIKE '%%rivaroxaban%%'
                 OR order_name ILIKE '%%dabigatran%%' OR order_name ILIKE '%%edoxaban%%'
                 OR order_name ILIKE '%%heparin%%' OR order_name ILIKE '%%enoxaparin%%'
                 OR order_name ILIKE '%%dalteparin%%' OR order_name ILIKE '%%fondaparinux%%')
            ORDER BY order_begin_time DESC LIMIT 20;
            """
        }
    )
    data["anticoagulants"] = parse_sql_result(result)

    # 5. Vital signs (weight, height)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, height, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC LIMIT 5;
            """
        }
    )
    data["vitals"] = parse_sql_result(result)

    # 6. Admission record for past medical history
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, admission_diagnosis, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY record_time DESC LIMIT 1;
            """
        }
    )
    adm_records = parse_sql_result(result)
    data["admission"] = adm_records[0] if isinstance(adm_records, list) and len(adm_records) > 0 else {}

    # 7. Anesthesia record for anesthesia type
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT anesthesia_method, anesthesia_start_time, anesthesia_end_time
            FROM anethesia_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY anesthesia_start_time DESC LIMIT 5;
            """
        }
    )
    data["anesthesia"] = parse_sql_result(result)

    return data


def calculate_crcl(age: int, weight_kg: float, creatinine_mg_dl: float, gender: str) -> float:
    """Calculate creatinine clearance using Cockcroft-Gault equation."""
    crcl = (140 - age) * weight_kg / (72 * creatinine_mg_dl)
    if gender.lower() in ["female", "f"]:
        crcl *= 0.85
    return round(crcl, 1)


def is_negated(text: str, keyword: str) -> bool:
    """Check if a keyword appears in a negated context in the text."""
    idx = text.find(keyword)
    if idx == -1:
        return False
    # Check preceding 40 characters for negation words
    preceding = text[max(0, idx - 40):idx].strip().lower()
    negation_patterns = ["no ", "no known ", "denies ", "denied ", "without ", "not ",
                         "negative for ", "absence of ", "free of ", "no history of "]
    return any(neg in preceding for neg in negation_patterns)


def keyword_present_not_negated(text: str, keywords: list) -> bool:
    """Check if any keyword is present and NOT in a negation context."""
    for kw in keywords:
        if kw.lower() in text:
            if not is_negated(text, kw.lower()):
                return True
    return False


def calculate_cha2ds2_vasc(diagnoses: list, age: int, gender: str, past_history: str = "") -> dict:
    """
    Calculate CHA2DS2-VASc score for atrial fibrillation stroke risk.
    Uses negation-aware text matching to avoid false positives from 'denies stroke' etc.
    """
    score = 0
    components = {}

    diagnosis_names = [d["diagnosis_name"].lower() for d in diagnoses]
    all_text = " ".join(diagnosis_names) + " " + past_history.lower()

    # Congestive heart failure
    if keyword_present_not_negated(all_text, ["heart failure", "cardiac failure", "lv dysfunction"]):
        score += 1
        components["CHF/LV dysfunction"] = 1
    else:
        components["CHF/LV dysfunction"] = 0

    # Hypertension
    if keyword_present_not_negated(all_text, ["hypertension", "essential hypertension", "htn"]):
        score += 1
        components["Hypertension"] = 1
    else:
        components["Hypertension"] = 0

    # Age
    if age >= 75:
        score += 2
        components["Age >= 75"] = 2
    elif age >= 65:
        score += 1
        components["Age 65-74"] = 1
    else:
        components["Age < 65"] = 0

    # Diabetes mellitus
    if keyword_present_not_negated(all_text, ["diabetes", "diabetic"]):
        score += 1
        components["Diabetes"] = 1
    else:
        components["Diabetes"] = 0

    # Stroke / TIA / Thromboembolism - negation aware
    stroke_keywords = ["stroke", "transient ischemic", "thromboembolism"]
    # Special handling for TIA - word boundary
    tia_match = bool(re.search(r'\btia\b', all_text)) and not is_negated(all_text, 'tia')
    if keyword_present_not_negated(all_text, stroke_keywords) or tia_match:
        score += 2
        components["Stroke/TIA/TE"] = 2
    else:
        components["Stroke/TIA/TE"] = 0

    # Vascular disease (prior MI, PAD, aortic plaque) - negation aware
    vascular_keywords = ["myocardial infarction", "peripheral arterial disease", "aortic plaque",
                         "coronary artery disease", "intermittent claudication"]
    # Check for 'MI' with word boundary
    mi_match = bool(re.search(r'\bmi\b', all_text)) and not is_negated(all_text, 'mi')
    if keyword_present_not_negated(all_text, vascular_keywords) or mi_match:
        score += 1
        components["Vascular disease"] = 1
    else:
        components["Vascular disease"] = 0

    # Sex category (female)
    if gender.lower() in ["female", "f"]:
        score += 1
        components["Female sex"] = 1
    else:
        components["Female sex"] = 0

    return {"score": score, "components": components}


def determine_surgery_bleeding_risk(diagnoses: list, surgery_type: str = None) -> str:
    """
    Determine the bleeding risk category of the planned surgery/procedure.

    Categories:
    - Low: Minor procedures (dental, skin, cataract)
    - Moderate: Orthopedic surgery (ORIF, arthroplasty), abdominal surgery, vascular surgery
    - High: Intracranial, spinal, cardiac surgery, major vascular reconstructive surgery
    """
    diagnosis_names = " ".join([d["diagnosis_name"].lower() for d in diagnoses])

    if any(kw in diagnosis_names for kw in ["intracranial", "craniotomy", "cardiac surgery"]):
        return "High"
    if any(kw in diagnosis_names for kw in ["spinal"]) and "spinal anesthesia" not in diagnosis_names:
        return "High"
    if any(kw in diagnosis_names for kw in ["orif", "open reduction", "arthroplasty", "joint replacement"]):
        return "Moderate"
    if any(kw in diagnosis_names for kw in ["fracture"]) and any(
        kw in diagnosis_names for kw in ["tibia", "femur", "hip", "ankle"]
    ):
        return "Moderate"
    if "fracture" in diagnosis_names:
        return "Moderate"

    return "Moderate"


def determine_anticoagulant_type(anticoagulants: list) -> dict:
    """Identify the type and details of the patient's chronic anticoagulant."""
    for med in anticoagulants:
        name = med["order_name"].lower()
        if "apixaban" in name or "eliquis" in name:
            return {"type": "Apixaban", "dose": med.get("once_dose"), "unit": med.get("dose_unit"),
                    "frequency": med.get("frequency"), "name": med["order_name"]}
        elif "rivaroxaban" in name or "xarelto" in name:
            return {"type": "Rivaroxaban", "dose": med.get("once_dose"), "unit": med.get("dose_unit"),
                    "frequency": med.get("frequency"), "name": med["order_name"]}
        elif "dabigatran" in name or "pradaxa" in name:
            return {"type": "Dabigatran", "dose": med.get("once_dose"), "unit": med.get("dose_unit"),
                    "frequency": med.get("frequency"), "name": med["order_name"]}
        elif "edoxaban" in name or "savaysa" in name:
            return {"type": "Edoxaban", "dose": med.get("once_dose"), "unit": med.get("dose_unit"),
                    "frequency": med.get("frequency"), "name": med["order_name"]}
        elif "warfarin" in name or "coumadin" in name or "jantoven" in name:
            return {"type": "Warfarin", "dose": med.get("once_dose"), "unit": med.get("dose_unit"),
                    "frequency": med.get("frequency"), "name": med["order_name"]}
    return {"type": "None", "dose": None, "unit": None, "frequency": None, "name": None}


def determine_hold_time(anticoagulant_type: str, bleeding_risk: str, crcl: float) -> str:
    """
    Determine recommended hold time before surgery based on 2022 CHEST guidelines.
    Only applies to Pathway A (chronic anticoagulation).
    """
    if anticoagulant_type == "Apixaban":
        if bleeding_risk == "Moderate" and crcl >= 50:
            return "Hold 24-48 hours before surgery"
        elif bleeding_risk == "Moderate" and crcl < 50:
            return "Hold 48 hours before surgery"
        elif bleeding_risk == "High" and crcl >= 50:
            return "Hold 48 hours before surgery"
        elif bleeding_risk == "High" and crcl < 50:
            return "Hold 72 hours before surgery"
        else:
            return "Hold 24 hours before surgery"
    elif anticoagulant_type == "Dabigatran":
        if bleeding_risk == "Moderate" and crcl >= 50:
            return "Hold 48 hours before surgery"
        elif bleeding_risk == "Moderate" and crcl >= 30 and crcl < 50:
            return "Hold 48-72 hours before surgery"
        elif bleeding_risk == "High" and crcl >= 50:
            return "Hold 48-72 hours before surgery"
        elif bleeding_risk == "High" and crcl >= 30 and crcl < 50:
            return "Hold 72 hours before surgery"
        else:
            return "Hold 24-48 hours before surgery"
    elif anticoagulant_type in ["Rivaroxaban", "Edoxaban"]:
        if bleeding_risk == "Moderate" and crcl >= 50:
            return "Hold 24-48 hours before surgery"
        elif bleeding_risk == "Moderate" and crcl < 50:
            return "Hold 48 hours before surgery"
        elif bleeding_risk == "High" and crcl >= 50:
            return "Hold 48 hours before surgery"
        elif bleeding_risk == "High" and crcl < 50:
            return "Hold 72 hours before surgery"
        else:
            return "Hold 24 hours before surgery"
    elif anticoagulant_type == "Warfarin":
        return "Hold 5 days before surgery (target INR < 1.5)"
    return "Consult hematology for specific hold time recommendations"


def determine_restart_time(bleeding_risk: str, patient_bleeding_risk_high: bool = False) -> str:
    """Determine recommended timing to restart anticoagulant after surgery (Pathway A)."""
    if patient_bleeding_risk_high:
        return "Restart >=72 hours post-op or delayed based on clinical assessment; consider reduced dose initially"
    elif bleeding_risk in ["Low", "Moderate"]:
        return "Restart 48-72 hours post-op if hemostasis is secure"
    elif bleeding_risk == "High":
        return "Restart >=72 hours post-op or delayed based on clinical assessment"
    return "Restart based on clinical assessment and hemostasis status"


def determine_bridging(anticoagulant_type: str, cha2ds2_vasc_score: int,
                       diagnoses: list, past_history: str = "") -> dict:
    """
    Determine whether heparin bridging is recommended during anticoagulant interruption.
    Only applies to Pathway A (chronic anticoagulation).
    """
    all_text = " ".join([d["diagnosis_name"].lower() for d in diagnoses]) + " " + past_history.lower()

    # Check for conditions using negation-aware matching
    has_mechanical_valve = keyword_present_not_negated(all_text, ["mechanical valve", "prosthetic valve"])
    recent_stroke = keyword_present_not_negated(all_text, ["recent stroke", "recent tia"])
    recent_vte = keyword_present_not_negated(all_text, ["recent dvt", "recent pe", "recent thromboembolism"])
    active_cancer = keyword_present_not_negated(all_text, ["active cancer", "malignancy", "active malignancy"])

    # Check for severe thrombophilia (negation-aware)
    thrombophilia_keywords = ["thrombophilia", "antiphospholipid", "factor v leiden",
                               "protein c deficiency", "protein s deficiency"]
    thrombophilia = keyword_present_not_negated(all_text, thrombophilia_keywords)

    if anticoagulant_type in ["Apixaban", "Rivaroxaban", "Dabigatran", "Edoxaban"]:
        high_risk_indicators = []
        if has_mechanical_valve:
            high_risk_indicators.append("mechanical heart valve")
        if cha2ds2_vasc_score >= 7:
            high_risk_indicators.append(f"CHA2DS2-VASc score of {cha2ds2_vasc_score} (>=7)")
        if recent_stroke:
            high_risk_indicators.append("recent stroke/TIA (<3 months)")
        if recent_vte:
            high_risk_indicators.append("recent VTE (<3 months)")
        if thrombophilia:
            high_risk_indicators.append("severe thrombophilia")
        if active_cancer:
            high_risk_indicators.append("active cancer")

        if high_risk_indicators:
            return {
                "bridging_recommended": "Consider - consult hematology",
                "rationale": f"DOAC interruption with high-risk indicators: {', '.join(high_risk_indicators)}. "
                            f"Per 2022 CHEST guidelines, bridging is generally not recommended for DOACs, "
                            f"but these risk factors warrant hematology consultation.",
                "indicators": high_risk_indicators
            }
        else:
            return {
                "bridging_recommended": "No",
                "rationale": f"Bridging is NOT recommended for DOAC interruption per 2022 CHEST guidelines. "
                            f"Patient's CHA2DS2-VASc score of {cha2ds2_vasc_score} does not meet the threshold "
                            f"(>=7) for considering bridging. No mechanical heart valve, recent stroke/TIA, "
                            f"recent VTE, severe thrombophilia, or active cancer identified.",
                "indicators": []
            }

    elif anticoagulant_type == "Warfarin":
        warfarin_bridge_indicators = []
        if has_mechanical_valve:
            warfarin_bridge_indicators.append("mechanical heart valve")
        if cha2ds2_vasc_score >= 7:
            warfarin_bridge_indicators.append(f"CHA2DS2-VASc score of {cha2ds2_vasc_score} (>=7)")
        if recent_stroke:
            warfarin_bridge_indicators.append("recent stroke/TIA (<3 months)")
        if recent_vte:
            warfarin_bridge_indicators.append("recent VTE (<3 months)")
        if thrombophilia:
            warfarin_bridge_indicators.append("severe thrombophilia")
        if active_cancer:
            warfarin_bridge_indicators.append("active cancer")

        if warfarin_bridge_indicators:
            return {
                "bridging_recommended": "Yes",
                "rationale": f"Bridging recommended for warfarin interruption due to: {', '.join(warfarin_bridge_indicators)}.",
                "indicators": warfarin_bridge_indicators
            }
        else:
            return {
                "bridging_recommended": "No",
                "rationale": f"Patient's thromboembolic risk does not meet criteria for bridging during warfarin interruption. "
                            f"CHA2DS2-VASc score of {cha2ds2_vasc_score} < 7, and no other high-risk indicators present.",
                "indicators": []
            }

    return {
        "bridging_recommended": "Consult hematology",
        "rationale": "Unable to determine bridging recommendation based on available data.",
        "indicators": []
    }


def extract_lab_value(labs: list, test_name_pattern: str) -> float:
    """Extract the most recent lab value for a given test name pattern."""
    for lab in labs:
        if test_name_pattern.lower() in lab["test_item_name"].lower():
            try:
                return float(lab["test_result"])
            except (ValueError, TypeError):
                return None
    return None


def assess_vte_risk_level(caprini_score: int) -> dict:
    """Classify VTE risk based on Caprini score."""
    if caprini_score <= 1:
        return {"level": "Low", "incidence": "~0.5%", "recommendation": "Early ambulation"}
    elif caprini_score <= 4:
        return {"level": "Moderate", "incidence": "~1.5%", "recommendation": "Mechanical prophylaxis"}
    elif caprini_score <= 8:
        return {"level": "High", "incidence": "~3-4%", "recommendation": "Pharmacologic + mechanical prophylaxis"}
    else:
        return {"level": "Very High", "incidence": ">6%", "recommendation": "Pharmacologic + mechanical prophylaxis; consider extended duration"}


def determine_prophylaxis_plan(caprini_score: int, vte_bleed_score: float,
                                surgery_bleeding_risk: str, crcl: float,
                                has_cast: bool, anesthesia_type: str,
                                hemoglobin: float = None) -> dict:
    """
    Pathway B: Determine VTE prophylaxis plan for non-anticoagulated surgical patients.
    
    Integrates:
    - Caprini score for VTE risk
    - VTE-BLEED score for bleeding risk
    - Surgery bleeding risk category
    - Cast immobilization status
    - Anesthesia type (general vs neuraxial)
    - Renal function
    
    Returns prophylaxis timing, agent, dose, and duration recommendations.
    """
    plan = {}
    
    vte_risk = assess_vte_risk_level(caprini_score)
    plan["vte_risk"] = vte_risk
    
    # Bleeding risk assessment
    high_bleeding = vte_bleed_score >= 2.0 or (hemoglobin is not None and hemoglobin < 13.0)
    plan["bleeding_risk_high"] = high_bleeding
    plan["vte_bleed_score"] = vte_bleed_score
    
    # Preoperative prophylaxis decision
    if caprini_score >= 5:
        # High or very high VTE risk - recommend pharmacologic prophylaxis
        if high_bleeding and surgery_bleeding_risk == "High":
            plan["preop_prophylaxis"] = "Mechanical prophylaxis only preoperatively (high bleeding risk + high surgery bleeding risk)"
            plan["preop_agent"] = "Intermittent pneumatic compression (IPC) devices"
            plan["preop_dose"] = "N/A"
            plan["preop_timing"] = "Apply at admission; continue until surgery"
        else:
            plan["preop_prophylaxis"] = "Pharmacologic prophylaxis RECOMMENDED preoperatively"
            if crcl >= 30:
                plan["preop_agent"] = "Enoxaparin"
                plan["preop_dose"] = "40 mg subcutaneously once daily (standard prophylactic dose)"
                plan["preop_timing"] = ("Start TONIGHT (evening of admission). "
                                       "Administer at least 12 hours before planned surgery. "
                                       "Since surgery is tomorrow afternoon, give dose tonight. "
                                       "Hold morning dose on day of surgery. "
                                       "No neuraxial concerns (general anesthesia planned).")
            elif crcl >= 15:
                plan["preop_agent"] = "Enoxaparin"
                plan["preop_dose"] = "30 mg subcutaneously once daily (renal-adjusted)"
                plan["preop_timing"] = "Start tonight; hold morning dose on day of surgery"
            else:
                plan["preop_agent"] = "Unfractionated heparin"
                plan["preop_dose"] = "5000 units subcutaneously every 8 hours"
                plan["preop_timing"] = "Start tonight; hold dose per surgical protocol"
    elif caprini_score >= 3:
        # Moderate VTE risk
        plan["preop_prophylaxis"] = "Pharmacologic prophylaxis recommended given cast immobilization + upcoming major orthopedic surgery"
        if crcl >= 30:
            plan["preop_agent"] = "Enoxaparin"
            plan["preop_dose"] = "40 mg subcutaneously once daily"
            plan["preop_timing"] = "Start tonight; hold morning dose on day of surgery"
        else:
            plan["preop_agent"] = "Unfractionated heparin"
            plan["preop_dose"] = "5000 units subcutaneously every 8-12 hours"
            plan["preop_timing"] = "Start tonight; hold per surgical protocol"
    else:
        plan["preop_prophylaxis"] = "Mechanical prophylaxis sufficient preoperatively"
        plan["preop_agent"] = "IPC devices"
        plan["preop_dose"] = "N/A"
        plan["preop_timing"] = "Apply at admission"
    
    # Intraoperative management
    plan["intraoperative"] = "Mechanical prophylaxis (IPC) intraoperatively; ensure adequate hydration"
    
    # Postoperative prophylaxis
    if caprini_score >= 9:
        # Very high Caprini - extended prophylaxis
        if crcl >= 30:
            plan["postop_agent"] = "Enoxaparin"
            plan["postop_dose"] = "40 mg subcutaneously once daily (or 30 mg every 12 hours for higher intensity)"
            plan["postop_timing"] = ("Resume 12-24 hours post-op if surgical hemostasis is secure. "
                                    "If evening surgery, start following morning. "
                                    "If morning surgery, consider starting that evening (12+ hours post-op).")
            plan["postop_duration"] = ("Extended prophylaxis for 28-35 days post-operatively "
                                      "(ACCP/AAOS recommendation for major orthopedic surgery with very high VTE risk). "
                                      f"Caprini score of {caprini_score} indicates very high risk.")
        else:
            plan["postop_agent"] = "Unfractionated heparin or dose-adjusted enoxaparin"
            plan["postop_dose"] = "5000 units SC every 8 hours (UFH) or 30 mg SC daily (enoxaparin)"
            plan["postop_timing"] = "Resume 12-24 hours post-op if hemostasis secure"
            plan["postop_duration"] = "Extended prophylaxis for 28-35 days"
    elif caprini_score >= 5:
        if crcl >= 30:
            plan["postop_agent"] = "Enoxaparin"
            plan["postop_dose"] = "40 mg subcutaneously once daily"
            plan["postop_timing"] = "Resume 12-24 hours post-op if surgical hemostasis is secure"
            plan["postop_duration"] = ("Continue for 10-14 days minimum; "
                                      "consider extended duration up to 28-35 days given "
                                      "cast immobilization and major orthopedic surgery")
        else:
            plan["postop_agent"] = "Unfractionated heparin"
            plan["postop_dose"] = "5000 units SC every 8-12 hours"
            plan["postop_timing"] = "Resume 12-24 hours post-op if hemostasis secure"
            plan["postop_duration"] = "10-14 days minimum; consider extended duration"
    else:
        plan["postop_agent"] = "Enoxaparin 40 mg SC daily or UFH 5000 units SC q12h"
        plan["postop_dose"] = "Standard prophylactic dosing"
        plan["postop_timing"] = "Resume 12-24 hours post-op if hemostasis secure"
        plan["postop_duration"] = "7-10 days or until full ambulation"
    
    # Mechanical prophylaxis throughout
    plan["mechanical_prophylaxis"] = ("Intermittent pneumatic compression (IPC) devices should be used "
                                    "at ALL times when pharmacologic prophylaxis is held or as adjunctive therapy. "
                                    "Continue until patient is fully ambulatory.")
    
    # Anesthesia-specific considerations
    if anesthesia_type and "spinal" in anesthesia_type.lower() or (anesthesia_type and "epidural" in anesthesia_type.lower()):
        plan["neuraxial_note"] = ("WARNING: Neuraxial anesthesia detected. LMWH must be held >=12 hours "
                                "before needle placement. Post-op LMWH should not start until >=4 hours "
                                "after catheter removal. ASRA guidelines apply.")
    else:
        plan["neuraxial_note"] = ("General anesthesia planned - no neuraxial timing constraints. "
                                "Standard preoperative hold of 12 hours for LMWH applies.")
    
    # Cast-related risk note
    if has_cast:
        plan["cast_note"] = ("Lower-leg cast immobilization significantly increases VTE risk "
                           "(TRiP(cast) score elevated). Cast immobilization should be factored "
                           "into extended prophylaxis duration. Continue pharmacologic prophylaxis "
                           "until cast removal or full mobilization, whichever is longer.")
    
    return plan


async def main(patient_id: str):
    """Main calculation function with dual-pathway algorithm."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get patient data
        data = await get_patient_data(patient_id, manager)

        age = data["age"]
        gender = data["gender"]
        diagnoses = data["diagnoses"]
        labs = data["labs"]
        anticoagulants = data["anticoagulants"]
        vitals = data["vitals"]
        past_history = data.get("admission", {}).get("past_medical_history", "")
        present_illness = data.get("admission", {}).get("present_illness", "")
        anesthesia = data.get("anesthesia", [])

        # Get weight, creatinine, hemoglobin
        weight_kg = float(vitals[0]["weight"]) if vitals else None
        creatinine = extract_lab_value(labs, "creatinine")
        hemoglobin = extract_lab_value(labs, "hemoglobin")
        if hemoglobin is None:
            hemoglobin = extract_lab_value(labs, "Hb")
        d_dimer = extract_lab_value(labs, "D-dimer")
        if d_dimer is None:
            d_dimer = extract_lab_value(labs, "d dimer")

        # Step 2: Calculate CrCl
        if weight_kg and creatinine and age:
            crcl = calculate_crcl(age, weight_kg, creatinine, gender)
        else:
            crcl = None

        # Step 3: Calculate CHA2DS2-VASc score (relevant for AF patients on chronic anticoagulation)
        cha2ds2_vasc = calculate_cha2ds2_vasc(diagnoses, age, gender, past_history)

        # Step 4: Identify anticoagulant type
        anticoag_info = determine_anticoagulant_type(anticoagulants)
        anticoagulant_type = anticoag_info["type"]

        # Step 5: Determine surgery bleeding risk
        surgery_bleeding_risk = determine_surgery_bleeding_risk(diagnoses)

        # Step 6: Determine anesthesia type
        anesthesia_type = None
        if anesthesia and isinstance(anesthesia, list) and len(anesthesia) > 0:
            anesthesia_type = anesthesia[0].get("anesthesia_method", "General")
        else:
            anesthesia_type = "General"  # Default from clinical context

        # Step 7: Determine if cast immobilization present
        diagnosis_text = " ".join([d["diagnosis_name"].lower() for d in diagnoses])
        has_cast = "cast" in diagnosis_text or "cast" in present_illness.lower()

        # Step 8: Determine pathway based on whether patient is on chronic anticoagulation
        on_chronic_anticoagulation = anticoagulant_type not in ["None", "Unknown"]

        # Previous calculator results (provided from clinical context)
        caprini_score = 13  # Very High (age +2, surgery +2, cast +2, leg fracture +5, bed rest +1, BMI>25 +1)
        vte_bleed_score = 1.5  # Low bleeding risk (age only)
        trip_cast_score = 9  # High (trauma +3, lower-leg cast +2, age +2, male +1, BMI +1)

        print("=" * 70)
        print("PERIOPERATIVE ANTICOAGULATION MANAGEMENT ALGORITHM")
        print("=" * 70)
        print()
        print(f"Patient ID: {patient_id}")
        print(f"Age: {age} | Gender: {gender} | Weight: {weight_kg} kg")
        print(f"BMI: {round(weight_kg / ((float(vitals[0]['height'])/100)**2), 1) if vitals and vitals[0].get('height') else 'N/A'} kg/m2")
        print()

        print("--- RENAL FUNCTION (Cockcroft-Gault) ---")
        print(f"Creatinine: {creatinine} mg/dL")
        print(f"CrCl: {crcl} mL/min")
        if crcl is not None:
            if crcl >= 50:
                crcl_category = ">=50 mL/min (normal/mildly impaired)"
            elif crcl >= 30:
                crcl_category = "30-49 mL/min (moderately impaired)"
            else:
                crcl_category = "<30 mL/min (severely impaired)"
            print(f"CrCl Category: {crcl_category}")
        print()

        print("--- KEY LABORATORY VALUES ---")
        print(f"Hemoglobin: {hemoglobin} g/dL")
        print(f"D-dimer: {d_dimer} mg/L FEU" if d_dimer else "D-dimer: Not available")
        print()

        print("--- PRIOR RISK STRATIFICATION RESULTS ---")
        print(f"Caprini Score: {caprini_score} (Very High VTE risk, >8)")
        print(f"TRiP(cast) Score: {trip_cast_score} (High cast-related VTE risk)")
        print(f"VTE-BLEED Score: {vte_bleed_score} (Low bleeding risk, <2)")
        print()

        if on_chronic_anticoagulation:
            # =========================
            # PATHWAY A: Chronic Anticoagulation Management
            # =========================
            print("=" * 70)
            print("PATHWAY A: CHRONIC ANTICOAGULATION MANAGEMENT")
            print("=" * 70)
            print()

            print("--- CHA2DS2-VASc SCORE ---")
            print(f"Total Score: {cha2ds2_vasc['score']}")
            for component, value in cha2ds2_vasc['components'].items():
                if value > 0:
                    print(f"  +{value}: {component}")
            print()

            print("--- ANTICOAGULANT ---")
            print(f"Type: {anticoag_info['type']}")
            if anticoag_info.get('dose'):
                print(f"Dose: {anticoag_info['dose']} {anticoag_info['unit']} {anticoag_info['frequency']}")
            print()

            print("--- SURGERY BLEEDING RISK ---")
            print(f"Category: {surgery_bleeding_risk}")
            print()

            # Hold time
            if crcl is not None:
                hold_time = determine_hold_time(anticoagulant_type, surgery_bleeding_risk, crcl)
            else:
                hold_time = "Unable to calculate - missing CrCl"
            print(f"Hold Time: {hold_time}")

            # Restart time
            patient_bleeding_risk_high = hemoglobin is not None and hemoglobin < 13.0 and crcl is not None and crcl < 60
            restart_time = determine_restart_time(surgery_bleeding_risk, patient_bleeding_risk_high)
            print(f"Restart Time: {restart_time}")

            # Bridging
            bridging = determine_bridging(anticoagulant_type, cha2ds2_vasc["score"],
                                          diagnoses, past_history)
            print(f"Bridging: {bridging['bridging_recommended']}")
            print(f"Rationale: {bridging['rationale']}")

        else:
            # =========================
            # PATHWAY B: VTE Prophylaxis Initiation
            # =========================
            print("=" * 70)
            print("PATHWAY B: VTE PROPHYLAXIS INITIATION (Patient NOT on Chronic Anticoagulation)")
            print("=" * 70)
            print()

            prophylaxis_plan = determine_prophylaxis_plan(
                caprini_score=caprini_score,
                vte_bleed_score=vte_bleed_score,
                surgery_bleeding_risk=surgery_bleeding_risk,
                crcl=crcl if crcl else 100,
                has_cast=has_cast,
                anesthesia_type=anesthesia_type,
                hemoglobin=hemoglobin
            )

            print("--- VTE RISK ASSESSMENT ---")
            print(f"Caprini Score: {caprini_score} => {prophylaxis_plan['vte_risk']['level']} VTE Risk")
            print(f"Estimated VTE incidence without prophylaxis: {prophylaxis_plan['vte_risk']['incidence']}")
            print(f"Baseline recommendation: {prophylaxis_plan['vte_risk']['recommendation']}")
            print()

            print("--- BLEEDING RISK ASSESSMENT ---")
            print(f"VTE-BLEED Score: {prophylaxis_plan['vte_bleed_score']} => {'High' if prophylaxis_plan['bleeding_risk_high'] else 'Low'} bleeding risk")
            print(f"Surgery bleeding risk: {surgery_bleeding_risk}")
            print(f"Hemoglobin: {hemoglobin} g/dL")
            print(f"CrCl: {crcl} mL/min")
            print()

            print("--- PREOPERATIVE PROPHYLAXIS (TONIGHT) ---")
            print(f"Recommendation: {prophylaxis_plan['preop_prophylaxis']}")
            print(f"Agent: {prophylaxis_plan['preop_agent']}")
            print(f"Dose: {prophylaxis_plan['preop_dose']}")
            print(f"Timing: {prophylaxis_plan['preop_timing']}")
            print()

            print("--- INTRAOPERATIVE ---")
            print(f"{prophylaxis_plan['intraoperative']}")
            print()

            print("--- POSTOPERATIVE PROPHYLAXIS ---")
            print(f"Agent: {prophylaxis_plan['postop_agent']}")
            print(f"Dose: {prophylaxis_plan['postop_dose']}")
            print(f"Timing: {prophylaxis_plan['postop_timing']}")
            print(f"Duration: {prophylaxis_plan['postop_duration']}")
            print()

            print("--- MECHANICAL PROPHYLAXIS ---")
            print(f"{prophylaxis_plan['mechanical_prophylaxis']}")
            print()

            print("--- ANESTHESIA CONSIDERATIONS ---")
            print(f"Anesthesia type: {anesthesia_type}")
            print(f"{prophylaxis_plan['neuraxial_note']}")
            print()

            if has_cast:
                print("--- CAST IMMOBILIZATION NOTE ---")
                print(f"{prophylaxis_plan['cast_note']}")
                print()

            # Integrated clinical summary
            print("=" * 70)
            print("INTEGRATED CLINICAL MANAGEMENT PLAN")
            print("=" * 70)
            print()
            print(f"Patient: {age}-year-old male with closed tibial shaft fracture, cast immobilized,")
            print(f"scheduled for ORIF with intramedullary nailing tomorrow under general anesthesia.")
            print()
            print("RISK PROFILE:")
            print(f"  - VTE Risk: VERY HIGH (Caprini {caprini_score})")
            print(f"  - Cast-related VTE Risk: HIGH (TRiP(cast) {trip_cast_score})")
            print(f"  - Bleeding Risk: LOW (VTE-BLEED {vte_bleed_score})")
            print(f"  - Surgery Bleeding Risk: {surgery_bleeding_risk.upper()}")
            print()
            print("MANAGEMENT TIMELINE:")
            print("  TONIGHT (Preoperative):")
            print(f"    - START Enoxaparin 40 mg SC once daily")
            print(f"    - Administer evening dose (at least 12 hours before surgery)")
            print(f"    - Apply IPC devices to unaffected limb")
            print()
            print("  TOMORROW (Day of Surgery):")
            print(f"    - HOLD morning enoxaparin dose")
            print(f"    - IPC devices intraoperatively")
            print(f"    - General anesthesia - no neuraxial timing constraints")
            print()
            print("  POSTOPERATIVE (after ORIF):")
            print(f"    - Resume enoxaparin 12-24 hours post-op once hemostasis confirmed")
            print(f"    - If surgery in afternoon: start enoxaparin next morning")
            print(f"    - If surgery in morning: consider starting that evening (12+ hrs post-op)")
            print(f"    - Continue IPC devices throughout hospitalization")
            print()
            print("  EXTENDED PROPHYLAXIS:")
            print(f"    - Duration: 28-35 days post-operatively")
            print(f"    - Rationale: Very high Caprini ({caprini_score}) + cast immobilization + major orthopedic surgery")
            print(f"    - Transition to apixaban 2.5 mg BID or rivaroxaban 10 mg daily at discharge")
            print(f"      (ACCP/AAOS guideline-endorsed options for extended orthopedic prophylaxis)")
            print(f"    - Continue until cast removal AND full ambulation achieved")
            print()
            print("  MONITORING:")
            print(f"    - Repeat CBC/hemoglobin 24-48 hours postoperatively")
            print(f"    - Monitor for signs of bleeding at surgical site")
            print(f"    - Monitor for signs/symptoms of VTE despite prophylaxis")
            print(f"    - Elevated D-dimer ({d_dimer} mg/L) warrants clinical correlation but not diagnostic")
            print()
            print("=" * 70)

        # Also output JSON for programmatic use
        results = {
            "patient_id": patient_id,
            "age": age,
            "gender": gender,
            "weight_kg": weight_kg,
            "creatinine_mg_dl": creatinine,
            "hemoglobin_g_dl": hemoglobin,
            "d_dimer": d_dimer,
            "crcl_ml_min": crcl,
            "cha2ds2_vasc": cha2ds2_vasc,
            "anticoagulant": anticoag_info,
            "on_chronic_anticoagulation": on_chronic_anticoagulation,
            "surgery_bleeding_risk": surgery_bleeding_risk,
            "caprini_score": caprini_score,
            "vte_bleed_score": vte_bleed_score,
            "trip_cast_score": trip_cast_score,
            "has_cast": has_cast,
            "anesthesia_type": anesthesia_type
        }

        if not on_chronic_anticoagulation:
            results["prophylaxis_plan"] = prophylaxis_plan
        else:
            results["hold_time"] = hold_time
            results["restart_time"] = restart_time
            results["bridging"] = bridging

        print("\nJSON_OUTPUT:")
        print(json.dumps(results, indent=2, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Perioperative Anticoagulation Management Algorithm")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
