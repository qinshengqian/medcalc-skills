#!/usr/bin/env python3
"""
Emergency Department Assessment of Chest Pain Score (EDACS) Calculator

Identifies chest pain patients with low risk of major adverse cardiac event
who could be considered for early discharge with negative troponins.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch patient demographics and admission record data from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics and admission record
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT pi.patient_id, pi.gender, pi.birth_date,
                       ar.chief_complaints, ar.present_illness, ar.physical_examination
                FROM patient_information pi
                LEFT JOIN admission_record ar ON pi.patient_id = ar.patient_id
                WHERE pi.patient_id = '{patient_id}'
                LIMIT 5
                """
            }
        )

        # Get patient age from visit_inpatient (fallback if birth_date is null)
        age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, patient_age, patient_age_unit, gender
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC LIMIT 1
                """
            }
        )

        # Parse results - SQL results are wrapped in [{"sql_id": 0, "result": [...]}]
        admission_raw = json.loads(admission_result) if isinstance(admission_result, str) else admission_result
        age_raw = json.loads(age_result) if isinstance(age_result, str) else age_result

        # Extract the actual data from the nested structure
        admission_data = None
        if admission_raw and isinstance(admission_raw, list) and len(admission_raw) > 0:
            inner = admission_raw[0].get("result", [])
            admission_data = inner[0] if inner else None

        age_data = None
        if age_raw and isinstance(age_raw, list) and len(age_raw) > 0:
            inner = age_raw[0].get("result", [])
            age_data = inner[0] if inner else None

        return {
            "admission": admission_data,
            "age_info": age_data
        }
    finally:
        await manager.cleanup()


def calculate_edacs_score(age: int, gender: str, combined_text: str) -> dict:
    """
    Calculate the EDACS score based on patient data.

    Parameters:
        age: Patient age in years
        gender: Patient gender ('Male' or 'Female')
        combined_text: Combined text from chief_complaints, present_illness, physical_examination

    Returns:
        Dictionary with score components, total score, risk category, and interpretation
    """
    combined_text_lower = combined_text.lower()
    score = 0
    components = {}

    # --- Age scoring ---
    if age is not None:
        if 18 <= age <= 50:
            age_points = -10
        elif 51 <= age <= 60:
            age_points = -6
        elif 61 <= age <= 70:
            age_points = -2
        elif 71 <= age <= 80:
            age_points = 3
        elif age > 80:
            age_points = 8
        else:
            age_points = -10
        components["age"] = {"value": age, "points": age_points}
        score += age_points
    else:
        components["age"] = {"value": None, "points": 0}

    # --- Male sex ---
    is_male = gender.lower() == "male" if gender else False
    sex_points = 6 if is_male else 0
    components["sex"] = {"value": "Male" if is_male else "Female", "points": sex_points}
    score += sex_points

    # --- Diaphoresis ---
    diaphoresis_keywords = ["diaphoresis", "diaphoretic", "sweating", "perspiration"]
    has_diaphoresis = any(kw in combined_text_lower for kw in diaphoresis_keywords)
    diaphoresis_points = 3 if has_diaphoresis else 0
    components["diaphoresis"] = {"value": has_diaphoresis, "points": diaphoresis_points}
    score += diaphoresis_points

    # --- Pain radiates to arm, shoulder, neck, or jaw ---
    radiation_keywords = ["radiat", "arm", "shoulder", "neck", "jaw"]
    has_radiation = any(kw in combined_text_lower for kw in radiation_keywords)
    radiation_points = 5 if has_radiation else 0
    components["pain_radiation"] = {"value": has_radiation, "points": radiation_points}
    score += radiation_points

    # --- Pleuritic pain (pain with inspiration) - NEGATIVE score ---
    pleuritic_keywords = ["pleuritic", "inspiration", "inspiratory", "worsen with inspir", "pain with inspir"]
    pleuritic_negation_keywords = ["no pleuritic", "without pleuritic", "not pleuritic", "non-pleuritic", "no inspirat", "without inspirat", "non-inspirat"]
    has_pleuritic_negation = any(kw in combined_text_lower for kw in pleuritic_negation_keywords)
    has_pleuritic = any(kw in combined_text_lower for kw in pleuritic_keywords) and not has_pleuritic_negation
    pleuritic_points = -4 if has_pleuritic else 0
    components["pleuritic_pain"] = {"value": has_pleuritic, "points": pleuritic_points}
    score += pleuritic_points

    # --- Pain reproduced by palpation - NEGATIVE score ---
    # Check for negative indicators first (non-tender, not reproducible)
    palpation_negative_keywords = ["non-tender", "not tender", "not reproducible", "no tenderness", "chest wall non-tender"]
    palpation_positive_keywords = ["reproduc", "tender", "palpat"]

    has_palpation_negative = any(kw in combined_text_lower for kw in palpation_negative_keywords)
    has_palpation_positive = any(kw in combined_text_lower for kw in palpation_positive_keywords) and not has_palpation_negative

    palpation_points = -6 if has_palpation_positive else 0
    components["pain_reproduced_by_palpation"] = {"value": has_palpation_positive, "points": palpation_points}
    score += palpation_points

    # --- Determine Risk Category ---
    if score < -1:
        risk_category = "Low Risk"
        interpretation = ("Patient may be considered for discharge to early outpatient follow-up "
                         "after negative 0-hour and 2-hour troponin testing, barring other "
                         "concerning features for ACS or life-threatening causes of chest pain.")
    else:
        risk_category = "Not Low Risk"
        interpretation = ("Proceed with standard ACS rule-out protocol including serial ECGs, "
                         "serial biomarkers, and further observation. Patient is not appropriate "
                         "for rapid discharge pathway.")

    return {
        "total_score": score,
        "components": components,
        "risk_category": risk_category,
        "interpretation": interpretation
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate EDACS (Emergency Department Assessment of Chest Pain Score)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for calculation"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    if not data["admission"] and not data["age_info"]:
        print(f"ERROR: No data found for patient {patient_id}")
        return

    # Extract gender and text data
    admission = data.get("admission") or {}
    age_info = data.get("age_info") or {}

    # Gender: prefer admission data, fallback to age_info
    gender = admission.get("gender") or age_info.get("gender", "")

    # Age calculation: prefer birth_date, fallback to patient_age
    age = None
    birth_date = admission.get("birth_date")
    if birth_date and str(birth_date) != "null":
        try:
            birth_dt = datetime.strptime(str(birth_date), "%Y-%m-%d")
            age = (datetime.now() - birth_dt).days // 365
        except (ValueError, TypeError):
            pass

    if age is None and age_info.get("patient_age"):
        try:
            age = int(age_info["patient_age"])
        except (ValueError, TypeError):
            pass

    # Combine text fields for symptom extraction
    chief_complaints = admission.get("chief_complaints") or ""
    present_illness = admission.get("present_illness") or ""
    physical_examination = admission.get("physical_examination") or ""
    combined_text = f"{chief_complaints} {present_illness} {physical_examination}"

    # Calculate EDACS score
    result = calculate_edacs_score(age, gender, combined_text)

    # Print results
    print("=" * 60)
    print("EDACS Score Calculation Results")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Gender: {gender}")
    print(f"Age: {age} years" if age is not None else "Age: Not available")
    print()
    print("Component Scores:")
    print("-" * 40)

    component_labels = {
        "age": "Age",
        "sex": "Male sex",
        "diaphoresis": "Diaphoresis",
        "pain_radiation": "Pain radiates to arm/shoulder/neck/jaw",
        "pleuritic_pain": "Pleuritic pain",
        "pain_reproduced_by_palpation": "Pain reproduced by palpation"
    }

    for component, details in result["components"].items():
        label = component_labels.get(component, component)
        val = details["value"]
        pts = details["points"]
        if isinstance(val, bool):
            val_str = "Yes" if val else "No"
        elif val is None:
            val_str = "N/A"
        else:
            val_str = str(val)
        sign = "+" if pts > 0 else ""
        print(f"  {label}: {val_str} → {sign}{pts} pts")

    print("-" * 40)
    total = result["total_score"]
    sign = "+" if total > 0 else ""
    print(f"\nTotal EDACS Score: {sign}{total}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Interpretation: {result['interpretation']}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
