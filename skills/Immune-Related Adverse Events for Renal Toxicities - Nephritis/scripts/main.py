#!/usr/bin/env python3
"""
Immune-Related Adverse Events for Renal Toxicities - Nephritis Grading Calculator

Grades the severity of immune-related nephritis based on serum creatinine levels
using CTCAE v5.0 criteria (both baseline-based and ULN-based grading).
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_lab_results(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve creatinine lab results for a patient."""

    query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (
        test_item_name ILIKE '%creatinine%'
        OR test_item_name ILIKE '%BUN%'
        OR test_item_name ILIKE '%eGFR%'
        OR test_item_name ILIKE '%肌酐%'
      )
      AND is_valid = true
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query},
    )

    parsed = json.loads(result) if isinstance(result, str) else result
    # Unwrap MCP result structure: [{'sql_id': 0, 'result': [rows]}]
    if isinstance(parsed, list) and len(parsed) > 0 and 'result' in parsed[0]:
        rows = parsed[0]['result']
    else:
        rows = parsed
    return rows


async def get_baseline_creatinine(manager: MCPManager, patient_id: str) -> float:
    """Attempt to retrieve baseline creatinine from admission records."""

    query = f"""
    SELECT document_content, present_illness, accessory_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY admission_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query},
    )

    parsed = json.loads(result) if isinstance(result, str) else result
    # Unwrap MCP result structure: [{'sql_id': 0, 'result': [rows]}]
    if isinstance(parsed, list) and len(parsed) > 0 and 'result' in parsed[0]:
        rows = parsed[0]['result']
    else:
        rows = parsed

    # Search for baseline creatinine in the document content
    import re
    baseline_pattern = re.compile(r'baseline\s+(?:creatinine\s+)?([0-9]+\.?[0-9]*)\s*mg/dL', re.IGNORECASE)
    creatinine_baseline = re.compile(r'creatinine\s+([0-9]+\.?[0-9]*)\s*mg/dL\s*\(baseline\s+([0-9]+\.?[0-9]*)', re.IGNORECASE)

    for row in rows:
        content = row.get("document_content", "") or ""
        illness = row.get("present_illness", "") or ""
        accessory = row.get("accessory_examination", "") or ""

        full_text = content + " " + illness + " " + accessory

        # Try pattern: creatinine X mg/dL (baseline Y mg/dL)
        match = creatinine_baseline.search(full_text)
        if match:
            return float(match.group(2))

        # Try pattern: baseline creatinine X mg/dL
        match = baseline_pattern.search(full_text)
        if match:
            return float(match.group(1))

    return None


def parse_lab_values(lab_rows: list) -> dict:
    """Parse lab results to extract creatinine with ULN value.
    
    When multiple creatinine values exist with null report times,
    prefer the abnormal-flagged value as the current value, and
    store the lower/normal value as a lab-derived baseline.
    """
    labs = {}
    all_creatinines = []

    for row in lab_rows:
        item_name = row.get("test_item_name", "").upper()
        test_result = row.get("test_result", "")
        normal_high = row.get("normal_high")
        abnormal_flag = (row.get("abnormal_flag") or "").upper()

        # Try to parse numeric values
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        try:
            uln = float(normal_high) if normal_high is not None else None
        except (ValueError, TypeError):
            uln = None

        if "CREATININE" in item_name or "肌酐" in item_name:
            all_creatinines.append({
                "value": value,
                "uln": uln,
                "unit": row.get("unit", ""),
                "abnormal_flag": abnormal_flag
            })

        elif "BUN" in item_name or "UREA" in item_name:
            if "BUN" not in labs:
                labs["BUN"] = {"value": value, "uln": uln, "unit": row.get("unit", "")}

        elif "EGFR" in item_name:
            if "eGFR" not in labs:
                labs["eGFR"] = {"value": value, "uln": uln, "unit": row.get("unit", "")}

    # Select the best current creatinine value
    if all_creatinines:
        # Prefer abnormal-flagged value as current (it's the elevated one triggering assessment)
        abnormal_entries = [c for c in all_creatinines if c["abnormal_flag"] in ("H", "HIGH")]
        if len(abnormal_entries) == 1:
            current = abnormal_entries[0]
        elif len(abnormal_entries) > 1:
            # Multiple abnormal: take the highest value
            current = max(abnormal_entries, key=lambda c: c["value"])
        else:
            # No abnormal values: take the highest creatinine as current
            current = max(all_creatinines, key=lambda c: c["value"])
        
        labs["Creatinine"] = {"value": current["value"], "uln": current["uln"], "unit": current["unit"]}
        
        # Store the lowest normal creatinine as a lab-derived baseline candidate
        normal_entries = [c for c in all_creatinines if c["abnormal_flag"] in ("N", "NORMAL", "", " ")]
        if normal_entries:
            baseline_candidate = min(normal_entries, key=lambda c: c["value"])
            labs["Creatinine_Baseline_Lab"] = {"value": baseline_candidate["value"], "uln": baseline_candidate["uln"]}

    return labs


def grade_creatinine_uln(multiple_uln: float) -> int:
    """Grade creatinine based on multiples of ULN (ASCO/NCCN criteria for immune-related nephritis)."""
    if multiple_uln <= 1.0:
        return 0  # Normal
    elif multiple_uln <= 1.5:
        return 1
    elif multiple_uln <= 3.0:
        return 2
    elif multiple_uln <= 6.0:
        return 3
    else:
        return 4


def grade_creatinine_baseline(current_cr: float, baseline_cr: float) -> int:
    """Grade creatinine based on ratio to baseline (CTCAE v5.0 AKI criteria).

    CTCAE v5.0 Acute Kidney Injury grading:
    - Grade 1: Increase >=0.3 mg/dL above baseline OR ratio 1.5-2.0x baseline
    - Grade 2: Ratio 2.0-3.0x baseline
    - Grade 3: Ratio >3.0x baseline OR creatinine >4.0 mg/dL
    - Grade 4: Life-threatening consequences (dialysis indicated)
    """
    ratio = current_cr / baseline_cr if baseline_cr > 0 else float('inf')
    absolute_increase = current_cr - baseline_cr

    # Check from most severe downward
    if current_cr > 4.0 or ratio > 3.0:
        return 3
    elif ratio > 2.0:
        return 2
    elif ratio > 1.5 or absolute_increase >= 0.3:
        return 1
    else:
        return 0


def grade_absolute_creatinine(current_cr: float) -> int:
    """Grade based on absolute creatinine thresholds (CTCAE v5.0 AKI criteria)."""
    increase_threshold = 0.3  # >0.3 mg/dL increase

    if current_cr > 4.0:
        return 3  # >4.0 mg/dL
    elif current_cr > 2.0:
        return 2  # Suggestive of more significant AKI
    elif current_cr > 1.3:
        return 1  # Above normal
    else:
        return 0


def get_interpretation(grade: int) -> str:
    """Return clinical interpretation and management recommendations based on grade."""
    interpretations = {
        0: "No nephritis - Creatinine within normal limits. No intervention required for renal toxicity.",
        1: "Grade 1 (Mild): Creatinine >ULN to 1.5x ULN or 1.5-2.0x baseline. Continue immunotherapy with close monitoring of creatinine every 1-2 weeks. Rule out other etiologies (dehydration, medications, obstruction). Obtain urinalysis and urine studies.",
        2: "Grade 2 (Moderate): Creatinine >1.5-3.0x ULN or 2.0-3.0x baseline. Hold immunotherapy. Start prednisone 0.5-1 mg/kg/day. Nephrology consult. Obtain urinalysis with sediment and urine protein/creatinine ratio. Resume ICPi when creatinine returns to <=Grade 1 and steroids tapered to <=10 mg/day prednisone equivalent.",
        3: "Grade 3 (Severe): Creatinine >3.0-6.0x ULN or >3.0x baseline or >4.0 mg/dL. Hold immunotherapy. Start IV methylprednisolone 1-2 mg/kg/day. Nephrology consult. Consider renal biopsy. If no improvement in 48-72h, add mycophenolate mofetil or tacrolimus. Consider permanent discontinuation of immunotherapy. Consider dialysis if indicated.",
        4: "Grade 4 (Life-threatening): Creatinine >6.0x ULN or life-threatening consequences. Permanently discontinue immunotherapy. IV methylprednisolone 2 mg/kg/day. Add mycophenolate mofetil. ICU-level care. Dialysis as needed.",
    }
    return interpretations.get(grade, "Unknown grade")


async def main(patient_id: str):
    """Main function to calculate immune-related nephritis grade."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Retrieve lab results
        lab_rows = await get_lab_results(manager, patient_id)

        # Step 2: Parse lab values
        labs = parse_lab_values(lab_rows)

        # Step 3: Validate required labs are present
        if "Creatinine" not in labs:
            print(f"Missing required lab value: Creatinine")
            print(f"Available labs found: {list(labs.keys())}")
            return

        # Step 4: Get baseline creatinine (from admission record, then from lab data)
        baseline_cr = await get_baseline_creatinine(manager, patient_id)
        baseline_source = "admission record"

        # Fall back to lab-derived baseline if admission record doesn't have one
        if baseline_cr is None and "Creatinine_Baseline_Lab" in labs:
            baseline_cr = labs["Creatinine_Baseline_Lab"]["value"]
            baseline_source = "lab (lowest normal value)"

        # Step 5: Extract values
        cr_info = labs["Creatinine"]
        cr_value = cr_info["value"]
        cr_uln = cr_info["uln"] if cr_info["uln"] else 1.3  # Default ULN for creatinine
        cr_unit = cr_info["unit"]

        # Step 6: Calculate grades
        cr_multiple_uln = cr_value / cr_uln
        grade_from_uln = grade_creatinine_uln(cr_multiple_uln)

        grade_from_baseline = 0
        baseline_info = "Not documented"
        if baseline_cr is not None and baseline_cr > 0:
            cr_ratio_baseline = cr_value / baseline_cr
            grade_from_baseline = grade_creatinine_baseline(cr_value, baseline_cr)
            baseline_info = f"{baseline_cr} mg/dL (ratio: {cr_ratio_baseline:.2f}x, source: {baseline_source})"
        else:
            cr_ratio_baseline = None

        # Step 7: Overall grade is the maximum of available grading methods
        overall_grade = max(grade_from_uln, grade_from_baseline)

        # Step 8: Get interpretation
        interpretation = get_interpretation(overall_grade)

        # Step 9: Output results
        print("=" * 70)
        print("Immune-Related Nephritis Grading (CTCAE v5.0 / ASCO)")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print(f"\n--- Laboratory Values ---")
        print(f"Creatinine: {cr_value} {cr_unit} (ULN: {cr_uln}) -> {cr_multiple_uln:.2f}x ULN -> ULN Grade {grade_from_uln}")
        print(f"Baseline Creatinine: {baseline_info}")
        if cr_ratio_baseline is not None:
            print(f"  -> Baseline Grade {grade_from_baseline}")

        if "BUN" in labs:
            bun_info = labs["BUN"]
            print(f"BUN: {bun_info['value']} {bun_info['unit']}")
        if "eGFR" in labs:
            egfr_info = labs["eGFR"]
            print(f"eGFR: {egfr_info['value']} {egfr_info['unit']}")

        print(f"\n--- Overall Grade ---")
        print(f"Grade {overall_grade}")
        print(f"\n--- Interpretation ---")
        print(interpretation)
        print("=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Grade immune-related nephritis severity using CTCAE v5.0 / ASCO criteria"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="The patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))