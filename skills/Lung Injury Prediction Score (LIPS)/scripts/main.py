#!/usr/bin/env python3
"""
Lung Injury Prediction Score (LIPS) Calculator

Identifies patients at high risk for developing acute lung injury (ALI)/ARDS
based on predisposing conditions, risk modifiers, and physiologic parameters.

Reference: Gajic O, et al. Am J Respir Crit Care Med. 2011
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the SQL result from MCP manager into a list of row dicts."""
    if raw_result is None:
        return []
    try:
        if isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        elif isinstance(raw_result, dict):
            if "result" in raw_result:
                inner = raw_result["result"]
                parsed = json.loads(inner) if isinstance(inner, str) else inner
            else:
                parsed = [raw_result]
        elif isinstance(raw_result, list):
            parsed = raw_result
        else:
            return []
        # The SQL executor returns: [{"sql_id": N, "result": [...rows...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"] if isinstance(first["result"], list) else []
            return parsed  # Already a list of rows
        return []
    except (json.JSONDecodeError, TypeError, IndexError):
        return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get(
        "MCP_CONFIG_PATH",
        "${PROJ_ROOT}/main/src/medcalc/mcp_server_agent/mymcp/servers_config.json"
    )
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch diagnoses
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT diagnosis_name, diagnosis_class_name, main_flag
                        FROM diagnostic_record
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                        ORDER BY diagnosis_time DESC NULLS LAST;"""
            }
        )
        diagnoses = parse_sql_result(diag_result)

        # Fetch vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT measure_time, breathe, pulse, heart_rate, temperature,
                        systolic_pressure, diastolic_pressure, height, weight
                        FROM vital_signs
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                        ORDER BY measure_time DESC LIMIT 10;"""
            }
        )
        vitals = parse_sql_result(vitals_result)

        # Fetch laboratory results
        labs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT test_item_name, test_result, unit, abnormal_flag, report_time,
                        comment
                        FROM laboratory_result
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                        ORDER BY report_time DESC LIMIT 50;"""
            }
        )
        labs = parse_sql_result(labs_result)

        # Fetch examination reports
        exams_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                        report_time
                        FROM examination_report
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                        ORDER BY report_time DESC LIMIT 10;"""
            }
        )
        exams = parse_sql_result(exams_result)

        # Fetch admission record for medical history
        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT past_medical_history, present_illness, admission_diagnosis,
                        physical_examination, accessory_examination
                        FROM admission_record
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                        LIMIT 5;"""
            }
        )
        admission = parse_sql_result(admit_result)

        # Fetch orders for oxygen/respiratory support
        orders_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT order_name, order_type, order_class, order_advice, usage,
                        specification, submit_time, order_begin_time
                        FROM order_inpatient
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                        ORDER BY submit_time DESC LIMIT 20;"""
            }
        )
        orders = parse_sql_result(orders_result)

        return {
            "diagnoses": diagnoses,
            "vitals": vitals,
            "labs": labs,
            "exams": exams,
            "admission": admission,
            "orders": orders
        }

    finally:
        await manager.cleanup()


def safe_float(value, default=None):
    """Safely convert a value to float."""
    if value is None:
        return default
    try:
        # Remove non-numeric characters except decimal point and minus sign
        cleaned = re.sub(r'[^0-9.\-]', '', str(value))
        return float(cleaned) if cleaned else default
    except (ValueError, TypeError):
        return default


