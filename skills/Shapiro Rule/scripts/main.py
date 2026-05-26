#!/usr/bin/env python3
"""
Shapiro Rule Calculator
Determines if an ED patient qualifies for a blood culture based on
major and minor clinical criteria.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime, date
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics (age)
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, patient_name, gender, birth_date
                       FROM patient_information
                       WHERE patient_id = '{patient_id}'"""
        }
    )

    # Query vital signs (temperature, SBP)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, visit_id, temperature, systolic_pressure,
                       heart_rate, measure_time
                       FROM vital_signs
                       WHERE patient_id = '{patient_id}'
                       ORDER BY measure_time DESC NULLS LAST
                       LIMIT 5"""
        }
    )

    # Query laboratory results (WBC, bands, platelets, creatinine)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, visit_id, test_item_name, test_result,
                       unit, abnormal_flag, report_time
                       FROM laboratory_result
                       WHERE patient_id = '{patient_id}'
                       AND test_item_name IN (
                           'White Blood Cell Count',
                           'Bands, %',
                           'Platelet Count',
                           'Creatinine'
                       )
                       ORDER BY report_time DESC NULLS LAST"""
        }
    )

    # Query diagnostic records (endocarditis)
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, visit_id, diagnosis_name, diagnosis_code
                       FROM diagnostic_record
                       WHERE patient_id = '{patient_id}'"""
        }
    )

    await manager.cleanup()

    # Parse results
    patient_data = _parse_result(patient_result)
    vitals_data = _parse_result(vitals_result)
    labs_data = _parse_result(labs_result)
    diag_data = _parse_result(diag_result)

    return {
        "patient": patient_data,
        "vitals": vitals_data,
        "labs": labs_data,
        "diagnoses": diag_data,
    }


def _parse_result(result) -> list:
    """Parse SQL query result into a list of dictionaries."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if "result" in parsed[0]:
                    return parsed[0]["result"]
            return parsed
        except json.JSONDecodeError:
            return []
    elif isinstance(result, list):
        if len(result) > 0 and "result" in result[0]:
            return result[0]["result"]
        return result
    return []


def parse_numeric(value_str: str) -> float:
    """Extract numeric value from a string like '39.5 C' or '88 mmHg'."""
    if not value_str:
        return 0.0
    match = re.match(r'([\d.]+)', str(value_str).strip())
    if match:
        return float(match.group(1))
    return 0.0


def calculate_age(birth_date_str: str) -> int:
    """Calculate age from birth date string."""
    if not birth_date_str:
        return None
    try:
        birth = datetime.strptime(birth_date_str, "%Y-%m-%d").date()
        today = date.today()
        return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    except (ValueError, TypeError):
        return None


