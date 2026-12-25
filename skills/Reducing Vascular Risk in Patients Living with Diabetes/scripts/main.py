#!/usr/bin/env python3
"""
Reducing Vascular Risk in Patients Living with Diabetes

Determines which patients with diabetes require vascular protective therapy
based on the 2018 Diabetes Canada Clinical Practice Guidelines.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import os
import asyncio
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse MCP execute result into a list of row dictionaries.
    
    Expected format from postgres_executor:
    [{"sql_id": 0, "result": [{col1: val1, col2: val2, ...}, ...]}]
    """
    def extract_rows(obj):
        if isinstance(obj, list):
            rows = []
            for item in obj:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, list):
                        for row in inner:
                            if isinstance(row, dict):
                                rows.append(row)
                    elif isinstance(inner, str):
                        try:
                            inner_parsed = json.loads(inner)
                            rows.extend(extract_rows(inner_parsed))
                        except (json.JSONDecodeError, TypeError):
                            pass
                elif isinstance(item, dict):
                    rows.append(item)
            return rows
        elif isinstance(obj, dict):
            if "result" in obj:
                return extract_rows([obj])
            return [obj]
        return []

    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            return extract_rows(parsed)
        except (json.JSONDecodeError, TypeError):
            return []
    return extract_rows(raw_result)


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all relevant patient data from the EHR database."""

    # 1. Fetch diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        }
    )
    diagnoses = parse_mcp_result(diag_result)

    # 2. Fetch lab results (HbA1c, lipid panel, UACR, eGFR)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )
    labs = parse_mcp_result(lab_result)

    # 3. Fetch examination reports (includes medical_history and patient_age)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_conclusion, exam_findings,
                   medical_history, clinic_diag_name, patient_age
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )
    exams = parse_mcp_result(exam_result)

    # 4. Fetch vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure, height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
            """
        }
    )
    vitals = parse_mcp_result(vs_result)

    # 5. Fetch patient demographics
    pt_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender, birth_date, ethnicity
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    patient_info = parse_mcp_result(pt_result)

    # 6. Fetch medication orders
    med_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, drug_flag, frequency
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY order_begin_time DESC
            """
        }
    )
    medications = parse_mcp_result(med_result)

    return {
        "diagnoses": diagnoses,
        "labs": labs,
        "exams": exams,
        "vitals": vitals,
        "patient_info": patient_info,
        "medications": medications,
    }


def parse_lab_value(labs: list, item_name: str) -> float:
    """Extract the most recent numeric lab value by test item name."""
    for lab in labs:
        if lab.get("test_item_name", "").lower() == item_name.lower():
            try:
                return float(lab["test_result"])
            except (ValueError, TypeError):
                return None
    return None


def assess_established_cvd(diagnoses: list, exams: list) -> dict:
    """Assess whether patient has established cardiovascular disease.
    
    CVD includes: angina, previous MI, previous PCI/PTCI, previous CABG,
    peripheral artery disease (claudication, peripheral bypass),
    cerebrovascular disease (TIA, CVA/stroke).
    
    Hypertension, dyslipidemia, and obesity are NOT CVD - they are risk factors.
    """
    # Use regex patterns with word boundaries to avoid false matches
    # (e.g., "tia" should not match inside "Essential")
    cvd_patterns = [
        r'\bangina\b', r'\bmyocardial infarction\b', r'\bmi\b',
        r'\bptci\b', r'\bpci\b', r'\bcabg\b',
        r'\bcoronary artery bypass\b', r'\bcoronary artery disease\b',
        r'\bclaudication\b', r'\bperipheral artery disease\b', r'\bperipheral bypass\b',
        r'\btia\b', r'\btransient ischemic attack\b', r'\bcva\b',
        r'\bcerebrovascular accident\b', r'\bstroke\b',
        r'\bischemic heart disease\b', r'\bstent\b'
    ]
    # Negation patterns
    negation_patterns = ["no ", "without ", "absent ", "negative for ",
                         "no evidence of ", "not ", "denies ", "free of ",
                         "no signs of ", "no sign of ",
                         "family history of ", "family history ", "fh of ", "fh: "]
    cvd_icd_prefixes = ["I20", "I21", "I22", "I23", "I24", "I25",
                        "I63", "I64", "I65", "I66", "I67", "I69",
                        "I70", "I71", "I73", "Z95"]

    evidence = []
    has_cvd = False

    def is_negated(text, match_obj):
        """Check if a regex match is negated by examining text before the match."""
        lower_text = text.lower()
        idx = match_obj.start()
        prefix = lower_text[:idx]
        for neg in negation_patterns:
            if neg in prefix:
                return True
        return False

    # Check diagnoses by ICD code first
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "")
        dx_code = dx.get("diagnosis_code", "")
        for prefix in cvd_icd_prefixes:
            if dx_code and dx_code.startswith(prefix):
                has_cvd = True
                evidence.append(f"Diagnosis code: {dx_code} ({dx_name})")
                break
        if not has_cvd:
            for pattern in cvd_patterns:
                match = re.search(pattern, dx_name, re.IGNORECASE)
                if match:
                    if not is_negated(dx_name, match):
                        has_cvd = True
                        evidence.append(f"Diagnosis: {dx_name}")
                        break

    # Check exam conclusions
    if not has_cvd:
        for exam in exams:
            conclusion = exam.get("exam_conclusion", "")
            findings = exam.get("exam_findings", "")
            for text in [conclusion, findings]:
                for pattern in cvd_patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        if not is_negated(text, match):
                            has_cvd = True
                            evidence.append(f"Exam ({exam.get('exam_item_name', '')}): {conclusion}")
                            break
                if has_cvd:
                    break
            if has_cvd:
                break

    return {"has_cvd": has_cvd, "evidence": evidence if evidence else ["No established CVD identified"]}


def assess_microvascular_disease(diagnoses: list, exams: list, labs: list) -> dict:
    """Assess whether patient has microvascular disease (retinopathy, nephropathy, neuropathy)."""
    micro_keywords = ["retinopathy", "microaneurysm", "nephropathy",
                      "albuminuria", "neuropathy", "microvascular"]
    negation_patterns = ["no ", "without ", "absent ", "negative for ",
                         "no evidence of ", "not ", "denies ", "free of ",
                         "no signs of ", "no sign of "]

    evidence = []
    has_micro = False

    def is_negated(text, keyword):
        lower_text = text.lower()
        idx = lower_text.find(keyword.lower())
        if idx == -1:
            return True
        prefix = lower_text[:idx]
        for neg in negation_patterns:
            if neg in prefix:
                return True
        return False

    # Check diagnoses
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "")
        for kw in micro_keywords:
            if kw.lower() in dx_name.lower() and not is_negated(dx_name, kw):
                has_micro = True
                evidence.append(f"Diagnosis: {dx_name}")
                break

    # Check exams
    if not has_micro:
        for exam in exams:
            conclusion = exam.get("exam_conclusion", "")
            findings = exam.get("exam_findings", "")
            for text in [conclusion, findings]:
                for kw in micro_keywords:
                    if kw.lower() in text.lower() and not is_negated(text, kw):
                        has_micro = True
                        evidence.append(f"Exam ({exam.get('exam_item_name', '')}): {conclusion}")
                        break
                if has_micro:
                    break
            if has_micro:
                break

    # Check labs for albuminuria
    if not has_micro:
        for lab in labs:
            item = lab.get("test_item_name", "").lower()
            if "albumin-to-creatinine" in item or "uacr" in item or "albumin/creatinine" in item:
                try:
                    val = float(lab.get("test_result", "0"))
                    unit = lab.get("unit", "").lower()
                    if ("mg/mmol" in unit and val >= 3.0) or ("mg/g" in unit and val >= 30):
                        has_micro = True
                        evidence.append(f"Lab: UACR = {val} {lab.get('unit', '')} (elevated)")
                except (ValueError, TypeError):
                    pass

    return {"has_microvascular": has_micro, "evidence": evidence if evidence else ["No microvascular disease identified"]}


def get_diabetes_info(diagnoses: list, exams: list, labs: list) -> dict:
    """Determine diabetes type, duration, and glycemic control."""
    diabetes_type = "Unknown"
    duration_years = None
    duration_source = None

    # Check diagnoses
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower()
        dx_code = dx.get("diagnosis_code", "")
        if "type 1" in dx_name or (dx_code and dx_code.startswith("E10")):
            diabetes_type = "Type 1"
            break
        elif "type 2" in dx_name or (dx_code and dx_code.startswith("E11")):
            diabetes_type = "Type 2"
            break
        elif "diabetes" in dx_name:
            diabetes_type = "Diabetes (unspecified type)"

    # Extract duration from medical history in exam reports
    for exam in exams:
        history = exam.get("medical_history") or ""
        if history:
            match = re.search(r'(?:~|about|approximately\s+)?(\d+)\s+years?', history, re.IGNORECASE)
            if match:
                duration_years = int(match.group(1))
                duration_source = f"From medical history: '{history}'"
                break

    # HbA1c - find the lab entry to check units
    hba1c = None
    hba1c_unit = "%"
    for lab in labs:
        if lab.get("test_item_name", "").lower() == "hemoglobin a1c":
            try:
                hba1c = float(lab["test_result"])
                hba1c_unit = (lab.get("unit") or "%").strip()
            except (ValueError, TypeError):
                pass
            break

    # Convert HbA1c from mmol/mol (IFCC) to % (NGSP) if needed
    # Formula: NGSP% = (IFCC_mmol/mol / 10.929) + 2.15
    if hba1c is not None and "mmol" in hba1c_unit.lower():
        hba1c_pct = round((hba1c / 10.929) + 2.15, 2)
    elif hba1c is not None and hba1c > 15:
        # If value > 15 and unit not specified, likely in mmol/mol
        hba1c_pct = round((hba1c / 10.929) + 2.15, 2)
    else:
        hba1c_pct = hba1c

    a1c_above_target = hba1c_pct is not None and hba1c_pct > 7.0

    # If no diabetes diagnosis found, mark as non-diabetic
    if diabetes_type == "Unknown":
        diabetes_type = "Non-diabetic"

    return {
        "diabetes_type": diabetes_type,
        "duration_years": duration_years,
        "duration_source": duration_source,
        "duration_gt_15": duration_years is not None and duration_years > 15,
        "hba1c": hba1c_pct,
        "hba1c_raw": hba1c,
        "hba1c_unit": hba1c_unit,
        "a1c_above_target": a1c_above_target,
    }


def get_age(exams: list) -> int:
    """Get patient age from examination reports."""
    for exam in exams:
        age = exam.get("patient_age")
        if age is not None:
            try:
                return int(age)
            except (ValueError, TypeError):
                pass
    return None


def identify_risk_factors(diagnoses: list, exams: list, labs: list,
                          vitals: list, age: int, a1c_above_target: bool) -> dict:
    """Identify additional cardiovascular risk factors."""
    risk_factors = []

    # Hypertension
    has_htn = any("hypertension" in dx.get("diagnosis_name", "").lower() for dx in diagnoses)
    if not has_htn:
        for vs in vitals:
            try:
                sbp = int(vs.get("systolic_pressure", 0))
                dbp = int(vs.get("diastolic_pressure", 0))
                if sbp >= 140 or dbp >= 90:
                    has_htn = True
                    break
            except (ValueError, TypeError):
                pass
    if has_htn:
        risk_factors.append({"factor": "Hypertension", "detail": "Diagnosed or BP >= 140/90"})

    # Dyslipidemia
    has_dyslipidemia = any("dyslipidemia" in dx.get("diagnosis_name", "").lower() for dx in diagnoses)
    if has_dyslipidemia:
        risk_factors.append({"factor": "Dyslipidemia", "detail": "Diagnosed"})

    # LDL elevation as additional evidence
    ldl = parse_lab_value(labs, "LDL Cholesterol")
    if ldl is not None and ldl >= 100 and not has_dyslipidemia:
        risk_factors.append({"factor": "Dyslipidemia", "detail": f"LDL {ldl} mg/dL"})

    # Smoking
    is_smoker = False
    for exam in exams:
        history = (exam.get("medical_history") or "").lower()
        if "smoker" in history and "non-smoker" not in history and "never smoked" not in history:
            is_smoker = True
            risk_factors.append({"factor": "Smoking", "detail": "Current or former smoker"})
            break

    # Overweight/Obesity
    has_overweight = any(
        "overweight" in dx.get("diagnosis_name", "").lower() or
        "obesity" in dx.get("diagnosis_name", "").lower() or
        "body mass index" in dx.get("diagnosis_name", "").lower()
        for dx in diagnoses
    )
    if has_overweight:
        risk_factors.append({"factor": "Overweight/Obesity", "detail": "Diagnosed"})

    # Age >50
    if age is not None and age > 50:
        risk_factors.append({"factor": "Age >50 years", "detail": f"Age {age} years"})

    # A1c above target
    if a1c_above_target:
        risk_factors.append({"factor": "HbA1c above target", "detail": ">7.0%"})

    # CKD (eGFR <60)
    egfr = parse_lab_value(labs, "eGFR")
    if egfr is not None and egfr < 60:
        risk_factors.append({"factor": "Chronic Kidney Disease", "detail": f"eGFR {egfr} mL/min/1.73m²"})

    return {
        "risk_factors": risk_factors,
        "count": len(risk_factors),
    }


def apply_recommendation_logic(
    has_cvd: bool,
    has_microvascular: bool,
    diabetes_type: str,
    duration_gt_15: bool,
    a1c_above_target: bool,
    age: int,
    risk_factors: list,
) -> dict:
    """Apply the 2018 Diabetes Canada guideline decision logic.
    
    Vascular protective therapy is indicated if:
    - Established CVD present
    - Microvascular disease present
    - Diabetes duration >15 years with >=1 additional risk factor
    - Diabetes duration <=15 years with >=2 risk factors
      (A1c above target, hypertension, dyslipidemia, age >50, obesity)
    """
    # Count guideline-specific risk factors
    specific_risk_names = []
    for rf in risk_factors:
        if rf["factor"] in ["Hypertension", "Dyslipidemia", "Overweight/Obesity", "Age >50 years"]:
            specific_risk_names.append(rf["factor"])
    if a1c_above_target:
        specific_risk_names.append("HbA1c above target")

    specific_count = len(specific_risk_names)

    if has_cvd:
        return {
            "therapy_indicated": True,
            "intensity": "High",
            "reason": "Established cardiovascular disease present — vascular protective therapy is strongly indicated.",
            "risk_category": "Established CVD",
            "statin_intensity": "High-intensity statin",
            "specific_risk_factor_count": specific_count,
            "specific_risk_factor_names": specific_risk_names,
            "recommended_interventions": [
                "High-intensity statin therapy (e.g., atorvastatin 40-80 mg or rosuvastatin 20-40 mg)",
                "ACE inhibitor or ARB",
                "Consider SGLT2 inhibitor with proven CV benefit (empagliflozin, dapagliflozin)",
                "Consider GLP-1 receptor agonist with proven CV benefit (liraglutide, semaglutide, dulaglutide)",
                "Antiplatelet therapy if clinically appropriate",
            ],
        }

    if has_microvascular:
        return {
            "therapy_indicated": True,
            "intensity": "Moderate-to-High",
            "reason": "Microvascular disease present — vascular protective therapy is indicated.",
            "risk_category": "Microvascular disease",
            "statin_intensity": "At least moderate-intensity statin",
            "specific_risk_factor_count": specific_count,
            "specific_risk_factor_names": specific_risk_names,
            "recommended_interventions": [
                "At least moderate-intensity statin therapy",
                "ACE inhibitor or ARB (especially with nephropathy)",
                "Consider SGLT2 inhibitor (especially with nephropathy/albuminuria)",
                "Consider GLP-1 receptor agonist with proven CV benefit",
            ],
        }

    if duration_gt_15 and specific_count >= 1:
        return {
            "therapy_indicated": True,
            "intensity": "Moderate-to-High",
            "reason": f"Diabetes duration >15 years with {specific_count} additional risk factor(s) — vascular protective therapy is indicated.",
            "risk_category": "Long-standing diabetes with risk factors",
            "statin_intensity": "Moderate-to-high intensity statin",
            "specific_risk_factor_count": specific_count,
            "specific_risk_factor_names": specific_risk_names,
            "recommended_interventions": [
                "At least moderate-intensity statin therapy",
                "ACE inhibitor or ARB",
                "Consider SGLT2 inhibitor with proven CV benefit",
                "Consider GLP-1 receptor agonist with proven CV benefit",
            ],
        }

    if specific_count >= 2:
        return {
            "therapy_indicated": True,
            "intensity": "Moderate",
            "reason": f"{specific_count} cardiovascular risk factors present ({', '.join(specific_risk_names)}) — vascular protective therapy is indicated.",
            "risk_category": "Diabetes with multiple risk factors",
            "statin_intensity": "Moderate-to-high intensity statin",
            "specific_risk_factor_count": specific_count,
            "specific_risk_factor_names": specific_risk_names,
            "recommended_interventions": [
                "Moderate-to-high intensity statin (e.g., atorvastatin 20-40 mg or rosuvastatin 10-20 mg)",
                "ACE inhibitor or ARB (especially with hypertension)",
                "Consider SGLT2 inhibitor with proven CV benefit",
                "Consider GLP-1 receptor agonist if A1c above target and CV risk elevated",
            ],
        }

    return {
        "therapy_indicated": False,
        "intensity": "Low",
        "reason": "Insufficient risk factors to meet guideline criteria for vascular protective therapy.",
        "risk_category": "Lower risk — lifestyle focus",
        "statin_intensity": "Not clearly indicated at this time",
        "specific_risk_factor_count": specific_count,
        "specific_risk_factor_names": specific_risk_names,
        "recommended_interventions": [
            "Healthy behaviour interventions (diet, exercise, weight management)",
            "Optimize glycemic control",
            "Monitor and reassess risk profile regularly",
        ],
    }


async def main(patient_id: str):
    """Main function to assess vascular risk in patients with diabetes."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(patient_id, manager)

        # Assess established CVD
        cvd_assessment = assess_established_cvd(data["diagnoses"], data["exams"])

        # Assess microvascular disease
        micro_assessment = assess_microvascular_disease(data["diagnoses"], data["exams"], data["labs"])

        # Determine diabetes info
        diabetes_info = get_diabetes_info(data["diagnoses"], data["exams"], data["labs"])

        # If patient is non-diabetic, this pathway is not applicable
        if diabetes_info["diabetes_type"] == "Non-diabetic":
            output = {
                "patient_id": patient_id,
                "calculator": "Reducing Vascular Risk in Patients Living with Diabetes",
                "guideline": "Diabetes Canada CPG 2018",
                "assessment_date": datetime.now().strftime("%Y-%m-%d"),
                "inputs": {
                    "diabetes_type": "Non-diabetic",
                    "a1c": {
                        "value": diabetes_info["hba1c"],
                        "unit": "%",
                        "above_target": diabetes_info["a1c_above_target"],
                    },
                },
                "output": {
                    "therapy_indicated": False,
                    "intensity": "Not applicable",
                    "reason": "Patient does not have diabetes. The Diabetes Canada vascular risk reduction pathway applies only to patients with diabetes (Type 1 or Type 2). This calculator is not applicable to this patient.",
                    "risk_category": "Non-diabetic — pathway not applicable",
                    "statin_intensity": "Not applicable (see ASCVD/general CVD prevention guidelines instead)",
                    "specific_risk_factor_count": 0,
                    "specific_risk_factor_names": [],
                    "recommended_interventions": [
                        "This pathway does not apply — refer to general CVD prevention guidelines (e.g., ACC/AHA ASCVD risk assessment) for statin and risk management recommendations",
                    ],
                },
            }
            print(json.dumps(output, indent=2))
            return output

        # Get age
        age = get_age(data["exams"])

        # Identify risk factors
        risk_assessment = identify_risk_factors(
            data["diagnoses"], data["exams"], data["labs"],
            data["vitals"], age, diabetes_info["a1c_above_target"]
        )

        # Apply recommendation logic
        recommendation = apply_recommendation_logic(
            has_cvd=cvd_assessment["has_cvd"],
            has_microvascular=micro_assessment["has_microvascular"],
            diabetes_type=diabetes_info["diabetes_type"],
            duration_gt_15=diabetes_info["duration_gt_15"],
            a1c_above_target=diabetes_info["a1c_above_target"],
            age=age,
            risk_factors=risk_assessment["risk_factors"],
        )

        # Compile output
        output = {
            "patient_id": patient_id,
            "calculator": "Reducing Vascular Risk in Patients Living with Diabetes",
            "guideline": "Diabetes Canada CPG 2018",
            "assessment_date": datetime.now().strftime("%Y-%m-%d"),
            "inputs": {
                "cardiovascular_disease": {
                    "present": cvd_assessment["has_cvd"],
                    "evidence": cvd_assessment["evidence"],
                },
                "microvascular_disease": {
                    "present": micro_assessment["has_microvascular"],
                    "evidence": micro_assessment["evidence"],
                },
                "diabetes_type": diabetes_info["diabetes_type"],
                "diabetes_duration": {
                    "years": diabetes_info["duration_years"],
                    "greater_than_15": diabetes_info["duration_gt_15"],
                    "source": diabetes_info["duration_source"],
                },
                "a1c": {
                    "value": diabetes_info["hba1c"],
                    "unit": "%",
                    "above_target": diabetes_info["a1c_above_target"],
                },
                "age": age,
                "additional_risk_factors": {
                    "factors": risk_assessment["risk_factors"],
                    "count": risk_assessment["count"],
                },
            },
            "output": {
                "therapy_indicated": recommendation["therapy_indicated"],
                "intensity": recommendation["intensity"],
                "reason": recommendation["reason"],
                "risk_category": recommendation["risk_category"],
                "statin_intensity": recommendation["statin_intensity"],
                "specific_risk_factor_count": recommendation["specific_risk_factor_count"],
                "specific_risk_factor_names": recommendation["specific_risk_factor_names"],
                "recommended_interventions": recommendation["recommended_interventions"],
            },
        }

        print(json.dumps(output, indent=2))
        return output

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Reducing Vascular Risk in Patients Living with Diabetes"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
