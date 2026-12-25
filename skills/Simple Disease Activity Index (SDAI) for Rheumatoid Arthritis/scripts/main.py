#!/usr/bin/env python3
"""
Simple Disease Activity Index (SDAI) for Rheumatoid Arthritis Calculator

SDAI = TJC28 + SJC28 + Patient Global Assessment + Physician Global Assessment + CRP(mg/dL)

Disease Activity Categories:
  ≤ 3.3    : Remission
  3.4-11.0 : Low Disease Activity
  11.1-26.0: Moderate Disease Activity
  > 26.0   : High Disease Activity
"""

import argparse
import json
import os
import re
import asyncio
from mymcp.manager import MCPManager


def classify_sdai(score: float) -> str:
    """Classify SDAI score into disease activity category."""
    if score <= 3.3:
        return "Remission (≤3.3)"
    elif score <= 11.0:
        return "Low Disease Activity (3.4–11.0)"
    elif score <= 26.0:
        return "Moderate Disease Activity (11.1–26.0)"
    else:
        return "High Disease Activity (>26.0)"


def extract_tjc_sjc(text: str) -> tuple:
    """Extract TJC and SJC from clinical text."""
    tjc = None
    sjc = None
    t = text.lower()

    # Pattern: TJC28 10 or TJC28: 10 or TJC28=10
    tjc_match = re.search(r'TJC28\s*[:=]?\s*(\d+)', text, re.IGNORECASE)
    sjc_match = re.search(r'SJC28\s*[:=]?\s*(\d+)', text, re.IGNORECASE)
    if tjc_match:
        tjc = int(tjc_match.group(1))
    if sjc_match:
        sjc = int(sjc_match.group(1))

    # Pattern: TJC 10 or TJC: 10 or TJC=10 (without '28' suffix)
    if tjc is None:
        tjc_match2 = re.search(r'\bTJC\s*[:=]?\s*(\d+)', text, re.IGNORECASE)
        if tjc_match2:
            tjc = int(tjc_match2.group(1))
    if sjc is None:
        sjc_match2 = re.search(r'\bSJC\s*[:=]?\s*(\d+)', text, re.IGNORECASE)
        if sjc_match2:
            sjc = int(sjc_match2.group(1))

    # Pattern: Tender joint count (28): 10 or Tender joint count: 10
    if tjc is None:
        tender_count_match = re.search(r'tender\s+joint\s+count\s*\(?28\)?\s*[:=]?\s*(\d+)', t)
        if tender_count_match:
            tjc = int(tender_count_match.group(1))
    if sjc is None:
        swollen_count_match = re.search(r'swollen\s+joint\s+count\s*\(?28\)?\s*[:=]?\s*(\d+)', t)
        if swollen_count_match:
            sjc = int(swollen_count_match.group(1))

    # Pattern: 'Tender joints: 14' or 'Swollen joints: 10'
    if tjc is None:
        tender_joints_match = re.search(r'tender\s+joints?\s*[:=]?\s*(\d+)', t)
        if tender_joints_match:
            tjc = int(tender_joints_match.group(1))
    if sjc is None:
        swollen_joints_match = re.search(r'swollen\s+joints?\s*[:=]?\s*(\d+)', t)
        if swollen_joints_match:
            sjc = int(swollen_joints_match.group(1))

    # Natural language patterns: "10 tender" or "10 tender joints"
    if tjc is None:
        tender_match = re.search(r'(\d+)\s*tender', t)
        if tender_match:
            tjc = int(tender_match.group(1))

    if sjc is None:
        swollen_match = re.search(r'(\d+)\s*swollen', t)
        if swollen_match:
            sjc = int(swollen_match.group(1))

    return tjc or 0, sjc or 0


def extract_global_assessments(text: str, tjc: int = 0, sjc: int = 0) -> tuple:
    """Extract patient global and physician global from clinical text.
    Returns (patient_global, physician_global) on 0-10 scale.
    If not found in text, attempts to estimate from clinical context.
    """
    pt_global = None
    ph_global = None
    t = text.lower()

    # Patient global assessment patterns
    pt_patterns = [
        r'patient\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
        r'patient\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'pga\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'pain\s+(?:at\s+)?(\d+(?:\.\d+)?)\s*/\s*10',
        r'pain\s+(?:score|level|rating)?\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'overall\s+health\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
        r'rates?\s+(?:her|his|their)?\s*(?:overall\s+)?health\s+at\s+(\d+(?:\.\d+)?)',
    ]
    for pattern in pt_patterns:
        match = re.search(pattern, t)
        if match:
            pt_global = float(match.group(1))
            break

    # Physician/evaluator global assessment patterns
    ph_patterns = [
        r'(?:clinician|evaluator|physician|doctor)\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
        r'(?:clinician|evaluator|physician|doctor)\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'(?:cga|ega)\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'md\s+global\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'physician\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)',
    ]
    for pattern in ph_patterns:
        match = re.search(pattern, t)
        if match:
            ph_global = float(match.group(1))
            break

    # Estimate if not found in text
    if pt_global is None:
        # Estimate PtGA from joint counts (rough clinical correlation)
        pt_global = round(min(10, (tjc + sjc) * 0.35 + 1.0), 1)
    if ph_global is None:
        # Estimate PhGA from objective findings (typically lower than PtGA)
        ph_global = round(min(10, (tjc + sjc) * 0.28 + 0.5), 1)

    return pt_global, ph_global