def calculate_lips(data: dict) -> dict:
    """
    Calculate the Lung Injury Prediction Score (LIPS).
    
    LIPS scoring components:
    - Predisposing Conditions: Shock (+2), Aspiration (+2), Sepsis (+1), Pneumonia (+1.5)
    - High-Risk Surgery: Orthopedic spine (+1), Acute abdomen (+2), Cardiac (+2.5),
      Aortic vascular (+3.5), Emergency surgery (+1.5)
    - High-Risk Trauma: TBI (+2), Smoke inhalation (+2), Near drowning (+2),
      Lung contusion (+1.5), Multiple fractures (+1.5)
    - Risk Modifiers: Alcohol abuse (+1), Obesity/BMI>30 (+1), Hypoalbuminemia (+1),
      Chemotherapy (+1), FiO2>0.35 (+2), Tachypnea/RR>30 (+1.5), SpO2<95% (+1),
      Acidosis/pH<7.35 (+1.5), Diabetes (if sepsis) (-1)
    """
    
    score = 0.0
    components = []
    
    # --- Extract key data ---
    diagnoses = data.get("diagnoses", [])
    vitals = data.get("vitals", [])
    labs = data.get("labs", [])
    orders = data.get("orders", [])
    admission = data.get("admission", [])
    
    # Build diagnosis text list for keyword matching
    diag_names = [d.get("diagnosis_name", "").lower() for d in diagnoses]
    diag_text = " ".join(diag_names)
    
    # Build admission text for additional context
    admit_text = ""
    for a in admission:
        for field in ["past_medical_history", "present_illness", "admission_diagnosis", "physical_examination"]:
            val = a.get(field, "")
            if val:
                admit_text += " " + val.lower()
    
    # Build orders text
    orders_text = " ".join([
        (str(o.get("order_name", "") or "") + " " + str(o.get("order_advice", "") or "") + " " + str(o.get("usage", "") or "")).lower()
        for o in orders
    ])
    
    # Build labs comments text
    labs_comments = " ".join([
        (str(l.get("comment", "") or "")).lower() for l in labs
    ])
    
    # ========================
    # PREDISPOSING CONDITIONS
    # ========================
    
    # Shock (+2)
    has_shock = any(kw in diag_text or kw in admit_text for kw in ["shock"])
    # Also check for vasopressor use as proxy for shock
    has_vasopressor = any(kw in orders_text for kw in ["norepinephrine", "vasopressin", "epinephrine", "phenylephrine", "dopamine"])
    # Also check for hypotension with MAP <65 as shock proxy
    has_map_shock = False
    for v in vitals:
        sbp = safe_float(v.get("systolic_pressure"))
        dbp = safe_float(v.get("diastolic_pressure"))
        if sbp is not None and dbp is not None:
            map_val = dbp + (sbp - dbp) / 3
            if map_val < 65:
                has_map_shock = True
                break
    # Also check for documented hypotension combined with sepsis as shock proxy
    has_septic_shock_proxy = (any(kw in diag_text or kw in admit_text for kw in ["sepsis", "septic"]) and
                               any(kw in diag_text or kw in admit_text for kw in ["hypotension"]))
    if has_shock or has_vasopressor or has_map_shock or has_septic_shock_proxy:
        score += 2
        if has_shock:
            source = "Diagnosed shock"
        elif has_vasopressor:
            source = "Vasopressor use (shock proxy)"
        elif has_map_shock:
            source = "MAP <65 mmHg (shock proxy)"
        else:
            source = "Sepsis with hypotension (septic shock proxy)"
        components.append({"factor": "Shock", "points": 2, "source": source})
    
    # Aspiration (+2)
    has_aspiration = any(kw in diag_text or kw in admit_text for kw in ["aspiration"])
    if has_aspiration:
        score += 2
        components.append({"factor": "Aspiration", "points": 2, "source": "Diagnosed aspiration"})
    
    # Sepsis (+1)
    has_sepsis = any(kw in diag_text or kw in admit_text for kw in ["sepsis", "septic"])
    if has_sepsis:
        score += 1
        components.append({"factor": "Sepsis", "points": 1, "source": "Diagnosed sepsis"})
    
    # Pneumonia (+1.5)
    has_pneumonia = any(kw in diag_text or kw in admit_text for kw in ["pneumonia"])
    if has_pneumonia:
        score += 1.5
        components.append({"factor": "Pneumonia", "points": 1.5, "source": "Diagnosed pneumonia"})
    
    # ========================
    # HIGH-RISK SURGERY
    # ========================
    
    surgery_keywords = {
        "orthopedic spine": 1,
        "acute abdomen": 2,
        "cardiac surgery": 2.5,
        "aortic vascular": 3.5,
    }
    for kw, pts in surgery_keywords.items():
        if kw in orders_text or kw in diag_text:
            score += pts
            components.append({"factor": f"High-Risk Surgery: {kw}", "points": pts, "source": f"Order/diagnosis: {kw}"})
    
    # Emergency surgery (+1.5)
    if "emergency" in orders_text and ("surgery" in orders_text or "operation" in orders_text):
        score += 1.5
        components.append({"factor": "Emergency surgery", "points": 1.5, "source": "Emergency surgery order"})
    
    # ========================
    # HIGH-RISK TRAUMA
    # ========================
    
    trauma_keywords = {
        "traumatic brain injury": 2,
        "tbi": 2,
        "smoke inhalation": 2,
        "near drowning": 2,
        "lung contusion": 1.5,
        "pulmonary contusion": 1.5,
        "multiple fractures": 1.5,
        "flail chest": 1.5,
    }
    for kw, pts in trauma_keywords.items():
        if kw in diag_text or kw in admit_text:
            score += pts
            components.append({"factor": f"High-Risk Trauma: {kw}", "points": pts, "source": f"Diagnosis/history: {kw}"})
    
    # ========================
    # RISK MODIFIERS
    # ========================
    
    # Alcohol abuse (+1)
    has_alcohol = any(kw in admit_text for kw in ["alcohol abuse", "alcoholism", "alcohol dependence", "etoh"])
    if has_alcohol:
        score += 1
        components.append({"factor": "Alcohol abuse", "points": 1, "source": "Medical history"})
    
    # Obesity (BMI >30) (+1)
    has_obesity = any(kw in diag_text or kw in admit_text for kw in ["obesity", "bmi"])
    # Also check for BMI value in labs or vitals
    bmi_value = None
    if not has_obesity:
        for v in vitals:
            h = safe_float(v.get("height"))
            w = safe_float(v.get("weight"))
            if h and w and h > 0:
                bmi_value = w / ((h / 100) ** 2) if h > 3 else w / (h ** 2)
                if bmi_value > 30:
                    has_obesity = True
                    break
    # Check diagnosis text for BMI value
    if not has_obesity:
        bmi_match = re.search(r'bmi[^0-9]*(\d+(?:\.\d+)?)', diag_text + admit_text)
        if bmi_match:
            bmi_value = float(bmi_match.group(1))
            if bmi_value > 30:
                has_obesity = True
    if has_obesity:
        score += 1
        bmi_str = f" (BMI ~{bmi_value:.0f})" if bmi_value else ""
        components.append({"factor": f"Obesity (BMI >30){bmi_str}", "points": 1, "source": "Diagnosis/vitals"})
    
    # Hypoalbuminemia (+1)
    albumin_val = None
    for lab in labs:
        if lab.get("test_item_name", "").lower() == "albumin":
            albumin_val = safe_float(lab.get("test_result"))
            if albumin_val is not None and albumin_val < 3.5:
                score += 1
                components.append({"factor": f"Hypoalbuminemia (Albumin={albumin_val} g/dL)", "points": 1, "source": "Lab result"})
                break
    
    # Chemotherapy (+1)
    has_chemo = any(kw in diag_text or kw in admit_text or kw in orders_text for kw in ["chemotherapy", "chemo"])
    if has_chemo:
        score += 1
        components.append({"factor": "Chemotherapy", "points": 1, "source": "History/orders"})
    
    # FiO2 > 0.35 (>4 L/min) (+2)
    fio2_exceeded = False
    # Check lab FiO2 values
    for lab in labs:
        name = lab.get("test_item_name", "").lower()
        if "fio2" in name:
            fio2_val = safe_float(lab.get("test_result"))
            if fio2_val is not None and fio2_val > 0.35:
                fio2_exceeded = True
                score += 2
                components.append({"factor": f"FiO2 > 0.35 (FiO2={fio2_val})", "points": 2, "source": "Lab/BG result"})
                break
    # Check orders for oxygen delivery >4L or HFNC
    if not fio2_exceeded:
        o2_keywords = ["high-flow", "hfnc", "non-invasive ventilation", "niv", "bipap", "cpap",
                       "mechanical ventilation", "ventilator"]
        for o in orders:
            order_text = (str(o.get("order_name", "") or "") + " " + str(o.get("order_advice", "") or "")).lower()
            for kw in o2_keywords:
                if kw in order_text:
                    fio2_exceeded = True
                    score += 2
                    components.append({"factor": f"FiO2 > 0.35 (high-flow/ventilatory support)", "points": 2, "source": f"Order: {o.get('order_name', '')}"})
                    break
            if fio2_exceeded:
                break
    # Also check labs comments for FiO2
    if not fio2_exceeded:
        if any(kw in labs_comments for kw in ["hfnc", "high-flow", "fio2", "ventilator"]):
            score += 2
            components.append({"factor": "FiO2 > 0.35 (supplemental O2 per documentation)", "points": 2, "source": "Lab comments"})
    
    # Tachypnea (RR >30) (+1.5)
    for v in vitals:
        breathe = v.get("breathe", "")
        if breathe:
            rr = safe_float(breathe)
            if rr is not None and rr > 30:
                score += 1.5
                components.append({"factor": f"Tachypnea (RR={rr})", "points": 1.5, "source": "Vital signs"})
                break
    # Also check admission text for documented tachypnea
    if not any(c["factor"].startswith("Tachypnea") for c in components):
        if "tachypnea" in admit_text or "tachypneic" in admit_text:
            score += 1.5
            components.append({"factor": "Tachypnea (documented)", "points": 1.5, "source": "Admission record"})
    
    # SpO2 <95% (+1)
    spo2_val = None
    for lab in labs:
        name = lab.get("test_item_name", "").lower()
        if name in ["spo2", "oxygen saturation", "sp02"]:
            spo2_val = safe_float(lab.get("test_result"))
            if spo2_val is not None and spo2_val < 95:
                score += 1
                components.append({"factor": f"SpO2 <95% (SpO2={spo2_val}%)", "points": 1, "source": "Lab result"})
                break
    # Check admission text for documented hypoxemia
    if not any(c["factor"].startswith("SpO2") for c in components):
        if any(kw in admit_text for kw in ["hypoxemia", "spo2", "satting", "saturat"]):
            # If documented hypoxemia, assume SpO2 <95% per clinical context
            score += 1
            components.append({"factor": "SpO2 <95% (documented hypoxemia)", "points": 1, "source": "Admission record"})
    
    # Acidosis (pH <7.35) (+1.5)
    for lab in labs:
        name = lab.get("test_item_name", "").lower()
        # Match various pH lab names: 'ph', 'pH (arterial)', 'pH(arterial)', etc.
        is_ph = (name == "ph" or name.startswith("ph ") or name.startswith("ph(")
                 or "ph " in name or "ph(" in name or re.match(r'^ph[^a-z]', name))
        if is_ph:
            ph_val = safe_float(lab.get("test_result"))
            if ph_val is not None and 6.0 < ph_val < 7.35:
                score += 1.5
                components.append({"factor": f"Acidosis (pH={ph_val})", "points": 1.5, "source": "Lab/BG result"})
                break
    # Also check admission/physical exam text for documented acidosis
    if not any(c["factor"].startswith("Acidosis") for c in components):
        if any(kw in admit_text for kw in ["acidosis", "acidemic"]):
            score += 1.5
            components.append({"factor": "Acidosis (documented)", "points": 1.5, "source": "Admission/clinical record"})
    
    # Diabetes mellitus (only if sepsis) (-1)
    has_diabetes = any(kw in diag_text or kw in admit_text for kw in ["diabetes mellitus", "diabetes", "dm2", "dm1", "type 2 diabetes", "type 1 diabetes"])
    if has_diabetes and has_sepsis:
        score -= 1
        components.append({"factor": "Diabetes mellitus (with sepsis)", "points": -1, "source": "Diagnosis/history"})
    
    # ========================
    # INTERPRETATION
    # ========================
    
    if score > 4:
        risk_category = "High risk"
        management = (
            "Implement ARDS-prevention bundle: "
            "lung-protective ventilation (≤6 mL/kg PBW, Pplat <30 cm H₂O), "
            "avoid high FiO₂ and high driving pressures, "
            "conservative IV fluid strategy with early diuresis once shock resolves, "
            "minimize transfusions with restrictive thresholds, "
            "treat underlying sepsis/pneumonia with appropriate antibiotics."
        )
    else:
        risk_category = "Low risk"
        management = "Continue standard management and routine monitoring."
    
    return {
        "lips_score": score,
        "risk_category": risk_category,
        "management_recommendation": management,
        "components": components
    }


def print_results(result: dict):
    """Print the LIPS calculation results in a readable format."""
    print("=" * 60)
    print("  LUNG INJURY PREDICTION SCORE (LIPS)")
    print("=" * 60)
    print()
    
    print("Scoring Components:")
    print("-" * 40)
    for comp in result["components"]:
        pts = comp["points"]
        sign = "+" if pts >= 0 else ""
        print(f"  {comp['factor']}: {sign}{pts} ({comp['source']})")
    print("-" * 40)
    print(f"  Total LIPS Score: {result['lips_score']}")
    print()
    
    print("Interpretation:")
    print("-" * 40)
    print(f"  Risk Category: {result['risk_category']}")
    print(f"  Management: {result['management_recommendation']}")
    print()
    print("=" * 60)


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Lung Injury Prediction Score (LIPS) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()
    
    # Fetch patient data from EHR
    data = await fetch_patient_data(args.patient_id)
    
    # Calculate LIPS score
    result = calculate_lips(data)
    
    # Print results
    print_results(result)


if __name__ == "__main__":
    asyncio.run(main())