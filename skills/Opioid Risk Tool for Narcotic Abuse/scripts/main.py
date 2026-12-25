#!/usr/bin/env python3
"""
Opioid Risk Tool (ORT) for Narcotic Abuse

Calculates ORT score based on gender-specific weighting of 5 risk factors:
1. Family history of substance abuse
2. Personal history of substance abuse
3. Age 16-45
4. History of preadolescent sexual abuse
5. Psychologic disease (depression, OCD, bipolar, schizophrenia)

Risk categories: Low (0-3), Moderate (4-7), High (8-13)
"""

import os
import argparse
import asyncio
import json

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query patient demographics and history from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics and admission history
    sql_query = f"""
    SELECT pi.patient_id, pi.gender, pi.birth_date, vi.patient_age,
           ar.past_medical_history, ar.personal_history, ar.family_history
    FROM patient_information pi
    LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
    LEFT JOIN admission_record ar ON pi.patient_id = ar.patient_id
    WHERE pi.patient_id = '{patient_id}'
    LIMIT 5;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    await manager.cleanup()
    return result


def parse_patient_data(raw_result) -> dict:
    """Parse the SQL query result into a structured dictionary."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            parsed = raw_result
    else:
        parsed = raw_result

    # Extract the first result row
    if isinstance(parsed, list) and len(parsed) > 0:
        row = parsed[0]
        if isinstance(row, dict) and "result" in row:
            results = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            if isinstance(results, list) and len(results) > 0:
                return results[0]
            return results
        return row
    return {}


def assess_family_substance_history(family_history: str) -> bool:
    """Check for family history of substance abuse."""
    if not family_history:
        return False
    keywords = ["substance", "alcohol", "drug", "misuse", "abuse", "addiction",
                "alcoholism", "alcoholic", "opioid", "narcotic", "dependence"]
    text = family_history.lower()
    # Check for negative statements first
    negative_phrases = ["denies", "no family history", "non-contributory", "negative",
                        "no history", "denied", "none", "no substance"]
    for phrase in negative_phrases:
        if phrase in text:
            return False
    for keyword in keywords:
        if keyword in text:
            return True
    return False


def assess_personal_substance_history(personal_history: str, past_medical_history: str = "") -> bool:
    """Check for personal history of substance abuse."""
    combined = f"{personal_history or ''} {past_medical_history or ''}"
    if not combined.strip():
        return False
    keywords = ["substance abuse", "alcohol abuse", "drug abuse", "alcoholism",
                "alcoholic", "drug dependence", "substance dependence", "opioid abuse",
                "illicit drug", "recreational drug", "misuse", "addiction"]
    text = combined.lower()
    # Check for negative statements first
    negative_phrases = ["denies", "no personal", "no alcohol", "no drug",
                        "denied", "no history", "no misuse", "no substance"]
    for phrase in negative_phrases:
        if phrase in text:
            return False
    for keyword in keywords:
        if keyword in text:
            return True
    return False


def assess_age_risk(patient_age: int) -> bool:
    """Check if age is between 16-45 (inclusive)."""
    if patient_age is None:
        return False
    return 16 <= patient_age <= 45


def assess_preadolescent_sexual_abuse(personal_history: str, past_medical_history: str = "") -> bool:
    """Check for history of preadolescent sexual abuse."""
    combined = f"{personal_history or ''} {past_medical_history or ''}"
    if not combined.strip():
        return False
    keywords = ["sexual abuse", "childhood abuse", "preadolescent abuse",
                "abuse as a child", "molestation", "childhood trauma"]
    text = combined.lower()
    for keyword in keywords:
        if keyword in text:
            return True
    return False


def assess_psychologic_disease(past_medical_history: str, personal_history: str = "") -> bool:
    """Check for psychologic disease (depression, OCD, bipolar, schizophrenia)."""
    combined = f"{past_medical_history or ''} {personal_history or ''}"
    if not combined.strip():
        return False
    keywords = ["depression", "major depressive", "bipolar", "schizophrenia",
                "obsessive-compulsive", "ocd", "psychiatric", "mental illness",
                "anxiety disorder", "panic disorder", "ptsd", "post-traumatic"]
    text = combined.lower()
    # Check for negative statements
    negative_phrases = ["no major psychiatric", "no psychiatric history", "no psych",
                        "denies psychiatric", "no mental health", "no history of depression",
                        "no depression", "no bipolar", "no schizophrenia"]
    for phrase in negative_phrases:
        if phrase in text:
            return False
    for keyword in keywords:
        if keyword in text:
            return True
    return False


