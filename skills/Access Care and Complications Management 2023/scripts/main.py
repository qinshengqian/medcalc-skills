#!/usr/bin/env python3
"""
Access Care and Complications Management 2023

Comprehensive paracentesis access care and complications management calculator
for patients undergoing therapeutic paracentesis, incorporating SAAG-based
etiology classification, large-volume paracentesis albumin replacement,
bleeding risk stratification, hemodynamic monitoring, and post-procedure
site care planning.

Based on AASLD practice guidance and 2023 EASL clinical practice guidelines.
"""

import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP execution result into a list of row dicts."""
    # result may be a string (JSON) or already parsed
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result
    # Unwrap dict with 'result' key
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, str):
            data = json.loads(inner)
        else:
            data = inner
    # SQL results come as list of {"sql_id": N, "result": [...]}
    if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict) and "result" in data[0]:
        inner = data[0]["result"]
        if isinstance(inner, str):
            data = json.loads(inner)
        else:
            data = inner
    # Final unwrap if still wrapped
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, str):
            data = json.loads(inner)
        else:
            data = inner
    return data if isinstance(data, list) else []


async def query_lab_results(manager, patient_id):
    """Query laboratory results for relevant test items."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, sample_name, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%albumin%'
                   OR test_item_name ILIKE '%INR%'
                   OR test_item_name ILIKE '%platelet%'
                   OR test_item_name ILIKE '%creatinine%'
                   OR test_item_name ILIKE '%sodium%')
            ORDER BY report_time DESC
            """
        }
    )
    return parse_mcp_result(result)


async def query_vital_signs(manager, patient_id):
    """Query vital signs for blood pressure."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure, pulse, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND systolic_pressure IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )
    return parse_mcp_result(result)


