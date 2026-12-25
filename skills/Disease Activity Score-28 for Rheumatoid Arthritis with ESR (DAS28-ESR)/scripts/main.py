#!/usr/bin/env python3
"""
Disease Activity Score-28 for Rheumatoid Arthritis with ESR (DAS28-ESR) Calculator

DAS28-ESR = 0.56 × √(TJC28) + 0.28 × √(SJC28) + 0.70 × ln(ESR) + 0.014 × PGA(mm)

Disease Activity Categories:
  < 2.6   : Remission
  2.6-3.2 : Low Disease Activity
  3.2-5.1 : Moderate Disease Activity
  > 5.1   : High Disease Activity
"""

import argparse
import json
import math
import os
import re
import asyncio
from mymcp.manager import MCPManager


def classify_das28(score: float) -> str:
    """Classify DAS28-ESR score into disease activity category."""
    if score < 2.6:
        return "Remission (<2.6)"
    elif score <= 3.2:
        return "Low Disease Activity (2.6–3.2)"
    elif score <= 5.1:
        return "Moderate Disease Activity (3.2–5.1)"
    else:
        return "High Disease Activity (>5.1)"


def extract_tjc_sjc(text: str) -> tuple:
    """Extract TJC28 and SJC28 from clinical text."""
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

    # Natural language patterns: "10 tender" or "10 swollen"
    if tjc is None:
        tender_match = re.search(r'(\d+)\s*tender', t)
        if tender_match:
            tjc = int(tender_match.group(1))
    if sjc is None:
        swollen_match = re.search(r'(\d+)\s*swollen', t)
        if swollen_match:
            sjc = int(swollen_match.group(1))

    return tjc or 0, sjc or 0


def extract_patient_global(text: str, scale: str = '0-100') -> float:
    """Extract patient global assessment from clinical text.
    
    Args:
        text: Clinical text to search
        scale: Expected scale - '0-100' for mm VAS or '0-10' for numeric rating
    
    Returns:
        PGA value on 0-100 mm scale
    """
    t = text.lower()
    pga = None

    # Pattern: PGA on 0-100 scale
    pga_patterns_100 = [
        r'patient\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:mm|/\s*100)',
        r'pga\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:mm|/\s*100)',
        r'patient\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*on\s*0.?100',
    ]
    for pattern in pga_patterns_100:
        match = re.search(pattern, t)
        if match:
            pga = float(match.group(1))
            break

    # Pattern: PGA on 0-10 scale (convert to 0-100)
    if pga is None:
        pga_patterns_10 = [
            r'patient\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
            r'overall\s+health\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
            r'rates?\s+(?:her|his|their)?\s*(?:overall\s+)?health\s+at\s+(\d+(?:\.\d+)?)',
            r'health\s+(?:assessment|rating|score)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
            r'pga\s*[:=]?\s*(\d+(?:\.\d+)?)\s*/\s*10',
        ]
        for pattern in pga_patterns_10:
            match = re.search(pattern, t)
            if match:
                pga = float(match.group(1)) * 10  # Convert 0-10 to 0-100
                break

    # Generic PGA without explicit scale
    if pga is None:
        pga_patterns_generic = [
            r'patient\s+global\s*(?:assessment)?\s*[:=]?\s*(\d+(?:\.\d+)?)',
            r'pga\s*[:=]?\s*(\d+(?:\.\d+)?)',
        ]
        for pattern in pga_patterns_generic:
            match = re.search(pattern, t)
            if match:
                val = float(match.group(1))
                # Heuristic: if <=10, assume 0-10 scale; if >10, assume 0-100
                if val <= 10:
                    pga = val * 10
                else:
                    pga = val
                break

    return pga


