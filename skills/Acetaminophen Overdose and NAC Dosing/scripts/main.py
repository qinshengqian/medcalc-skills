#!/usr/bin/env python3
"""
Acetaminophen Overdose and NAC Dosing Calculator

Evaluates acetaminophen toxicity using the Rumack-Matthew nomogram
and calculates IV NAC dosing based on dosing weight (IBW for obese patients).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP tool execution result robustly."""
    if raw_result is None:
        return []
    if isinstance(raw_result, (list, dict)):
        return raw_result
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            if isinstance(parsed, dict) and "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        pass
                return inner
            return parsed
        except (json.JSONDecodeError, TypeError):
            return raw_result
    return raw_result


def extract_sql_rows(parsed_result):
    """Extract data rows from a SQL query result."""
    if isinstance(parsed_result, list):
        if len(parsed_result) > 0 and isinstance(parsed_result[0], dict):
            item = parsed_result[0]
            if "result" in item:
                inner = item["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        return []
                if isinstance(inner, list):
                    return inner
                elif isinstance(inner, dict):
                    return [inner]
                else:
                    return []
            return parsed_result
        return parsed_result
    elif isinstance(parsed_result, dict):
        if "result" in parsed_result:
            inner = parsed_result["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, dict):
                return [inner]
            else:
                return []
        return [parsed_result]
    return []


async def query_sql(manager: MCPManager, sql: str):
    """Execute a SQL query and return the data rows."""
    raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql},
    )
    parsed = parse_mcp_result(raw)
    return extract_sql_rows(parsed)


