#!/usr/bin/env python3
"""
Revised Schwartz Equation for Glomerular Filtration Rate (GFR) (2009)

Estimates GFR in pediatric patients using the bedside Schwartz formula:
    eGFR = 0.413 * (Height_cm / Serum_Creatinine_mg_dL)

Validated for children aged 1-18 years with IDMS-standardized creatinine assays.
"""

import argparse
import os
import asyncio
import json
from mymcp.manager import MCPManager


async def query_db(manager, sql):
    """Execute a read-only SQL query via MCP and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    # Parse the result - handle nested format [{"sql_id": 0, "result": [...]}]
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # Handle the nested format
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]

    return parsed


def calculate_revised_schwartz(height_cm, serum_creatinine_mg_dL, k=0.413):
    """
    Calculate eGFR using the Revised Schwartz Equation (2009).

    Formula: eGFR = k * (Height_cm / Serum_Creatinine_mg_dL)

    Default k = 0.413 (IDMS-standardized creatinine, applicable to all pediatric patients).

    Args:
        height_cm: Patient height in centimeters
        serum_creatinine_mg_dL: Serum creatinine in mg/dL (IDMS-standardized)
        k: Proportionality constant (default 0.413 for IDMS-standardized assay)

    Returns:
        eGFR in mL/min/1.73m2
    """
    if serum_creatinine_mg_dL <= 0:
        raise ValueError("Serum creatinine must be positive")
    if height_cm <= 0:
        raise ValueError("Height must be positive")

    eGFR = k * (height_cm / serum_creatinine_mg_dL)
    return round(eGFR, 2)


def classify_ckd_stage(egfr):
    """Classify CKD stage based on eGFR per KDIGO guidelines."""
    if egfr >= 90:
        return "G1 - Normal or high"
    elif egfr >= 60:
        return "G2 - Mildly decreased"
    elif egfr >= 45:
        return "G3a - Mildly to moderately decreased"
    elif egfr >= 30:
        return "G3b - Moderately to severely decreased"
    elif egfr >= 15:
        return "G4 - Severely decreased"
    else:
        return "G5 - Kidney failure"


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient demographics
        demo_data = await query_db(manager,
            f"""SELECT patient_id, patient_name, gender, birth_date
               FROM patient_information
               WHERE patient_id = '{patient_id}'""")

        if not demo_data or not isinstance(demo_data, list) or len(demo_data) == 0:
            print(f"No patient found with ID: {patient_id}")
            return

        patient = demo_data[0]
        sex = patient.get("gender", "Unknown")
        birth_date = patient.get("birth_date", None)

        # Query age from visit_inpatient (for age verification)
        age_data = await query_db(manager,
            f"""SELECT patient_age, patient_age_unit
               FROM visit_inpatient
               WHERE patient_id = '{patient_id}'
               ORDER BY admission_time DESC LIMIT 1""")

        age = None
        if age_data and isinstance(age_data, list) and len(age_data) > 0 and isinstance(age_data[0], dict):
            try:
                age_val = float(age_data[0].get("patient_age", 0))
                age_unit = age_data[0].get("patient_age_unit", "years")
                if age_unit in ("years", "year"):
                    age = int(age_val)
                elif age_unit in ("months", "month"):
                    age = round(age_val / 12, 1)
                elif age_unit in ("days", "day"):
                    age = 0
            except (ValueError, TypeError):
                pass

        # Query vital signs for height
        vs_data = await query_db(manager,
            f"""SELECT height, weight
               FROM vital_signs
               WHERE patient_id = '{patient_id}'
                 AND height IS NOT NULL AND height != ''
               ORDER BY measure_time DESC NULLS LAST LIMIT 1""")

        height_cm = None
        weight_kg = None
        if vs_data and isinstance(vs_data, list) and len(vs_data) > 0 and isinstance(vs_data[0], dict):
            try:
                height_cm = float(vs_data[0].get("height", 0))
            except (ValueError, TypeError):
                pass
            try:
                weight_kg = float(vs_data[0].get("weight", 0))
            except (ValueError, TypeError):
                pass

        # Query most recent serum creatinine
        cr_data = await query_db(manager,
            f"""SELECT test_result, unit, comment
               FROM laboratory_result
               WHERE patient_id = '{patient_id}'
                 AND test_item_name = 'Creatinine, Serum'
                 AND test_result IS NOT NULL
               ORDER BY report_time DESC NULLS LAST, create_time DESC NULLS LAST
               LIMIT 1""")

        scr = None
        scr_unit = None
        scr_comment = None
        if cr_data and isinstance(cr_data, list) and len(cr_data) > 0 and isinstance(cr_data[0], dict):
            try:
                scr = float(cr_data[0].get("test_result", 0))
                scr_unit = cr_data[0].get("unit", "")
                scr_comment = cr_data[0].get("comment", "")
            except (ValueError, TypeError):
                pass

        # Validate required inputs
        errors = []
        if height_cm is None:
            errors.append("Height not found in vital_signs for this patient.")
        if scr is None:
            errors.append("Serum creatinine not found in laboratory_result for this patient.")

        if errors:
            print("ERROR: Missing required data:")
            for e in errors:
                print(f"  - {e}")
            return

        # Calculate Revised Schwartz eGFR
        eGFR = calculate_revised_schwartz(height_cm, scr)
        ckd_stage = classify_ckd_stage(eGFR)

        # Age-appropriate warning
        age_warning = ""
        if age is not None:
            if age > 18:
                age_warning = (
                    "\nWARNING: Patient is >18 years old. "
                    "The Revised Schwartz Equation is validated for children aged 1-18. "
                    "Consider using CKD-EPI or MDRD for adult patients."
                )
            elif age < 1:
                age_warning = (
                    "\nNOTE: Patient is <1 year old. "
                    "The Revised Schwartz Equation may be less accurate in infants. "
                    "Neonatal creatinine reflects maternal levels initially."
                )
        else:
            age_warning = (
                "\nNOTE: Patient age could not be verified. "
                "The Revised Schwartz Equation is intended for pediatric patients (ages 1-18). "
                "Confirm patient age before using this estimate for clinical decisions."
            )

        # Output results
        print("=" * 60)
        print("Revised Schwartz Equation for GFR (2009)")
        print("=" * 60)
        print(f"Patient ID:          {patient_id}")
        print(f"Gender:              {sex}")
        if age is not None:
            print(f"Age:                 {age} years")
        print(f"Height:              {height_cm} cm")
        if weight_kg is not None:
            print(f"Weight:              {weight_kg} kg")
        print(f"Serum Creatinine:    {scr:.2f} mg/dL" + (f" (unit: {scr_unit})" if scr_unit and "umol" in scr_unit.lower() else ""))
        if scr_comment:
            print(f"Creatinine Comment:  {scr_comment}")
        print(f"Constant (k):        0.413 (IDMS-standardized)")
        print("-" * 60)
        print(f"eGFR:                {eGFR} mL/min/1.73m2")
        print(f"CKD Stage:           {ckd_stage}")
        print("=" * 60)
        if age_warning:
            print(age_warning)
        print()
        print("Formula: eGFR = 0.413 x (Height_cm / Scr_mg_dL)")
        print(f"Calculation: 0.413 x ({height_cm} / {scr:.2f}) = {eGFR} mL/min/1.73m2")
        print()
        print("Notes:")
        print("  - This equation is validated for children aged 1-18 years")
        print("  - The coefficient 0.413 assumes IDMS-standardized creatinine assays")
        print("  - For non-IDMS creatinine, use original Schwartz constants:")
        print("    k = 0.55 (children), 0.70 (adolescent males)")
        print("  - In acutely changing renal function, static estimates may not")
        print("    reflect real-time filtration capacity")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Revised Schwartz Equation for GFR (2009) - Pediatric eGFR Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))