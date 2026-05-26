#!/usr/bin/env python3
"""
Mehran Score for Post-PCI Contrast Nephropathy Calculator

Predicts the risk of contrast-induced nephropathy (CIN) and need for dialysis
after percutaneous coronary intervention (PCI).

Reference: Mehran R, et al. J Am Coll Cardiol. 2004;44(7):1393-1399.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    # Parse the result - handle various MCP response formats
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    
    # Handle format: [{'sql_id': 0, 'result': [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []
            elif isinstance(inner, list):
                return inner
            else:
                return []
        # Might be direct list of rows
        return parsed
    
    # Handle format: {'result': [...]} or {'result': '[...rows...]'}
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                return json.loads(inner)
            except json.JSONDecodeError:
                return []
        elif isinstance(inner, list):
            # Could be the [{'sql_id': 0, 'result': [...]}] format nested
            if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                nested = inner[0]["result"]
                if isinstance(nested, str):
                    try:
                        return json.loads(nested)
                    except json.JSONDecodeError:
                        return []
                return nested if isinstance(nested, list) else []
            return inner
        else:
            return []
    
    return []


async def calculate_mehran_score(patient_id: str, contrast_volume_ml: float = None) -> dict:
    """Calculate the Mehran Score for a given patient."""
    
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # --- Fetch patient demographics ---
        demo_query = f"""
        SELECT pi.gender, vi.patient_age
        FROM patient_information pi
        JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
        WHERE pi.patient_id = '{patient_id}'
        LIMIT 1
        """
        demo_rows = await execute_sql(manager, demo_query)
        gender = None
        age = None
        if demo_rows:
            gender = demo_rows[0].get("gender", None)
            age = demo_rows[0].get("patient_age", None)
            if age is not None:
                age = int(age) if isinstance(age, (int, float, str)) else None
        
        # --- Fetch vital signs (systolic BP) ---
        vs_query = f"""
        SELECT systolic_pressure, heart_rate
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
        AND systolic_pressure IS NOT NULL
        ORDER BY measure_time DESC
        LIMIT 5
        """
        vs_rows = await execute_sql(manager, vs_query)
        systolic_bp = None
        if vs_rows:
            try:
                # Get the lowest systolic BP
                bp_values = []
                for row in vs_rows:
                    sp = row.get("systolic_pressure")
                    if sp is not None:
                        bp_values.append(float(str(sp).split("/")[0]))
                if bp_values:
                    systolic_bp = min(bp_values)  # Use lowest for risk assessment
            except (ValueError, TypeError):
                systolic_bp = None
        
        # --- Fetch laboratory results ---
        lab_query = f"""
        SELECT test_item_name, test_result, unit, abnormal_flag
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        ORDER BY report_time DESC
        """
        lab_rows = await execute_sql(manager, lab_query)
        
        creatinine = None
        eGFR = None
        hematocrit = None
        hemoglobin = None
        
        for row in lab_rows:
            item_name = (row.get("test_item_name", "") or "").lower()
            result_str = row.get("test_result", "")
            
            if "creatinine" in item_name and creatinine is None:
                try:
                    creatinine = float(str(result_str).replace(">=", "").replace("<=", "").replace(">", "").replace("<", "").strip())
                except (ValueError, TypeError):
                    pass
            
            if "egfr" in item_name and eGFR is None:
                try:
                    val = str(result_str).replace(">=", "").replace("<=", "").replace(">", "").replace("<", "").strip()
                    eGFR = float(val)
                except (ValueError, TypeError):
                    # eGFR might be ">=60" or similar
                    if ">=" in str(result_str) or ">" in str(result_str):
                        eGFR = 60  # minimum value when >=60
                    pass
            
            if ("hematocrit" in item_name or item_name == "hct") and hematocrit is None:
                try:
                    hematocrit = float(str(result_str).replace("%", "").strip())
                except (ValueError, TypeError):
                    pass
            
            if "hemoglobin" in item_name and hemoglobin is None:
                try:
                    hemoglobin = float(str(result_str).replace("g", "").replace("/", "").replace("dL", "").replace("L", "").strip())
                except (ValueError, TypeError):
                    pass
        
        # --- Fetch diagnostic records ---
        dx_query = f"""
        SELECT diagnosis_name, diagnosis_class_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        """
        dx_rows = await execute_sql(manager, dx_query)
        
        has_diabetes = False
        has_chf = False
        has_hypotension_dx = False
        has_anemia_dx = False
        
        for row in dx_rows:
            dx_name = (row.get("diagnosis_name", "") or "").lower()
            if "diabetes" in dx_name or "diabetic" in dx_name:
                has_diabetes = True
            if "heart failure" in dx_name or "chf" in dx_name or "cardiac failure" in dx_name:
                has_chf = True
            if "hypotension" in dx_name:
                has_hypotension_dx = True
            if "anemia" in dx_name or "anaemia" in dx_name:
                has_anemia_dx = True
        
        # --- Fetch admission record for PMH ---
        adm_query = f"""
        SELECT past_medical_history, physical_examination
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        LIMIT 1
        """
        adm_rows = await execute_sql(manager, adm_query)
        if adm_rows:
            pmh = (adm_rows[0].get("past_medical_history", "") or "").lower()
            if "diabetes" in pmh and "denies diabetes" not in pmh and "no diabetes" not in pmh:
                has_diabetes = True
            if "diabetes" in pmh and ("denies diabetes" in pmh or "no diabetes" in pmh):
                has_diabetes = False
            if ("heart failure" in pmh or "chf" in pmh) and "denies" not in pmh:
                has_chf = True
            if "denies congestive heart failure" in pmh or "no chf" in pmh or "no heart failure" in pmh:
                has_chf = False
        
        # --- Estimate hematocrit from hemoglobin if not available ---
        if hematocrit is None and hemoglobin is not None:
            # Rough conversion: Hct ≈ Hb × 3
            hematocrit = hemoglobin * 3.0
        
        # --- Default contrast volume if not specified ---
        if contrast_volume_ml is None:
            contrast_volume_ml = 120  # Default from clinical scenario
        
        # ========== CALCULATE MEHRAN SCORE ==========
        score = 0
        details = {}
        
        # 1. Hypotension (SBP <80 mmHg for ≥1 hour requiring inotropes/IABP)
        hypotension = False
        if systolic_bp is not None and systolic_bp < 80:
            hypotension = True
        if has_hypotension_dx:
            hypotension = True
        if hypotension:
            score += 5
        details["hypotension"] = {"present": hypotension, "points": 5 if hypotension else 0, "sbp": systolic_bp}
        
        # 2. IABP use - not typically documented in EHR, default to False
        iabp = False
        score += 0
        details["iabp"] = {"present": iabp, "points": 0}
        
        # 3. Congestive Heart Failure (NYHA III/IV or pulmonary edema)
        if has_chf:
            score += 5
        details["chf"] = {"present": has_chf, "points": 5 if has_chf else 0}
        
        # 4. Age >75
        age_over_75 = age is not None and age > 75
        if age_over_75:
            score += 4
        details["age_over_75"] = {"present": age_over_75, "points": 4 if age_over_75 else 0, "age": age}
        
        # 5. Anemia (Hct <39% men, <36% women)
        anemia = False
        if hematocrit is not None:
            hct_threshold = 36.0 if gender == "Female" else 39.0
            if hematocrit < hct_threshold:
                anemia = True
        # Also check diagnostic records for anemia if not already detected from labs
        if not anemia and has_anemia_dx:
            anemia = True
        if anemia:
            score += 3
        details["anemia"] = {
            "present": anemia,
            "points": 3 if anemia else 0,
            "hematocrit": hematocrit,
            "threshold": 36.0 if gender == "Female" else 39.0,
            "anemia_diagnosis": has_anemia_dx
        }
        
        # 6. Diabetes mellitus
        if has_diabetes:
            score += 3
        details["diabetes"] = {"present": has_diabetes, "points": 3 if has_diabetes else 0}
        
        # 7. Contrast volume (1 point per 100 mL)
        contrast_points = contrast_volume_ml / 100.0
        score += contrast_points
        details["contrast_volume"] = {
            "volume_ml": contrast_volume_ml,
            "points": contrast_points
        }
        
        # 8. Renal function impairment (eGFR-based preferred)
        renal_points = 0
        if eGFR is not None:
            if eGFR < 20:
                renal_points = 6
            elif eGFR < 40:
                renal_points = 4
            elif eGFR < 60:
                renal_points = 2
            else:
                renal_points = 0
        elif creatinine is not None:
            if creatinine > 1.5:
                renal_points = 4
            else:
                renal_points = 0
        score += renal_points
        details["renal_function"] = {
            "eGFR": eGFR,
            "creatinine": creatinine,
            "points": renal_points
        }
        
        # ========== DETERMINE RISK CATEGORY ==========
        if score <= 5:
            risk_category = "Low"
            cin_risk = 7.5
            dialysis_risk = 0.04
        elif score <= 10:
            risk_category = "Moderate"
            cin_risk = 14.0
            dialysis_risk = 0.12
        elif score <= 15:
            risk_category = "High"
            cin_risk = 26.1
            dialysis_risk = 1.09
        else:
            risk_category = "Very High"
            cin_risk = 57.3
            dialysis_risk = 12.8
        
        result = {
            "patient_id": patient_id,
            "mehran_score": round(score, 2),
            "risk_category": risk_category,
            "cin_risk_percent": cin_risk,
            "dialysis_risk_percent": dialysis_risk,
            "components": details,
            "clinical_summary": {
                "age": age,
                "gender": gender,
                "systolic_bp": systolic_bp,
                "creatinine_mg_dL": creatinine,
                "eGFR": eGFR,
                "hematocrit_percent": hematocrit,
                "diabetes": has_diabetes,
                "chf": has_chf,
                "hypotension": hypotension,
                "iabp": iabp,
                "contrast_volume_ml": contrast_volume_ml
            }
        }
        
        print(json.dumps(result, indent=2))
        return result
        
    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Mehran Score for Post-PCI Contrast Nephropathy"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--contrast_volume",
        type=float,
        default=120,
        help="Estimated contrast volume in mL (default: 120)"
    )
    args = parser.parse_args()
    
    asyncio.run(calculate_mehran_score(args.patient_id, args.contrast_volume))


if __name__ == "__main__":
    main()
