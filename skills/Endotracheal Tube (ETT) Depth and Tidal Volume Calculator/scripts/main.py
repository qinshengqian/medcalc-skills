#!/usr/bin/env python3
"""
Endotracheal Tube (ETT) Depth and Tidal Volume Calculator

Estimates depth of optimal ETT placement and target tidal volume
for mechanically ventilated patients (adults and pediatric).

Adult Formulas (age >= 16):
- PBW (Male):   50 + 0.91 * (height_cm - 152.4)
- PBW (Female): 45.5 + 0.91 * (height_cm - 152.4)
- Tidal Volume Range: 6-8 mL/kg * PBW
- ETT Depth (at lips): (height_cm / 10) + 5  [Chula rule]

Pediatric Formulas (age < 16):
- ETT Size (cuffed): (age/4) + 3.5
- ETT Depth (at lips): (age/2) + 12 cm
- ETT Depth alternative: 3 x ETT internal diameter (mm)
- Tidal Volume Range: 6-10 mL/kg * actual body weight

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP execute result into a list of row dicts."""
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict):
            if "result" in result[0]:
                inner = result[0]["result"]
                return inner if isinstance(inner, list) else []
        return result
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            return inner if isinstance(inner, list) else []
        return [result]
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return parse_mcp_result(parsed)
        except (json.JSONDecodeError, TypeError):
            return []
    return []


