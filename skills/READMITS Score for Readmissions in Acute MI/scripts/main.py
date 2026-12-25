#!/usr/bin/env python3
"""
READMITS Score for Readmissions in Acute MI

Predicts 30-day readmission risk in patients admitted for acute myocardial infarction.

Scoring Components:
  - Renal function: Creatinine >2 mg/dL → +6
  - Elevated BNP (≥50 pg/mL) or NT-proBNP (≥125 pg/mL) → +8
  - Diabetes mellitus history → +4
  - Sex: Female → +2
  - sBP <100 mmHg → +3
  - No timely PCI within 24h → +1

Total range: 0-24
"""

import argparse
import asyncio
import json
import os

from mymcp.manager import MCPManager


def _parse_mcp_result(raw_result):
    """Safely parse MCP tool result into a list of row dicts."""
    try:
        if isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        else:
            parsed = raw_result
        if isinstance(parsed, list) and len(parsed) > 0:
            result = parsed[0].get("result")
            if isinstance(result, list):
                return result
        return []
    except (json.JSONDecodeError, TypeError, IndexError, KeyError):
        return []


def calculate_readmits_score(creatinine, bnp, nt_probnp, has_diabetes, gender, sbp_values, timely_pci):
    """
    Calculate the READMITS Score for Readmissions in Acute MI.

    Scoring:
      - Creatinine >2 mg/dL → +6
      - BNP ≥50 pg/mL or NT-proBNP ≥125 pg/mL → +8
      - Diabetes mellitus → +4
      - Female sex → +2
      - sBP <100 mmHg at any time → +3
      - No timely PCI within 24h → +1
    """
    score = 0
    details = []

    # 1. Renal function: Creatinine >2 mg/dL
    if creatinine is not None and creatinine > 2:
        score += 6
        details.append(f"Creatinine {creatinine} mg/dL >2 → +6")
    else:
        creat_val = f"{creatinine}" if creatinine is not None else "N/A"
        details.append(f"Creatinine {creat_val} mg/dL ≤2 → +0")

    # 2. Elevated BNP or NT-proBNP
    bnp_elevated = (bnp is not None and bnp >= 50)
    nt_probnp_elevated = (nt_probnp is not None and nt_probnp >= 125)
    if bnp_elevated or nt_probnp_elevated:
        score += 8
        if bnp_elevated:
            details.append(f"BNP {bnp} pg/mL ≥50 → +8")
        if nt_probnp_elevated:
            details.append(f"NT-proBNP {nt_probnp} pg/mL ≥125 → +8")
    else:
        bnp_val = f"{bnp}" if bnp is not None else "N/A"
        nt_val = f"{nt_probnp}" if nt_probnp is not None else "N/A"
        details.append(f"BNP {bnp_val} pg/mL / NT-proBNP {nt_val} pg/mL (not elevated) → +0")

    # 3. Diabetes mellitus
    if has_diabetes:
        score += 4
        details.append("Diabetes mellitus present → +4")
    else:
        details.append("Diabetes mellitus absent → +0")

    # 4. Sex
    if gender and gender.lower() == 'female':
        score += 2
        details.append("Female sex → +2")
    else:
        details.append("Male sex → +0")

    # 5. sBP <100 mmHg
    if sbp_values and any(sbp < 100 for sbp in sbp_values):
        score += 3
        min_sbp = min(sbp_values)
        details.append(f"sBP {min_sbp} mmHg <100 at any time → +3")
    else:
        min_sbp = min(sbp_values) if sbp_values else "N/A"
        details.append(f"sBP minimum {min_sbp} mmHg ≥100 → +0")

    # 6. Intervention with timely PCI
    if timely_pci:
        details.append("Timely PCI within 24h → +0")
    else:
        score += 1
        details.append("No timely PCI within 24h → +1")

    # Determine risk category
    if score >= 12:
        risk_category = "High"
    elif score >= 6:
        risk_category = "Intermediate"
    else:
        risk_category = "Low"

    return score, risk_category, details


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ── 1. Query patient_information for gender ────────────────────────
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT gender FROM patient_information
                WHERE patient_id = '{patient_id}' LIMIT 1;
            """
        }
    )
    patient_rows = _parse_mcp_result(patient_result)
    gender = patient_rows[0].get("gender", "") if patient_rows else ""

    # ── 2. Query laboratory_result for creatinine, BNP, NT-proBNP ─────
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    lab_rows = _parse_mcp_result(labs_result)

    creatinine = None
    bnp = None
    nt_probnp = None
    for row in lab_rows:
        item_name = (row.get("test_item_name", "") or "").lower()
        test_result = row.get("test_result")
        try:
            value = float(test_result)
        except (TypeError, ValueError):
            continue
        if "creatinine" in item_name and "clearance" not in item_name:
            creatinine = value
        elif "bnp" in item_name and "nt" not in item_name and "pro" not in item_name:
            bnp = value
        elif "nt-probnp" in item_name or "nt_probnp" in item_name or "probnp" in item_name:
            nt_probnp = value

    # ── 3. Query diagnostic_record for diabetes ───────────────────────
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_code
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    diag_rows = _parse_mcp_result(diag_result)
    has_diabetes = False
    for row in diag_rows:
        diag_name = (row.get("diagnosis_name", "") or "").lower()
        diag_code = (row.get("diagnosis_code", "") or "").upper()
        if "diabetes" in diag_name or diag_code.startswith("E1"):
            has_diabetes = True

    # ── 4. Query vital_signs for systolic BP ──────────────────────────
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT systolic_pressure
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    vital_rows = _parse_mcp_result(vitals_result)
    sbp_values = []
    for row in vital_rows:
        sbp = row.get("systolic_pressure")
        if sbp is not None:
            try:
                sbp_values.append(float(sbp))
            except (TypeError, ValueError):
                pass

    # ── 5. Query examination_report for PCI status ───────────────────
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_type, exam_item_name, exam_conclusion,
                       summary_note, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    exam_rows = _parse_mcp_result(exams_result)
    timely_pci = False
    for row in exam_rows:
        combined_text = " ".join(filter(None, [
            row.get("exam_type", ""),
            row.get("exam_item_name", ""),
            row.get("summary_note", ""),
            row.get("exam_conclusion", ""),
            row.get("intact_exam_report", "")
        ])).lower()
        if "pci" in combined_text or "angioplasty" in combined_text or "stent" in combined_text:
            if any(kw in combined_text for kw in ["timely", "within 90", "primary pci", "timi 3", "successful"]):
                timely_pci = True
            elif any(kw in combined_text for kw in ["pci", "angioplasty", "stent"]):
                timely_pci = True

    await manager.cleanup()

    # ── 6. Calculate READMITS Score ───────────────────────────────────
    score, risk_category, details = calculate_readmits_score(
        creatinine, bnp, nt_probnp, has_diabetes, gender, sbp_values, timely_pci
    )

    # ── 7. Output ─────────────────────────────────────────────────────
    result = {
        "patient_id": patient_id,
        "readmits_score": score,
        "risk_category": risk_category,
        "components": {
            "creatinine_mg_dL": creatinine,
            "BNP_pg_mL": bnp,
            "NT_proBNP_pg_mL": nt_probnp,
            "diabetes": has_diabetes,
            "gender": gender,
            "sBP_minimum": min(sbp_values) if sbp_values else None,
            "timely_PCI": timely_pci,
        },
        "scoring_breakdown": details,
        "interpretation": (
            f"READMITS Score = {score} ({risk_category} risk of 30-day readmission). "
            + (
                "High-risk patients are most likely to benefit from targeted readmission "
                "reduction interventions (transition of care programs, early follow-up, "
                "patient education)."
                if risk_category == "High"
                else (
                    "Consider standard readmission prevention strategies."
                    if risk_category == "Intermediate"
                    else "Standard discharge planning is likely sufficient."
                )
            )
        ),
    }

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate READMITS Score for Readmissions in Acute MI"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