async def query_esr(manager, patient_id: str) -> float:
    """Query ESR from laboratory results."""
    sql = f"""
    SELECT test_result
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
      AND (test_item_name ILIKE '%ESR%'
           OR test_item_name ILIKE '%erythrocyte sedimentation%'
           OR test_item_name ILIKE '%sedimentation rate%')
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
                    return float(item["test_result"])
                except (ValueError, TypeError, KeyError):
                    pass
    return None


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


async def calculate(patient_id: str, pga_override: float = None) -> dict:
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch data from EHR
        admission = await query_admission_record(manager, patient_id)
        exam = await query_exam_report(manager, patient_id)
        esr = await query_esr(manager, patient_id)

        # Combine all clinical text for parsing joint counts and PGA
        present_illness = admission.get("present_illness", "") or ""
        physical_exam = admission.get("physical_examination", "") or ""
        intact_pe = admission.get("intact_physical_examination", "") or ""
        chief_complaints = admission.get("chief_complaints", "") or ""
        exam_findings = exam.get("exam_findings", "") or ""
        exam_conclusion = exam.get("exam_conclusion", "") or ""

        combined_text = f"{present_illness} {physical_exam} {intact_pe} {chief_complaints} {exam_findings} {exam_conclusion}"

        # Extract TJC28 and SJC28
        tjc28, sjc28 = extract_tjc_sjc(combined_text)

        # Extract PGA (0-100 mm VAS)
        pga_mm = extract_patient_global(combined_text, scale='0-100')

        # Apply override if provided (0-10 scale → convert to 0-100)
        if pga_override is not None:
            pga_mm = pga_override * 10  # Convert 0-10 to 0-100 mm
        elif pga_mm is None:
            # Estimate PGA from clinical context if not found
            pga_mm = min(100, (tjc28 + sjc28) * 3.5 + 10)

        # Validate ESR
        if esr is None:
            return {
                "error": "ESR value not found in laboratory results",
                "patient_id": patient_id
            }

        # DAS28-ESR formula
        # DAS28-ESR = 0.56 × √(TJC28) + 0.28 × √(SJC28) + 0.70 × ln(ESR) + 0.014 × PGA(mm)
        das28 = (
            0.56 * math.sqrt(tjc28) +
            0.28 * math.sqrt(sjc28) +
            0.70 * math.log(esr) +
            0.014 * pga_mm
        )
        das28 = round(das28, 2)

        category = classify_das28(das28)

        # Build output
        output = {
            "patient_id": patient_id,
            "calculator": "Disease Activity Score-28 for Rheumatoid Arthritis with ESR (DAS28-ESR)",
            "components": {
                "tender_joint_count_28": tjc28,
                "swollen_joint_count_28": sjc28,
                "esr_mm_hr": esr,
                "patient_global_assessment_mm": pga_mm,
                "patient_global_assessment_0_10": round(pga_mm / 10, 1)
            },
            "das28_esr": das28,
            "disease_activity_category": category,
            "formula": f"DAS28-ESR = 0.56×√({tjc28}) + 0.28×√({sjc28}) + 0.70×ln({esr}) + 0.014×{pga_mm} = {das28}",
            "step_by_step": {
                "term1_tjc": f"0.56 × √{tjc28} = 0.56 × {round(math.sqrt(tjc28), 4)} = {round(0.56 * math.sqrt(tjc28), 4)}",
                "term2_sjc": f"0.28 × √{sjc28} = 0.28 × {round(math.sqrt(sjc28), 4)} = {round(0.28 * math.sqrt(sjc28), 4)}",
                "term3_esr": f"0.70 × ln({esr}) = 0.70 × {round(math.log(esr), 4)} = {round(0.70 * math.log(esr), 4)}",
                "term4_pga": f"0.014 × {pga_mm} = {round(0.014 * pga_mm, 4)}"
            },
            "interpretation": {
                "Remission": "<2.6",
                "Low Disease Activity": "2.6–3.2",
                "Moderate Disease Activity": "3.2–5.1",
                "High Disease Activity": ">5.1"
            },
            "clinical_response_criteria": {
                "EULAR_good_response": "DAS28 ≤ 3.2 AND decrease ≥ 1.2 from baseline",
                "EULAR_moderate_response": "DAS28 improvement 0.6–1.2 OR DAS28 ≤ 5.1 with improvement >0.6",
                "EULAR_no_response": "Improvement < 0.6 OR DAS28 > 5.1 with improvement ≤ 0.6"
            }
        }

        return output

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Disease Activity Score-28 for Rheumatoid Arthritis with ESR (DAS28-ESR) Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    parser.add_argument(
        "--pga", type=float, default=None,
        help="Override patient global assessment on 0-10 scale. If not provided, extracted from EHR or estimated."
    )
    args = parser.parse_args()

    result = asyncio.run(calculate(args.patient_id, args.pga))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()