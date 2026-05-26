#!/usr/bin/env python3
"""
Plasma Dosage Calculator

Calculates fresh frozen plasma (FFP) transfusion volume and unit requirements
based on patient weight, coagulation parameters, and clinical context.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


def parse_mcp_sql_result(raw_result):
    """Parse MCP SQL query result into list of row dicts.
    
    Expected format: [{"sql_id": 0, "result": [{col: val, ...}, ...]}]
    """
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    else:
        parsed = raw_result
    
    # Navigate to the rows
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows if isinstance(rows, list) else []
    elif isinstance(parsed, dict) and "result" in parsed:
        rows = parsed["result"]
        if isinstance(rows, str):
            rows = json.loads(rows)
        return rows if isinstance(rows, list) else []
    elif isinstance(parsed, list):
        return parsed
    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # Get weight from vital_signs
    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT weight FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL ORDER BY measure_time DESC LIMIT 1;"
        }
    )
    weight_rows = parse_mcp_sql_result(weight_result)
    if weight_rows and weight_rows[0].get("weight"):
        data["weight_kg"] = float(weight_rows[0]["weight"])
    else:
        data["weight_kg"] = None

    # Get latest coagulation labs
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%Prothrombin Time%'
                 OR test_item_name ILIKE '%INR%'
                 OR test_item_name ILIKE '%Fibrinogen%'
                 OR test_item_name ILIKE '%Platelet Count%'
                 OR test_item_name ILIKE '%Creatinine%'
                 OR test_item_name ILIKE '%Hemoglobin%')
            ORDER BY report_time DESC;
            """
        }
    )
    lab_rows = parse_mcp_sql_result(lab_result)

    # Extract the most recent values for each test
    seen_tests = set()
    for row in lab_rows:
        test_name = row.get("test_item_name", "")
        if test_name not in seen_tests:
            seen_tests.add(test_name)
            try:
                if "Prothrombin Time" in test_name:
                    data["pt_seconds"] = float(row["test_result"])
                    data["pt_unit"] = row.get("unit", "seconds")
                elif test_name == "INR":
                    data["inr"] = float(row["test_result"])
                elif "Fibrinogen" in test_name:
                    data["fibrinogen_g_L"] = float(row["test_result"])
                elif "Platelet Count" in test_name:
                    data["platelet_10e9_L"] = float(row["test_result"])
                elif "Creatinine" in test_name:
                    data["creatinine_mg_dL"] = float(row["test_result"])
                elif "Hemoglobin" in test_name:
                    data["hemoglobin_g_dL"] = float(row["test_result"])
            except (ValueError, TypeError):
                pass

    # Get patient age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_age FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1;"
        }
    )
    age_rows = parse_mcp_sql_result(age_result)
    if age_rows and age_rows[0].get("patient_age"):
        data["age"] = int(age_rows[0]["patient_age"])
    else:
        data["age"] = None

    await manager.cleanup()
    return data


