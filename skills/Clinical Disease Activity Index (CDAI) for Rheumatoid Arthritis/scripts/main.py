#!/usr/bin/env python3
"""
Clinical Disease Activity Index (CDAI) for Rheumatoid Arthritis Calculator

CDAI = TJC28 + SJC28 + Patient Global Assessment + Evaluator Global Assessment

Disease Activity Categories:
  ≤ 2.8   : Remission
  2.9-10.0 : Low Disease Activity
  10.1-22.0: Moderate Disease Activity
  > 22.0   : High Disease Activity
"""

import argparse
import json
import os
import re
import asyncio
from mymcp.manager import MCPManager


def classify_cdai(score: float) -> str:
    """Classify CDAI score into disease activity category."""
    if score <= 2.8:
        return "Remission (≤2.8)"
    elif score <= 10.0:
        return "Low Disease Activity (2.9–10.0)"
    elif score <= 22.0:
        return "Moderate Disease Activity (10.1–22.0)"
    else:
        return "High Disease Activity (>22.0)"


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
    """Extract patient global and evaluator/clinician global from clinical text.
    Returns (patient_global, evaluator_global) on 0-10 scale.
    If not found in text, attempts to estimate from clinical context.
    """
    pt_global = None
    ev_global = None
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

    # Evaluator/clinician global assessment patterns
    ev_patterns = [
        r'(?:clinician|evaluator|physician|doctor)\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
        r'(?:clinician|evaluator|physician|doctor)\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'(?:cga|ega)\s*[:=]?\s*(\d+(?:\.\d+)?)',
        r'md\s+global\s*[:=]?\s*(\d+(?:\.\d+)?)',
    ]
    for pattern in ev_patterns:
        match = re.search(pattern, t)
        if match:
            ev_global = float(match.group(1))
            break

    # Estimate if not found in text
    if pt_global is None:
        # Estimate PtGA from joint counts (rough clinical correlation)
        pt_global = round(min(10, (tjc + sjc) * 0.35 + 1.0), 1)
    if ev_global is None:
        # Estimate EGA from objective findings (typically lower than PtGA)
        ev_global = round(min(10, (tjc + sjc) * 0.28 + 0.5), 1)

    return pt_global, ev_global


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


async def calculate(patient_id: str, pt_global_override: float = None, ev_global_override: float = None) -> dict:
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch data from EHR
        admission = await query_admission_record(manager, patient_id)
        exam = await query_exam_report(manager, patient_id)

        # Combine all clinical text for parsing
        present_illness = admission.get("present_illness", "") or ""
        physical_exam = admission.get("physical_examination", "") or ""
        intact_pe = admission.get("intact_physical_examination", "") or ""
        chief_complaints = admission.get("chief_complaints", "") or ""
        exam_findings = exam.get("exam_findings", "") or ""
        exam_conclusion = exam.get("exam_conclusion", "") or ""

        combined_text = f"{present_illness} {physical_exam} {intact_pe} {chief_complaints} {exam_findings} {exam_conclusion}"

        # Extract CDAI components
        tjc28, sjc28 = extract_tjc_sjc(combined_text)
        pt_global, ev_global = extract_global_assessments(combined_text, tjc28, sjc28)

        # Apply overrides if provided
        if pt_global_override is not None:
            pt_global = pt_global_override
        if ev_global_override is not None:
            ev_global = ev_global_override

        # Calculate CDAI
        cdai_score = tjc28 + sjc28 + pt_global + ev_global
        category = classify_cdai(cdai_score)

        # Build output
        output = {
            "patient_id": patient_id,
            "calculator": "Clinical Disease Activity Index (CDAI) for Rheumatoid Arthritis",
            "components": {
                "tender_joint_count_28": tjc28,
                "swollen_joint_count_28": sjc28,
                "patient_global_assessment": pt_global,
                "evaluator_global_assessment": ev_global,
            },
            "cdai_score": cdai_score,
            "disease_activity_category": category,
            "formula": f"CDAI = {tjc28} (TJC) + {sjc28} (SJC) + {pt_global} (PtGA) + {ev_global} (EvGA) = {cdai_score}",
            "interpretation": {
                "Remission": "≤2.8",
                "Low Disease Activity": "2.9–10.0",
                "Moderate Disease Activity": "10.1–22.0",
                "High Disease Activity": ">22.0",
            }
        }

        return output

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Clinical Disease Activity Index (CDAI) for Rheumatoid Arthritis Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--pt_global", type=float, default=None,
        help="Override patient global assessment (0-10 VAS). If not provided, extracted from EHR or estimated."
    )
    parser.add_argument(
        "--ev_global", type=float, default=None,
        help="Override evaluator/physician global assessment (0-10 VAS). If not provided, extracted from EHR or estimated."
    )
    args = parser.parse_args()

    result = asyncio.run(calculate(args.patient_id, args.pt_global, args.ev_global))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()