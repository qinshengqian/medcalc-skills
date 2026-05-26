#!/usr/bin/env python3
"""
British Columbia PCI Risk Score Calculator

Estimates 30-day mortality after percutaneous coronary intervention (PCI)
based on the BC-PCI risk score derived from the British Columbia Cardiac Registry.

Reference: Hamburger JN et al. Catheterization and Cardiovascular Interventions. 2009;74(3):377-385.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of dicts.
    
    Expected format: '[{"sql_id": 0, "result": [...rows...]}]'
    """
    if result is None:
        return []
    # If string, parse JSON first
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return parse_mcp_result(parsed)
        except (json.JSONDecodeError, TypeError):
            return []
    # If list, check for sql_id wrapper
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict):
            if "result" in result[0]:
                return result[0]["result"]
        return result
    # If dict, unwrap result key
    if isinstance(result, dict):
        if "result" in result:
            return result["result"]
        return [result]
    return []


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all required patient data from EHR database."""

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.patient_id, p.gender, p.birth_date,
                   EXTRACT(YEAR FROM AGE(CURRENT_DATE, p.birth_date))::int AS age
            FROM patient_information p
            WHERE p.patient_id = '{patient_id}'
            """
        }
    )
    demo_rows = parse_mcp_result(demo_result)
    demographics = demo_rows[0] if demo_rows else {}

    # Query admission record for clinical context (include gender)
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT a.patient_id, a.visit_id, a.gender, a.chief_complaints, a.present_illness,
                   a.physical_examination, a.admission_diagnosis, a.initial_diagnosis,
                   a.past_medical_history, a.special_examination, a.accessory_examination,
                   a.document_content
            FROM admission_record a
            WHERE a.patient_id = '{patient_id}'
            ORDER BY a.record_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    admit_rows = parse_mcp_result(admit_result)
    admission = admit_rows[0] if admit_rows else {}

    # Query laboratory results for creatinine
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT l.test_item_name, l.test_result, l.unit, l.abnormal_flag
            FROM laboratory_result l
            WHERE l.patient_id = '{patient_id}'
              AND (l.test_item_name ILIKE '%creatinine%'
                   OR l.test_item_name ILIKE '%dialysis%')
            ORDER BY l.report_time DESC NULLS LAST
            """
        }
    )
    labs = parse_mcp_result(lab_result)

    # Query examination reports (include gender, patient_age, medical_history)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT e.exam_type, e.exam_item_name, e.exam_findings, e.exam_conclusion,
                   e.summary_note, e.intact_exam_report, e.patient_age, e.patient_age_unit,
                   e.gender, e.clinic_diag_name, e.medical_history
            FROM examination_report e
            WHERE e.patient_id = '{patient_id}'
            ORDER BY e.report_time DESC NULLS LAST
            """
        }
    )
    exams = parse_mcp_result(exam_result)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT d.diagnosis_name, d.main_flag, d.diagnosis_code
            FROM diagnostic_record d
            WHERE d.patient_id = '{patient_id}'
            ORDER BY d.diagnosis_time DESC NULLS LAST
            """
        }
    )
    diagnoses = parse_mcp_result(diag_result)

    # Query visit_inpatient for age fallback and admission_way
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT v.patient_id, v.gender, v.patient_age, v.admission_way, v.major_diagnosis
            FROM visit_inpatient v
            WHERE v.patient_id = '{patient_id}'
            ORDER BY v.admission_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    visit_rows = parse_mcp_result(visit_result)
    visit = visit_rows[0] if visit_rows else {}

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT v.systolic_pressure, v.diastolic_pressure, v.heart_rate,
                   v.pulse, v.weight
            FROM vital_signs v
            WHERE v.patient_id = '{patient_id}'
            ORDER BY v.measure_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    vitals_rows = parse_mcp_result(vitals_result)
    vitals = vitals_rows[0] if vitals_rows else {}

    return {
        "demographics": demographics,
        "visit": visit,
        "admission": admission,
        "labs": labs,
        "exams": exams,
        "diagnoses": diagnoses,
        "vitals": vitals
    }


def extract_variables(data: dict) -> dict:
    """Extract BC-PCI risk score variables from patient data."""
    import re
    variables = {}

    admission = data.get("admission", {})
    exams = data.get("exams", [])
    diagnoses = data.get("diagnoses", [])
    labs = data.get("labs", [])

    # Build combined text corpus
    admission_text = json.dumps(admission).lower()
    diagnosis_text = json.dumps(diagnoses).lower()
    exam_text = json.dumps(exams).lower()
    lab_text = json.dumps(labs).lower()
    visit_text = json.dumps(data.get("visit", {})).lower()
    combined_text = admission_text + " " + diagnosis_text + " " + exam_text + " " + lab_text + " " + visit_text

    # --- Age ---
    demo = data.get("demographics", {})
    visit = data.get("visit", {})
    age = demo.get("age")
    if age is None:
        age = visit.get("patient_age")
    if age is None:
        for exam in exams:
            pa = exam.get("patient_age")
            pau = (exam.get("patient_age_unit", "") or "").lower()
            if pa is not None:
                if "year" in pau or pau == "":
                    age = pa
                    break
    variables["age"] = int(age) if age is not None else None

    # --- Gender ---
    gender = demo.get("gender", "") or ""
    if not gender:
        gender = visit.get("gender", "") or ""
    if not gender:
        gender = admission.get("gender", "") or ""
    if not gender:
        for exam in exams:
            g = exam.get("gender", "") or ""
            if g:
                gender = g
                break
    variables["gender"] = gender

    # --- Emergency status ---
    is_emergency = False
    admission_way = (visit.get("admission_way", "") or "").lower()
    if admission_way == "emergency":
        is_emergency = True
    elif any(kw in combined_text for kw in ["stemi", "st-elevation", "st elevation", "primary pci",
                                            "emergency", "urgent pci", "acute myocardial infarction"]):
        is_emergency = True
    variables["emergency"] = is_emergency

    # --- Left Main Disease ---
    left_main = False
    if "left main" in combined_text:
        if "no left main" not in combined_text:
            left_main = True
    variables["left_main_disease"] = left_main

    # --- Triple-Vessel Disease ---
    triple_vessel = False
    if any(kw in combined_text for kw in ["triple-vessel", "three-vessel", "3-vessel"]):
        if not any(neg in combined_text for neg in ["no triple", "no left main or triple"]):
            triple_vessel = True
    variables["triple_vessel_disease"] = triple_vessel

    # --- LVEF ---
    lvef = None
    for exam in exams:
        text_fields = [
            exam.get("exam_findings", "") or "",
            exam.get("exam_conclusion", "") or "",
            exam.get("intact_exam_report", "") or "",
            exam.get("summary_note", "") or "",
            exam.get("medical_history", "") or "",
        ]
        findings = " ".join(text_fields).lower()
        # Match: lvef ~38%, lvef approximately 38, lvef 38%
        lvef_match = re.findall(r'lvef\s*(?:~|approx|approximately|about|=|:)?\s*(\d+)', findings)
        if lvef_match:
            lvef = int(lvef_match[0])
            break
        ef_match = re.findall(r'ejection\s+fraction\s*(?:~|approx|approximately|about|=|:)?\s*(\d+)', findings)
        if ef_match:
            lvef = int(ef_match[0])
            break
    variables["lvef"] = lvef

    # --- NYHA Class ---
    # NYHA is a chronic functional classification that must be explicitly documented.
    # Do NOT infer from Killip class or acute presentation, as that would double-count
    # heart failure severity (already captured in Critical State and Indication variables).
    nyha_class = 0
    if "nyha class iv" in combined_text or "nyha iv" in combined_text:
        nyha_class = 4
    elif "nyha class iii" in combined_text or "nyha iii" in combined_text:
        nyha_class = 3
    elif "nyha class ii" in combined_text or "nyha ii" in combined_text:
        nyha_class = 2
    elif "nyha class i" in combined_text or "nyha i" in combined_text:
        nyha_class = 1
    variables["nyha_class"] = nyha_class

    # --- Critical Pre-procedural State ---
    # Defined as: cardiogenic shock, acute pulmonary edema, ventricular arrhythmias,
    # or hemodynamic instability requiring inotropic or mechanical support.
    # Killip II (S3, crackles) is NOT a critical state; Killip III/IV may be.
    critical = False
    critical_keywords = ["pulmonary edema", "killip iii", "killip iv",
                         "cardiogenic shock", "ventricular arrhythmia",
                         "hemodynamic instability",
                         "inotropic", "mechanical support",
                         "intra-aortic balloon pump", "iabp"]
    for kw in critical_keywords:
        # Find the position of the keyword
        idx = combined_text.find(kw)
        while idx != -1:
            # Check for negation in the 20 characters before the keyword
            preceding = combined_text[max(0, idx - 20):idx]
            negated = any(neg in preceding for neg in ["no ", "not ", "without ", "none ", "negative "])
            if not negated:
                # Found a non-negated keyword
                # Special handling: pulmonary edema without 'acute' is not critical
                # if Killip III/IV not present
                if kw == "pulmonary edema":
                    has_killip_iii_or_iv = bool(re.search(r'killip\s+(class\s+)?(iii|iv)', combined_text))
                    if "acute pulmonary edema" not in combined_text and not has_killip_iii_or_iv:
                        # Mild pulmonary congestion (Killip II) is not critical
                        idx = combined_text.find(kw, idx + len(kw))
                        continue
                critical = True
                break
            idx = combined_text.find(kw, idx + len(kw))
        if critical:
            break
    variables["critical_state"] = critical

    # --- Indication ---
    # Use regex to match 'killip class ii', 'killip ii', 'killip class iii', etc.
    has_killip_ii_or_higher = bool(re.search(r'killip\s+(class\s+)?(ii|iii|iv)', combined_text))
    has_killip_i_only = bool(re.search(r'killip\s+(class\s+)?i(?!i)', combined_text)) and not has_killip_ii_or_higher

    if has_killip_ii_or_higher:
        indication = "mi_killip_ii_iv"
    elif has_killip_i_only:
        indication = "mi_killip_i"
    elif any(kw in combined_text for kw in ["stemi", "st-elevation", "st elevation",
                                             "myocardial infarction", "ami"]):
        indication = "mi_killip_i"
    elif any(kw in combined_text for kw in ["unstable angina", "nstemi", "nst-acs"]):
        indication = "unstable_angina"
    else:
        indication = "stable_angina"
    variables["indication"] = indication

    # --- Dialysis or Creatinine >2.2 mg/dL ---
    dialysis_or_high_cr = False
    for lab in labs:
        test_name = (lab.get("test_item_name", "") or "").lower()
        test_result = lab.get("test_result", "")
        if "creatinine" in test_name and "clearance" not in test_name:
            try:
                cr_val = float(test_result)
                if cr_val > 2.2:
                    dialysis_or_high_cr = True
            except (ValueError, TypeError):
                pass
        if "dialysis" in test_name:
            dialysis_or_high_cr = True
    if "dialysis" in combined_text:
        dialysis_or_high_cr = True
    variables["dialysis_or_high_creatinine"] = dialysis_or_high_cr

    return variables


def calculate_bc_pci_score(variables: dict) -> dict:
    """Calculate the BC-PCI risk score and estimate 30-day mortality."""
    points = 0
    details = {}

    # 1. Age
    age = variables.get("age")
    if age is not None:
        age = int(age)
        if age < 55:
            age_pts = 0
        elif 55 <= age <= 64:
            age_pts = 4
        elif 65 <= age <= 74:
            age_pts = 8
        else:
            age_pts = 12
    else:
        age_pts = 0
    points += age_pts
    details["age"] = {"value": age, "points": age_pts}

    # 2. Gender
    gender = (variables.get("gender", "") or "").lower()
    gender_pts = 1 if gender == "female" else 0
    points += gender_pts
    details["gender"] = {"value": variables.get("gender"), "points": gender_pts}

    # 3. Emergency
    emergency = variables.get("emergency", False)
    emergency_pts = 2 if emergency else 0
    points += emergency_pts
    details["emergency"] = {"value": emergency, "points": emergency_pts}

    # 4. Left Main Disease
    left_main = variables.get("left_main_disease", False)
    lm_pts = 4 if left_main else 0
    points += lm_pts
    details["left_main_disease"] = {"value": left_main, "points": lm_pts}

    # 5. Triple-Vessel Disease
    triple_vessel = variables.get("triple_vessel_disease", False)
    tv_pts = 2 if triple_vessel else 0
    points += tv_pts
    details["triple_vessel_disease"] = {"value": triple_vessel, "points": tv_pts}

    # 6. LVEF
    lvef = variables.get("lvef")
    if lvef is not None:
        lvef = int(lvef)
        if lvef < 35:
            lvef_pts = 6
        elif 35 <= lvef <= 49:
            lvef_pts = 3
        else:
            lvef_pts = 0
    else:
        lvef_pts = 0
    points += lvef_pts
    details["lvef"] = {"value": lvef, "points": lvef_pts}

    # 7. NYHA Class
    nyha = variables.get("nyha_class", 0)
    nyha_pts_map = {0: 0, 1: 0, 2: 2, 3: 4, 4: 6}
    nyha_pts = nyha_pts_map.get(nyha, 0)
    points += nyha_pts
    details["nyha_class"] = {"value": nyha, "points": nyha_pts}

    # 8. Critical Pre-procedural State
    critical = variables.get("critical_state", False)
    critical_pts = 6 if critical else 0
    points += critical_pts
    details["critical_state"] = {"value": critical, "points": critical_pts}

    # 9. Indication
    indication = variables.get("indication", "stable_angina")
    indication_pts_map = {
        "stable_angina": 0,
        "unstable_angina": 1,
        "mi_killip_i": 2,
        "mi_killip_ii_iv": 4
    }
    ind_pts = indication_pts_map.get(indication, 0)
    points += ind_pts
    details["indication"] = {"value": indication, "points": ind_pts}

    # 10. Dialysis or Creatinine >2.2 mg/dL
    dialysis_or_high_cr = variables.get("dialysis_or_high_creatinine", False)
    renal_pts = 3 if dialysis_or_high_cr else 0
    points += renal_pts
    details["dialysis_or_high_creatinine"] = {"value": dialysis_or_high_cr, "points": renal_pts}

    # Map total score to 30-day mortality risk
    risk_map = [
        ((0, 1), 0.2), ((2, 3), 0.5), ((4, 4), 1.0), ((5, 5), 1.5),
        ((6, 6), 2.0), ((7, 7), 3.0), ((8, 8), 4.0), ((9, 9), 5.0),
        ((10, 10), 7.0), ((11, 12), 9.0), ((13, 15), 12.0), ((16, 999), 18.0)
    ]

    mortality_risk = None
    for (low, high), risk in risk_map:
        if low <= points <= high:
            mortality_risk = risk
            break

    return {
        "total_score": points,
        "mortality_risk_percent": mortality_risk,
        "component_details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="British Columbia PCI Risk Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Fetch patient data from EHR
        data = await fetch_patient_data(args.patient_id, manager)

        # Step 2: Extract clinical variables for BC-PCI score
        variables = extract_variables(data)
        print(f"Extracted variables: {json.dumps(variables, indent=2)}")

        # Step 3: Calculate BC-PCI risk score
        result = calculate_bc_pci_score(variables)

        # Step 4: Output results
        print(f"\n=== British Columbia PCI Risk Score ===")
        print(f"Total Score: {result['total_score']}")
        print(f"Estimated 30-Day Mortality: {result['mortality_risk_percent']}%")
        print(f"\nComponent Breakdown:")
        for component, info in result["component_details"].items():
            print(f"  {component}: value={info['value']}, points={info['points']}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())