def extract_age_from_text(text) -> int:
    """Extract age in years from clinical text."""
    if text is None or not isinstance(text, str):
        return None
    patterns = [
        r'(\d+)\s*-?\s*year\s*-?\s*old',
        r'(\d+)\s*y/o',
        r'age\s+(\d+)',
        r'(\d+)\s*yo\b',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch patient height, weight, gender, and age from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient gender and birth_date
        gender_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT pi.gender, pi.patient_name, pi.birth_date
                    FROM patient_information pi
                    WHERE pi.patient_id = '{patient_id}'
                """
            }
        )

        gender_rows = parse_mcp_result(gender_result)
        if not gender_rows:
            raise ValueError(f"No patient information found for patient_id: {patient_id}")

        patient_info = gender_rows[0]
        gender = patient_info.get("gender", "")
        patient_name = patient_info.get("patient_name", "")
        birth_date_str = patient_info.get("birth_date")

        # Calculate age from birth_date if available
        age = None
        if birth_date_str and str(birth_date_str).strip() not in ("", "None", "null"):
            try:
                if isinstance(birth_date_str, date):
                    birth_d = birth_date_str
                else:
                    birth_d = datetime.strptime(str(birth_date_str).strip(), "%Y-%m-%d").date()
                today = date.today()
                age = today.year - birth_d.year - ((today.month, today.day) < (birth_d.month, birth_d.day))
            except (ValueError, TypeError):
                age = None

        # Query height and weight from vital_signs
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT height, weight
                    FROM vital_signs
                    WHERE patient_id = '{patient_id}'
                      AND height IS NOT NULL AND height != ''
                    ORDER BY measure_time DESC
                    LIMIT 1
                """
            }
        )

        vs_rows = parse_mcp_result(vs_result)
        height_cm = None
        weight_kg = None
        if vs_rows:
            height_str = vs_rows[0].get("height", "")
            weight_str = vs_rows[0].get("weight", "")
            match_h = re.search(r"([\d.]+)", str(height_str))
            if match_h:
                height_cm = float(match_h.group(1))
            if weight_str:
                match_w = re.search(r"([\d.]+)", str(weight_str))
                if match_w:
                    weight_kg = float(match_w.group(1))

        # Fallback: check admission_record for height/weight/age
        if height_cm is None or age is None:
            admission_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""
                        SELECT document_content
                        FROM admission_record
                        WHERE patient_id = '{patient_id}'
                        ORDER BY create_time DESC
                        LIMIT 1
                    """
                }
            )
            admission_rows = parse_mcp_result(admission_result)
            if admission_rows:
                doc = admission_rows[0].get("document_content", "")
                if not isinstance(doc, str):
                    doc = str(doc) if doc is not None else ""
                if height_cm is None:
                    match = re.search(r'(\d+(?:\.\d+)?)\s*cm', doc)
                    if match:
                        height_cm = float(match.group(1))
                    else:
                        match = re.search(r'(\d+(?:\.\d+)?)\s*in', doc)
                        if match:
                            height_cm = float(match.group(1)) * 2.54
                if age is None:
                    extracted = extract_age_from_text(doc)
                    if extracted is not None:
                        age = extracted

        # Fallback: check visit_inpatient for age
        if age is None:
            visit_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""
                        SELECT patient_age, patient_age_unit
                        FROM visit_inpatient
                        WHERE patient_id = '{patient_id}'
                          AND patient_age IS NOT NULL
                        ORDER BY create_time DESC
                        LIMIT 1
                    """
                }
            )
            visit_rows = parse_mcp_result(visit_result)
            if visit_rows:
                pa = visit_rows[0].get("patient_age")
                pau = visit_rows[0].get("patient_age_unit", "")
                if pa is not None:
                    pa_int = int(pa) if not isinstance(pa, int) else pa
                    if "year" in str(pau).lower() or pau == "":
                        age = pa_int
                    elif "month" in str(pau).lower():
                        age = pa_int / 12

        # If weight still not found, try separate query
        if weight_kg is None:
            weight_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""
                        SELECT weight
                        FROM vital_signs
                        WHERE patient_id = '{patient_id}'
                          AND weight IS NOT NULL AND weight != ''
                        ORDER BY measure_time DESC
                        LIMIT 1
                    """
                }
            )
            weight_rows = parse_mcp_result(weight_result)
            if weight_rows:
                weight_str = weight_rows[0].get("weight", "")
                match_w = re.search(r"([\d.]+)", str(weight_str))
                if match_w:
                    weight_kg = float(match_w.group(1))

    finally:
        try:
            await manager.cleanup()
        except Exception:
            pass

    return {
        "patient_id": patient_id,
        "patient_name": patient_name,
        "gender": gender,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "age": age,
    }


def calculate_ett_depth_and_tidal_volume(
    height_cm: float, gender: str, age: int = None, weight_kg: float = None
) -> dict:
    """
    Calculate ETT depth and lung-protective tidal volume range.
    Supports both adult and pediatric patients.
    """
    is_pediatric = age is not None and age < 16

    if is_pediatric:
        # Pediatric calculations
        ett_size_cuffed = (age / 4) + 3.5
        ett_size_uncuffed = (age / 4) + 4.0
        ett_depth = (age / 2) + 12
        ett_depth_alt = 3 * ett_size_cuffed

        weight_estimated = False
        if weight_kg is not None:
            tv_low = 6 * weight_kg
            tv_high = 10 * weight_kg
            tv_protective_high = 8 * weight_kg
        else:
            # APLS weight estimation fallback for pediatric patients
            if age is not None:
                if age <= 5:
                    weight_kg = (age + 4) * 2  # APLS formula for 1-5 years
                elif age <= 12:
                    weight_kg = 3 * age + 7  # APLS formula for 6-12 years
                else:
                    weight_kg = 3.5 * age  # Approximate for adolescents 13-15
                weight_estimated = True
                tv_low = 6 * weight_kg
                tv_high = 10 * weight_kg
                tv_protective_high = 8 * weight_kg
            else:
                tv_low = None
                tv_high = None
                tv_protective_high = None

        return {
            "patient_type": "Pediatric",
            "age": age,
            "ett_size_cuffed_mm": round(ett_size_cuffed, 1),
            "ett_size_uncuffed_mm": round(ett_size_uncuffed, 1),
            "ett_depth_cm": round(ett_depth, 1),
            "ett_depth_alt_cm": round(ett_depth_alt, 1),
            "weight_kg": round(weight_kg, 1) if weight_kg is not None else None,
            "weight_estimated": weight_estimated,
            "tidal_volume_low_ml": round(tv_low) if tv_low is not None else None,
            "tidal_volume_high_ml": round(tv_high) if tv_high is not None else None,
            "tidal_volume_protective_high_ml": round(tv_protective_high) if tv_protective_high is not None else None,
        }
    else:
        # Adult calculations
        if gender == "Male":
            pbw = 50 + 0.91 * (height_cm - 152.4)
        else:
            pbw = 45.5 + 0.91 * (height_cm - 152.4)

        tv_low = 6 * pbw
        tv_high = 8 * pbw
        ett_depth = (height_cm / 10) + 5

        return {
            "patient_type": "Adult",
            "pbw_kg": round(pbw, 1),
            "tidal_volume_low_ml": round(tv_low),
            "tidal_volume_high_ml": round(tv_high),
            "ett_depth_cm": round(ett_depth, 1),
        }


async def main():
    parser = argparse.ArgumentParser(
        description="Endotracheal Tube (ETT) Depth and Tidal Volume Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system",
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    patient_data = await fetch_patient_data(args.patient_id)

    # Perform calculations
    results = calculate_ett_depth_and_tidal_volume(
        height_cm=patient_data["height_cm"],
        gender=patient_data["gender"],
        age=patient_data.get("age"),
        weight_kg=patient_data.get("weight_kg"),
    )

    # Format and print output
    print("=" * 60)
    print("Endotracheal Tube (ETT) Depth and Tidal Volume Calculator")
    print("=" * 60)
    print(f"Patient ID:   {patient_data['patient_id']}")
    print(f"Patient Name: {patient_data['patient_name']}")
    print(f"Gender:       {patient_data['gender']}")
    if patient_data.get('age') is not None:
        print(f"Age:          {patient_data['age']} years")
    if patient_data.get('height_cm') is not None:
        print(f"Height:       {patient_data['height_cm']} cm")
    if results.get('weight_kg') is not None:
        est_note = " (APLS estimated)" if results.get('weight_estimated') else ""
        print(f"Weight:       {results['weight_kg']} kg{est_note}")
    elif patient_data.get('weight_kg') is not None:
        print(f"Weight:       {patient_data['weight_kg']} kg")
    print("-" * 60)

    if results["patient_type"] == "Pediatric":
        print(f"Patient Type:            Pediatric (age < 16)")
        print(f"ETT Size (cuffed):       {results['ett_size_cuffed_mm']} mm ID")
        print(f"ETT Size (uncuffed):     {results['ett_size_uncuffed_mm']} mm ID")
        print(f"ETT Depth (age-based):   {results['ett_depth_cm']} cm at the lips")
        print(f"  Formula: (Age/2) + 12 = ({results['age']}/2) + 12 = {results['ett_depth_cm']}")
        print(f"ETT Depth (3xID):        {results['ett_depth_alt_cm']} cm at the lips")
        print(f"  Formula: 3 x ETT ID = 3 x {results['ett_size_cuffed_mm']} = {results['ett_depth_alt_cm']}")
        if results['tidal_volume_low_ml'] is not None:
            est_note = " (APLS estimated)" if results.get('weight_estimated') else ""
            print(f"Tidal Volume Range:      {results['tidal_volume_low_ml']} - {results['tidal_volume_high_ml']} mL")
            print(f"  Formula: 6-10 mL/kg x {results['weight_kg']} kg{est_note} actual BW")
            print(f"Lung-Protective Range:   {results['tidal_volume_low_ml']} - {results['tidal_volume_protective_high_ml']} mL")
            print(f"  Formula: 6-8 mL/kg x {results['weight_kg']} kg{est_note} actual BW (preferred for TBI)")
    else:
        print(f"Patient Type:            Adult")
        print(f"Predicted Body Weight:   {results['pbw_kg']} kg")
        print(f"Target Tidal Volume:     {results['tidal_volume_low_ml']} - {results['tidal_volume_high_ml']} mL")
        print(f"  Formula: 6-8 mL/kg x {results['pbw_kg']} kg PBW")
        print(f"Recommended ETT Depth:   {results['ett_depth_cm']} cm at the lips")
        print(f"  Formula: (Height/10) + 5")

    print("=" * 60)
    print("\nNotes:")
    if results["patient_type"] == "Pediatric":
        print("- Pediatric ETT depth: (age/2) + 12 cm at the lips (primary formula).")
        print("- Alternative depth: 3 x ETT internal diameter (mm).")
        print("- ETT position should be confirmed with chest radiograph.")
        print("- Tidal volume of 6-10 mL/kg actual body weight is a safe initial setting.")
        print("- For lung-protective ventilation (preferred in TBI/ARDS): 6-8 mL/kg.")
        if results.get('weight_estimated'):
            print("- WARNING: Actual weight unavailable. Weight estimated using APLS formula:")
            print("  Age 6-12: (3 x age) + 7 kg. Replace with actual weight when available.")
    else:
        print("- ETT position should be confirmed with chest radiograph.")
        print("- Tidal volume of 6-8 mL/kg PBW is a safe initial setting;")
        print("  further adjustment may be needed based on plateau pressures")
        print("  and adequacy of ventilation.")

    return results


if __name__ == "__main__":
    asyncio.run(main())