#!/usr/bin/env python3
"""
Rockall Score for Upper GI Bleeding (Pre-Endoscopy) Calculator

Calculates the pre-endoscopic Rockall score for risk stratification
of upper GI bleeding patients before endoscopy, using only clinical
parameters: Age, Shock, and Comorbidity.

Maximum pre-endoscopy score = 7.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, list):
        # Check if it's wrapped in {"sql_id": ..., "result": [...]} structure
        if result and isinstance(result[0], dict) and "result" in result[0]:
            return result[0]["result"]
        return result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                # Check if it's wrapped in {"sql_id": ..., "result": [...]} structure
                if parsed and isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            if isinstance(parsed, dict):
                return parsed.get("result", [])
        except json.JSONDecodeError:
            return []
    return []


def calculate_age_score(age: int) -> int:
    """Calculate Rockall age score."""
    if age < 60:
        return 0
    elif age <= 79:
        return 1
    else:
        return 2


def calculate_shock_score(sbp: float, hr: float) -> int:
    """Calculate Rockall shock score."""
    if sbp >= 100 and hr < 100:
        return 0  # No shock
    elif sbp >= 100 and hr >= 100:
        return 1  # Tachycardia only
    else:
        return 2  # Hypotension (SBP < 100)


def calculate_comorbidity_score(diagnoses: list, past_medical_history: str = "") -> int:
    """
    Calculate Rockall comorbidity score based on diagnostic records.

    Priority: Liver failure / Renal failure / Disseminated malignancy (3) >
              Heart failure / IHD / Other major comorbidity (2) >
              None (0)
    """
    # Keywords for severe comorbidity (score 3)
    severe_comorbidity_keywords = [
        "renal failure", "kidney failure", "esrd", "end-stage renal",
        "chronic kidney disease stage 5", "ckd stage 5", "dialysis",
        "liver failure", "cirrhosis", "hepatic failure",
        "disseminated malignancy", "metastatic cancer", "metastatic carcinoma",
        "advanced cancer", "stage iv cancer"
    ]

    # Keywords for major comorbidity (score 2)
    major_comorbidity_keywords = [
        "heart failure", "cardiac failure", "congestive heart",
        "ischemic heart disease", "ischaemic heart disease",
        "coronary artery", "myocardial infarction", "ihd",
        "major comorbidity"
    ]

    # Combine all text for searching
    # Only use diagnosis records for comorbidity detection (past_medical_history
    # may contain negated references like 'no heart failure' which cause false positives)
    diagnosis_text = " ".join(
        [d.get("diagnosis_name", "") for d in diagnoses] +
        [d.get("diagnosis_class_name", "") for d in diagnoses]
    ).lower()

    # For past medical history, check for negation patterns before matching
    pmh_lower = past_medical_history.lower()

    # Check severe comorbidity first (higher priority)
    for keyword in severe_comorbidity_keywords:
        if keyword in diagnosis_text:
            return 3
        # Check PMH with negation awareness
        if keyword in pmh_lower:
            # Look for negation within ~30 chars before the keyword
            idx = pmh_lower.index(keyword)
            prefix = pmh_lower[max(0, idx - 30):idx]
            if not re.search(r'\bno\b|\bnot\b|\bwithout\b|\bneg(ative)?\b|\bdenies\b|\bdenied\b|\bnever\b|\brule(d)?\s*out\b', prefix, re.IGNORECASE):
                return 3

    # Check major comorbidity
    for keyword in major_comorbidity_keywords:
        if keyword in diagnosis_text:
            return 2
        # Check PMH with negation awareness
        if keyword in pmh_lower:
            idx = pmh_lower.index(keyword)
            prefix = pmh_lower[max(0, idx - 30):idx]
            if not re.search(r'\bno\b|\bnot\b|\bwithout\b|\bneg(ative)?\b|\bdenies\b|\bdenied\b|\bnever\b|\brule(d)?\s*out\b', prefix, re.IGNORECASE):
                return 2

    return 0


def interpret_score(score: int) -> dict:
    """Interpret the pre-endoscopic Rockall score."""
    if score == 0:
        return {
            "risk_category": "Low",
            "rebleeding_risk": "<5%",
            "mortality_risk": "<0.5%",
            "clinical_recommendation": "Consider early discharge or outpatient endoscopy; low urgency"
        }
    elif score <= 2:
        return {
            "risk_category": "Low-Moderate",
            "rebleeding_risk": "~5-10%",
            "mortality_risk": "~1-3%",
            "clinical_recommendation": "Ward admission; elective endoscopy within 24h"
        }
    elif score <= 4:
        return {
            "risk_category": "Moderate-High",
            "rebleeding_risk": "~10-25%",
            "mortality_risk": "~5-10%",
            "clinical_recommendation": "Ward or step-down; urgent endoscopy within 12h"
        }
    else:  # score >= 5
        return {
            "risk_category": "High",
            "rebleeding_risk": ">25%",
            "mortality_risk": ">15%",
            "clinical_recommendation": "ICU admission; emergent endoscopy after resuscitation; highest risk of rebleeding and death"
        }


async def calculate_rockall_pre_endoscopy(patient_id: str) -> dict:
    """Main calculation function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get patient age from birth_date
        patient_info = await execute_sql(
            manager,
            f"SELECT patient_id, birth_date, gender FROM patient_information WHERE patient_id = '{patient_id}'"
        )

        age = None
        if patient_info and patient_info[0].get("birth_date"):
            birth_date = datetime.strptime(patient_info[0]["birth_date"], "%Y-%m-%d")
            age = (datetime.now() - birth_date).days // 365

        # If age not found from birth_date, try visit_inpatient table
        if age is None:
            visit_info = await execute_sql(
                manager,
                f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1"
            )
            if visit_info:
                try:
                    age_val = float(visit_info[0].get("patient_age", 0))
                    age_unit = (visit_info[0].get("patient_age_unit", "") or "").lower()
                    if age_unit in ["years", "year", "y"] or age_val > 0:
                        age = int(age_val)
                except (ValueError, TypeError):
                    age = None

        # Step 2: Get vital signs (most recent)
        vitals = await execute_sql(
            manager,
            f"SELECT systolic_pressure, heart_rate, pulse FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 1"
        )

        sbp = None
        hr = None
        if vitals:
            try:
                sbp_val = vitals[0].get("systolic_pressure")
                if sbp_val:
                    m = re.search(r'[\d.]+', str(sbp_val))
                    sbp = float(m.group()) if m else None
            except (ValueError, TypeError):
                sbp = None
            try:
                hr_val = vitals[0].get("heart_rate") or vitals[0].get("pulse")
                if hr_val:
                    m = re.search(r'[\d.]+', str(hr_val))
                    hr = float(m.group()) if m else None
            except (ValueError, TypeError):
                hr = None

        # Step 3: Get diagnostic records for comorbidity assessment
        diagnoses = await execute_sql(
            manager,
            f"SELECT diagnosis_name, diagnosis_class_name, main_flag FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true"
        )

        # Step 4: Get past medical history from admission record
        admission = await execute_sql(
            manager,
            f"SELECT past_medical_history, physical_examination FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
        )

        past_medical_history = ""
        physical_exam = ""
        if admission:
            past_medical_history = admission[0].get("past_medical_history", "") or ""
            physical_exam = admission[0].get("physical_examination", "") or ""

        # Also try to extract age from clinical text if not found
        if age is None:
            age_patterns = [
                r'(\d{1,3})\s*-?\s*year\s*-?\s*old',
                r'(\d{1,3})\s*-?\s*yr\s*-?\s*old',
                r'age[:\s]+(\d{1,3})',
            ]
            combined_text = f"{past_medical_history} {physical_exam}"
            for pattern in age_patterns:
                match = re.search(pattern, combined_text, re.IGNORECASE)
                if match:
                    age = int(match.group(1))
                    break

        # Step 5: Extract SBP and HR from physical examination if not in vitals
        if sbp is None or hr is None:
            if sbp is None:
                sbp_match = re.search(r'SBP[:\s]*(\d+)', physical_exam, re.IGNORECASE)
                if not sbp_match:
                    sbp_match = re.search(r'(?:blood pressure|BP)[:\s]*(\d+)', physical_exam, re.IGNORECASE)
                if not sbp_match:
                    sbp_match = re.search(r'(\d+)\s*(?:mmHg|mm hg)', physical_exam, re.IGNORECASE)
                if sbp_match:
                    sbp = float(sbp_match.group(1))

            if hr is None:
                hr_match = re.search(r'(?:HR|heart rate)[:\s]*(\d+)', physical_exam, re.IGNORECASE)
                if not hr_match:
                    hr_match = re.search(r'(\d+)\s*(?:bpm|beats)', physical_exam, re.IGNORECASE)
                if hr_match:
                    hr = float(hr_match.group(1))

        # Step 6: Calculate component scores
        if age is None:
            raise ValueError("Unable to determine patient age from available records")

        age_score = calculate_age_score(age)

        if sbp is None or hr is None:
            raise ValueError("Unable to determine SBP and/or HR from available records")

        shock_score = calculate_shock_score(sbp, hr)

        comorbidity_score = calculate_comorbidity_score(
            diagnoses if diagnoses else [],
            past_medical_history
        )

        # Step 7: Calculate total score
        total_score = age_score + shock_score + comorbidity_score

        # Step 8: Interpret
        interpretation = interpret_score(total_score)

        result = {
            "patient_id": patient_id,
            "age": age,
            "age_score": age_score,
            "systolic_bp": sbp,
            "heart_rate": hr,
            "shock_score": shock_score,
            "comorbidity_score": comorbidity_score,
            "pre_endoscopic_rockall_score": total_score,
            **interpretation
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Pre-Endoscopic Rockall Score for Upper GI Bleeding"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient identifier in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_rockall_pre_endoscopy(args.patient_id))

    print("=" * 60)
    print("ROCKALL SCORE (PRE-ENDOSCOPY) - UPPER GI BLEEDING")
    print("=" * 60)
    print(f"Patient ID:          {result['patient_id']}")
    print(f"Age:                 {result['age']} (Score: {result['age_score']})")
    print(f"Systolic BP:         {result['systolic_bp']:.0f} mmHg")
    print(f"Heart Rate:          {result['heart_rate']:.0f} bpm (Score: {result['shock_score']})")
    print(f"Comorbidity Score:   {result['comorbidity_score']}")
    print("-" * 60)
    print(f"TOTAL SCORE:         {result['pre_endoscopic_rockall_score']} / 7")
    print("-" * 60)
    print(f"Risk Category:       {result['risk_category']}")
    print(f"Rebleeding Risk:     {result['rebleeding_risk']}")
    print(f"Mortality Risk:      {result['mortality_risk']}")
    print(f"Recommendation:      {result['clinical_recommendation']}")
    print("=" * 60)


if __name__ == "__main__":
    main()
