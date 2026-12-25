#!/usr/bin/env python3
"""
Alcohol Relapse Risk after Liver Transplant Calculator
Based on De Gottardi A et al., Archives of Internal Medicine 2007;167(11):1183-1188

Calculates the risk of alcohol relapse following liver transplantation
using a validated scoring system.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient data from EHR database for Alcohol Relapse Risk calculation."""

    # Query admission_record for personal_history (alcohol use details)
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT personal_history, past_medical_history, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )

    # Query diagnostic_record for psychiatric disorders and alcohol use disorder
    diagnosis_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Parse results - handle nested SQL result format: [{"sql_id": 0, "result": [...]}]
    admission_parsed = json.loads(admission_result) if isinstance(admission_result, str) else admission_result
    diagnosis_parsed = json.loads(diagnosis_result) if isinstance(diagnosis_result, str) else diagnosis_result

    # Navigate to the actual result array inside the SQL wrapper
    admission_data = admission_parsed[0]["result"] if isinstance(admission_parsed, list) and len(admission_parsed) > 0 and "result" in admission_parsed[0] else admission_parsed
    diagnosis_data = diagnosis_parsed[0]["result"] if isinstance(diagnosis_parsed, list) and len(diagnosis_parsed) > 0 and "result" in diagnosis_parsed[0] else diagnosis_parsed

    return {
        "admission": admission_data,
        "diagnoses": diagnosis_data
    }


def extract_alcohol_variables(data: dict) -> dict:
    """Extract alcohol relapse risk variables from patient data."""

    variables = {
        "duration_heavy_drinking_years": None,
        "daily_drinks": None,
        "prior_inpatient_treatment": False,
        "psychiatric_disorder": False,
        "abstinence_months": None
    }

    # Extract from admission record personal_history
    admission_records = data.get("admission", [])
    combined_text = ""
    if admission_records:
        record = admission_records[0] if isinstance(admission_records, list) else admission_records
        personal_history = record.get("personal_history", "") or ""
        past_medical_history = record.get("past_medical_history", "") or ""
        combined_text = personal_history + " " + past_medical_history

        # Extract duration of heavy drinking (look for patterns like "~X years", "X years")
        duration_match = re.search(r'(?:alcohol|drinking|drank).*?~?(\d+)\s*years?', combined_text, re.IGNORECASE)
        if duration_match:
            variables["duration_heavy_drinking_years"] = float(duration_match.group(1))
        else:
            # Try standalone year pattern near alcohol context
            year_match = re.search(r'~?(\d+)\s*years?.*?(?:alcohol|drinking|drinks?/day)', combined_text, re.IGNORECASE)
            if year_match:
                variables["duration_heavy_drinking_years"] = float(year_match.group(1))

        # Extract daily drinks (look for patterns like "~X drinks/day", "X drinks per day")
        drinks_match = re.search(r'~?(\d+)\s*drinks?\s*(?:/|per)\s*day', combined_text, re.IGNORECASE)
        if drinks_match:
            variables["daily_drinks"] = float(drinks_match.group(1))

        # Extract abstinence duration (handle multiple patterns)
        # Pattern 1: "abstinent for X months", "abstinent x3 months", "abstinence X months"
        abstinence_match = re.search(r'abstin\w+\s+(?:for\s+|[xX]\s*)?~?(\d+)\s*months?', combined_text, re.IGNORECASE)
        if abstinence_match:
            variables["abstinence_months"] = float(abstinence_match.group(1))
        else:
            # Pattern 2: "abstinent for X weeks" / "abstinent x3 weeks" - convert weeks to months (weeks / 4.345)
            abstinence_weeks_match = re.search(r'abstin\w+\s+(?:for\s+|[xX]\s*)?~?(\d+)\s*weeks?', combined_text, re.IGNORECASE)
            if abstinence_weeks_match:
                variables["abstinence_months"] = float(abstinence_weeks_match.group(1)) / 4.345
            else:
                # Pattern 3: "last alcohol use X months ago" or "last drink X months ago"
                last_use_match = re.search(r'last\s+(?:alcohol\s+(?:use|drink)|drink)\s+~?(\d+)\s*months?\s+ago', combined_text, re.IGNORECASE)
                if last_use_match:
                    variables["abstinence_months"] = float(last_use_match.group(1))
                else:
                    # Pattern 4: "last alcohol use X weeks ago"
                    last_use_weeks_match = re.search(r'last\s+(?:alcohol\s+(?:use|drink)|drink)\s+~?(\d+)\s*weeks?\s+ago', combined_text, re.IGNORECASE)
                    if last_use_weeks_match:
                        variables["abstinence_months"] = float(last_use_weeks_match.group(1)) / 4.345

        # Check for prior inpatient treatment
        inpatient_patterns = [
            r'rehab', r'inpatient\s+treatment', r'detox', r'rehabilitation',
            r'alcoholism\s+treatment', r'residential\s+treatment'
        ]
        for pattern in inpatient_patterns:
            if re.search(pattern, combined_text, re.IGNORECASE):
                variables["prior_inpatient_treatment"] = True
                break

    psychiatric_keywords = ['depression', 'anxiety', 'bipolar', 'schizo', 'psychiatric',
                           'mental', 'mood disorder', 'personality disorder', 'PTSD',
                           'depressive disorder', 'major depression']

    # Check admission text for psychiatric keywords first
    if not variables["psychiatric_disorder"]:
        for keyword in psychiatric_keywords:
            if keyword.lower() in combined_text.lower():
                variables["psychiatric_disorder"] = True
                break

    # Extract psychiatric disorder from diagnostic records
    diagnosis_records = data.get("diagnoses", [])

    for diag in diagnosis_records:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        diag_code = diag.get("diagnosis_code", "") or ""

        # Check for psychiatric diagnosis by code (F-codes in ICD-10, 290-319 in ICD-9)
        if diag_code.startswith('F') and not diag_code.startswith('F10'):
            # F10 codes are alcohol-related; other F codes are psychiatric
            variables["psychiatric_disorder"] = True
            break

        # Check by keyword
        for keyword in psychiatric_keywords:
            if keyword.lower() in diag_name:
                variables["psychiatric_disorder"] = True
                break
        if variables["psychiatric_disorder"]:
            break

    return variables


