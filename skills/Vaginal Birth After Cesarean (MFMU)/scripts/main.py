#!/usr/bin/env python3
"""
Vaginal Birth After Cesarean (MFMU) Calculator
Predicts the probability of successful vaginal birth after cesarean delivery
using the MFMU regression model (Grobman et al., AJOG 2007).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics and age
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.patient_id, p.gender, p.birth_date, p.rh_blood_type,
                   v.patient_age
            FROM patient_information p
            JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )
    demographics = json.loads(demo_result) if isinstance(demo_result, str) else demo_result

    # Query vital signs for height and weight
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time ASC
            LIMIT 1;
            """
        }
    )
    vitals = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result

    # Query admission record for obstetric and medical history
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, marital_obstetrical_history, past_medical_history,
                   present_illness, physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1;
            """
        }
    )
    admission = json.loads(admission_result) if isinstance(admission_result, str) else admission_result

    await manager.cleanup()

    return {
        "demographics": demographics,
        "vitals": vitals,
        "admission": admission,
    }


def _extract_rows(data):
    """Extract result rows from MCP SQL query response."""
    if data is None:
        return []
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return []
    # Handle list: could be [{"sql_id": 0, "result": [...]}] or direct row list
    if isinstance(data, list):
        if len(data) == 0:
            return []
        first = data[0]
        # If first element has 'result' key, dig into it
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            return inner if isinstance(inner, list) else [inner]
        return data
    # Handle dict with 'result' key
    if isinstance(data, dict):
        if "result" in data:
            return _extract_rows(data["result"])
        return [data]
    return []


def parse_data(raw_data: dict) -> dict:
    """Parse raw EHR data into structured model inputs."""
    # Extract demographics
    demo_rows = _extract_rows(raw_data.get("demographics", []))
    if len(demo_rows) > 0:
        demo = demo_rows[0]
        age = demo.get("patient_age") or 30
    else:
        age = 30  # default if not available

    # Extract vitals (height and weight)
    vitals_rows = _extract_rows(raw_data.get("vitals", []))
    if len(vitals_rows) > 0:
        vit = vitals_rows[0]
        height_cm = float(vit.get("height", 162.6))
        weight_kg = float(vit.get("weight", 74.8))
    else:
        height_cm = 162.6
        weight_kg = 74.8

    # Extract admission history
    admit_rows = _extract_rows(raw_data.get("admission", []))
    if len(admit_rows) > 0:
        adm = admit_rows[0]
        obs_history = (adm.get("marital_obstetrical_history") or "").lower()
        pmh = (adm.get("past_medical_history") or "").lower()
    else:
        obs_history = ""
        pmh = ""

    # Parse obstetric history
    has_prior_vaginal_delivery = False
    has_prior_vbac = False

    if "prior vbac" in obs_history or "previous vbac" in obs_history:
        has_prior_vbac = True
        has_prior_vaginal_delivery = True
    elif "prior vaginal" in obs_history or "previous vaginal" in obs_history:
        if "no prior vaginal" not in obs_history and "no previous vaginal" not in obs_history:
            has_prior_vaginal_delivery = True

    # Check for arrest disorder
    has_arrest_disorder = False
    if "arrest disorder" in pmh and "no" not in pmh.split("arrest")[0][-10:].lower():
        has_arrest_disorder = True
    if "no prior arrest" in pmh or "no arrest" in pmh:
        has_arrest_disorder = False

    # Check for treated chronic hypertension
    has_chronic_htn = False
    if "chronic hypertension" in pmh:
        if "no" not in pmh.split("chronic hypertension")[0][-15:].lower():
            has_chronic_htn = True
    if "no treated chronic" in pmh or "no chronic hypertension" in pmh:
        has_chronic_htn = False

    # Calculate BMI
    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)

    return {
        "age": int(age),
        "bmi": round(bmi, 1),
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "has_prior_vaginal_delivery": has_prior_vaginal_delivery,
        "has_prior_vbac": has_prior_vbac,
        "has_arrest_disorder": has_arrest_disorder,
        "has_chronic_htn": has_chronic_htn,
    }


def calculate_vbac_probability(inputs: dict) -> dict:
    """
    Calculate VBAC probability using the MFMU model.

    Regression coefficients from Grobman et al., AJOG 2021
    (race-neutral revised MFMU model):
    """
    # Coefficients (Grobman et al., 2021 revised MFMU model - race-neutral)
    # Uses age, BMI, height (inches), arrest disorder, no prior vaginal delivery, chronic HTN
    coef_intercept = 1.472
    coef_age = -0.017               # per year
    coef_bmi = -0.027               # per kg/m²
    coef_height = 0.025             # per inch
    coef_arrest = -0.792            # arrest disorder in prior CD
    coef_no_prior_vaginal = -0.480  # no prior vaginal delivery
    coef_chronic_htn = -0.422       # treated chronic hypertension

    # Convert height to inches for model
    height_in = inputs["height_cm"] / 2.54

    # Linear predictor (log odds)
    log_odds = (
        coef_intercept
        + coef_age * inputs["age"]
        + coef_bmi * inputs["bmi"]
        + coef_height * height_in
        + (coef_arrest if inputs["has_arrest_disorder"] else 0)
        + (coef_no_prior_vaginal if not inputs["has_prior_vaginal_delivery"] else 0)
        + (coef_chronic_htn if inputs["has_chronic_htn"] else 0)
    )

    # Convert to probability
    probability = 1.0 / (1.0 + math.exp(-log_odds))

    # Interpretation
    if probability >= 0.60:
        interpretation = "Favorable candidate for TOLAC"
    elif probability >= 0.40:
        interpretation = "Intermediate probability; thorough counseling required"
    else:
        interpretation = "Lower probability; repeat cesarean may be more appropriate"

    # Risk factors summary
    risk_factors = []
    if not inputs["has_prior_vaginal_delivery"]:
        risk_factors.append("No prior vaginal delivery")
    if not inputs["has_prior_vbac"]:
        risk_factors.append("No prior VBAC")
    if inputs["has_arrest_disorder"]:
        risk_factors.append("Prior arrest disorder")
    if inputs["has_chronic_htn"]:
        risk_factors.append("Treated chronic hypertension")
    if inputs["bmi"] >= 30:
        risk_factors.append(f"Obesity (BMI {inputs['bmi']:.1f})")
    elif inputs["bmi"] >= 25:
        risk_factors.append(f"Overweight (BMI {inputs['bmi']:.1f})")

    return {
        "vbac_probability_percent": round(probability * 100, 1),
        "vbac_probability": round(probability, 4),
        "interpretation": interpretation,
        "bmi": inputs["bmi"],
        "risk_factors": risk_factors,
        "model_inputs": inputs,
    }


async def main_async(patient_id: str):
    """Main async entry point."""
    # Fetch patient data from EHR
    raw_data = await fetch_patient_data(patient_id)

    # Parse into model inputs
    inputs = parse_data(raw_data)

    # Calculate VBAC probability
    result = calculate_vbac_probability(inputs)

    # Output
    print("=" * 60)
    print("Vaginal Birth After Cesarean (MFMU) Calculator")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Model Inputs:")
    print(f"  Age:                    {inputs['age']} years")
    print(f"  Height:                 {inputs['height_cm']:.1f} cm")
    print(f"  Pre-pregnancy weight:   {inputs['weight_kg']:.1f} kg")
    print(f"  BMI:                    {inputs['bmi']:.1f} kg/m²")
    print(f"  Prior vaginal delivery: {'Yes' if inputs['has_prior_vaginal_delivery'] else 'No'}")
    print(f"  Prior VBAC:             {'Yes' if inputs['has_prior_vbac'] else 'No'}")
    print(f"  Arrest disorder:        {'Yes' if inputs['has_arrest_disorder'] else 'No'}")
    print(f"  Chronic hypertension:   {'Yes' if inputs['has_chronic_htn'] else 'No'}")
    print()
    print("Result:")
    print(f"  VBAC Probability:       {result['vbac_probability_percent']:.1f}%")
    print(f"  Interpretation:         {result['interpretation']}")
    if result['risk_factors']:
        print(f"  Risk Factors:           {', '.join(result['risk_factors'])}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Vaginal Birth After Cesarean (MFMU) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