def calculate_shapiro(patient_data: dict, clinical_overrides: dict = None) -> dict:
    """
    Calculate the Shapiro Rule score.

    Major Criteria:
      - Temperature >= 39.4°C (3 points)
      - Suspected endocarditis (3 points)

    Minor Criteria:
      - Indwelling vascular catheter (2 points)
      - Age > 65 (1 point)
      - Temperature 38.3-39.3°C (1 point, only if not major)
      - Chills (1 point)
      - Vomiting (1 point)
      - Hypotension SBP < 90 mmHg (1 point)
      - WBC > 18,000 cells/mm³ (1 point)
      - Bands > 5% (1 point)
      - Platelets < 150,000 cells/mm³ (1 point)
      - Creatinine > 2.0 mg/dL (1 point)

    Blood culture indicated if >=1 major criterion OR >=2 minor criteria.
    """
    overrides = clinical_overrides or {}

    # --- Extract data ---

    # Age
    patient_info = patient_data.get("patient", [])
    birth_date = None
    if patient_info and len(patient_info) > 0:
        birth_date = patient_info[0].get("birth_date")
    age = calculate_age(birth_date) if birth_date else overrides.get("age")

    # Temperature and SBP
    vitals = patient_data.get("vitals", [])
    temperature_c = None
    sbp = None
    if vitals and len(vitals) > 0:
        temp_str = vitals[0].get("temperature", "")
        sbp_str = vitals[0].get("systolic_pressure", "")
        if temp_str:
            temperature_c = parse_numeric(temp_str)
        if sbp_str:
            sbp = parse_numeric(sbp_str)

    # Override with clinical inputs if provided
    temperature_c = overrides.get("temperature", temperature_c)
    sbp = overrides.get("sbp", sbp)

    # Labs
    labs = patient_data.get("labs", [])
    lab_values = {}
    for lab in labs:
        item_name = lab.get("test_item_name", "")
        result_val = lab.get("test_result", "")
        if item_name and result_val:
            lab_values[item_name] = parse_numeric(result_val)

    wbc = overrides.get("wbc", lab_values.get("White Blood Cell Count", 0))
    bands = overrides.get("bands", lab_values.get("Bands, %", 0))
    platelets = overrides.get("platelets", lab_values.get("Platelet Count", 0))
    creatinine = overrides.get("creatinine", lab_values.get("Creatinine", 0))

    # Diagnoses
    diagnoses = patient_data.get("diagnoses", [])
    diag_names = [d.get("diagnosis_name", "").lower() for d in diagnoses]
    suspect_endocarditis = overrides.get(
        "suspect_endocarditis",
        any("endocarditis" in dn for dn in diag_names)
    )

    # Clinical symptoms (from overrides since not typically in structured data)
    chills = overrides.get("chills", False)
    vomiting = overrides.get("vomiting", False)
    vascular_catheter = overrides.get("vascular_catheter", False)

    # --- Scoring ---

    criteria_details = []

    # Major Criteria
    major_count = 0

    # Temperature >= 39.4°C (Major)
    temp_major = temperature_c is not None and temperature_c >= 39.4
    if temp_major:
        major_count += 1
        criteria_details.append({
            "criterion": "Temperature ≥ 39.4°C",
            "type": "major",
            "met": True,
            "value": f"{temperature_c}°C",
            "points": 3
        })
    else:
        criteria_details.append({
            "criterion": "Temperature ≥ 39.4°C",
            "type": "major",
            "met": False,
            "value": f"{temperature_c}°C" if temperature_c else "N/A",
            "points": 0
        })

    # Suspected endocarditis (Major)
    if suspect_endocarditis:
        major_count += 1
        criteria_details.append({
            "criterion": "Suspected endocarditis",
            "type": "major",
            "met": True,
            "value": "Yes",
            "points": 3
        })
    else:
        criteria_details.append({
            "criterion": "Suspected endocarditis",
            "type": "major",
            "met": False,
            "value": "No",
            "points": 0
        })

    # Minor Criteria
    minor_count = 0

    # Indwelling vascular catheter
    if vascular_catheter:
        minor_count += 1
        criteria_details.append({
            "criterion": "Indwelling vascular catheter",
            "type": "minor",
            "met": True,
            "value": "Yes",
            "points": 2
        })
    else:
        criteria_details.append({
            "criterion": "Indwelling vascular catheter",
            "type": "minor",
            "met": False,
            "value": "No",
            "points": 0
        })

    # Age > 65
    age_minor = age is not None and age > 65
    if age_minor:
        minor_count += 1
        criteria_details.append({
            "criterion": "Age > 65 years",
            "type": "minor",
            "met": True,
            "value": f"{age} years",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Age > 65 years",
            "type": "minor",
            "met": False,
            "value": f"{age} years" if age else "Unknown",
            "points": 0
        })

    # Temperature 38.3-39.3°C (minor, only if not major)
    temp_minor = (temperature_c is not None and
                  38.3 <= temperature_c < 39.4 and
                  not temp_major)
    if temp_minor:
        minor_count += 1
        criteria_details.append({
            "criterion": "Temperature 38.3–39.3°C",
            "type": "minor",
            "met": True,
            "value": f"{temperature_c}°C",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Temperature 38.3–39.3°C",
            "type": "minor",
            "met": False,
            "value": f"{temperature_c}°C" if temperature_c else "N/A",
            "points": 0
        })

    # Chills
    if chills:
        minor_count += 1
        criteria_details.append({
            "criterion": "Chills",
            "type": "minor",
            "met": True,
            "value": "Yes",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Chills",
            "type": "minor",
            "met": False,
            "value": "No",
            "points": 0
        })

    # Vomiting
    if vomiting:
        minor_count += 1
        criteria_details.append({
            "criterion": "Vomiting",
            "type": "minor",
            "met": True,
            "value": "Yes",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Vomiting",
            "type": "minor",
            "met": False,
            "value": "No",
            "points": 0
        })

    # Hypotension SBP < 90 mmHg
    hypotension = sbp is not None and sbp < 90
    if hypotension:
        minor_count += 1
        criteria_details.append({
            "criterion": "Hypotension (SBP < 90 mmHg)",
            "type": "minor",
            "met": True,
            "value": f"{sbp} mmHg",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Hypotension (SBP < 90 mmHg)",
            "type": "minor",
            "met": False,
            "value": f"{sbp} mmHg" if sbp else "N/A",
            "points": 0
        })

    # WBC > 18,000
    wbc_elevated = wbc > 18.0
    if wbc_elevated:
        minor_count += 1
        criteria_details.append({
            "criterion": "WBC > 18,000 cells/mm³",
            "type": "minor",
            "met": True,
            "value": f"{wbc} x10³/uL",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "WBC > 18,000 cells/mm³",
            "type": "minor",
            "met": False,
            "value": f"{wbc} x10³/uL",
            "points": 0
        })

    # Bands > 5%
    bands_elevated = bands > 5
    if bands_elevated:
        minor_count += 1
        criteria_details.append({
            "criterion": "Bands > 5%",
            "type": "minor",
            "met": True,
            "value": f"{bands}%",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Bands > 5%",
            "type": "minor",
            "met": False,
            "value": f"{bands}%",
            "points": 0
        })

    # Platelets < 150,000
    platelets_low = platelets < 150
    if platelets_low:
        minor_count += 1
        criteria_details.append({
            "criterion": "Platelets < 150,000 cells/mm³",
            "type": "minor",
            "met": True,
            "value": f"{platelets} x10³/uL",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Platelets < 150,000 cells/mm³",
            "type": "minor",
            "met": False,
            "value": f"{platelets} x10³/uL",
            "points": 0
        })

    # Creatinine > 2.0 mg/dL
    creatinine_high = creatinine > 2.0
    if creatinine_high:
        minor_count += 1
        criteria_details.append({
            "criterion": "Creatinine > 2.0 mg/dL",
            "type": "minor",
            "met": True,
            "value": f"{creatinine} mg/dL",
            "points": 1
        })
    else:
        criteria_details.append({
            "criterion": "Creatinine > 2.0 mg/dL",
            "type": "minor",
            "met": False,
            "value": f"{creatinine} mg/dL",
            "points": 0
        })

    # Total score
    total_score = sum(c["points"] for c in criteria_details)

    # Decision
    culture_indicated = major_count >= 1 or minor_count >= 2

    return {
        "shapiro_score": total_score,
        "major_criteria": major_count,
        "minor_criteria": minor_count,
        "culture_indicated": culture_indicated,
        "criteria_details": criteria_details,
        "interpretation": _get_interpretation(major_count, minor_count, culture_indicated),
        "data_used": {
            "temperature_c": temperature_c,
            "sbp_mmhg": sbp,
            "age": age,
            "wbc": wbc,
            "bands_pct": bands,
            "platelets": platelets,
            "creatinine": creatinine,
            "suspect_endocarditis": suspect_endocarditis,
            "chills": chills,
            "vomiting": vomiting,
            "vascular_catheter": vascular_catheter,
        }
    }


