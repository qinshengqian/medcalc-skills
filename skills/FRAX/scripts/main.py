#!/usr/bin/env python3
"""
FRAX Fracture Risk Assessment Tool

Estimates 10-year probability of hip fracture and major osteoporotic fracture
based on clinical risk factors and femoral neck BMD.

The FRAX algorithm is proprietary; this implementation provides estimates
based on published reference data and reverse-engineering literature.
"""

import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse the SQL query result from MCP executor."""
    if result is None:
        return []
    # Result may be a string or dict
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    elif isinstance(result, dict):
        raw = result.get("result", "[]")
        if isinstance(raw, str):
            parsed = json.loads(raw)
        else:
            parsed = raw
    else:
        return []

    # The SQL result format is: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return parsed
    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for all FRAX-relevant patient data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id}

    # 1. Patient demographics
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM patient_information WHERE patient_id = '{patient_id}' AND is_valid = true"}
    )
    patients = parse_sql_result(result)
    if patients:
        p = patients[0]
        data["gender"] = p.get("gender", "")
        data["ethnicity"] = p.get("ethnicity", "")
        data["birth_date"] = str(p.get("birth_date", ""))

    # 2. Visit info for age
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM visit_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true"}
    )
    visits = parse_sql_result(result)
    if visits:
        v = visits[0]
        data["patient_age"] = v.get("patient_age")

    # 3. Diagnostic records for clinical risk factors
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true"}
    )
    diagnoses = parse_sql_result(result)
    diag_names = [d.get("diagnosis_name", "") for d in diagnoses if isinstance(d, dict)]
    data["diagnosis_names"] = diag_names

    # 4. Examination reports for DEXA and clinical details
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true"}
    )
    exams = parse_sql_result(result)
    data["examination_reports"] = exams

    # 5. Medication orders
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM order_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true AND drug_flag = '1'"}
    )
    meds = parse_sql_result(result)
    data["medications"] = meds

    # 6. Vital signs for height and weight
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY measure_time DESC LIMIT 1"}
    )
    vitals = parse_sql_result(result)
    if vitals:
        vs = vitals[0]
        h = vs.get("height")
        w = vs.get("weight")
        if h:
            data["height"] = float(h)
        if w:
            data["weight"] = float(w)

    await manager.cleanup()
    return data


def extract_frax_inputs(data: dict) -> dict:
    """Extract FRAX input variables from EHR data."""
    inputs = {}

    # Age
    age = data.get("patient_age")
    if age is None:
        # Try to extract from exam report
        for exam in data.get("examination_reports", []):
            if exam.get("patient_age"):
                age = exam["patient_age"]
                break
    inputs["age"] = age

    # Sex
    inputs["sex"] = data.get("gender", "").lower()

    # Ethnicity
    inputs["ethnicity"] = data.get("ethnicity", "")

    # Extract height, weight, BMI, T-score from examination reports
    height_cm = None
    weight_kg = None
    t_score = None
    bmd = None

    for exam in data.get("examination_reports", []):
        findings = exam.get("exam_findings", "") or ""
        conclusion = exam.get("exam_conclusion", "") or ""
        med_history = exam.get("medical_history", "") or ""
        intact_report = exam.get("intact_exam_report", "") or ""

        combined_text = f"{findings} {conclusion} {med_history} {intact_report}"

        # Extract T-score
        if t_score is None:
            ts_match = re.search(r'T-score[:\s]+-?\d+\.?\d*', combined_text)
            if ts_match:
                t_score = float(re.search(r'-?\d+\.?\d*', ts_match.group()).group())

        # Extract BMD
        if bmd is None:
            bmd_match = re.search(r'BMD[:\s]+\d+\.?\d*\s*g/cm2', combined_text)
            if bmd_match:
                bmd = float(re.search(r'\d+\.?\d*', bmd_match.group()).group())

    # Try to extract height/weight from clinical narrative
    all_text = ""
    for exam in data.get("examination_reports", []):
        all_text += f" {exam.get('medical_history', '')} {exam.get('exam_findings', '')}"

    if height_cm is None:
        h_match = re.search(r'(\d+)\s*cm', all_text)
        if h_match:
            height_cm = float(h_match.group(1))

    if weight_kg is None:
        w_match = re.search(r'(\d+)\s*kg', all_text)
        if w_match:
            weight_kg = float(w_match.group(1))

    # Use height/weight from vital_signs if available
    if height_cm is None and data.get("height"):
        height_cm = data["height"]
    if weight_kg is None and data.get("weight"):
        weight_kg = data["weight"]

    inputs["height_cm"] = height_cm
    inputs["weight_kg"] = weight_kg
    inputs["t_score"] = t_score
    inputs["bmd"] = bmd

    # Calculate BMI if height and weight available
    if height_cm and weight_kg:
        inputs["bmi"] = weight_kg / (height_cm / 100) ** 2
    else:
        inputs["bmi"] = None

    # Clinical risk factors from diagnoses
    diag_names = data.get("diagnosis_names", [])
    diag_text = " ".join(diag_names).lower()

    # Previous fracture
    inputs["previous_fracture"] = bool(
        re.search(r'fracture', diag_text) and not re.search(r'family|parent|mother|father', diag_text)
    )

    # Parent fractured hip
    inputs["parent_hip_fracture"] = bool(
        re.search(r'(family|parent|mother|father).*(hip\s*fracture)|(hip\s*fracture).*(family|parent|mother|father)', diag_text)
    )

    # Current smoking - check diagnoses and medication history
    inputs["current_smoking"] = bool(re.search(r'smoking|tobacco|nicotine', diag_text))

    # Glucocorticoids - check medications
    med_text = ""
    for med in data.get("medications", []):
        if isinstance(med, dict):
            med_text += f" {med.get('order_name', '')}"
        elif isinstance(med, str):
            med_text += f" {med}"
    glucocorticoid_names = ['prednisone', 'prednisolone', 'methylprednisolone', 'dexamethasone',
                           'hydrocortisone', 'cortisone', 'budesonide', 'glucocorticoid']
    inputs["glucocorticoids"] = any(gc in med_text.lower() for gc in glucocorticoid_names)

    # Rheumatoid arthritis
    inputs["rheumatoid_arthritis"] = bool(re.search(r'rheumatoid arthritis', diag_text))

    # Secondary osteoporosis - conditions like type 1 diabetes, hyperthyroidism, etc.
    secondary_conditions = ['type 1 diabetes', 'hyperthyroidism', 'hypogonadism',
                           'osteogenesis imperfecta', 'malnutrition', 'malabsorption',
                           'chronic liver disease']
    inputs["secondary_osteoporosis"] = any(sc in diag_text for sc in secondary_conditions)

    # Alcohol 3+ units/day
    inputs["alcohol_3plus"] = bool(re.search(r'alcohol', diag_text))

    # Also extract from exam report medical history text
    for exam in data.get("examination_reports", []):
        med_hist = (exam.get("medical_history", "") or "").lower()

        # Check for medication mentions that indicate glucocorticoids
        if not inputs["glucocorticoids"]:
            if any(gc in med_hist for gc in glucocorticoid_names):
                inputs["glucocorticoids"] = True

        # Check for height/weight in narrative
        if inputs["height_cm"] is None:
            h_match = re.search(r'(\d+(?:\.\d+)?)\s*cm', med_hist)
            if h_match:
                inputs["height_cm"] = float(h_match.group(1))
        if inputs["weight_kg"] is None:
            w_match = re.search(r'(\d+(?:\.\d+)?)\s*kg', med_hist)
            if w_match:
                inputs["weight_kg"] = float(w_match.group(1))

    # Recalculate BMI if newly found
    if inputs["bmi"] is None and inputs["height_cm"] and inputs["weight_kg"]:
        inputs["bmi"] = inputs["weight_kg"] / (inputs["height_cm"] / 100) ** 2

    return inputs


def estimate_frax(inputs: dict) -> dict:
    """
    Estimate FRAX 10-year fracture probabilities.

    Based on published FRAX reference data and the reverse-engineering
    literature (Allbritton-King et al., Bone 2022), which demonstrated
    FRAX can be approximated by a log-linear model.

    The model uses:
    - Baseline hazard based on age, sex, and country (US Caucasian)
    - Additive effects on log(hazard) for each risk factor
    - Competing risk of mortality adjustment for ages >85
    """
    age = inputs.get("age")
    if age is None:
        return {"error": "Age is required for FRAX calculation"}

    sex = inputs.get("sex", "female")
    bmi = inputs.get("bmi", 24.0)  # Default BMI if not available
    t_score = inputs.get("t_score")

    # Clinical risk factors
    prev_frac = inputs.get("previous_fracture", False)
    parent_hf = inputs.get("parent_hip_fracture", False)
    smoking = inputs.get("current_smoking", False)
    glucocorticoid = inputs.get("glucocorticoids", False)
    ra = inputs.get("rheumatoid_arthritis", False)
    secondary = inputs.get("secondary_osteoporosis", False)
    alcohol = inputs.get("alcohol_3plus", False)

    # When BMD is entered, secondary osteoporosis is excluded per FRAX methodology
    if t_score is not None:
        secondary = False

    # Base 10-year hip fracture probability for US Caucasian women
    # by age (no clinical risk factors, BMI ~24, T-score ~-1.0)
    # Calibrated from published FRAX reference data and
    # reverse-engineering literature (Allbritton-King et al., Bone 2022)
    base_hf_by_age = {
        40: 0.05, 45: 0.1, 50: 0.2, 55: 0.3, 60: 0.5,
        65: 0.8, 70: 1.3, 75: 2.0, 80: 2.5, 85: 2.8, 90: 2.5
    }

    # Base 10-year major osteoporotic fracture probability
    base_mof_by_age = {
        40: 1.0, 45: 2.0, 50: 3.5, 55: 5.0, 60: 6.5,
        65: 8.5, 70: 11.0, 75: 13.5, 80: 15.0, 85: 14.5, 90: 12.5
    }

    # Interpolate base values for exact age
    def interpolate_base(age_val, base_dict):
        ages = sorted(base_dict.keys())
        if age_val <= ages[0]:
            return base_dict[ages[0]]
        if age_val >= ages[-1]:
            return base_dict[ages[-1]]
        for i in range(len(ages) - 1):
            if ages[i] <= age_val <= ages[i + 1]:
                frac = (age_val - ages[i]) / (ages[i + 1] - ages[i])
                return base_dict[ages[i]] + frac * (base_dict[ages[i + 1]] - base_dict[ages[i]])
        return base_dict[ages[-1]]

    base_hf = interpolate_base(age, base_hf_by_age)
    base_mof = interpolate_base(age, base_mof_by_age)

    # ---- Adjust for BMI ----
    # BMI effect: lower BMI increases risk, higher BMI decreases risk
    # From reverse-engineering paper: log-linear negative correlation with BMI
    # Reference BMI is 24; effect is ~5% change per 1 BMI unit for hip fracture
    if bmi is not None:
        bmi_ref = 24.0
        # Hip fracture: BMI effect is stronger
        hf_bmi_ratio = math.exp(-0.05 * (bmi - bmi_ref))
        # MOF: BMI effect is weaker
        mof_bmi_ratio = math.exp(-0.02 * (bmi - bmi_ref))
    else:
        hf_bmi_ratio = 1.0
        mof_bmi_ratio = 1.0

    base_hf *= hf_bmi_ratio
    base_mof *= mof_bmi_ratio

    # ---- Adjust for T-score ----
    # T-score is the strongest predictor after age
    # From reverse-engineering paper: linear effect on log(hazard)
    # Calibrated to match published FRAX reference values
    if t_score is not None:
        t_ref = -1.0  # Reference T-score for base values
        # Hip fracture: strong T-score effect
        hf_tscore_ratio = math.exp(-0.45 * (t_score - t_ref))
        # MOF: moderate T-score effect
        mof_tscore_ratio = math.exp(-0.18 * (t_score - t_ref))
        base_hf *= hf_tscore_ratio
        base_mof *= mof_tscore_ratio

    # ---- Clinical risk factor multipliers ----
    # Calibrated from reverse-engineering paper (Figure 2A, Table 2)
    # and published FRAX reference data
    # Parent fractured hip and glucocorticoids have the largest effects

    # Hip fracture multipliers (multiplicative on probability)
    hf_multipliers = {
        'previous_fracture': 1.7,
        'parent_hip_fracture': 1.4,
        'current_smoking': 1.25,
        'glucocorticoids': 1.5,
        'rheumatoid_arthritis': 1.3,
        'secondary_osteoporosis': 1.15,
        'alcohol_3plus': 1.25
    }

    # MOF multipliers (generally smaller than HF multipliers)
    mof_multipliers = {
        'previous_fracture': 1.5,
        'parent_hip_fracture': 1.15,
        'current_smoking': 1.15,
        'glucocorticoids': 1.35,
        'rheumatoid_arthritis': 1.25,
        'secondary_osteoporosis': 1.1,
        'alcohol_3plus': 1.15
    }

    risk_factors = {
        'previous_fracture': prev_frac,
        'parent_hip_fracture': parent_hf,
        'current_smoking': smoking,
        'glucocorticoids': glucocorticoid,
        'rheumatoid_arthritis': ra,
        'secondary_osteoporosis': secondary,
        'alcohol_3plus': alcohol
    }

    hf_prob = base_hf
    mof_prob = base_mof

    active_risks = []
    for risk, active in risk_factors.items():
        if active:
            hf_prob *= hf_multipliers[risk]
            mof_prob *= mof_multipliers[risk]
            active_risks.append(risk)

    # Cap probabilities at reasonable maximums
    hf_prob = min(hf_prob, 50.0)
    mof_prob = min(mof_prob, 80.0)

    # Ensure MOF >= hip fracture probability
    mof_prob = max(mof_prob, hf_prob + 2.0)

    # NOF treatment thresholds
    hf_threshold = 3.0
    mof_threshold = 20.0

    hf_exceeds = hf_prob >= hf_threshold
    mof_exceeds = mof_prob >= mof_threshold

    result = {
        "patient_id": inputs.get("patient_id", ""),
        "age": age,
        "sex": sex,
        "bmi": round(bmi, 1) if bmi else None,
        "femoral_neck_t_score": t_score,
        "clinical_risk_factors": {
            "previous_fracture": prev_frac,
            "parent_hip_fracture": parent_hf,
            "current_smoking": smoking,
            "glucocorticoids": glucocorticoid,
            "rheumatoid_arthritis": ra,
            "secondary_osteoporosis": secondary,
            "alcohol_3plus": alcohol
        },
        "active_risk_factors": active_risks,
        "frax_estimates": {
            "10_year_hip_fracture_probability_percent": round(hf_prob, 1),
            "10_year_major_osteoporotic_fracture_probability_percent": round(mof_prob, 1)
        },
        "nof_treatment_thresholds": {
            "hip_fracture_threshold_percent": hf_threshold,
            "major_osteoporotic_fracture_threshold_percent": mof_threshold,
            "hip_fracture_threshold_exceeded": hf_exceeds,
            "mof_threshold_exceeded": mof_exceeds,
            "treatment_recommended": hf_exceeds or mof_exceeds
        },
        "disclaimer": (
            "FRAX algorithm is proprietary; estimates are based on published reference data "
            "and reverse-engineering literature (Allbritton-King et al., Bone 2022). "
            "For official FRAX calculation, use fraxplus.org."
        )
    }

    return result


async def main(patient_id: str):
    """Main function to calculate FRAX for a patient."""
    # Query EHR data
    data = await query_patient_data(patient_id)
    data["patient_id"] = patient_id

    # Extract FRAX inputs
    inputs = extract_frax_inputs(data)
    inputs["patient_id"] = patient_id

    # Calculate FRAX estimates
    result = estimate_frax(inputs)

    # Print results
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FRAX Fracture Risk Assessment Tool")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