async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant patient data from EHR database."""
    vital_signs = await query_sql(manager, f"""
        SELECT height, weight, temperature, measure_time
        FROM vital_signs
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY measure_time DESC LIMIT 1
    """)

    patient_info = await query_sql(manager, f"""
        SELECT gender, birth_date, patient_id
        FROM patient_information
        WHERE patient_id = '{patient_id}'
    """)

    apap_levels = await query_sql(manager, f"""
        SELECT test_item_name, test_result, unit, report_time, comment
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
          AND (LOWER(test_item_name) LIKE '%acetaminophen%'
               OR LOWER(test_item_name) LIKE '%paracetamol%'
               OR LOWER(test_item_name) LIKE '%apap%')
        ORDER BY report_time DESC LIMIT 5
    """)

    lft_data = await query_sql(manager, f"""
        SELECT test_item_name, test_result, unit, normal_low, normal_high, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
          AND (LOWER(test_item_name) LIKE '%alt%'
               OR LOWER(test_item_name) LIKE '%ast%'
               OR LOWER(test_item_name) LIKE '%inr%'
               OR LOWER(test_item_name) LIKE '%bilirubin%'
               OR LOWER(test_item_name) LIKE '%creatinine%')
        ORDER BY report_time DESC LIMIT 10
    """)

    diagnoses = await query_sql(manager, f"""
        SELECT diagnosis_name, main_flag
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY diagnosis_time DESC
    """)

    admission = await query_sql(manager, f"""
        SELECT present_illness, chief_complaints, document_content
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY admission_time DESC LIMIT 1
    """)

    return {
        "vital_signs": vital_signs,
        "patient_info": patient_info,
        "apap_levels": apap_levels,
        "lft_data": lft_data,
        "diagnoses": diagnoses,
        "admission": admission,
    }


def calculate_ibw(height_cm: float, gender: str) -> float:
    """Calculate Ideal Body Weight using the Devine formula (metric)."""
    if gender.lower().startswith("f"):
        ibw = 45.5 + 0.91 * (height_cm - 152.4)
    else:
        ibw = 50.0 + 0.91 * (height_cm - 152.4)
    return round(ibw, 1)


def determine_dosing_weight(
    actual_weight_kg: float,
    height_cm: float,
    gender: str,
    is_obese_diagnosis: bool = False,
    has_edema: bool = False,
) -> dict:
    """Determine the appropriate dosing weight for NAC.

    For pediatric patients (height < 152 cm), the Devine IBW formula
    is NOT valid; always use actual body weight for dosing.

    For adult patients (height >= 152 cm):
    - For PK-obese patients (actual weight > 130% IBW), use IBW to avoid
      over-dosing with weight-based NAC.
    - An obesity diagnosis alone, without meeting the >130% IBW criterion,
      does NOT justify using IBW (NAC has a wide therapeutic index;
      using IBW in a non-PK-obese patient could lead to under-dosing).
    - For patients with edema/fluid shifts making actual weight unreliable,
      use IBW.
    """
    is_pediatric = height_cm < 152

    if is_pediatric:
        # Devine IBW formula is not valid for children/neonates
        # Always use actual body weight for pediatric dosing
        return {
            "actual_weight_kg": actual_weight_kg,
            "ibw_kg": None,
            "actual_to_ibw_ratio": None,
            "is_pk_obese": False,
            "is_pediatric": True,
            "obesity_diagnosis_present": is_obese_diagnosis,
            "has_edema": has_edema,
            "dosing_weight_kg": actual_weight_kg,
            "weight_used": "Actual weight (pediatric: Devine IBW not valid for height < 152 cm)",
        }

    ibw = calculate_ibw(height_cm, gender)
    ratio = actual_weight_kg / ibw if ibw > 0 else 0
    is_pk_obese = actual_weight_kg > 1.3 * ibw  # Pharmacokinetic obesity criterion
    use_ibw = is_pk_obese or has_edema
    dosing_weight = ibw if use_ibw else actual_weight_kg
    reason = []
    if has_edema:
        reason.append("edema/fluid shifts")
    if is_pk_obese:
        reason.append("PK-obese (>130% IBW)")
    weight_used_label = f"IBW ({', '.join(reason)})" if reason else "Actual weight"
    return {
        "actual_weight_kg": actual_weight_kg,
        "ibw_kg": ibw,
        "actual_to_ibw_ratio": round(ratio, 2),
        "is_pk_obese": is_pk_obese,
        "is_pediatric": False,
        "obesity_diagnosis_present": is_obese_diagnosis,
        "has_edema": has_edema,
        "dosing_weight_kg": dosing_weight,
        "weight_used": weight_used_label,
    }


def calculate_nomogram_threshold(hours_post_ingestion: float) -> float:
    """Calculate the Rumack-Matthew nomogram treatment threshold."""
    if hours_post_ingestion < 4:
        return None
    if hours_post_ingestion > 24:
        return None
    threshold = 150 * (0.5 ** ((hours_post_ingestion - 4) / 4))
    return round(threshold, 1)


def evaluate_toxicity(
    apap_level_ug_ml,
    hours_post_ingestion,
    ast_value=None,
    alt_value=None,
    ast_upper_limit=40,
    alt_upper_limit=40,
    is_chronic_ingestion=False,
) -> dict:
    """Evaluate whether NAC is indicated."""
    # Chronic ingestion pathway
    if is_chronic_ingestion:
        ast_abnormal = ast_value is not None and ast_value > ast_upper_limit
        alt_abnormal = alt_value is not None and alt_value > alt_upper_limit
        detectable = apap_level_ug_ml is not None and apap_level_ug_ml > 0
        # If APAP level is pending and LFTs also unavailable, start NAC pending results
        labs_pending = apap_level_ug_ml is None and ast_value is None and alt_value is None
        nac_indicated = detectable or ast_abnormal or alt_abnormal or labs_pending
        reason_parts = ["Chronic/repeated ingestion detected."]
        if apap_level_ug_ml is not None:
            reason_parts.append(f"APAP level: {apap_level_ug_ml} ug/mL")
        else:
            reason_parts.append("APAP level: pending (not yet available)")
        reason_parts.append(f"Abnormal AST: {ast_abnormal}")
        reason_parts.append(f"Abnormal ALT: {alt_abnormal}")
        if nac_indicated:
            if labs_pending:
                reason_parts.append("NAC indicated - start pending lab results for chronic ingestion with clinical concern.")
            elif detectable:
                reason_parts.append("NAC indicated - detectable APAP in chronic ingestion.")
            else:
                reason_parts.append("NAC indicated - abnormal transaminases in chronic ingestion.")
        else:
            reason_parts.append("NAC not indicated - APAP undetectable and LFTs normal.")
        return {
            "apap_level_ug_ml": apap_level_ug_ml,
            "hours_post_ingestion": hours_post_ingestion,
            "treatment_threshold_ug_ml": None,
            "above_treatment_line": None,
            "nac_indicated": nac_indicated,
            "reason": " ".join(reason_parts),
        }

    # Acute ingestion with known time, nomogram valid (4-24h)
    if hours_post_ingestion is not None and 4 <= hours_post_ingestion <= 24:
        threshold = calculate_nomogram_threshold(hours_post_ingestion)
        above_line = apap_level_ug_ml is not None and apap_level_ug_ml >= threshold
        return {
            "apap_level_ug_ml": apap_level_ug_ml,
            "hours_post_ingestion": hours_post_ingestion,
            "treatment_threshold_ug_ml": threshold,
            "above_treatment_line": above_line,
            "nac_indicated": above_line,
            "reason": (
                f"Level {apap_level_ug_ml} ug/mL at {hours_post_ingestion}h "
                f"is {'ABOVE' if above_line else 'BELOW'} treatment line ({threshold} ug/mL)"
            ),
        }
    # Acute ingestion <4h: nomogram not valid yet
    elif hours_post_ingestion is not None and hours_post_ingestion < 4:
        return {
            "apap_level_ug_ml": apap_level_ug_ml,
            "hours_post_ingestion": hours_post_ingestion,
            "treatment_threshold_ug_ml": None,
            "above_treatment_line": None,
            "nac_indicated": True,
            "reason": "Level drawn <4h post-ingestion; nomogram not valid yet. Repeat at 4h. Start NAC pending result.",
        }
    else:
        # Unknown time of ingestion
        ast_abnormal = ast_value is not None and ast_value > ast_upper_limit
        alt_abnormal = alt_value is not None and alt_value > alt_upper_limit
        nac_indicated = (apap_level_ug_ml is not None and apap_level_ug_ml > 0) or ast_abnormal or alt_abnormal
        return {
            "apap_level_ug_ml": apap_level_ug_ml,
            "hours_post_ingestion": hours_post_ingestion,
            "nac_indicated": nac_indicated,
            "reason": (
                f"Unknown ingestion time; detectable APAP={apap_level_ug_ml is not None and apap_level_ug_ml > 0}, "
                f"abnormal AST={ast_abnormal}, abnormal ALT={alt_abnormal}"
            ),
        }


def calculate_nac_dosing(dosing_weight_kg: float) -> dict:
    """Calculate IV NAC dosing using the standard 3-step regimen.

    Total dose: 300 mg/kg over 21 hours.
    - Loading: 150 mg/kg over 1 hour
    - First maintenance: 50 mg/kg over 4 hours
    - Second maintenance: 100 mg/kg over 16 hours
    """
    loading_dose_mg = round(150 * dosing_weight_kg)
    maintenance_1_mg = round(50 * dosing_weight_kg)
    maintenance_2_mg = round(100 * dosing_weight_kg)
    total_dose_mg = loading_dose_mg + maintenance_1_mg + maintenance_2_mg

    if dosing_weight_kg <= 20:
        # Pediatric: Use concentrated solutions to avoid fluid overload
        loading_vol_ml = round(loading_dose_mg / 3)      # 3 mg/mL concentration
        maint1_vol_ml = round(maintenance_1_mg / 3)      # 3 mg/mL concentration
        maint2_vol_ml = round(maintenance_2_mg / 6)      # 6 mg/mL concentration
        loading_diluent = f"{loading_vol_ml} mL D5W (3 mg/mL)"
        maint1_diluent = f"{maint1_vol_ml} mL D5W (3 mg/mL)"
        maint2_diluent = f"{maint2_vol_ml} mL D5W (6 mg/mL)"
    else:
        # Adult standard volumes
        loading_diluent = "200 mL D5W"
        maint1_diluent = "500 mL D5W"
        maint2_diluent = "1000 mL D5W"

    return {
        "dosing_weight_kg": dosing_weight_kg,
        "regimen": "IV NAC 3-step (21-hour)",
        "steps": [
            {
                "step": 1,
                "name": "Loading dose",
                "dose_mg_per_kg": 150,
                "total_dose_mg": loading_dose_mg,
                "diluent": loading_diluent,
                "infusion_duration": "60 minutes",
            },
            {
                "step": 2,
                "name": "First maintenance",
                "dose_mg_per_kg": 50,
                "total_dose_mg": maintenance_1_mg,
                "diluent": maint1_diluent,
                "infusion_duration": "4 hours",
            },
            {
                "step": 3,
                "name": "Second maintenance",
                "dose_mg_per_kg": 100,
                "total_dose_mg": maintenance_2_mg,
                "diluent": maint2_diluent,
                "infusion_duration": "16 hours",
            },
        ],
        "total_dose_mg": total_dose_mg,
        "total_dose_mg_per_kg": round(total_dose_mg / dosing_weight_kg, 1),
    }


def parse_hours_post_ingestion(apap_comment: str, admission_text: str) -> float:
    """Extract hours post-ingestion from lab comment or admission text."""
    for text in [apap_comment or "", admission_text or ""]:
        # Match patterns like "3 hours prior", "3 hours ago"
        match = re.search(r'(\d+\.?\d*)\s*hours?\s+(?:prior|ago|before)', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        # Match patterns like "4.5 h post"
        match = re.search(r'(\d+\.?\d*)\s*h(?:ours?)?(?:\s+post)', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        # Match patterns like "4.5 h after"
        match = re.search(r'(\d+\.?\d*)\s*h(?:ours?)?(?:\s+after)', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        # Simple pattern: "X.X h"
        match = re.search(r'(\d+\.?\d*)\s*h(?![a-z])', text)
        if match:
            val = float(match.group(1))
            if 0 < val <= 48:
                return val
    return None


def detect_edema(admission_text: str) -> bool:
    """Detect edema/fluid shift concerns from admission text."""
    edema_patterns = [
        r"edema",
        r"fluid\s+shift",
        r"fluid\s+overload",
        r"weight.*unreliable",
        r"possible.*edema",
    ]
    for pattern in edema_patterns:
        if re.search(pattern, admission_text, re.IGNORECASE):
            return True
    return False


async def main_async(patient_id: str):
    """Main async function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await query_patient_data(manager, patient_id)

        # Extract key values from vital signs
        vs = data["vital_signs"][0] if data["vital_signs"] else {}
        pi = data["patient_info"][0] if data["patient_info"] else {}
        apap = data["apap_levels"][0] if data["apap_levels"] else {}

        height_cm = float(vs.get("height", 0))
        actual_weight_kg = float(vs.get("weight", 0))
        gender = pi.get("gender", "Unknown")

        # Handle APAP level - may be missing from lab results
        apap_level = None
        if apap and isinstance(apap, dict):
            try:
                apap_level = float(apap.get("test_result", 0))
            except (ValueError, TypeError):
                apap_level = None

        # Parse hours post-ingestion from comment or admission record
        apap_comment = apap.get("comment", "") if isinstance(apap, dict) else ""
        admission_text = ""
        is_chronic_ingestion = False
        has_edema = False
        if data["admission"]:
            adm = data["admission"][0]
            admission_text = (
                adm.get("present_illness", "") + " " +
                adm.get("chief_complaints", "") + " " +
                adm.get("document_content", "")
            )
            # Detect chronic/repeated ingestion patterns
            chronic_patterns = [
                r"mg/kg/day",
                r"every\s+\d+\s+hours",
                r"repeated\s+(use|dosing|acetaminophen)",
                r"chronic.*ingestion",
                r"overexposure",
            ]
            for pattern in chronic_patterns:
                if re.search(pattern, admission_text, re.IGNORECASE):
                    is_chronic_ingestion = True
                    break
            # Detect edema
            has_edema = detect_edema(admission_text)

        hours_post_ingestion = parse_hours_post_ingestion(apap_comment, admission_text)

        # Extract AST/ALT values
        ast_value = None
        alt_value = None
        for lab in data["lft_data"]:
            if not isinstance(lab, dict):
                continue
            name = lab.get("test_item_name", "").upper()
            if "AST" in name and "GGT" not in name:
                try:
                    ast_value = float(lab["test_result"])
                except (ValueError, TypeError):
                    pass
            elif "ALT" in name:
                try:
                    alt_value = float(lab["test_result"])
                except (ValueError, TypeError):
                    pass

        # Check for obesity diagnosis
        is_obese_diagnosis = any(
            isinstance(d, dict) and "obesity" in d.get("diagnosis_name", "").lower()
            for d in data["diagnoses"]
        )

        # Step 1: Determine dosing weight
        weight_info = determine_dosing_weight(
            actual_weight_kg, height_cm, gender, is_obese_diagnosis, has_edema
        )

        # Step 2: Evaluate toxicity using nomogram
        toxicity_info = evaluate_toxicity(
            apap_level_ug_ml=apap_level,
            hours_post_ingestion=hours_post_ingestion,
            ast_value=ast_value,
            alt_value=alt_value,
            is_chronic_ingestion=is_chronic_ingestion,
        )

        # Step 3: Calculate NAC dosing if indicated
        nac_dosing = None
        if toxicity_info.get("nac_indicated", False):
            nac_dosing = calculate_nac_dosing(weight_info["dosing_weight_kg"])

        # Build result
        result = {
            "patient_id": patient_id,
            "dosing_weight": weight_info,
            "toxicity_assessment": toxicity_info,
            "nac_dosing": nac_dosing,
        }

        # Print formatted output
        print("=" * 70)
        print("ACETAMINOPHEN OVERDOSE AND NAC DOSING ASSESSMENT")
        print("=" * 70)
        print()
        print(f"Patient ID: {patient_id}")
        print(f"Gender: {gender}")
        print(f"Height: {height_cm} cm")
        print(f"Actual Weight: {actual_weight_kg} kg")
        print()
        print("--- DOSING WEIGHT ---")
        if weight_info.get('is_pediatric'):
            print(f"Pediatric Patient (height < 152 cm): Devine IBW formula not valid")
            print(f"Obesity Diagnosis Present: {weight_info.get('obesity_diagnosis_present', False)}")
            print(f"Edema/Fluid Shifts: {weight_info.get('has_edema', False)}")
            print(f"Dosing Weight Used: {weight_info['dosing_weight_kg']} kg ({weight_info['weight_used']})")
        else:
            print(f"IBW: {weight_info['ibw_kg']} kg")
            print(f"Actual/IBW Ratio: {weight_info['actual_to_ibw_ratio']}")
            print(f"PK-Obese (actual > 130% IBW): {weight_info['is_pk_obese']}")
            print(f"Obesity Diagnosis Present: {weight_info.get('obesity_diagnosis_present', False)}")
            print(f"Edema/Fluid Shifts: {weight_info['has_edema']}")
            print(f"Dosing Weight Used: {weight_info['dosing_weight_kg']} kg ({weight_info['weight_used']})")
        print()
        print("--- TOXICITY ASSESSMENT (Rumack-Matthew Nomogram) ---")
        apap_display = f"{apap_level} ug/mL" if apap_level is not None else "Pending (not available)"
        print(f"Acetaminophen Level: {apap_display}")
        print(f"Hours Post-Ingestion: {hours_post_ingestion}")
        print(f"Chronic/Repeated Ingestion: {is_chronic_ingestion}")
        if toxicity_info.get("treatment_threshold_ug_ml"):
            print(f"Treatment Threshold at {hours_post_ingestion}h: {toxicity_info['treatment_threshold_ug_ml']} ug/mL")
        print(f"Above Treatment Line: {toxicity_info.get('above_treatment_line', 'N/A')}")
        print(f"NAC Indicated: {toxicity_info['nac_indicated']}")
        print(f"Reason: {toxicity_info['reason']}")
        print()
        if nac_dosing:
            print("--- IV NAC DOSING REGIMEN ---")
            print(f"Dosing Weight: {nac_dosing['dosing_weight_kg']} kg")
            print(f"Regimen: {nac_dosing['regimen']}")
            for step in nac_dosing["steps"]:
                print(
                    f"  Step {step['step']}: {step['name']} - "
                    f"{step['dose_mg_per_kg']} mg/kg = {step['total_dose_mg']} mg "
                    f"in {step['diluent']} over {step['infusion_duration']}"
                )
            print(f"Total NAC Dose: {nac_dosing['total_dose_mg']} mg ({nac_dosing['total_dose_mg_per_kg']} mg/kg)")
            print()
            print("NOTE: Monitor for anaphylactoid reactions, especially during loading dose.")
            print("NOTE: Check serial AST/ALT, INR, and acetaminophen levels during therapy.")
        else:
            print("NAC NOT INDICATED - No dosing required per nomogram.")
        print("=" * 70)

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Acetaminophen Overdose and NAC Dosing Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval",
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
    return result


if __name__ == "__main__":
    main()