def calculate_ort(gender: str, patient_age: int, family_substance: bool,
                  personal_substance: bool, preadolescent_abuse: bool,
                  psychologic_disease: bool) -> dict:
    """Calculate the ORT score with gender-specific weighting."""
    gender_lower = (gender or "").lower()

    if gender_lower == "male":
        scores = {
            "family_history_substance_abuse": 3 if family_substance else 0,
            "personal_history_substance_abuse": 3 if personal_substance else 0,
            "age_16_45": 1 if assess_age_risk(patient_age) else 0,
            "preadolescent_sexual_abuse": 0,  # Always 0 for males
            "psychologic_disease": 3 if psychologic_disease else 0,
        }
    else:  # Female
        scores = {
            "family_history_substance_abuse": 1 if family_substance else 0,
            "personal_history_substance_abuse": 3 if personal_substance else 0,
            "age_16_45": 3 if assess_age_risk(patient_age) else 0,
            "preadolescent_sexual_abuse": 3 if preadolescent_abuse else 0,
            "psychologic_disease": 3 if psychologic_disease else 0,
        }

    total_score = sum(scores.values())

    if total_score <= 3:
        risk_category = "Low"
    elif total_score <= 7:
        risk_category = "Moderate"
    else:
        risk_category = "High"

    return {
        "gender": gender,
        "patient_age": patient_age,
        "risk_factors": {
            "family_history_substance_abuse": {
                "present": family_substance,
                "points": scores["family_history_substance_abuse"]
            },
            "personal_history_substance_abuse": {
                "present": personal_substance,
                "points": scores["personal_history_substance_abuse"]
            },
            "age_16_45": {
                "present": assess_age_risk(patient_age),
                "points": scores["age_16_45"]
            },
            "preadolescent_sexual_abuse": {
                "present": preadolescent_abuse,
                "points": scores["preadolescent_sexual_abuse"]
            },
            "psychologic_disease": {
                "present": psychologic_disease,
                "points": scores["psychologic_disease"]
            },
        },
        "total_score": total_score,
        "risk_category": risk_category,
    }


async def main_async(patient_id: str):
    """Main async function."""
    # Get patient data from EHR
    raw_result = await get_patient_data(patient_id)
    patient_data = parse_patient_data(raw_result)

    if not patient_data:
        print(f"ERROR: No data found for patient_id: {patient_id}")
        return

    # Extract relevant fields
    gender = patient_data.get("gender", "Unknown")
    patient_age = patient_data.get("patient_age")
    past_medical_history = patient_data.get("past_medical_history", "")
    personal_history = patient_data.get("personal_history", "")
    family_history = patient_data.get("family_history", "")

    # Assess each risk factor
    family_substance = assess_family_substance_history(family_history)
    personal_substance = assess_personal_substance_history(personal_history, past_medical_history)
    preadolescent_abuse = assess_preadolescent_sexual_abuse(personal_history, past_medical_history)
    psychologic_disease = assess_psychologic_disease(past_medical_history, personal_history)

    # Calculate ORT score
    result = calculate_ort(
        gender=gender,
        patient_age=patient_age,
        family_substance=family_substance,
        personal_substance=personal_substance,
        preadolescent_abuse=preadolescent_abuse,
        psychologic_disease=psychologic_disease
    )

    # Print results
    print("=" * 60)
    print("OPIOID RISK TOOL (ORT) FOR NARCOTIC ABUSE")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Gender: {result['gender']}")
    print(f"Age: {result['patient_age']}")
    print()
    print("Risk Factor Assessment:")
    print("-" * 40)

    # Use gender-specific label for preadolescent sexual abuse
    gender_lower = (gender or "").lower()
    preadolescent_note = " (not weighted for males)" if gender_lower == "male" else ""

    for factor, details in result["risk_factors"].items():
        factor_display = factor.replace("_", " ").title()
        if factor == "preadolescent_sexual_abuse":
            factor_display = f"Preadolescent Sexual Abuse{preadolescent_note}"
        present_str = "Yes" if details["present"] else "No"
        print(f"  {factor_display}: {present_str} ({details['points']} point{'s' if details['points'] != 1 else ''})")

    print()
    print(f"Total ORT Score: {result['total_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print()
    print("Interpretation:")
    if result["risk_category"] == "Low":
        print("  Low risk (0-3): Opioid therapy may be appropriate with standard monitoring.")
    elif result["risk_category"] == "Moderate":
        print("  Moderate risk (4-7): Enhanced monitoring recommended; consider non-opioid alternatives.")
    else:
        print("  High risk (8-13): Avoid or carefully justify opioids; close monitoring, frequent follow-up,")
        print("  and consider addiction medicine consultation.")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Opioid Risk Tool (ORT) score for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to calculate ORT score for"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
