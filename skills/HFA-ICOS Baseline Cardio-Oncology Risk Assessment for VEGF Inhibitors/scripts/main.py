#!/usr/bin/env python3
"""
HFA-ICOS Baseline Cardio-Oncology Risk Assessment for VEGF Inhibitors

Stratifies cardiotoxicity risk in cancer patients scheduled to receive
VEGF inhibitor therapy based on cardiovascular history, biomarkers,
demographics, and risk factors.

Reference:
  Lyon AR et al. Eur J Heart Fail. 2020;22(11):1945-1960.
  Lyon AR et al. Eur Heart J. 2022;43(41):4229-4361.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def run_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP and return rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query},
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    if isinstance(parsed, list) and len(parsed) > 0 and "result" in parsed[0]:
        res = parsed[0]["result"]
        # Handle case where result is a string (e.g., 'Query executed successfully. No results returned.')
        if isinstance(res, str):
            return []
        return res
    return []


def parse_int(val):
    if val is None:
        return None
    try:
        cleaned = re.sub(r'[^0-9\-]', '', str(val).split('.')[0])
        return int(cleaned) if cleaned else None
    except (ValueError, TypeError):
        return None


def parse_float(val):
    if val is None:
        return None
    try:
        cleaned = re.sub(r'[^0-9.\-]', '', str(val))
        return float(cleaned) if cleaned else None
    except (ValueError, TypeError):
        return None


def negation_aware_search(text, positive_terms, negative_terms=None):
    """Search for positive terms, return False if negation nearby."""
    text_lower = text.lower()
    for pt in positive_terms:
        pattern = r'\b' + re.escape(pt) + r'\b'
        for m in re.finditer(pattern, text_lower):
            start = max(0, m.start() - 80)
            context = text_lower[start:m.start()]
            negated = False
            if negative_terms:
                for nt in negative_terms:
                    if nt in context:
                        negated = True
                        break
            if not negated:
                return True
    return False


async def calculate(patient_id: str):
    mgr = MCPManager(os.environ.get("MCP_CONFIG_PATH"))
    await mgr.initialize()
    try:
        return await _calculate_inner(mgr, patient_id)
    finally:
        await mgr.cleanup()


async def _calculate_inner(mgr, patient_id):
    # 1. Patient demographics
    rows = await run_sql(mgr, f"SELECT gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'")
    gender = None
    age = None
    if rows:
        gender = rows[0].get("gender")
        bd = rows[0].get("birth_date")
        if bd:
            if isinstance(bd, str):
                birth_date = datetime.strptime(bd[:10], "%Y-%m-%d")
            else:
                birth_date = bd
            age = (datetime.now() - birth_date).days // 365

    # 1b. Fallback: get age from visit_inpatient if not available
    if age is None:
        vis_rows = await run_sql(mgr, f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1")
        if vis_rows:
            pa = parse_int(vis_rows[0].get("patient_age"))
            pau = (vis_rows[0].get("patient_age_unit") or "").lower()
            if pa is not None and ("year" in pau or pau == ""):
                age = pa

    # 2. Vital signs
    rows = await run_sql(mgr, f"SELECT height, weight, systolic_pressure, diastolic_pressure FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 1")
    height_cm = None
    weight_kg = None
    systolic = None
    diastolic = None
    if rows:
        height_cm = parse_float(rows[0].get("height"))
        weight_kg = parse_float(rows[0].get("weight"))
        systolic = parse_int(rows[0].get("systolic_pressure"))
        diastolic = parse_int(rows[0].get("diastolic_pressure"))
    bmi = None
    if height_cm and weight_kg:
        bmi = round(weight_kg / ((height_cm / 100) ** 2), 1)

    # 2b. Fallback: extract age and BMI from admission record text
    adm_rows = await run_sql(mgr, f"SELECT past_medical_history, personal_history FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1")
    adm_text = ""
    if adm_rows:
        adm_text = ((adm_rows[0].get("past_medical_history") or "") + " " + (adm_rows[0].get("personal_history") or "")).lower()

    if age is None and adm_text:
        m = re.search(r'(\d{1,3})\s*-?\s*year[- ]old', adm_text)
        if m:
            age = int(m.group(1))
        else:
            m = re.search(r'age[:\s]*(\d{1,3})', adm_text)
            if m:
                age = int(m.group(1))

    if bmi is None and adm_text:
        m = re.search(r'bmi[:\s]*(\d+(?:\.\d+)?)', adm_text)
        if m:
            bmi = float(m.group(1))

    # 3. Diagnoses
    rows = await run_sql(mgr, f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true")
    diagnoses = [r["diagnosis_name"].lower() for r in rows if r.get("diagnosis_name")]

    # 4. Admission record
    rows = await run_sql(mgr, f"SELECT past_medical_history, personal_history FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1")
    pmh = ""
    ph = ""
    if rows:
        pmh = (rows[0].get("past_medical_history") or "").lower()
        ph = (rows[0].get("personal_history") or "").lower()

    # 5. Laboratory results
    lab_rows = await run_sql(mgr, f"SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag FROM laboratory_result WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY report_time DESC")
    labs = {}
    for r in lab_rows:
        name = (r.get("test_item_name") or "").lower()
        if name not in labs:
            labs[name] = {
                "result": r.get("test_result"),
                "unit": r.get("unit"),
                "normal_low": r.get("normal_low"),
                "normal_high": r.get("normal_high"),
                "abnormal_flag": r.get("abnormal_flag"),
            }

    troponin_flag = None
    for key in ["troponin i (hs)", "troponin i", "high-sensitivity troponin", "hs-troponin", "troponin t (hs)", "troponin t"]:
        if key in labs:
            troponin_flag = labs[key].get("abnormal_flag")
            break

    bnp_flag = None
    for key in ["nt-probnp", "bnp", "nt-probnp (b-type natriuretic peptide)"]:
        if key in labs:
            bnp_flag = labs[key].get("abnormal_flag")
            break

    egfr_val = None
    for key in ["egfr", "egfr (ckd-epi)", "estimated gfr"]:
        if key in labs:
            egfr_val = parse_float(labs[key]["result"])
            break

    proteinuria = False
    for key in ["urine protein", "protein urine"]:
        if key in labs:
            res = str(labs[key]["result"]).lower()
            if any(t in res for t in ["trace", "1+", "2+", "3+", "4+", "positive"]):
                proteinuria = True
            break

    # 6. Examination reports
    exam_rows = await run_sql(mgr, f"SELECT exam_type, exam_item_name, exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY report_time DESC")
    lvef = None
    qtc = None
    arrhythmia = False
    for r in exam_rows:
        item = (r.get("exam_item_name") or "").lower()
        findings = (r.get("exam_findings") or "").lower()
        conclusion = (r.get("exam_conclusion") or "").lower()
        combined = item + " " + findings + " " + conclusion
        if "echo" in item or "echo" in combined:
            m = re.search(r'(?:lvef|ejection\s+fraction)[^0-9]*([0-9]+)', combined)
            if m:
                lvef = int(m.group(1))
        if "ecg" in item or "electrocardio" in item:
            m = re.search(r'qtc[^0-9]*([0-9]+)', combined)
            if m:
                qtc = int(m.group(1))
            if any(t in combined for t in ["atrial fibrillation", "atrial flutter", "ventricular tachycardia", "ventricular fibrillation"]):
                arrhythmia = True

    # ------------------------------------------------------------------
    # 7. HFA-ICOS VEGF Inhibitor Risk Scoring
    # ------------------------------------------------------------------
    very_high_factors = []
    high_factors = []
    medium2_factors = []
    medium1_factors = []

    all_diag_text = " ".join(diagnoses)
    all_clinical_text = all_diag_text + " " + pmh + " " + ph
    negations = ["no prior", "no history", "without", "negative for", "no ", "denies", "not ", "never ", "never-"]

    # --- Very High Risk Factors ---
    has_hf_cm = negation_aware_search(all_clinical_text,
        ["heart failure", "cardiomyopathy", "lv dysfunction"], negations)
    if has_hf_cm:
        very_high_factors.append("Heart failure or cardiomyopathy")

    has_avd = negation_aware_search(all_clinical_text, [
        "arterial vascular disease", "ischaemic heart disease", "ischemic heart disease",
        "myocardial infarction", "coronary artery disease", "percutaneous coronary intervention",
        "coronary artery bypass", "stable angina", "unstable angina",
        "transient ischaemic attack", "transient ischemic attack",
        "stroke", "peripheral vascular disease",
    ], negations)
    if has_avd:
        very_high_factors.append("Arterial vascular disease")

    # --- High Risk Factors ---
    has_vt = negation_aware_search(all_clinical_text, [
        "venous thrombosis", "deep vein thrombosis", "dvt", "pulmonary embolism",
    ], negations)
    if has_vt:
        high_factors.append("Venous thrombosis (DVT or PE)")

    if lvef is not None and lvef < 50:
        high_factors.append(f"Baseline LVEF <50% (LVEF={lvef}%)")

    if qtc is not None and qtc >= 480:
        high_factors.append(f"QTc >= 480 ms (QTc={qtc} ms)")

    if age is not None and age >= 75:
        high_factors.append(f"Age >= 75 years (age={age})")

    has_htn = negation_aware_search(all_clinical_text,
        ["hypertension", "primary hypertension", "essential hypertension"], negations)
    if not has_htn and ((systolic is not None and systolic > 140) or (diastolic is not None and diastolic > 90)):
        has_htn = True
    if has_htn:
        high_factors.append("Hypertension")

    has_anthracycline = negation_aware_search(all_clinical_text,
        ["anthracycline"], negations)
    if has_anthracycline:
        high_factors.append("Prior anthracycline exposure")

    # --- Medium Risk Factors (2 points each) ---
    if lvef is not None and 50 <= lvef <= 54:
        medium2_factors.append(f"Borderline LVEF 50-54% (LVEF={lvef}%)")

    if qtc is not None:
        if gender and gender.lower() == "male" and 450 <= qtc < 480:
            medium2_factors.append(f"QTc 450-479 ms men (QTc={qtc} ms)")
        elif gender and gender.lower() == "female" and 460 <= qtc < 480:
            medium2_factors.append(f"QTc 460-479 ms women (QTc={qtc} ms)")

    if arrhythmia:
        medium2_factors.append("Arrhythmia (AF, atrial flutter, VT, VF)")

    # --- Medium Risk Factors (1 point each) ---
    if troponin_flag is not None and str(troponin_flag).upper() == "H":
        medium1_factors.append("Elevated baseline troponin")

    if bnp_flag is not None and str(bnp_flag).upper() == "H":
        medium1_factors.append("Elevated baseline BNP/NT-proBNP")

    if age is not None and 65 <= age <= 74:
        medium1_factors.append(f"Age 65-74 years (age={age})")

    has_dm = negation_aware_search(all_clinical_text,
        ["diabetes", "diabetes mellitus", "type 2 diabetes", "type 1 diabetes"], negations)
    if has_dm:
        medium1_factors.append("Diabetes mellitus")

    has_ckd_text = negation_aware_search(all_clinical_text,
        ["chronic kidney disease", "ckd"], negations)
    # HFA-ICOS defines CKD criterion as eGFR <60; if eGFR is available,
    # use the lab value as the authoritative source regardless of text diagnosis.
    if egfr_val is not None:
        has_ckd = egfr_val < 60
    else:
        has_ckd = has_ckd_text
    if has_ckd:
        medium1_factors.append(f"Chronic kidney disease (eGFR={egfr_val})")

    if proteinuria:
        medium1_factors.append("Proteinuria")

    has_hld = negation_aware_search(all_clinical_text,
        ["hyperlipidemia", "hyperlipidaemia", "hypercholesterolemia", "dyslipidemia"], negations)
    if has_hld:
        medium1_factors.append("Hyperlipidemia")

    has_prior_rt = negation_aware_search(all_clinical_text,
        ["radiotherapy to left chest", "mediastinal radiotherapy", "radiotherapy to mediastinum",
         "chest radiotherapy", "thoracic radiotherapy"], negations)
    if has_prior_rt:
        medium1_factors.append("Prior radiotherapy to left chest/mediastinum")

    has_smoking = negation_aware_search(all_clinical_text,
        ["smoker", "smoking", "nicotine dependence", "tobacco"],
        ["no history of smoking", "non-smoker", "never smoker", "never smoked", "never ", "never-"])
    if has_smoking:
        medium1_factors.append("Current smoker or significant smoking history")

    if bmi is not None and bmi > 30:
        medium1_factors.append(f"Obesity (BMI={bmi})")

    # ------------------------------------------------------------------
    # 8. Determine overall risk category
    # ------------------------------------------------------------------
    medium_points = len(medium2_factors) * 2 + len(medium1_factors) * 1

    if very_high_factors:
        risk_category = "Very High"
    elif high_factors:
        risk_category = "High"
    elif medium_points >= 5:
        risk_category = "High"
    elif medium_points >= 2:
        risk_category = "Moderate"
    elif medium_points == 1:
        risk_category = "Low"
    else:
        risk_category = "Low"

    # 9. Build output
    details = []
    if very_high_factors:
        details.append("VERY HIGH RISK FACTORS: " + "; ".join(very_high_factors))
    if high_factors:
        details.append("HIGH RISK FACTORS: " + "; ".join(high_factors))
    if medium2_factors:
        details.append("MEDIUM RISK FACTORS (2 pts each): " + "; ".join(medium2_factors))
    if medium1_factors:
        details.append("MEDIUM RISK FACTORS (1 pt each): " + "; ".join(medium1_factors))
    details.append(f"Total medium risk points: {medium_points}")

    result = {
        "patient_id": patient_id,
        "age": age,
        "gender": gender,
        "lvef": lvef,
        "qtc_ms": qtc,
        "bmi": bmi,
        "egfr": egfr_val,
        "troponin_normal": troponin_flag != "H" if troponin_flag else True,
        "bnp_normal": bnp_flag != "H" if bnp_flag else True,
        "very_high_risk_factors": very_high_factors,
        "high_risk_factors": high_factors,
        "medium2_risk_factors": medium2_factors,
        "medium1_risk_factors": medium1_factors,
        "medium_risk_points": medium_points,
        "risk_category": risk_category,
        "risk_factor_details": " | ".join(details),
    }
    return result


def main():
    parser = argparse.ArgumentParser(
        description="HFA-ICOS Baseline Cardio-Oncology Risk Assessment for VEGF Inhibitors"
    )
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR")
    args = parser.parse_args()

    result = asyncio.run(calculate(args.patient_id))

    print("=" * 70)
    print("HFA-ICOS Baseline Cardio-Oncology Risk Assessment for VEGF Inhibitors")
    print("=" * 70)
    print(f"Patient ID           : {result['patient_id']}")
    print(f"Age                  : {result['age']} years")
    print(f"Gender               : {result['gender']}")
    if result['lvef']:
        print(f"LVEF                 : {result['lvef']}%")
    else:
        print("LVEF                 : Not available")
    if result['qtc_ms']:
        print(f"QTc                  : {result['qtc_ms']} ms")
    else:
        print("QTc                  : Not available")
    if result['bmi']:
        print(f"BMI                  : {result['bmi']} kg/m2")
    else:
        print("BMI                  : Not available")
    if result['egfr']:
        print(f"eGFR                 : {result['egfr']} mL/min/1.73m2")
    else:
        print("eGFR                 : Not available")
    print(f"Troponin normal      : {result['troponin_normal']}")
    print(f"BNP/NT-proBNP normal : {result['bnp_normal']}")
    print("-" * 70)
    if result['very_high_risk_factors']:
        print(f"VERY HIGH RISK FACTORS (any -> Very High): {', '.join(result['very_high_risk_factors'])}")
    if result['high_risk_factors']:
        print(f"HIGH RISK FACTORS (any -> High): {', '.join(result['high_risk_factors'])}")
    if result['medium2_risk_factors']:
        print(f"MEDIUM RISK (2 pts each): {', '.join(result['medium2_risk_factors'])}")
    if result['medium1_risk_factors']:
        print(f"MEDIUM RISK (1 pt each): {', '.join(result['medium1_risk_factors'])}")
    print(f"Total medium risk points: {result['medium_risk_points']}")
    print("=" * 70)
    print(f"OVERALL CARDIOTOXICITY RISK: {result['risk_category'].upper()}")
    print("=" * 70)

    if result['risk_category'] == "Low":
        print("Management: Continue treatment with appropriate cardiovascular surveillance.")
    elif result['risk_category'] == "Moderate":
        print("Management: Closer monitoring of cardiovascular health. Consider cardio-oncology or cardiology referral.")
    elif result['risk_category'] in ("High", "Very High"):
        print("Management: Discuss risks/benefits of proposed VEGF inhibitor therapy.")
        print("           Initiate closer cardiac monitoring.")
        print("           Refer for cardio-oncology or cardiology assessment to optimise risk factors and provide a personalised management plan.")

    print("\n--- JSON OUTPUT ---")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
