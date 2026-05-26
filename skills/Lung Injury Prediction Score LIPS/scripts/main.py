#!/usr/bin/env python3
"""
Lung Injury Prediction Score (LIPS) Calculator

Identifies patients at high risk for developing acute lung injury (ALI) / ARDS
based on predisposing conditions, high-risk surgery/trauma, and risk modifiers.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse the result from MCPManager's run_read_only_sql.

    MCPManager returns a JSON string in the format:
    [{"sql_id": 0, "result": [...rows...]}]

    This helper extracts the list of row dicts from that structure.
    """
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    elif isinstance(raw_result, (dict, list)):
        parsed = raw_result
    else:
        return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return parsed
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC NULLS LAST
            """
        },
    )
    diagnoses = parse_mcp_result(diag_result)

    # Fetch vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, heart_rate, pulse, temperature,
                   systolic_pressure, diastolic_pressure, height, weight,
                   measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
            """
        },
    )
    vitals = parse_mcp_result(vitals_result)

    # Fetch laboratory results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag,
                   normal_low, normal_high, report_time, comment, sample_name
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        },
    )
    labs = parse_mcp_result(labs_result)

    # Fetch examination reports
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                   medical_history, clinic_diag_name, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        },
    )
    exams = parse_mcp_result(exams_result)

    # Fetch orders
    orders_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, order_class, usage, frequency,
                   order_advice, drug_flag, procedure_name, submit_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY submit_time DESC
            """
        },
    )
    orders = parse_mcp_result(orders_result)

    await manager.cleanup()

    return {
        "diagnoses": diagnoses,
        "vitals": vitals,
        "labs": labs,
        "exams": exams,
        "orders": orders,
    }


def safe_float(value, default=None):
    """Safely convert a value to float."""
    if value is None:
        return default
    try:
        # Extract numeric portion from strings like "36 /min" or "98"
        match = re.match(r"^([0-9]*\.?[0-9]+)", str(value).strip())
        if match:
            return float(match.group(1))
        return default
    except (ValueError, TypeError):
        return default


def calculate_lips(data: dict) -> dict:
    """
    Calculate the Lung Injury Prediction Score (LIPS) based on patient data.

    LIPS scoring criteria (from mdcalc.com / Trillo-Alvarez et al. 2011):

    Predisposing Conditions:
        Shock: +2
        Aspiration: +2
        Sepsis: +1
        Pneumonia: +1.5

    High-Risk Surgery:
        Orthopedic spine: +1
        Acute abdomen: +2
        Cardiac: +2.5
        Aortic vascular: +3.5
        Emergency surgery: +1.5

    High-Risk Trauma:
        Traumatic brain injury: +2
        Smoke inhalation: +2
        Near drowning: +2
        Lung contusion: +1.5
        Multiple fractures: +1.5

    Risk Modifiers:
        Alcohol abuse: +1
        Obesity (BMI >30): +1
        Hypoalbuminemia: +1
        Chemotherapy: +1
        FiO2 >0.35 (>4 L/min): +2
        Tachypnea (RR >30): +1.5
        SpO2 <95%: +1
        Acidosis (pH <7.35): +1.5
        Diabetes mellitus (only if sepsis): -1
    """
    lips_score = 0.0
    details = []

    # =========================================================================
    # PREDISPOSING CONDITIONS
    # =========================================================================
    diag_names_lower = []
    for d in data.get("diagnoses", []):
        name = d.get("diagnosis_name", "") or ""
        diag_names_lower.append(name.lower())

    # Shock: +2
    has_shock = any(kw in dn for dn in diag_names_lower for kw in ["shock"])
    # Also check vitals for shock physiology (SBP < 90 or on vasopressors)
    if not has_shock:
        for v in data.get("vitals", []):
            sbp = safe_float(v.get("systolic_pressure"))
            if sbp is not None and sbp < 90:
                has_shock = True
                break
    if not has_shock:
        for o in data.get("orders", []):
            order_name = (o.get("order_name", "") or "").lower()
            if "norepinephrine" in order_name or "vasopressor" in order_name or "epinephrine" in order_name or "phenylephrine" in order_name or "vasopressin" in order_name or "dopamine" in order_name:
                has_shock = True
                break
    if has_shock:
        lips_score += 2
        details.append("Shock: +2")

    # Aspiration: +2
    has_aspiration = any(kw in dn for dn in diag_names_lower for kw in ["aspiration"])
    if not has_aspiration:
        for e in data.get("exams", []):
            text = (e.get("exam_findings", "") or "" + e.get("medical_history", "") or "").lower()
            if "aspiration" in text:
                has_aspiration = True
                break
    if has_aspiration:
        lips_score += 2
        details.append("Aspiration: +2")

    # Sepsis: +1
    has_sepsis = any(kw in dn for dn in diag_names_lower for kw in ["sepsis", "septic"])
    if has_sepsis:
        lips_score += 1
        details.append("Sepsis: +1")

    # Pneumonia: +1.5
    has_pneumonia = any(kw in dn for dn in diag_names_lower for kw in ["pneumonia"])
    if has_pneumonia:
        lips_score += 1.5
        details.append("Pneumonia: +1.5")

    # =========================================================================
    # HIGH-RISK SURGERY
    # =========================================================================
    for o in data.get("orders", []):
        order_type = (o.get("order_type", "") or "").lower()
        order_name = (o.get("order_name", "") or "").lower()
        proc_name = (o.get("procedure_name", "") or "").lower()
        combined = order_type + " " + order_name + " " + proc_name

        if "orthopedic" in combined and "spine" in combined:
            lips_score += 1
            details.append("Orthopedic spine surgery: +1")
        if "acute abdomen" in combined:
            lips_score += 2
            details.append("Acute abdomen surgery: +2")
        if "cardiac" in combined and ("surgery" in combined or "bypass" in combined or "cabg" in combined):
            lips_score += 2.5
            details.append("Cardiac surgery: +2.5")
        if "aortic" in combined and "vascular" in combined:
            lips_score += 3.5
            details.append("Aortic vascular surgery: +3.5")
        if "emergency" in combined and "surgery" in combined:
            lips_score += 1.5
            details.append("Emergency surgery: +1.5")

    # =========================================================================
    # HIGH-RISK TRAUMA
    # =========================================================================
    trauma_keywords = {
        "traumatic brain injury": 2,
        "brain injury": 2,
        "tbi": 2,
        "smoke inhalation": 2,
        "near drowning": 2,
        "drowning": 2,
        "lung contusion": 1.5,
        "pulmonary contusion": 1.5,
        "multiple fractures": 1.5,
    }
    for d in data.get("diagnoses", []):
        dn = (d.get("diagnosis_name", "") or "").lower()
        for kw, pts in trauma_keywords.items():
            if kw in dn:
                lips_score += pts
                details.append(f"{kw.capitalize()}: +{pts}")

    # =========================================================================
    # RISK MODIFIERS
    # =========================================================================

    # Alcohol abuse: +1
    has_alcohol = any(kw in dn for dn in diag_names_lower for kw in ["alcohol", "alcoholism", "alcohol abuse"])
    if not has_alcohol:
        for e in data.get("exams", []):
            text = (e.get("medical_history", "") or "").lower()
            if "alcohol" in text:
                has_alcohol = True
                break
    if has_alcohol:
        lips_score += 1
        details.append("Alcohol abuse: +1")

    # Obesity (BMI >30): +1
    has_obesity = any(kw in dn for dn in diag_names_lower for kw in ["obesity", "obese"])
    if not has_obesity:
        # Try to compute BMI from height/weight
        weight_kg = None
        height_m = None
        for v in data.get("vitals", []):
            w = safe_float(v.get("weight"))
            h = safe_float(v.get("height"))
            if w is not None and w > 0:
                weight_kg = w
            if h is not None and h > 0:
                height_m = h / 100.0 if h > 3 else h  # convert cm to m if needed
        if weight_kg and height_m and weight_kg / (height_m ** 2) > 30:
            has_obesity = True
    if has_obesity:
        lips_score += 1
        details.append("Obesity (BMI >30): +1")

    # Hypoalbuminemia: +1
    has_hypoalbuminemia = False
    for lab in data.get("labs", []):
        item = (lab.get("test_item_name", "") or "").lower()
        if "albumin" in item:
            alb = safe_float(lab.get("test_result"))
            unit = (lab.get("unit", "") or "").lower()
            if alb is not None:
                if "g/dl" in unit and alb < 3.5:
                    has_hypoalbuminemia = True
                elif "g/l" in unit and alb < 35:
                    has_hypoalbuminemia = True
            break
    if has_hypoalbuminemia:
        lips_score += 1
        details.append("Hypoalbuminemia: +1")

    # Chemotherapy: +1
    has_chemo = any(kw in dn for dn in diag_names_lower for kw in ["chemotherapy", "chemo"])
    if not has_chemo:
        for o in data.get("orders", []):
            order_name = (o.get("order_name", "") or "").lower()
            if "chemotherapy" in order_name or "chemo" in order_name:
                has_chemo = True
                break
    if has_chemo:
        lips_score += 1
        details.append("Chemotherapy: +1")

    # FiO2 > 0.35 (>4 L/min): +2
    has_high_fio2 = False
    # Check lab results for FiO2
    for lab in data.get("labs", []):
        item = (lab.get("test_item_name", "") or "").lower()
        if "fio2" in item:
            fio2 = safe_float(lab.get("test_result"))
            if fio2 is not None and fio2 > 0.35:
                has_high_fio2 = True
                break
    # Also check orders for oxygen therapy / HFNC / ventilation with FiO2
    if not has_high_fio2:
        for o in data.get("orders", []):
            order_name = (o.get("order_name", "") or "").lower()
            advice = (o.get("order_advice", "") or "").lower()
            combined = order_name + " " + advice
            # Look for FiO2 mentions
            fio2_match = re.search(r"fio2\s*([0-9]*\.?[0-9]+)", combined)
            if fio2_match:
                fio2_val = float(fio2_match.group(1))
                if fio2_val > 0.35:
                    has_high_fio2 = True
                    break
            # High-flow nasal cannula or oxygen > 4L implies FiO2 > 0.35
            if "high-flow" in combined or "hfnc" in combined or "non-rebreather" in combined:
                has_high_fio2 = True
                break
            # Check for liter flow > 4
            lpm_match = re.search(r"(\d+)\s*l(?:\/min|pm)?", combined)
            if lpm_match and int(lpm_match.group(1)) > 4:
                has_high_fio2 = True
                break
    if has_high_fio2:
        lips_score += 2
        details.append("FiO2 >0.35 (>4 L/min): +2")

    # Tachypnea (RR >30): +1.5
    has_tachypnea = False
    for v in data.get("vitals", []):
        rr_str = v.get("breathe", "") or ""
        rr = safe_float(rr_str)
        if rr is not None and rr > 30:
            has_tachypnea = True
            break
    if has_tachypnea:
        lips_score += 1.5
        details.append("Tachypnea (RR >30): +1.5")

    # SpO2 <95%: +1
    has_low_spo2 = False
    for lab in data.get("labs", []):
        item = (lab.get("test_item_name", "") or "").lower()
        if "spo2" in item or "oxygen saturation" in item:
            spo2 = safe_float(lab.get("test_result"))
            if spo2 is not None and spo2 < 95:
                has_low_spo2 = True
                break
    # Also check vitals if SpO2 stored there (not in this schema, but future-proof)
    if has_low_spo2:
        lips_score += 1
        details.append("SpO2 <95%: +1")

    # Acidosis (pH <7.35): +1.5
    has_acidosis = False
    for lab in data.get("labs", []):
        item = (lab.get("test_item_name", "") or "").lower()
        if item == "ph":
            ph = safe_float(lab.get("test_result"))
            if ph is not None and ph < 7.35:
                has_acidosis = True
                break
    if has_acidosis:
        lips_score += 1.5
        details.append("Acidosis (pH <7.35): +1.5")

    # Diabetes mellitus (only if sepsis): -1
    has_diabetes = any(kw in dn for dn in diag_names_lower for kw in ["diabetes", "diabetic", "dm2", "dm1", "type 2 diabetes", "type 1 diabetes"])
    if has_diabetes and has_sepsis:
        lips_score -= 1
        details.append("Diabetes mellitus (with sepsis): -1")

    # =========================================================================
    # INTERPRETATION
    # =========================================================================
    if lips_score > 4:
        risk_level = "High risk"
        management = (
            "Implement ARDS-prevention bundle: "
            "Close SpO2 and work of breathing monitoring; "
            "Lung-protective ventilation (≤6 mL/kg PBW, Pplat <30 cm H2O); "
            "Avoid high FiO2 and high driving pressures; "
            "Conservative IV fluid strategy with early diuresis once shock resolves; "
            "Restrictive transfusion thresholds; "
            "Treat underlying sepsis/pneumonia with appropriate antibiotics."
        )
    else:
        risk_level = "Low risk"
        management = "Continue standard management and routine monitoring."

    return {
        "lips_score": lips_score,
        "risk_level": risk_level,
        "management": management,
        "details": details,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Lung Injury Prediction Score (LIPS)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    data = await fetch_patient_data(args.patient_id)

    # Calculate LIPS
    result = calculate_lips(data)

    # Output
    print("=" * 60)
    print("LUNG INJURY PREDICTION SCORE (LIPS)")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    print()
    print("Scoring Breakdown:")
    for d in result["details"]:
        print(f"  {d}")
    print()
    print(f"Total LIPS Score: {result['lips_score']}")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Management: {result['management']}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())