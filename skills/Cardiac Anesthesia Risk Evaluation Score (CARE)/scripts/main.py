#!/usr/bin/env python3
"""
Cardiac Anesthesia Risk Evaluation Score (CARE) Calculator

12-factor additive CARE Score (Dupuis et al., 2001/2004) predicting
perioperative mortality after cardiac surgery.

Each of 12 risk factors = 1 point; total score range 0–12.

Reference: Dupuis JY et al. Anesthesiology. 2001;94(2):267-277;
           Dupuis JY. Can J Cardiol. 2004;20(Suppl B):13B-17B.
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse SQL query results from MCP executor output."""
    rows = []
    try:
        if isinstance(raw_result, str):
            parsed = json.loads(raw_result)
            return parse_sql_result(parsed)
        if isinstance(raw_result, dict):
            result_val = raw_result.get("result", raw_result)
            if isinstance(result_val, str):
                parsed = json.loads(result_val)
                return parse_sql_result(parsed)
            if isinstance(result_val, list):
                if len(result_val) > 0 and isinstance(result_val[0], dict) and "result" in result_val[0]:
                    for item in result_val:
                        inner = item.get("result", [])
                        if isinstance(inner, list):
                            rows.extend(inner)
                        elif isinstance(inner, str):
                            rows.extend(json.loads(inner))
                else:
                    rows = result_val
                return rows
            return parse_sql_result(result_val)
        if isinstance(raw_result, list):
            if len(raw_result) > 0 and isinstance(raw_result[0], dict) and "result" in raw_result[0]:
                for item in raw_result:
                    inner = item.get("result", [])
                    if isinstance(inner, list):
                        rows.extend(inner)
                    elif isinstance(inner, str):
                        rows.extend(json.loads(inner))
            else:
                rows = raw_result
            return rows
    except (json.JSONDecodeError, TypeError, KeyError, IndexError) as e:
        print(f"Warning: Error parsing SQL result: {e}")
    return rows


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for clinical data relevant to CARE score calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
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

    # Query admission records
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                patient_id, visit_id, chief_complaints, present_illness,
                past_medical_history, physical_examination,
                admission_diagnosis, initial_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 5
            """
        }
    )

    # Query diagnostic records
    diagnosis_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                patient_id, visit_id, diagnosis_name, diagnosis_code,
                main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query anesthesia records
    anesthesia_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                patient_id, visit_id, asa_class_code,
                preoperative_diagnosis, propose_surgery_name,
                intraoperative_surgical_name, anesthesia_type
            FROM anethesia_record
            WHERE patient_id = '{patient_id}'
            ORDER BY anesthesia_start_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )

    # Query examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                patient_id, visit_id, patient_age, patient_age_unit,
                exam_type, exam_item_name, exam_findings, exam_conclusion,
                clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    # Query laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                patient_id, visit_id, test_item_name, test_result,
                unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 30
            """
        }
    )

    # Query order records for IABP, inotropes, etc.
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, order_name, order_content,
                   order_class_name, order_type
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY order_time DESC
            LIMIT 30
            """
        }
    )

    await manager.cleanup()

    patients = parse_sql_result(patient_result)
    admissions = parse_sql_result(admission_result)
    diagnoses = parse_sql_result(diagnosis_result)
    anesthesia = parse_sql_result(anesthesia_result)
    exams = parse_sql_result(exam_result)
    labs = parse_sql_result(lab_result)
    orders = parse_sql_result(order_result)

    print(f"  Parsed records - Patients: {len(patients)}, Admissions: {len(admissions)}, "
          f"Diagnoses: {len(diagnoses)}, Anesthesia: {len(anesthesia)}, "
          f"Exams: {len(exams)}, Labs: {len(labs)}, Orders: {len(orders)}")

    return {
        "patients": patients,
        "admissions": admissions,
        "diagnoses": diagnoses,
        "anesthesia": anesthesia,
        "exams": exams,
        "labs": labs,
        "orders": orders
    }


def get_patient_age(data: dict) -> int:
    """Extract patient age from examination_report or patient_information."""
    # Try exam report first (has patient_age field)
    for exam in data.get("exams", []):
        age = exam.get("patient_age")
        if age is not None:
            return int(age)
    # Fallback: could calculate from birth_date if available
    for p in data.get("patients", []):
        bd = p.get("birth_date")
        if bd:
            from datetime import datetime
            try:
                birth = datetime.strptime(str(bd)[:10], "%Y-%m-%d")
                today = datetime.now()
                return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
            except:
                pass
    return None


def assess_risk_factors(data: dict) -> dict:
    """
    Assess each of the 12 CARE score risk factors.
    Returns dict with factor name, present (bool), and justification.
    """
    factors = {}
    all_text = []

    # Gather all clinical text for keyword searches
    for source_name in ["admissions", "diagnoses", "exams", "anesthesia"]:
        for record in data.get(source_name, []):
            for field in record:
                val = record.get(field)
                if val and isinstance(val, str):
                    all_text.append(val.lower())

    combined_text = " ".join(all_text)

    # ------------------------------------------------------------------
    # Factor 1: Age >= 70 years
    # ------------------------------------------------------------------
    age = get_patient_age(data)
    if age is not None:
        age_ge_70 = age >= 70
        factors["age_ge_70"] = {
            "present": age_ge_70,
            "detail": f"Patient age: {age} years",
            "criteria": "Age >= 70 years"
        }
    else:
        factors["age_ge_70"] = {
            "present": False,
            "detail": "Age not available in record",
            "criteria": "Age >= 70 years"
        }

    # ------------------------------------------------------------------
    # Factor 2: LVEF < 35%
    # ------------------------------------------------------------------
    lvef_value = None
    # Search echo text for EF
    for exam in data.get("exams", []):
        findings = str(exam.get("exam_findings", "")).lower()
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        for text in [findings, conclusion]:
            # Look for EF percentage
            ef_match = re.search(r'(?:ejection fraction|ef|lvef)\s*(?:is|:|=|~|approximately|about)?\s*(\d{1,3})(?:\s*%)?', text)
            if ef_match:
                lvef_value = int(ef_match.group(1))
                break
            # Look for "preserved" keyword
            if 'preserved' in text and 'function' in text:
                lvef_value = 55  # Preserved typically implies >= 50%
        if lvef_value is not None:
            break

    # Also search for LV dimensions to calculate
    if lvef_value is None or lvef_value == 55:
        for exam in data.get("exams", []):
            findings = str(exam.get("exam_findings", "")).lower()
            edd_match = re.search(r'end-diastolic dimension\s*(\d+)\s*mm', findings)
            esd_match = re.search(r'end-systolic dimension\s*(\d+)\s*mm', findings)
            if edd_match and esd_match:
                edd = float(edd_match.group(1))
                esd = float(esd_match.group(1))
                # Teichholz method
                edd_cm = edd / 10
                esd_cm = esd / 10
                edv = (7.0 / (2.4 + edd_cm)) * edd_cm**3
                esv = (7.0 / (2.4 + esd_cm)) * esd_cm**3
                if edv > 0:
                    calc_ef = (edv - esv) / edv * 100
                    if lvef_value is None:
                        lvef_value = round(calc_ef)
                    # If preserved keyword was used, keep that as supporting

    if lvef_value is not None:
        lvef_lt_35 = lvef_value < 35
        factors["lvef_lt_35"] = {
            "present": lvef_lt_35,
            "detail": f"LVEF: ~{lvef_value}%",
            "criteria": "LVEF < 35%"
        }
    else:
        factors["lvef_lt_35"] = {
            "present": False,
            "detail": "LVEF not explicitly documented; defaulting to not present",
            "criteria": "LVEF < 35%"
        }

    # ------------------------------------------------------------------
    # Factor 3: Emergency surgery
    # ------------------------------------------------------------------
    emergency_keywords = ["emergency", "emergent", "urgent surgery"]
    emergency_found = any(re.search(r'\b' + re.escape(kw) + r'\b', combined_text) for kw in emergency_keywords)
    # Check if anesthesia type indicates emergency
    for rec in data.get("anesthesia", []):
        diag = str(rec.get("preoperative_diagnosis", "")).lower()
        surgery = str(rec.get("propose_surgery_name", "")).lower()
        if any(re.search(r'\b' + re.escape(kw) + r'\b', diag) or re.search(r'\b' + re.escape(kw) + r'\b', surgery) for kw in emergency_keywords):
            emergency_found = True
    factors["emergency_surgery"] = {
        "present": emergency_found,
        "detail": "Emergency surgery indicated" if emergency_found else "Elective/planned procedure",
        "criteria": "Emergency surgery"
    }

    # ------------------------------------------------------------------
    # Factor 4: Reoperation (prior cardiac surgery)
    # ------------------------------------------------------------------
    reop_keywords = ["reoperation", "redo", "repeat surgery", "previous cardiac surgery",
                     "prior cabg", "prior valve", "previous sternotomy", "redo sternotomy",
                     "prior avr", "prior mvr"]
    reop_found = any(kw in combined_text for kw in reop_keywords)
    factors["reoperation"] = {
        "present": reop_found,
        "detail": "Prior cardiac surgery requiring reoperation" if reop_found else "No prior cardiac surgery documented",
        "criteria": "Reoperation"
    }

    # ------------------------------------------------------------------
    # Factor 5: Preoperative IABP
    # ------------------------------------------------------------------
    iabp_keywords = ["iabp", "intra-aortic balloon pump", "intraaortic balloon",
                     "counterpulsation", "balloon pump"]
    iabp_found = any(kw in combined_text for kw in iabp_keywords)
    # Also check orders
    for order in data.get("orders", []):
        order_name = str(order.get("order_name", "")).lower()
        order_content = str(order.get("order_content", "")).lower()
        if any(kw in order_name or kw in order_content for kw in iabp_keywords):
            iabp_found = True
    factors["preop_iabp"] = {
        "present": iabp_found,
        "detail": "IABP placed preoperatively" if iabp_found else "No preoperative IABP documented",
        "criteria": "Preoperative IABP"
    }

    # ------------------------------------------------------------------
    # Factor 6: Renal failure (Cr >= 180 umol/L or ~2.0 mg/dL, or on dialysis)
    # ------------------------------------------------------------------
    renal_failure = False
    cr_value = None
    cr_unit = None
    # Check labs
    for lab in data.get("labs", []):
        item_name = str(lab.get("test_item_name", "")).lower()
        if "creatinine" in item_name or "cr" == item_name.strip():
            try:
                cr_value = float(lab.get("test_result", "").split()[0])
                cr_unit = str(lab.get("unit", "")).lower()
            except (ValueError, IndexError):
                pass
            break
    # Check text for creatinine
    if cr_value is None:
        cr_match = re.search(r'creatinine\s*(?:is|:|=|~|approximately)?\s*(\d+\.?\d*)\s*(mg/dl|umol/l|µmol/l)?', combined_text)
        if cr_match:
            cr_value = float(cr_match.group(1))
            cr_unit = cr_match.group(2).lower() if cr_match.group(2) else "mg/dl"
    if cr_value is not None:
        if cr_unit and ("umol" in cr_unit or "µmol" in cr_unit):
            renal_failure = cr_value >= 180
        else:  # default mg/dL
            renal_failure = cr_value >= 2.0
    # Check for dialysis
    dialysis_keywords = ["dialysis", "hemodialysis", "peritoneal dialysis", "hd ", "on hd"]
    if any(kw in combined_text for kw in dialysis_keywords):
        renal_failure = True
    cr_detail = f"Creatinine: {cr_value} {cr_unit}" if cr_value is not None else "Creatinine not documented"
    if renal_failure and cr_value is None:
        cr_detail = "On dialysis"
    factors["renal_failure"] = {
        "present": renal_failure,
        "detail": cr_detail,
        "criteria": "Creatinine >= 180 µmol/L (≈2.0 mg/dL) or on dialysis"
    }

    # ------------------------------------------------------------------
    # Factor 7: Active endocarditis
    # ------------------------------------------------------------------
    endo_keywords = ["endocarditis", "infective endocarditis", "ie ", "vegetation"]
    endo_found = any(kw in combined_text for kw in endo_keywords)
    # Exclude healed/treated endocarditis
    healed_keywords = ["healed endocarditis", "treated endocarditis", "history of endocarditis"]
    if any(kw in combined_text for kw in healed_keywords):
        endo_found = False
    factors["active_endocarditis"] = {
        "present": endo_found,
        "detail": "Active endocarditis documented" if endo_found else "No active endocarditis",
        "criteria": "Active endocarditis"
    }

    # ------------------------------------------------------------------
    # Factor 8: Critical preoperative state
    # VT/VF, cardiac massage, mechanical ventilation, inotropic support, IABP
    # ------------------------------------------------------------------
    critical_keywords = [
        "ventricular tachycardia", "ventricular fibrillation",
        "cardiac massage", "cardiopulmonary resuscitation",
        "mechanical ventilation", "ventilator", "intubated",
        "inotropic", "inotrope", "dobutamine", "milrinone",
        "norepinephrine", "vasopressor"
    ]
    # Short abbreviations need word-boundary matching
    critical_word_boundary_keywords = ["vt", "vf", "cpr"]

    critical_found = False
    for kw in critical_keywords:
        if re.search(r'\b' + re.escape(kw) + r'\b', combined_text):
            critical_found = True
            break
    if not critical_found:
        for kw in critical_word_boundary_keywords:
            if re.search(r'\b' + re.escape(kw) + r'\b', combined_text):
                critical_found = True
                break
    # Check orders for inotropes/pressors
    for order in data.get("orders", []):
        order_name = str(order.get("order_name", "")).lower()
        order_content = str(order.get("order_content", "")).lower()
        for kw in ["inotropic", "dobutamine", "milrinone", "norepinephrine", "vasopressor"]:
            if kw in order_name or kw in order_content:
                critical_found = True
    # Exclude "dopamine" as a keyword since it can appear in non-critical contexts
    # (renal dose dopamine). Only flag if combined with "inotrope" or "pressor" context.
    factors["critical_preop_state"] = {
        "present": critical_found,
        "detail": "Critical preoperative state present" if critical_found else "No critical preoperative state",
        "criteria": "VT/VF, cardiac massage, mechanical ventilation, inotropic support, or IABP"
    }

    # ------------------------------------------------------------------
    # Factor 9: Severe aortic stenosis (AVA <= 1.0 cm² or mean gradient >= 50 mmHg)
    # ------------------------------------------------------------------
    severe_as = False
    ava_value = None
    mean_grad = None
    for exam in data.get("exams", []):
        findings = str(exam.get("exam_findings", "")).lower()
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        for text in [findings, conclusion]:
            # AVA
            ava_match = re.search(r'(?:aortic valve area|ava)\s*(?:is|:|=|~|approximately|about)?\s*(\d+\.?\d*)\s*cm', text)
            if ava_match:
                ava_value = float(ava_match.group(1))
            # Mean gradient
            mg_match = re.search(r'mean(?:\s+transvalvular)?(?:\s+gradient)?\s*(?:is|:|=|~|approximately)?\s*(\d+\.?\d*)\s*mmhg', text)
            if mg_match:
                mean_grad = float(mg_match.group(1))
    # Also check diagnoses
    for diag in data.get("diagnoses", []):
        dname = str(diag.get("diagnosis_name", "")).lower()
        if "severe" in dname and ("aortic" in dname or "as" in dname.split()):
            severe_as = True
    if ava_value is not None and ava_value <= 1.0:
        severe_as = True
    if mean_grad is not None and mean_grad >= 50:
        severe_as = True
    as_detail = []
    if ava_value is not None:
        as_detail.append(f"AVA: {ava_value} cm²")
    if mean_grad is not None:
        as_detail.append(f"Mean gradient: {mean_grad} mmHg")
    if not as_detail:
        as_detail.append("Severe AS by diagnosis") if severe_as else as_detail.append("No severe AS")
    factors["severe_aortic_stenosis"] = {
        "present": severe_as,
        "detail": "; ".join(as_detail),
        "criteria": "AVA <= 1.0 cm² or mean gradient >= 50 mmHg"
    }

    # ------------------------------------------------------------------
    # Factor 10: Severe mitral regurgitation (grade 3-4/4)
    # ------------------------------------------------------------------
    severe_mr = False
    mr_keywords = ["severe mitral regurgitation", "severe mr", "mr grade 3",
                   "mr grade 4", "3+/4", "4+/4", "3+ mr", "4+ mr"]
    for kw in mr_keywords:
        if kw in combined_text:
            severe_mr = True
            break
    factors["severe_mitral_regurgitation"] = {
        "present": severe_mr,
        "detail": "Severe MR (grade 3-4/4)" if severe_mr else "No severe mitral regurgitation documented",
        "criteria": "MR grade 3-4/4"
    }

    # ------------------------------------------------------------------
    # Factor 11: Combined procedure (CABG + valve)
    # ------------------------------------------------------------------
    combined_procedure = False
    cabg_keywords = ["cabg", "bypass", "coronary artery bypass"]
    valve_keywords = ["valve replacement", "valve repair", "avr", "mvr", "tavr",
                      "aortic valve", "mitral valve", "tricuspid valve", "savr"]
    has_cabg = any(kw in combined_text for kw in cabg_keywords)
    has_valve = any(kw in combined_text for kw in valve_keywords)
    # Check anesthesia planned surgery specifically
    for rec in data.get("anesthesia", []):
        surgery = str(rec.get("propose_surgery_name", "")).lower()
        diag = str(rec.get("preoperative_diagnosis", "")).lower()
        s_has_cabg = any(kw in surgery for kw in cabg_keywords)
        s_has_valve = any(kw in surgery for kw in valve_keywords)
        if s_has_cabg and s_has_valve:
            combined_procedure = True
        elif s_has_cabg and any(kw in diag for kw in valve_keywords):
            combined_procedure = True
        elif s_has_valve and any(kw in diag for kw in cabg_keywords):
            combined_procedure = True
    if not combined_procedure and has_cabg and has_valve:
        combined_procedure = True
    factors["combined_procedure"] = {
        "present": combined_procedure,
        "detail": "CABG + valve procedure planned" if combined_procedure else "Isolated valve or CABG procedure",
        "criteria": "Combined procedure (CABG + valve)"
    }

    # ------------------------------------------------------------------
    # Factor 12: Pulmonary hypertension (systolic PAP >= 60 mmHg)
    # ------------------------------------------------------------------
    pulm_htn = False
    spap_value = None
    for exam in data.get("exams", []):
        findings = str(exam.get("exam_findings", "")).lower()
        conclusion = str(exam.get("exam_conclusion", "")).lower()
        for text in [findings, conclusion]:
            # Look for RVSP or sPAP
            spap_match = re.search(r'(?:rv systolic pressure|rvsp|systolic pap|spap|systolic pulmonary arterial pressure)\s*(?:is|:|=|~|approximately|about)?\s*(\d+\.?\d*)\s*mmhg', text)
            if spap_match:
                spap_value = float(spap_match.group(1))
    # Also check diagnoses
    for diag in data.get("diagnoses", []):
        dname = str(diag.get("diagnosis_name", "")).lower()
        if "pulmonary hypertension" in dname:
            # Try to extract pressure from diagnosis name
            p_match = re.search(r'(\d+\.?\d*)\s*mmhg', dname)
            if p_match:
                spap_value = float(p_match.group(1))
    if spap_value is not None:
        pulm_htn = spap_value >= 60
    else:
        # If pulmonary HTN diagnosed without specific pressure, check severity keywords
        if "pulmonary hypertension" in combined_text:
            if "severe" in combined_text:
                pulm_htn = True  # Assume severe PH meets threshold
    spap_detail = f"sPAP/RVSP: ~{spap_value} mmHg" if spap_value is not None else "sPAP not specifically documented"
    factors["pulmonary_hypertension"] = {
        "present": pulm_htn,
        "detail": spap_detail,
        "criteria": "Systolic PAP >= 60 mmHg"
    }

    return factors


def calculate_care_score(factors: dict) -> tuple:
    """
    Calculate the total CARE score (0-12) from the 12 risk factors.
    Returns (total_score, risk_category, estimated_mortality).
    """
    total = sum(1 for f in factors.values() if f["present"])

    if total <= 1:
        risk_category = "Low"
        mortality = "0.4–1.1%"
    elif total <= 3:
        risk_category = "Intermediate"
        mortality = "4.5–6.8%"
    elif total <= 5:
        risk_category = "High"
        mortality = "11.4–18.4%"
    else:
        risk_category = "Very High"
        mortality = ">30%"

    return total, risk_category, mortality


async def main(patient_id: str):
    """Main function to calculate CARE score for a given patient."""
    print("=" * 60)
    print("Cardiac Anesthesia Risk Evaluation Score (CARE)")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Query patient data from EHR
    print("\nQuerying patient data from EHR database...")
    data = await query_patient_data(patient_id)

    # Assess each of the 12 risk factors
    factors = assess_risk_factors(data)

    # Display factor-by-factor assessment
    print("\n--- CARE Score Factor Assessment ---")
    factor_names = [
        ("age_ge_70", "1. Age >= 70 years"),
        ("lvef_lt_35", "2. LVEF < 35%"),
        ("emergency_surgery", "3. Emergency surgery"),
        ("reoperation", "4. Reoperation"),
        ("preop_iabp", "5. Preoperative IABP"),
        ("renal_failure", "6. Renal failure"),
        ("active_endocarditis", "7. Active endocarditis"),
        ("critical_preop_state", "8. Critical preop state"),
        ("severe_aortic_stenosis", "9. Severe aortic stenosis"),
        ("severe_mitral_regurgitation", "10. Severe mitral regurgitation"),
        ("combined_procedure", "11. Combined procedure"),
        ("pulmonary_hypertension", "12. Pulmonary hypertension"),
    ]

    for key, label in factor_names:
        f = factors.get(key, {"present": False, "detail": "N/A", "criteria": "N/A"})
        pts = 1 if f["present"] else 0
        status = "YES (+1)" if f["present"] else "No (0)"
        print(f"  {label}: {status} — {f['detail']}")

    # Calculate total score
    total_score, risk_category, mortality = calculate_care_score(factors)

    print(f"\n--- CARE Score Result ---")
    print(f"Total CARE Score: {total_score}/12")
    print(f"Risk Category: {risk_category}")
    print(f"Estimated Perioperative Mortality: {mortality}")

    # Interpretation
    print(f"\n--- Clinical Interpretation ---")
    if total_score <= 1:
        print("Low operative risk. Standard perioperative management appropriate.")
    elif total_score <= 3:
        print("Intermediate operative risk. Preoperative optimization recommended;")
        print("inform patient of moderate risk. Consider less invasive alternatives")
        print("(e.g., TAVR) if anatomically suitable.")
    elif total_score <= 5:
        print("High operative risk. Aggressive preoperative optimization essential;")
        print("careful risk-benefit discussion required. Strongly consider less")
        print("invasive alternatives if available.")
    else:
        print("Very high operative risk. Exhaustive discussion of goals of care;")
        print("consider palliative approaches or less invasive alternatives.")

    # JSON output
    result = {
        "patient_id": patient_id,
        "care_score": total_score,
        "risk_category": risk_category,
        "estimated_mortality": mortality,
        "factors": {key: {"present": f["present"], "detail": f["detail"], "criteria": f["criteria"]} for key, f in factors.items()}
    }
    print(f"\n--- JSON Output ---")
    print(json.dumps(result, indent=2))

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate the Cardiac Anesthesia Risk Evaluation Score (CARE) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate the CARE score for"
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
