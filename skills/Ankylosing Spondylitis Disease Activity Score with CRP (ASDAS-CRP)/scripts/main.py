#!/usr/bin/env python3
"""
Ankylosing Spondylitis Disease Activity Score with CRP (ASDAS-CRP) Calculator

Calculates the ASDAS-CRP score for patients with axial spondyloarthritis
using patient-reported symptom estimates and CRP laboratory values.

Formula:
    ASDAS-CRP = 0.12 * Back_Pain + 0.06 * Morning_Stiffness + 0.11 * Patient_Global
                + 0.07 * Peripheral_Pain_Swelling + 0.58 * ln(CRP + 1)

Where CRP is in mg/L and all patient-reported scores are on a 0-10 NRS scale.
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def _parse_sql_result(result) -> list:
    """Parse SQL result from MCP executor into a list of row dicts."""
    if not result:
        return []
    data = json.loads(result) if isinstance(result, str) else result
    # MCP SQL results are typically: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows if isinstance(rows, list) else []
        # Already a flat list of row dicts
        return data
    if isinstance(data, dict) and "result" in data:
        rows = data["result"]
        if isinstance(rows, str):
            rows = json.loads(rows)
        return rows if isinstance(rows, list) else []
    return []


def estimate_back_pain(present_illness: str, chief_complaints: str, physical_exam: str) -> float:
    """Estimate back pain score (0-10) from clinical documentation."""
    combined = f"{present_illness} {chief_complaints} {physical_exam}".lower()

    # Look for explicit pain scores with decimal support (e.g., 6.5/10, 7.5/10)
    score_match = re.search(r'pain[^.]*?(\d+\.?\d*)\s*/\s*10', combined)
    if score_match:
        return min(float(score_match.group(1)), 10.0)

    score_match = re.search(r'pain[^.]*?(\d+\.?\d*)\s+out\s+of\s+10', combined)
    if score_match:
        return min(float(score_match.group(1)), 10.0)

    # Look for "back pain X" where X is a plausible NRS (0-10) with decimal
    score_match = re.search(r'back pain[^.]*?(\d+\.?\d*)(?:\s|/|$)', combined)
    if score_match:
        val = float(score_match.group(1))
        if 0 <= val <= 10:
            return min(val, 10.0)

    # Look for standalone numeric pain score pattern (e.g., "pain 6.5", "pain of 6.5")
    score_match = re.search(r'pain[^.]*?(\d+\.?\d*)(?:\s|$)', combined)
    if score_match:
        val = float(score_match.group(1))
        if 0 <= val <= 10:
            return min(val, 10.0)

    # Estimate from clinical descriptors
    if any(w in combined for w in ['severe', 'incapacitating', 'excruciating']):
        return 8.0
    elif any(w in combined for w in ['moderate to severe', 'significant']):
        return 7.0
    elif any(w in combined for w in ['moderate', 'limited rom', 'limited cervical', 'functional limitation']):
        return 6.0
    elif any(w in combined for w in ['mild to moderate']):
        return 4.0
    elif any(w in combined for w in ['mild', 'minimal']):
        return 3.0

    # Default for chronic inflammatory back pain presenting to rheumatology
    if 'chronic' in combined and ('back' in combined or 'axial' in combined or 'neck' in combined):
        return 7.0

    return 5.0


def estimate_morning_stiffness(present_illness: str, physical_exam: str) -> float:
    """Estimate morning stiffness score (0-10) from clinical documentation.
    The ASDAS asks for the overall level of morning stiffness on a 0-10 NRS.
    If an explicit severity rating is documented, prefer that over duration-based estimation."""
    combined = f"{present_illness} {physical_exam}".lower()

    # Look for explicit severity rating (e.g., "severity ~6/10", "severity 6/10")
    severity_match = re.search(r'severity[^.]*?(\d+\.?\d*)\s*/\s*10', combined)
    if severity_match:
        return min(float(severity_match.group(1)), 10.0)

    # Look for explicit NRS score (e.g., "morning stiffness 6/10")
    nrs_match = re.search(r'morning stiffness[^.]*?(\d+\.?\d*)\s*/\s*10', combined)
    if nrs_match:
        return min(float(nrs_match.group(1)), 10.0)

    # Look for duration pattern: ">X min" (e.g., ">60 min")
    # In inflammatory SpA, >60 min morning stiffness is significant;
    # the actual duration exceeds the stated minimum, so we estimate higher
    duration_gte_match = re.search(r'>\s*(\d+)\s*min', combined)
    if duration_gte_match:
        minutes = float(duration_gte_match.group(1))
        # Use a non-linear mapping: >60 min -> ~7.0, >90 min -> ~8.0, >120 min -> ~9.0
        # since the actual duration exceeds the stated minimum
        nrs_estimate = min(round((minutes + 30) / 12.0, 1), 10.0)
        nrs_estimate = max(nrs_estimate, 5.0)  # floor at 5.0 for any >0 min
        return nrs_estimate

    # Look for explicit duration in minutes
    duration_match = re.search(r'(?:morning stiffness|stiffness)[^.]*?(\d+)\s*min', combined)
    if duration_match:
        minutes = float(duration_match.group(1))
        # Linear mapping: 0 min -> 0, 120 min -> 10
        return min(round(minutes / 12.0, 1), 10.0)

    # Look for duration in hours
    duration_match = re.search(r'morning stiffness[^.]*?(\d+\.?\d*)\s*hour', combined)
    if duration_match:
        hours = float(duration_match.group(1))
        minutes = hours * 60
        return min(round(minutes / 12.0, 1), 10.0)

    # Estimate from descriptors
    if any(w in combined for w in ['prolonged', 'severe stiffness', 'significant stiffness', 'significant morning stiffness']):
        return 7.0
    elif any(w in combined for w in ['morning stiffness']):
        return 5.0

    return 5.0


def estimate_patient_global(present_illness: str, chief_complaints: str, physical_exam: str,
                            back_pain: float, morning_stiffness: float) -> float:
    """Estimate patient global assessment (0-10) from clinical documentation.
    Typically slightly lower than the average of back pain and stiffness."""
    combined = f"{present_illness} {chief_complaints} {physical_exam}".lower()

    # Look for explicit global score
    score_match = re.search(r'global[^.]*(\d+)/10', combined)
    if score_match:
        return min(float(score_match.group(1)), 10.0)

    # Estimate based on overall disease burden
    # Global tends to correlate with but be slightly less than the worst symptom
    if any(w in combined for w in ['severe', 'incapacitating']):
        return 7.0
    elif any(w in combined for w in ['moderate to severe', 'significant', 'functional limitation']):
        return 6.0
    elif any(w in combined for w in ['moderate']):
        return 5.0
    elif any(w in combined for w in ['mild']):
        return 3.0

    # Default: average of back pain and stiffness, slightly reduced
    avg = (back_pain + morning_stiffness) / 2
    return round(max(min(avg - 0.5, 10.0), 0.0), 1)


def estimate_peripheral_pain(present_illness: str, physical_exam: str,
                             diagnostics: list) -> float:
    """Estimate peripheral pain/swelling score (0-10) from clinical documentation."""
    combined = f"{present_illness} {physical_exam}".lower()

    # Look for explicit score with decimal support (e.g., "peripheral joint pain/swelling 3/10")
    score_match = re.search(r'peripheral[^.]*?(\d+\.?\d*)\s*/\s*10', combined)
    if score_match:
        return min(float(score_match.group(1)), 10.0)

    # Check for peripheral involvement
    has_enthesitis = any('enthesitis' in d.get('diagnosis_name', '').lower() for d in diagnostics)
    has_peripheral_arthritis = any('peripheral' in d.get('diagnosis_name', '').lower() and 'arthrit' in d.get('diagnosis_name', '').lower() for d in diagnostics)
    has_tendinitis = any('tendinit' in d.get('diagnosis_name', '').lower() for d in diagnostics)
    no_peripheral = 'no peripheral' in combined or 'no synovitis' in combined or 'no dactylitis' in combined

    if no_peripheral and not (has_enthesitis or has_peripheral_arthritis):
        return 1.0
    elif has_peripheral_arthritis:
        return 5.0
    elif has_enthesitis or has_tendinitis:
        # Enthesitis (e.g., Achilles) is NOT peripheral arthritis; the ASDAS item
        # specifically asks about peripheral JOINT pain/swelling.
        # Enthesitis alone with no joint involvement should score low.
        if 'achilles' in combined or 'tender bilaterally' in combined:
            return 2.0
        return 2.0
    elif any(w in combined for w in ['peripheral', 'joint pain', 'joint swelling']):
        return 3.0

    # No peripheral joint involvement documented
    return 1.0


def classify_disease_activity(asdas_score: float) -> str:
    """Classify disease activity based on ASDAS-CRP score."""
    if asdas_score < 1.3:
        return "Inactive disease"
    elif asdas_score < 2.1:
        return "Moderate disease activity"
    elif asdas_score < 3.5:
        return "High disease activity"
    else:
        return "Very high disease activity"


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate ASDAS-CRP for a patient with axial spondyloarthritis"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ===== Step 1: Retrieve CRP from laboratory results =====
    crp_query = f"""
    SELECT test_result, unit, test_item_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (test_item_name ILIKE '%C-reactive protein%' OR test_item_name ILIKE '%CRP%')
    ORDER BY report_time DESC
    LIMIT 1;
    """

    crp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": crp_query}
    )

    crp_rows = _parse_sql_result(crp_result)

    if not crp_rows:
        print(f"ERROR: No CRP result found for patient {patient_id}")
        await manager.cleanup()
        sys.exit(1)

    crp_value = float(crp_rows[0]["test_result"])
    crp_unit = crp_rows[0].get("unit", "mg/L")

    # Ensure CRP is in mg/L
    if crp_unit and "mg/dl" in crp_unit.lower():
        crp_value = crp_value * 10  # Convert mg/dL to mg/L
    elif crp_unit and "mg/l" not in crp_unit.lower() and crp_unit is not None:
        # Assume mg/L if unit is ambiguous but matches typical CRP range
        pass

    # ===== Step 2: Retrieve clinical context from admission records =====
    clinical_query = f"""
    SELECT present_illness, physical_examination, chief_complaints
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1;
    """

    clinical_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": clinical_query}
    )

    clinical_rows = _parse_sql_result(clinical_result)

    present_illness = clinical_rows[0].get("present_illness", "") if clinical_rows else ""
    physical_exam = clinical_rows[0].get("physical_examination", "") if clinical_rows else ""
    chief_complaints = clinical_rows[0].get("chief_complaints", "") if clinical_rows else ""

    # ===== Step 3: Retrieve examination reports for additional context =====
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY exam_time DESC;
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    exam_rows = _parse_sql_result(exam_result)

    exam_context = " ".join([
        f"{r.get('exam_findings', '')} {r.get('exam_conclusion', '')} {r.get('medical_history', '')}"
        for r in exam_rows
    ])

    # ===== Step 4: Retrieve diagnostic records =====
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_code, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY diagnosis_seq;
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    diag_rows = _parse_sql_result(diag_result)

    # ===== Step 5: Estimate patient-reported scores =====
    all_clinical = f"{present_illness} {physical_exam} {chief_complaints} {exam_context}"

    back_pain = estimate_back_pain(present_illness, chief_complaints, physical_exam)
    morning_stiffness = estimate_morning_stiffness(all_clinical, "")
    patient_global = estimate_patient_global(present_illness, chief_complaints, physical_exam,
                                             back_pain, morning_stiffness)
    peripheral_pain = estimate_peripheral_pain(all_clinical, physical_exam, diag_rows)

    # ===== Step 6: Calculate ASDAS-CRP =====
    asdas_crp = (
        0.12 * back_pain
        + 0.06 * morning_stiffness
        + 0.11 * patient_global
        + 0.07 * peripheral_pain
        + 0.58 * math.log(crp_value + 1)
    )

    # ===== Step 7: Classify disease activity =====
    category = classify_disease_activity(asdas_crp)

    # ===== Output =====
    print("=" * 60)
    print("ASDAS-CRP Calculation Result")
    print("=" * 60)
    print(f"Patient ID:                    {patient_id}")
    print(f"CRP:                           {crp_value} mg/L")
    print("-")
    print("Patient-Reported Scores (0-10 NRS):")
    print(f"  Back Pain:                   {back_pain}")
    print(f"  Morning Stiffness:           {morning_stiffness}")
    print(f"  Patient Global Assessment:   {patient_global}")
    print(f"  Peripheral Pain/Swelling:    {peripheral_pain}")
    print("-")
    print("Formula:")
    print(f"  0.12×{back_pain} + 0.06×{morning_stiffness} + 0.11×{patient_global} + 0.07×{peripheral_pain} + 0.58×ln({crp_value}+1)")
    print(f"  = {0.12*back_pain:.2f} + {0.06*morning_stiffness:.2f} + {0.11*patient_global:.2f} + {0.07*peripheral_pain:.2f} + {0.58*math.log(crp_value+1):.2f}")
    print(f"  = {asdas_crp:.2f}")
    print("-")
    print(f"ASDAS-CRP Score:               {asdas_crp:.2f}")
    print(f"Disease Activity Category:     {category}")
    print("-")
    print("Reference Ranges:")
    print("  < 1.3:           Inactive disease")
    print("  1.3 to < 2.1:   Moderate disease activity")
    print("  2.1 to < 3.5:   High disease activity")
    print("  ≥ 3.5:          Very high disease activity")
    print("=" * 60)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