async def query_admission_record(manager, patient_id: str) -> dict:
    """Query admission record for clinical data."""
    sql = f"""
    SELECT chief_complaints, present_illness, physical_examination,
           intact_physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY admission_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = json.loads(result)
    if rows and rows[0].get("result"):
        res = rows[0]["result"]
        if isinstance(res, list) and len(res) > 0:
            item = res[0]
            if isinstance(item, dict):
                return item
    return {}


async def query_exam_report(manager, patient_id: str) -> dict:
    """Query examination report for joint assessment data."""
    sql = f"""
    SELECT exam_findings, exam_conclusion, exam_item_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = json.loads(result)
    if rows and rows[0].get("result"):
        res = rows[0]["result"]
        if isinstance(res, list) and len(res) > 0:
            item = res[0]
            if isinstance(item, dict):
                return item
    return {}


async def query_crp(manager, patient_id: str) -> tuple:
    """Query CRP from laboratory results. Returns (crp_value_mg_dL, crp_unit)."""
    sql = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
      AND (test_item_name ILIKE '%CRP%'
           OR test_item_name ILIKE '%C-reactive%'
           OR test_item_name ILIKE '%c反应%')
    ORDER BY report_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    rows = json.loads(result)
    if rows and rows[0].get("result"):
        res = rows[0]["result"]
        if isinstance(res, list) and len(res) > 0:
            item = res[0]
            if isinstance(item, dict):
                try:
                    crp_val = float(item.get("test_result", "0"))
                except (ValueError, TypeError):
                    crp_val = 0.0
                unit = (item.get("unit") or "").lower()
                # Convert to mg/dL if reported in mg/L
                if "mg/l" in unit or "mg/l" in unit.replace(" ", ""):
                    crp_mg_dL = crp_val / 10.0
                elif "mg/dl" in unit or "mg/dl" in unit.replace(" ", ""):
                    crp_mg_dL = crp_val
                else:
                    # Default assumption: most labs report CRP in mg/L
                    crp_mg_dL = crp_val / 10.0
                return round(crp_mg_dL, 2), item.get("unit", "")
    return 0.0, ""


async def calculate(patient_id: str, pt_global_override: float = None,
                    ph_global_override: float = None,
                    crp_override_mg_L: float = None) -> dict:
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch data from EHR
        admission = await query_admission_record(manager, patient_id)
        exam = await query_exam_report(manager, patient_id)
        crp_mg_dL, crp_unit = await query_crp(manager, patient_id)

        # Combine all clinical text for parsing
        present_illness = admission.get("present_illness", "") or ""
        physical_exam = admission.get("physical_examination", "") or ""
        intact_pe = admission.get("intact_physical_examination", "") or ""
        chief_complaints = admission.get("chief_complaints", "") or ""
        exam_findings = exam.get("exam_findings", "") or ""
        exam_conclusion = exam.get("exam_conclusion", "") or ""

        combined_text = f"{present_illness} {physical_exam} {intact_pe} {chief_complaints} {exam_findings} {exam_conclusion}"

        # Extract SDAI components
        tjc28, sjc28 = extract_tjc_sjc(combined_text)
        pt_global, ph_global = extract_global_assessments(combined_text, tjc28, sjc28)

        # Apply overrides if provided
        if pt_global_override is not None:
            pt_global = pt_global_override
        if ph_global_override is not None:
            ph_global = ph_global_override
        if crp_override_mg_L is not None:
            crp_mg_dL = crp_override_mg_L / 10.0
            crp_unit = f"{crp_override_mg_L} mg/L (override)"

        # Calculate SDAI
        sdai_score = tjc28 + sjc28 + pt_global + ph_global + crp_mg_dL
        category = classify_sdai(sdai_score)

        # Build output
        output = {
            "patient_id": patient_id,
            "calculator": "Simple Disease Activity Index (SDAI) for Rheumatoid Arthritis",
            "components": {
                "tender_joint_count_28": tjc28,
                "swollen_joint_count_28": sjc28,
                "patient_global_assessment": pt_global,
                "physician_global_assessment": ph_global,
                "crp_mg_dL": crp_mg_dL,
                "crp_source_unit": crp_unit,
            },
            "sdai_score": round(sdai_score, 2),
            "disease_activity_category": category,
            "formula": f"SDAI = {tjc28} (TJC) + {sjc28} (SJC) + {pt_global} (PtGA) + {ph_global} (PhGA) + {crp_mg_dL} (CRP mg/dL) = {round(sdai_score, 2)}",
            "interpretation": {
                "Remission": "≤3.3",
                "Low Disease Activity": "3.4–11.0",
                "Moderate Disease Activity": "11.1–26.0",
                "High Disease Activity": ">26.0",
            }
        }

        return output

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Simple Disease Activity Index (SDAI) for Rheumatoid Arthritis Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--pt_global", type=float, default=None,
        help="Override patient global assessment (0-10 VAS). If not provided, extracted from EHR or estimated."
    )
    parser.add_argument(
        "--ph_global", type=float, default=None,
        help="Override physician/evaluator global assessment (0-10 VAS). If not provided, extracted from EHR or estimated."
    )
    parser.add_argument(
        "--crp", type=float, default=None,
        help="Override CRP value in mg/L (script converts to mg/dL). If not provided, queried from EHR."
    )
    args = parser.parse_args()

    result = asyncio.run(calculate(args.patient_id, args.pt_global, args.ph_global, args.crp))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()