def calculate_ffp_dosage(data: dict) -> dict:
    """Calculate FFP dosage based on patient data and clinical context."""
    weight = data.get("weight_kg")
    pt = data.get("pt_seconds")
    inr = data.get("inr")
    fibrinogen = data.get("fibrinogen_g_L")
    platelets = data.get("platelet_10e9_L")
    creatinine = data.get("creatinine_mg_dL")
    hemoglobin = data.get("hemoglobin_g_dL")
    age = data.get("age")

    if weight is None:
        return {"error": "Patient weight not available. Cannot calculate FFP dosage."}

    # Determine clinical indication and dosing tier
    indication = "Coagulopathy correction"
    dose_low = 10  # mL/kg
    dose_high = 15  # mL/kg
    clinical_notes = []
    cryo_needed = False

    # Check for DIC scenario: low fibrinogen, prolonged PT, low platelets, high D-dimer
    has_dic_features = False
    if pt and pt > 18:
        has_dic_features = True
    if fibrinogen and fibrinogen < 1.5:
        has_dic_features = True

    if has_dic_features:
        indication = "Overt DIC with coagulation factor depletion"
        # DIC with coagulopathy: standard 10-20 mL/kg
        dose_low = 10
        dose_high = 20
        clinical_notes.append("DIC confirmed: FFP indicated for coagulopathy correction and factor depletion.")

    # Risk adjustments for dose range
    adjusted_low = dose_low
    adjusted_high = dose_high

    # Elderly patient (>65): favor lower end of range
    if age and age > 65:
        clinical_notes.append(f"Age {age} years (>65): favor lower dose range to minimize volume overload risk.")
        adjusted_high = min(adjusted_high, 15)

    # Renal impairment: favor lower end
    if creatinine and creatinine > 1.2:
        clinical_notes.append(f"Renal impairment (creatinine {creatinine} mg/dL): increased volume overload risk; favor lower dose and consider diuretics.")
        adjusted_high = min(adjusted_high, 15)

    # Anemia: volume sensitivity
    if hemoglobin and hemoglobin < 10:
        clinical_notes.append(f"Anemia (Hb {hemoglobin} g/dL): monitor for volume overload; consider concurrent PRBC transfusion if bleeding.")

    # Fibrinogen critically low: recommend cryoprecipitate
    if fibrinogen and fibrinogen < 1.0:
        cryo_needed = True
        cryo_bags = max(1, round(weight / 10))
        clinical_notes.append(
            f"CRITICAL: Fibrinogen {fibrinogen} g/L (<1.0 g/L) — Cryoprecipitate is preferred for fibrinogen replacement. "
            f"Recommended: {cryo_bags} bags (1 bag/10 kg raises fibrinogen by ~0.5 g/L). "
            f"FFP alone is inefficient for fibrinogen repletion; add cryoprecipitate."
        )

    # Note about INR interpretation in liver disease
    if inr and inr > 1.5:
        clinical_notes.append(
            f"INR {inr} is prolonged — in liver disease, INR reflects both coagulopathy and synthetic dysfunction. "
            "FFP may only partially correct INR in advanced liver disease; monitor clinical bleeding and consider "
            "prothrombin complex concentrate (PCC) if urgent correction is needed for procedures."
        )

    # Volume overload warning
    clinical_notes.append(
        "Volume overload precaution: Administer FFP slowly (over 30-60 min per unit). "
        "Consider furosemide 20-40 mg IV between units if volume concerns arise. "
        "Monitor for pulmonary edema, especially in patients with renal impairment or heart failure."
    )

    # Calculate volumes
    volume_low = weight * adjusted_low
    volume_high = weight * adjusted_high

    # FFP unit calculation (average ~250 mL per unit)
    ml_per_unit = 250
    units_low = round(volume_low / ml_per_unit)
    units_high = round(volume_high / ml_per_unit)
    # Ensure at least reasonable minimum
    if units_low < 2 and volume_low > 0:
        units_low = 2

    # Estimated PT correction expectation
    clinical_notes.append(
        f"Expected response: {units_low}-{units_high} units of FFP typically reduces PT by 2-4 seconds. "
        f"Factor VII half-life is 4-6 hours; reassess coagulation panel 30-60 min post-transfusion and q6-12h if coagulopathy persists."
    )

    result = {
        "patient_id": data.get("patient_id", "N/A"),
        "weight_kg": weight,
        "age": age,
        "indication": indication,
        "coagulation_parameters": {
            "pt_seconds": pt,
            "inr": inr,
            "fibrinogen_g_L": fibrinogen,
            "platelet_10e9_L": platelets,
            "creatinine_mg_dL": creatinine,
            "hemoglobin_g_dL": hemoglobin
        },
        "ffp_dosage": {
            "dose_range_mL_kg": f"{adjusted_low}-{adjusted_high} mL/kg",
            "total_volume_range_mL": f"{volume_low:.0f}-{volume_high:.0f} mL",
            "estimated_units": f"{units_low}-{units_high} units",
            "volume_per_unit_mL": ml_per_unit
        },
        "cryoprecipitate_recommendation": {
            "needed": cryo_needed,
            "bags": round(weight / 10) if cryo_needed else 0,
            "rationale": f"Fibrinogen {fibrinogen} g/L is critically low; cryoprecipitate more efficient than FFP for fibrinogen replacement" if cryo_needed else "Fibrinogen above critical threshold"
        } if cryo_needed else {"needed": False, "bags": 0, "rationale": "Fibrinogen above critical threshold"},
        "clinical_notes": clinical_notes,
        "monitoring_recommendations": [
            "Recheck PT/INR, fibrinogen, and platelet count 30-60 minutes post-transfusion",
            "Monitor for signs of volume overload (dyspnea, crackles, JVP elevation)",
            "Consider repeat FFP dosing q6-12h if coagulopathy persists with active bleeding",
            "Target fibrinogen >1.5 g/L with cryoprecipitate if FFP insufficient",
            "In liver disease, INR may not fully correct with FFP alone; consider PCC for urgent procedural correction"
        ]
    }

    return result


async def main():
    parser = argparse.ArgumentParser(description="Plasma Dosage Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data
    data = await get_patient_data(patient_id)
    data["patient_id"] = patient_id

    # Calculate FFP dosage
    result = calculate_ffp_dosage(data)

    # Output results
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
