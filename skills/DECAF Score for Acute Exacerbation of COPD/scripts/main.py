#!/usr/bin/env python3
"""
DECAF Score for Acute Exacerbation of COPD

Predicts in-hospital mortality using:
- eMRCD (extended MRC Dyspnea Scale)
- Eosinopenia (eosinophils < 0.05 x10^9/L)
- Consolidation on chest X-ray
- Acidemia (pH < 7.30)
- Atrial fibrillation

Reference: Steer J, et al. Thorax 2012;67(11):970-976.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_rows(result) -> list:
    """
    Parse MCP execute() result into a list of row dicts.
    Handles various nested formats returned by postgres_executor.
    """
    if result is None:
        return []

    # If already a list of dicts with column keys
    if isinstance(result, list) and len(result) > 0:
        if isinstance(result[0], dict):
            # Check if it's the SQL wrapper format [{"sql_id": 0, "result": [...]}]
            if "result" in result[0]:
                inner = result[0]["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    if "No results returned" in inner:
                        return []
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            return parsed
                    except json.JSONDecodeError:
                        pass
            # Otherwise it's already row dicts
            return result
        return []

    # If list with single element that's a string (empty result message)
    if isinstance(result, list) and len(result) == 0:
        return []

    # If dict, try common wrapper formats
    if isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, str) and "No results returned" in inner:
                return []
            return parse_mcp_rows(inner)
        # Might be a single row dict
        # Check if it looks like a data row (has typical column names)
        typical_cols = {"diagnosis_name", "test_item_name", "exam_item_name",
                       "exam_findings", "exam_conclusion", "test_result"}
        if typical_cols & set(result.keys()):
            return [result]
        return []

    # If string, try JSON parse
    if isinstance(result, str):
        if "No results returned" in result:
            return []
        try:
            parsed = json.loads(result)
            return parse_mcp_rows(parsed)
        except json.JSONDecodeError:
            return []

    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all DECAF-relevant data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # --- 1. Eosinophils and pH from laboratory_result ---
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
              AND (
                test_item_name ILIKE '%eosinoph%'
                OR test_item_name = 'pH'
              )
            ORDER BY report_time DESC NULLS LAST
            """
        },
    )
    lab_rows = parse_mcp_rows(lab_result)
    for row in lab_rows:
        item = (row.get("test_item_name") or "").lower()
        val_str = row.get("test_result", "")
        if "eosinoph" in item and "eosinophils" not in data:
            try:
                m = re.match(r"([0-9]*\.?[0-9]+)", str(val_str).strip())
                if m:
                    data["eosinophils"] = float(m.group(1))
            except (ValueError, TypeError):
                pass
        elif item.strip() == "ph" and "ph" not in data:
            try:
                m = re.match(r"([0-9]*\.?[0-9]+)", str(val_str).strip())
                if m:
                    v = float(m.group(1))
                    if 6.8 <= v <= 7.8:
                        data["ph"] = v
            except (ValueError, TypeError):
                pass

    # --- 2. Chest imaging for consolidation ---
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
              AND (
                exam_item_name ILIKE '%chest%'
                OR exam_item_name ILIKE '%x-ray%'
                OR exam_item_name ILIKE '%radiograph%'
              )
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5
            """
        },
    )
    exam_rows = parse_mcp_rows(exam_result)
    consolidation = False
    for row in exam_rows:
        findings = (row.get("exam_findings") or "").lower()
        conclusion = (row.get("exam_conclusion") or "").lower()
        combined = findings + " " + conclusion
        if re.search(r"consolidat", combined):
            if not re.search(r"no.{0,20}consolidat", combined) and \
               not re.search(r"without.{0,20}consolidat", combined):
                consolidation = True
                break
    data["consolidation"] = consolidation

    # --- 3. Atrial fibrillation from diagnostic_record ---
    af_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
              AND (
                diagnosis_name ILIKE '%atrial fibrillat%'
                OR diagnosis_name ILIKE '%atrial fib%'
                OR diagnosis_name ILIKE '%a. fib%'
                OR diagnosis_name ILIKE '%a-fib%'
              )
            """
        },
    )
    af_rows = parse_mcp_rows(af_result)
    data["atrial_fibrillation"] = len(af_rows) > 0

    # --- 4. ECG reports for AF ---
    ecg_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
              AND (
                exam_item_name ILIKE '%ECG%'
                OR exam_item_name ILIKE '%EKG%'
                OR exam_item_name ILIKE '%electrocardi%'
              )
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5
            """
        },
    )
    ecg_rows = parse_mcp_rows(ecg_result)
    for row in ecg_rows:
        findings = (row.get("exam_findings") or "").lower()
        conclusion = (row.get("exam_conclusion") or "").lower()
        combined = findings + " " + conclusion
        if re.search(r"atrial fibrillat", combined) or re.search(r"\bAF\b", combined):
            data["atrial_fibrillation"] = True
            break

    # --- 5. Admission record for dyspnea / functional status ---
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
            LIMIT 1
            """
        },
    )
    admit_rows = parse_mcp_rows(admit_result)
    if admit_rows:
        row = admit_rows[0]
        data["chief_complaints"] = row.get("chief_complaints", "")
        data["present_illness"] = row.get("present_illness", "")
        data["past_medical_history"] = row.get("past_medical_history", "")
        data["physical_examination"] = row.get("physical_examination", "")

    await manager.cleanup()
    return data