def calculate_alcohol_relapse_risk(
    duration_heavy_drinking_years: float,
    daily_drinks: float,
    prior_inpatient_treatment: bool,
    psychiatric_disorder: bool,
    abstinence_months: float
) -> dict:
    """
    Calculate Alcohol Relapse Risk Score after Liver Transplant.

    Scoring (De Gottardi et al., 2007):
    - Duration of heavy drinking >5 years: 2 points
    - Number of daily drinks >5: 2 points
    - Prior alcoholism inpatient treatment: 1 point
    - Psychiatric disorder: 1 point

    Risk: Score >= 3 = High; Score < 3 = Low
    """

    # Calculate individual component scores
    duration_points = 2 if duration_heavy_drinking_years and duration_heavy_drinking_years > 5 else 0
    drinks_points = 2 if daily_drinks and daily_drinks > 5 else 0
    treatment_points = 1 if prior_inpatient_treatment else 0
    psychiatric_points = 1 if psychiatric_disorder else 0

    total_score = duration_points + drinks_points + treatment_points + psychiatric_points

    risk_category = "High" if total_score >= 3 else "Low"

    abstinence_status = "Early remission (<6 months)" if abstinence_months and abstinence_months < 6 else "Sustained remission (>=6 months)"

    return {
        "duration_heavy_drinking_years": duration_heavy_drinking_years,
        "duration_points": duration_points,
        "daily_drinks": daily_drinks,
        "drinks_points": drinks_points,
        "prior_inpatient_treatment": prior_inpatient_treatment,
        "treatment_points": treatment_points,
        "psychiatric_disorder": psychiatric_disorder,
        "psychiatric_points": psychiatric_points,
        "abstinence_months": abstinence_months,
        "abstinence_status": abstinence_status,
        "total_score": total_score,
        "risk_category": risk_category
    }


async def main(patient_id: str):
    """Main function to calculate Alcohol Relapse Risk for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data from EHR
        data = await get_patient_data(patient_id, manager)

        # Extract alcohol relapse risk variables
        variables = extract_alcohol_variables(data)

        # Calculate the risk score
        result = calculate_alcohol_relapse_risk(
            duration_heavy_drinking_years=variables["duration_heavy_drinking_years"],
            daily_drinks=variables["daily_drinks"],
            prior_inpatient_treatment=variables["prior_inpatient_treatment"],
            psychiatric_disorder=variables["psychiatric_disorder"],
            abstinence_months=variables["abstinence_months"]
        )

        # Output results
        print("=" * 60)
        print("Alcohol Relapse Risk after Liver Transplant")
        print("De Gottardi et al., Arch Intern Med 2007")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Component Scores:")
        print(f"  Duration of heavy drinking: {variables['duration_heavy_drinking_years']} years -> {result['duration_points']} points (>5 years = 2 pts)")
        print(f"  Daily drinks: {variables['daily_drinks']} drinks/day -> {result['drinks_points']} points (>5 drinks = 2 pts)")
        print(f"  Prior inpatient treatment: {'Yes' if variables['prior_inpatient_treatment'] else 'No'} -> {result['treatment_points']} points (Yes = 1 pt)")
        print(f"  Psychiatric disorder: {'Yes' if variables['psychiatric_disorder'] else 'No'} -> {result['psychiatric_points']} points (Yes = 1 pt)")
        print()
        print(f"Total Score: {result['total_score']} / 6")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Abstinence Status: {result['abstinence_status']}")
        print()
        print("Interpretation:")
        if result['risk_category'] == 'High':
            print("  HIGH relapse risk. Enhanced support structures, mandatory")
            print("  addiction counseling, close monitoring agreements, and")
            print("  potentially longer sobriety requirements recommended")
            print("  before proceeding with transplant listing.")
        else:
            print("  LOW relapse risk. Standard pre-transplant monitoring")
            print("  and support may be sufficient.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Alcohol Relapse Risk after Liver Transplant Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for the calculation"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