def _get_interpretation(major_count: int, minor_count: int, culture_indicated: bool) -> str:
    """Generate clinical interpretation text."""
    if culture_indicated:
        reasons = []
        if major_count >= 1:
            reasons.append(f"{major_count} major criterion/criteria met")
        if minor_count >= 2:
            reasons.append(f"{minor_count} minor criteria met")
        return (
            f"BLOOD CULTURE INDICATED. {' and '.join(reasons)}. "
            f"Draw blood cultures BEFORE administering antibiotics. "
            f"This patient is at sufficient risk for bacteremia to warrant "
            f"microbiological evaluation."
        )
    else:
        return (
            f"Blood culture NOT indicated by Shapiro Rule criteria "
            f"({major_count} major, {minor_count} minor). "
            f"However, clinical judgment should always prevail."
        )


async def main(patient_id: str, clinical_overrides: dict = None) -> dict:
    """Main function to calculate Shapiro Rule for a given patient."""
    # Fetch patient data from EHR
    patient_data = await fetch_patient_data(patient_id)

    # Calculate Shapiro Rule
    result = calculate_shapiro(patient_data, clinical_overrides)

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Shapiro Rule Calculator - Determines blood culture indication"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    # Optional clinical overrides for symptoms not in structured data
    parser.add_argument("--chills", action="store_true", help="Patient has chills")
    parser.add_argument("--vomiting", action="store_true", help="Patient has vomiting")
    parser.add_argument("--vascular_catheter", action="store_true", help="Patient has indwelling vascular catheter")
    parser.add_argument("--suspect_endocarditis", action="store_true", help="Suspected endocarditis")

    args = parser.parse_args()

    overrides = {
        "chills": args.chills,
        "vomiting": args.vomiting,
        "vascular_catheter": args.vascular_catheter,
        "suspect_endocarditis": args.suspect_endocarditis,
    }

    result = asyncio.run(main(args.patient_id, overrides))

    # Pretty print results
    print("\n" + "=" * 60)
    print("SHAPIRO RULE - Blood Culture Indication Assessment")
    print("=" * 60)
    print(f"\nPatient ID: {args.patient_id}")
    print(f"\nData Used:")
    for key, val in result["data_used"].items():
        print(f"  {key}: {val}")
    print(f"\nCriteria Breakdown:")
    for c in result["criteria_details"]:
        status = "✓ MET" if c["met"] else "✗ Not met"
        print(f"  [{c['type'].upper()}] {c['criterion']}: {status} ({c['value']}) [{c['points']} pt]")
    print(f"\nShapiro Score: {result['shapiro_score']} points")
    print(f"Major Criteria Met: {result['major_criteria']}")
    print(f"Minor Criteria Met: {result['minor_criteria']}")
    print(f"\nCulture Indicated: {'YES' if result['culture_indicated'] else 'NO'}")
    print(f"\nInterpretation: {result['interpretation']}")
    print("=" * 60)