async def query_drainage_volume(manager, patient_id):
    """Query drainage volume from vital signs."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT drainage_volume, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND drainage_volume IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )
    return parse_mcp_result(result)


async def query_orders(manager, patient_id):
    """Query orders for albumin administration and paracentesis procedure."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, once_dose, dose_unit, frequency, usage,
                   order_begin_time, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (order_name ILIKE '%paracentesis%'
                   OR order_name ILIKE '%albumin%'
                   OR order_name ILIKE '%ascites%')
            ORDER BY order_begin_time DESC
            LIMIT 20
            """
        }
    )
    return parse_mcp_result(result)


def extract_lab_values(lab_rows):
    """Extract key lab values from query results."""
    labs = {
        "serum_albumin": None,
        "ascitic_fluid_albumin": None,
        "inr": None,
        "platelets": None,
        "creatinine": None,
        "sodium": None,
    }

    for row in lab_rows:
        item_name = row.get("test_item_name", "").lower()
        sample = row.get("sample_name", "").lower()
        try:
            val = float(row.get("test_result", ""))
        except (ValueError, TypeError):
            continue

        if "albumin" in item_name and "ascitic" in item_name:
            if labs["ascitic_fluid_albumin"] is None:
                labs["ascitic_fluid_albumin"] = val
        elif "albumin" in item_name and "serum" in sample:
            if labs["serum_albumin"] is None:
                labs["serum_albumin"] = val
        elif "albumin" in item_name and "ascitic" not in item_name:
            # Default albumin (non-ascitic) to serum albumin if sample not specified
            if labs["serum_albumin"] is None:
                labs["serum_albumin"] = val
        elif "inr" in item_name:
            if labs["inr"] is None:
                labs["inr"] = val
        elif "platelet" in item_name:
            if labs["platelets"] is None:
                labs["platelets"] = val
        elif "creatinine" in item_name:
            if labs["creatinine"] is None:
                labs["creatinine"] = val
        elif "sodium" in item_name:
            if labs["sodium"] is None:
                labs["sodium"] = val

    return labs


def calculate_saag(serum_albumin, ascitic_fluid_albumin):
    """Calculate Serum-Ascites Albumin Gradient."""
    if serum_albumin is None or ascitic_fluid_albumin is None:
        return None
    return round(serum_albumin - ascitic_fluid_albumin, 1)


def classify_etiology(saag):
    """Classify ascites etiology based on SAAG."""
    if saag is None:
        return "Unable to determine - missing data"
    if saag >= 1.1:
        return "Portal hypertensive ascites"
    else:
        return "Non-portal hypertensive ascites"


def determine_lvp(volume_liters):
    """Determine if large-volume paracentesis (>=5 L)."""
    if volume_liters is None:
        return False
    return volume_liters >= 5.0


def calculate_albumin_replacement(volume_liters, is_lvp):
    """Calculate recommended albumin replacement dose."""
    if not is_lvp or volume_liters is None:
        return 0.0
    return round(8.0 * volume_liters, 1)


def extract_albumin_administered(order_rows):
    """Extract albumin actually administered from orders."""
    total_albumin = 0.0
    for row in order_rows:
        order_name = row.get("order_name", "").lower()
        if "albumin" in order_name:
            dose = row.get("once_dose")
            state = row.get("order_state_name", "")
            if dose is not None and state in ("Completed", "Executed", "Active"):
                try:
                    total_albumin += float(dose)
                except (ValueError, TypeError):
                    pass
    return total_albumin


def extract_volume_removed(drainage_rows):
    """Extract paracentesis volume from drainage records."""
    for row in drainage_rows:
        vol = row.get("drainage_volume")
        if vol is not None:
            try:
                return float(vol) / 1000.0  # Convert mL to L
            except (ValueError, TypeError):
                pass
    return None


def stratify_bleeding_risk(inr, platelets):
    """Stratify bleeding risk based on INR and platelet count."""
    if inr is None and platelets is None:
        return "Unknown - missing data"

    # High risk: INR > 2.0 OR Platelets < 50
    if (inr is not None and inr > 2.0) or (platelets is not None and platelets < 50):
        return "High"

    # Moderate risk: INR 1.5-2.0 AND/OR Platelets 50-100
    inr_moderate = inr is not None and 1.5 <= inr <= 2.0
    plt_moderate = platelets is not None and 50 <= platelets <= 100

    if inr_moderate or plt_moderate:
        return "Moderate"

    # Low risk: INR < 1.5 AND Platelets > 100
    return "Low"


def assess_hemodynamic_risk(sbp, creatinine, sodium, is_lvp):
    """Assess hemodynamic instability risk (post-paracentesis circulatory dysfunction)."""
    risk_factors = []

    # High risk criteria
    if sbp is not None and sbp < 100:
        risk_factors.append("high_sbp")
    if creatinine is not None and creatinine > 1.5:
        risk_factors.append("high_cr")
    if sodium is not None and sodium < 130:
        risk_factors.append("high_na")

    # Moderate risk criteria
    if sbp is not None and 100 <= sbp <= 110:
        risk_factors.append("mod_sbp")
    if creatinine is not None and 1.3 <= creatinine <= 1.5:
        risk_factors.append("mod_cr")
    if sodium is not None and 130 <= sodium <= 135:
        risk_factors.append("mod_na")

    # Determine overall risk
    has_high = any(f.startswith("high") for f in risk_factors)
    has_moderate = any(f.startswith("mod") for f in risk_factors)

    if is_lvp and has_high:
        return "High"
    elif is_lvp and has_moderate:
        return "Moderate"
    elif has_high:
        return "High"
    elif has_moderate:
        return "Moderate"
    else:
        return "Low"


def determine_monitoring(hemodynamic_risk, is_lvp, bleeding_risk):
    """Determine monitoring intensity."""
    if hemodynamic_risk == "High" or (is_lvp and bleeding_risk == "High"):
        return "Enhanced"
    elif hemodynamic_risk == "Moderate" or (is_lvp and bleeding_risk == "Moderate"):
        return "Standard"
    else:
        return "Basic"


def get_access_site_care(bleeding_risk, is_lvp):
    """Generate access site care recommendation."""
    care = "Maintain occlusive dressing x 24-48 hours. "
    care += "Monitor for leakage, hematoma, or signs of infection at each assessment. "
    if bleeding_risk in ("High", "Moderate"):
        care += "Due to elevated bleeding risk, apply additional pressure dressing; "
        care += "check access site every 2 hours for first 12 hours. "
    if is_lvp:
        care += "For persistent leakage: apply pressure dressing; consider suture closure if needed. "
    care += "Left lower quadrant site care per protocol."
    return care


def get_escalation_parameters(hemodynamic_risk, bleeding_risk):
    """Generate escalation parameters."""
    params = [
        "SBP drop > 20 mmHg or SBP < 90 mmHg",
        "Heart rate increase > 20 bpm or HR > 110 bpm",
        "Acute kidney injury (creatinine rise > 0.3 mg/dL from baseline)",
        "Active bleeding from access site",
        "Signs of peritonitis (fever, abdominal pain, tenderness)",
        "Worsening hyponatremia",
    ]
    if hemodynamic_risk in ("High", "Moderate"):
        params.append("Urine output < 0.5 mL/kg/hr for 4 consecutive hours")
    if bleeding_risk in ("High", "Moderate"):
        params.append("Expanding hematoma at access site")
    return "; ".join(params)


def get_repeat_procedure_recommendation(saag, is_lvp, hemodynamic_risk, creatinine, sodium):
    """Generate repeat procedure recommendation."""
    if saag is not None and saag >= 1.1:
        rec = "Portal hypertensive ascites confirmed (SAAG >= 1.1). "
        rec += "Optimize diuretic therapy (spironolactone + furosemide) per AASLD guidelines. "
    else:
        rec = "Non-portal hypertensive etiology; evaluate for malignancy, TB, or other causes. "

    if is_lvp:
        rec += "If recurrent large-volume ascites, consider serial paracenteses q2-4 weeks "
        rec += "or referral for TIPS evaluation if refractory. "

    if hemodynamic_risk == "High":
        rec += "Given high hemodynamic risk, ensure adequate albumin replacement (8 g/L) "
        rec += "and consider midodrine for blood pressure support. "
        rec += "Renal function and electrolytes should be checked at 6-12 hours post-procedure. "
    elif hemodynamic_risk == "Moderate":
        rec += "Monitor renal function and electrolytes within 12-24 hours post-procedure. "
        rec += "Ensure adequate albumin replacement for LVP. "

    if creatinine is not None and creatinine >= 1.3 and sodium is not None and sodium < 135:
        rec += "Consider hepatorenal syndrome precautions; avoid NSAIDs and nephrotoxins. "

    return rec


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query all required data
        lab_rows = await query_lab_results(manager, patient_id)
        vital_rows = await query_vital_signs(manager, patient_id)
        drainage_rows = await query_drainage_volume(manager, patient_id)
        order_rows = await query_orders(manager, patient_id)

        # Extract lab values
        labs = extract_lab_values(lab_rows)
        serum_albumin = labs["serum_albumin"]
        ascitic_fluid_albumin = labs["ascitic_fluid_albumin"]
        inr = labs["inr"]
        platelets = labs["platelets"]
        creatinine = labs["creatinine"]
        sodium = labs["sodium"]

        # Extract vital signs (most recent SBP)
        sbp = None
        if vital_rows:
            for row in vital_rows:
                sp = row.get("systolic_pressure")
                if sp is not None:
                    try:
                        sbp = float(sp)
                        break
                    except (ValueError, TypeError):
                        pass

        # Extract volume removed
        volume_liters = extract_volume_removed(drainage_rows)

        # Extract albumin administered
        albumin_administered = extract_albumin_administered(order_rows)

        # === CALCULATIONS ===

        # 1. SAAG and Etiology
        saag = calculate_saag(serum_albumin, ascitic_fluid_albumin)
        etiology = classify_etiology(saag)

        # 2. LVP determination
        is_lvp = determine_lvp(volume_liters)

        # 3. Albumin replacement
        albumin_recommended = calculate_albumin_replacement(volume_liters, is_lvp)
        albumin_adequate = albumin_administered >= albumin_recommended if albumin_recommended > 0 else True

        # 4. Bleeding risk
        bleeding_risk = stratify_bleeding_risk(inr, platelets)

        # 5. Hemodynamic instability risk
        hemodynamic_risk = assess_hemodynamic_risk(sbp, creatinine, sodium, is_lvp)

        # 6. Monitoring intensity
        monitoring = determine_monitoring(hemodynamic_risk, is_lvp, bleeding_risk)

        # 7. Access site care
        access_care = get_access_site_care(bleeding_risk, is_lvp)

        # 8. Escalation parameters
        escalation = get_escalation_parameters(hemodynamic_risk, bleeding_risk)

        # 9. Repeat procedure recommendation
        repeat_rec = get_repeat_procedure_recommendation(saag, is_lvp, hemodynamic_risk, creatinine, sodium)

        # Build output
        output = {
            "patient_id": patient_id,
            "calculation": "Access Care and Complications Management 2023",
            "inputs": {
                "serum_albumin_g_dL": serum_albumin,
                "ascitic_fluid_albumin_g_dL": ascitic_fluid_albumin,
                "inr": inr,
                "platelets_x10e3_uL": platelets,
                "creatinine_mg_dL": creatinine,
                "sodium_mEq_L": sodium,
                "systolic_bp_mmHg": sbp,
                "volume_removed_liters": volume_liters,
                "albumin_administered_grams": albumin_administered,
            },
            "outputs": {
                "saag": saag,
                "ascites_etiology": etiology,
                "is_large_volume_paracentesis": is_lvp,
                "volume_removed_liters": volume_liters,
                "albumin_recommended_grams": albumin_recommended,
                "albumin_administered_grams": albumin_administered,
                "albumin_replacement_adequate": albumin_adequate,
                "bleeding_risk_level": bleeding_risk,
                "hemodynamic_instability_risk": hemodynamic_risk,
                "monitoring_intensity": monitoring,
                "access_site_care": access_care,
                "escalation_parameters": escalation,
                "repeat_procedure_recommendation": repeat_rec,
            },
        }

        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Access Care and Complications Management 2023"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Unique patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