def infer_emrcd(data: dict) -> str:
    """
    Infer extended MRC Dyspnea Scale grade from clinical text.

    eMRCD scoring:
    - 1-4: Not too dyspneic to leave house (0 points)
    - 5a: Too dyspneic to leave house but independent with washing/dressing (1 point)
    - 5b: Too dyspneic to leave house AND wash/dress (2 points)
    """
    pi = (data.get("present_illness", "") or "").lower()
    pmh = (data.get("past_medical_history", "") or "").lower()
    cc = (data.get("chief_complaints", "") or "").lower()
    pe = (data.get("physical_examination", "") or "").lower()
    combined = pi + " " + pmh + " " + cc + " " + pe

    # Explicit eMRCD / MRC documentation
    m = re.search(r"emrcd\s*(\d+[ab]?)", combined)
    if m:
        return m.group(1)
    m = re.search(r"mrc\s*(\d+)", combined)
    if m:
        val = int(m.group(1))
        if val <= 4:
            return "1-4"
        if val == 5:
            if re.search(r"wash|dress|independent|adl", combined):
                return "5a"
            return "5b"

    # Severe baseline dyspnea keywords
    for kw in ["bedbound", "cannot dress", "cannot wash", "dependent",
               "bedridden", "unable to perform adl"]:
        if kw in combined:
            return "5b"

    # Moderate baseline dyspnea keywords
    moderate_kw = ["housebound", "house-bound", "cannot leave house",
                   "confined to home", "homebound", "home oxygen"]
    has_moderate = any(kw in combined for kw in moderate_kw)
    has_o2 = bool(re.search(r"oxygen|o2|nasal cannula|supplemental", combined))

    if has_moderate:
        return "5a"

    # Only infer 5a if there is EXPLICIT evidence of being housebound
    # FEV1 alone does NOT determine housebound status - eMRCD is about
    # functional limitation (can they leave house on a good day), not spirometry
    if re.search(r"home oxygen|housebound|homebound|confined to home|cannot leave house", combined):
        return "5a"

    return "1-4"


def calculate_decaf(emrcd: str, eosinophils, consolidation: bool,
                    ph, afib: bool) -> dict:
    """
    Calculate the DECAF score.

    Scoring:
      eMRCD 1-4 → 0; 5a → 1; 5b → 2
      Eosinophils <0.05 × 10⁹/L → 1
      Consolidation on CXR → 1
      pH <7.30 → 1
      Atrial fibrillation → 1

    Total 0-6.  Low (0-1), Intermediate (2), High (3-6).
    """
    score = 0
    details = {}

    # eMRCD
    if "5b" in str(emrcd):
        emrcd_pts = 2
    elif "5a" in str(emrcd):
        emrcd_pts = 1
    else:
        emrcd_pts = 0
    score += emrcd_pts
    details["eMRCD"] = {"grade": str(emrcd), "points": emrcd_pts,
                       "reason": f"eMRCD {emrcd} → {emrcd_pts} point(s)"}

    # Eosinopenia
    if eosinophils is not None and eosinophils < 0.05:
        eos_pts = 1
        eos_reason = f"Eosinophils {eosinophils} < 0.05 × 10⁹/L → eosinopenia"
    elif eosinophils is not None:
        eos_pts = 0
        eos_reason = f"Eosinophils {eosinophils} ≥ 0.05 × 10⁹/L → no eosinopenia"
    else:
        eos_pts = 0
        eos_reason = "Eosinophils not available → default 0"
    score += eos_pts
    details["eosinopenia"] = {"points": eos_pts, "reason": eos_reason}

    # Consolidation
    con_pts = 1 if consolidation else 0
    score += con_pts
    details["consolidation"] = {"points": con_pts,
                              "reason": "Consolidation on CXR" if consolidation else "No consolidation on CXR"}

    # Acidemia
    if ph is not None and ph < 7.30:
        ph_pts = 1
        ph_reason = f"pH {ph} < 7.30 → acidemia"
    elif ph is not None:
        ph_pts = 0
        ph_reason = f"pH {ph} ≥ 7.30 → no acidemia"
    else:
        ph_pts = 0
        ph_reason = "pH not available → default 0"
    score += ph_pts
    details["acidemia"] = {"points": ph_pts, "reason": ph_reason}

    # AF
    af_pts = 1 if afib else 0
    score += af_pts
    details["atrial_fibrillation"] = {"points": af_pts,
                                     "reason": "AF present" if afib else "No AF"}

    # Risk category
    if score <= 1:
        risk = "Low"
        mort = "~1.5–2.4% in-hospital mortality"
    elif score == 2:
        risk = "Intermediate"
        mort = "~5.2–5.5% in-hospital mortality"
    else:
        risk = "High"
        mort = "~11.1–24.0% in-hospital mortality"

    return {"decaf_score": score, "risk_category": risk,
            "mortality_estimate": mort, "components": details}


async def main_async(patient_id: str):
    data = await fetch_patient_data(patient_id)
    emrcd = infer_emrcd(data)
    result = calculate_decaf(
        emrcd=emrcd,
        eosinophils=data.get("eosinophils"),
        consolidation=data.get("consolidation", False),
        ph=data.get("ph"),
        afib=data.get("atrial_fibrillation", False),
    )

    output = {"patient_id": patient_id, **result}
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DECAF Score Calculator")
    parser.add_argument("--patient_id", required=True)
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))
