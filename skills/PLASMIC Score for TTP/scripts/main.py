#!/usr/bin/env python3
"""
PLASMIC Score for TTP Calculator

Predicts likelihood of severe ADAMTS13 deficiency in adults with suspected
thrombotic thrombocytopenic purpura (TTP).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def parse_mcp_result(result_str: str):
    """Parse the MCP SQL result format and return the list of row dicts."""
    parsed = json.loads(result_str)
    if isinstance(parsed, list) and len(parsed) > 0:
        outer = parsed[0]
        if isinstance(outer, dict) and "result" in outer:
            return outer["result"]
    return []


async def query_lab_result(manager: MCPManager, patient_id: str, test_item_name: str):
    """Query the latest lab result for a specific test item."""
    sql = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND test_item_name ILIKE '%{test_item_name}%'
    ORDER BY report_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = await parse_mcp_result(result)
    if rows and len(rows) > 0:
        row = rows[0]
        if isinstance(row, dict) and "test_result" in row:
            return row
    return None


async def query_diagnoses(manager: MCPManager, patient_id: str):
    """Query diagnostic records for cancer and transplant history."""
    sql = f"""
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY diagnosis_time DESC
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = await parse_mcp_result(result)
    return rows if rows else []


async def query_admission_history(manager: MCPManager, patient_id: str):
    """Query admission record for past medical history (cancer, transplant)."""
    sql = f"""
    SELECT past_medical_history
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = await parse_mcp_result(result)
    if rows and len(rows) > 0:
        row = rows[0]
        if isinstance(row, dict) and "past_medical_history" in row:
            return row["past_medical_history"]
    return None


def safe_float(val):
    """Safely convert a value to float."""
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


async def calculate_plasmic(patient_id: str):
    """Calculate the PLASMIC score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # --- Query lab results ---
        platelet_row = await query_lab_result(manager, patient_id, "Platelets")
        if not platelet_row:
            platelet_row = await query_lab_result(manager, patient_id, "Platelet count")
        inr_row = await query_lab_result(manager, patient_id, "INR")
        creatinine_row = await query_lab_result(manager, patient_id, "Creatinine")
        mcv_row = await query_lab_result(manager, patient_id, "MCV")
        # Hemolysis markers
        retic_row = await query_lab_result(manager, patient_id, "Reticulocyte")
        haptoglobin_row = await query_lab_result(manager, patient_id, "Haptoglobin")
        indirect_bilirubin_row = await query_lab_result(manager, patient_id, "Indirect bilirubin")
        ldh_row = await query_lab_result(manager, patient_id, "LDH")

        # --- Query medical history ---
        past_history = await query_admission_history(manager, patient_id)
        diagnoses = await query_diagnoses(manager, patient_id)

        # --- Extract values ---
        platelet_count = safe_float(platelet_row["test_result"]) if platelet_row else None
        inr = safe_float(inr_row["test_result"]) if inr_row else None
        creatinine = safe_float(creatinine_row["test_result"]) if creatinine_row else None
        mcv = safe_float(mcv_row["test_result"]) if mcv_row else None

        # Hemolysis assessment
        reticulocyte_pct = safe_float(retic_row["test_result"]) if retic_row else None
        haptoglobin_val = haptoglobin_row["test_result"] if haptoglobin_row else None
        indirect_bili = safe_float(indirect_bilirubin_row["test_result"]) if indirect_bilirubin_row else None

        # Cancer and transplant from medical history
        active_cancer = False
        transplant_history = False
        if past_history:
            history_lower = past_history.lower()
            # Check for cancer
            cancer_keywords = ["cancer", "malignancy", "carcinoma", "lymphoma", "leukemia", "chemotherapy", "oncology"]
            for kw in cancer_keywords:
                if kw in history_lower:
                    active_cancer = True
                    break
            # Check for no cancer explicitly stated
            if "no history of active cancer" in history_lower or "no active cancer" in history_lower:
                active_cancer = False
            # Check for transplant
            transplant_keywords = ["transplant", "stem cell", "bone marrow"]
            for kw in transplant_keywords:
                if kw in history_lower:
                    transplant_history = True
                    break
            # Check for no transplant explicitly stated
            if "no" in history_lower and "transplant" in history_lower:
                # More nuanced: look for negation
                import re
                neg_transplant = re.search(r'no\s+.*transplant|no\s+prior\s+transplant|no\s+solid.organ\s+transplant', history_lower)
                if neg_transplant:
                    transplant_history = False

        # Also check diagnoses for cancer/transplant
        for diag in diagnoses:
            diag_name = diag.get("diagnosis_name", "").lower() if isinstance(diag, dict) else ""
            cancer_diag_kw = ["cancer", "malignancy", "carcinoma", "lymphoma", "leukemia"]
            for kw in cancer_diag_kw:
                if kw in diag_name:
                    active_cancer = True
                    break
            transplant_diag_kw = ["transplant"]
            for kw in transplant_diag_kw:
                if kw in diag_name:
                    transplant_history = True
                    break

        # --- Calculate PLASMIC Score ---
        score_details = {}
        total_score = 0
        missing = []

        # P - Platelet count < 30 x10^9/L
        if platelet_count is not None:
            p_score = 1 if platelet_count < 30 else 0
            score_details["P_Platelet_count"] = {
                "value": platelet_count,
                "unit": "x10^9/L",
                "criterion": "<30 x10^9/L",
                "points": p_score
            }
            total_score += p_score
        else:
            missing.append("Platelet count")

        # L - Laboratory hemolysis
        hemolysis = False
        hemolysis_evidence = []
        if reticulocyte_pct is not None and reticulocyte_pct > 2.5:
            hemolysis = True
            hemolysis_evidence.append(f"Reticulocyte {reticulocyte_pct}% >2.5%")
        if haptoglobin_val is not None:
            hapt_lower = haptoglobin_val.lower() if isinstance(haptoglobin_val, str) else str(haptoglobin_val)
            if "undetectable" in hapt_lower or "low" in hapt_lower:
                hemolysis = True
                hemolysis_evidence.append(f"Haptoglobin {haptoglobin_val} (undetectable/low)")
            else:
                hapt_num = safe_float(haptoglobin_val)
                if hapt_num is not None and hapt_num < 30:
                    hemolysis = True
                    hemolysis_evidence.append(f"Haptoglobin {haptoglobin_val} <30 mg/dL")
        if indirect_bili is not None and indirect_bili > 2.0:
            hemolysis = True
            hemolysis_evidence.append(f"Indirect bilirubin {indirect_bili} >2.0 mg/dL")

        if reticulocyte_pct is not None or haptoglobin_val is not None or indirect_bili is not None:
            l_score = 1 if hemolysis else 0
            score_details["L_Hemolysis"] = {
                "value": hemolysis,
                "evidence": hemolysis_evidence if hemolysis_evidence else ["No hemolysis markers met criteria"],
                "criterion": "Reticulocyte >2.5%, haptoglobin undetectable, or indirect bilirubin >2.0 mg/dL",
                "points": l_score
            }
            total_score += l_score
        else:
            missing.append("Hemolysis markers (reticulocyte, haptoglobin, indirect bilirubin)")

        # A - Active cancer (ABSENCE = +1)
        a_score = 0 if active_cancer else 1
        score_details["A_Active_cancer"] = {
            "value": active_cancer,
            "criterion": "Treated for cancer within past year (absence = +1)",
            "points": a_score
        }
        total_score += a_score

        # M - MCV <90 fL
        if mcv is not None:
            m_score = 1 if mcv < 90 else 0
            score_details["M_MCV"] = {
                "value": mcv,
                "unit": "fL",
                "criterion": "<90 fL",
                "points": m_score
            }
            total_score += m_score
        else:
            missing.append("MCV")

        # I - INR <1.5
        if inr is not None:
            i_score = 1 if inr < 1.5 else 0
            score_details["I_INR"] = {
                "value": inr,
                "criterion": "<1.5",
                "points": i_score
            }
            total_score += i_score
        else:
            missing.append("INR")

        # C - Creatinine <2.0 mg/dL
        if creatinine is not None:
            c1_score = 1 if creatinine < 2.0 else 0
            score_details["C_Creatinine"] = {
                "value": creatinine,
                "unit": "mg/dL",
                "criterion": "<2.0 mg/dL",
                "points": c1_score
            }
            total_score += c1_score
        else:
            missing.append("Creatinine")

        # C - Constitution (transplant) (ABSENCE = +1)
        c2_score = 0 if transplant_history else 1
        score_details["C_Transplant"] = {
            "value": transplant_history,
            "criterion": "History of solid-organ/stem-cell transplant (absence = +1)",
            "points": c2_score
        }
        total_score += c2_score

        # --- Determine risk category ---
        if total_score <= 4:
            risk_category = "Low"
        elif total_score == 5:
            risk_category = "Intermediate"
        else:
            risk_category = "High"

        # --- Output ---
        output = {
            "patient_id": patient_id,
            "calculator": "PLASMIC Score for TTP",
            "plasmic_score": total_score,
            "risk_category": risk_category,
            "score_breakdown": score_details,
            "missing_data": missing if missing else None,
            "interpretation": {
                "Low (0-4)": "Low probability of severe ADAMTS13 deficiency. Consider alternative diagnoses (e.g., DIC, HIT, HUS). Plasma exchange unlikely needed.",
                "Intermediate (5)": "Moderate probability. Send ADAMTS13 testing, maintain close observation, obtain expert consultation, consider plasma exchange if no other cause identified.",
                "High (6-7)": "High probability of severe ADAMTS13 deficiency. Send for ADAMTS13 testing, obtain expert consultation, initiate immediate plasma exchange."
            }
        }

        print(json.dumps(output, indent=2))
        return output

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate PLASMIC Score for TTP")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(calculate_plasmic(args.patient_id))


if __name__ == "__main__":
    main()
