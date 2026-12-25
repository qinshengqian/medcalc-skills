#!/usr/bin/env python3
"""
Ejection Fraction (Simplified) Calculator

Calculates LVEF using the Teichholz method from LV dimensions
retrieved from echocardiogram reports in the EHR database,
and classifies heart failure phenotype.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_echo_data(patient_id: str) -> dict:
    """Query the EHR database for echocardiogram data for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT report_id, exam_item_name, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%echo%'
        OR exam_item_name ILIKE '%超声心动%'
        OR exam_item_name ILIKE '%TTE%'
        OR exam_item_name ILIKE '%Doppler%'
        OR exam_type ILIKE '%Ultrasound%'
        OR exam_type ILIKE '%超声%'
        OR exam_type ILIKE '%Echocardiography%')
    ORDER BY exam_time DESC NULLS LAST
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    parsed = json.loads(result)

    # The SQL result format is: [{"sql_id": 0, "result": [...actual rows...]}]
    rows = []
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, str):
                    try:
                        rows.extend(json.loads(inner))
                    except json.JSONDecodeError:
                        pass
                elif isinstance(inner, list):
                    rows.extend(inner)
            elif isinstance(item, dict) and "exam_findings" in item:
                # Direct row item
                rows.append(item)
    elif isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                rows = json.loads(inner)
            except json.JSONDecodeError:
                rows = []
        elif isinstance(inner, list):
            rows = inner

    return rows


def extract_dimensions(echo_data: list) -> dict:
    """Extract LVEDD and LVESD values from echocardiogram report text."""
    dimensions = {"lvedd_mm": None, "lvesd_mm": None}

    for row in echo_data:
        # Combine all text fields for searching
        text_fields = []
        for key in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
            val = row.get(key, "") or ""
            text_fields.append(val)
        combined_text = " ".join(text_fields)

        # Extract LVEDD (support both mm and cm units)
        lvedd_patterns = [
            (r'LVEDD\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LV\s*end-?diastolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'End-?diastolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LV\s*diastolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LVIDd\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LVDd\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LVEDD\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LV\s*end-?diastolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'End-?diastolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LV\s*diastolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LVIDd\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LVDd\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
        ]
        for pattern, unit in lvedd_patterns:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                val = float(match.group(1))
                dimensions["lvedd_mm"] = val if unit == 'mm' else val * 10.0
                break

        # Extract LVESD (support both mm and cm units)
        lvesd_patterns = [
            (r'LVESD\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LV\s*end-?systolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'End-?systolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LV\s*systolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LVIDs\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LVDs\s*[:\s]*~?(\d+\.?\d*)\s*mm', 'mm'),
            (r'LVESD\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LV\s*end-?systolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'End-?systolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LV\s*systolic\s*dim(?:ension|eter)\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LVIDs\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
            (r'LVDs\s*[:\s]*~?(\d+\.?\d*)\s*cm', 'cm'),
        ]
        for pattern, unit in lvesd_patterns:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                val = float(match.group(1))
                dimensions["lvesd_mm"] = val if unit == 'mm' else val * 10.0
                break

        # If we found both, stop looking
        if dimensions["lvedd_mm"] is not None and dimensions["lvesd_mm"] is not None:
            break

    return dimensions


def teichholz_volume(d_cm: float) -> float:
    """
    Calculate LV volume using the Teichholz formula.

    V = 7 * D^3 / (2.4 + D)

    Args:
        d_cm: LV dimension in cm

    Returns:
        Volume in mL
    """
    return 7.0 * (d_cm ** 3) / (2.4 + d_cm)


def calculate_ef(lvedd_mm: float, lvesd_mm: float) -> dict:
    """
    Calculate ejection fraction using the Teichholz method.

    Args:
        lvedd_mm: LV end-diastolic dimension in mm
        lvesd_mm: LV end-systolic dimension in mm

    Returns:
        Dictionary with LVEDV, LVESV, EF%, and HF phenotype
    """
    # Convert mm to cm
    lvedd_cm = lvedd_mm / 10.0
    lvesd_cm = lvesd_mm / 10.0

    # Calculate volumes
    lvedv = teichholz_volume(lvedd_cm)
    lvesv = teichholz_volume(lvesd_cm)

    # Calculate EF
    ef = (lvedv - lvesv) / lvedv * 100.0

    # Classify HF phenotype (2022 ACC/AHA and 2021 ESC guidelines)
    if ef <= 40:
        phenotype = "HFrEF"
        phenotype_full = "Heart Failure with Reduced Ejection Fraction"
    elif ef <= 49:
        phenotype = "HFmrEF"
        phenotype_full = "Heart Failure with Mildly Reduced Ejection Fraction"
    else:
        phenotype = "HFpEF"
        phenotype_full = "Heart Failure with Preserved Ejection Fraction"

    return {
        "lvedd_mm": lvedd_mm,
        "lvesd_mm": lvesd_mm,
        "lvedv_ml": round(lvedv, 1),
        "lvesv_ml": round(lvesv, 1),
        "ef_percent": round(ef, 1),
        "hf_phenotype": phenotype,
        "hf_phenotype_full": phenotype_full,
    }


async def main(patient_id: str):
    """Main function to calculate EF and classify HF phenotype."""
    # Step 1: Get echo data from EHR
    echo_data = await get_echo_data(patient_id)

    if not echo_data:
        print(f"ERROR: No echocardiogram data found for patient {patient_id}")
        sys.exit(1)

    # Step 2: Extract LV dimensions
    dimensions = extract_dimensions(echo_data)

    if dimensions["lvedd_mm"] is None or dimensions["lvesd_mm"] is None:
        print(f"ERROR: Could not extract LVEDD and/or LVESD from echo reports for patient {patient_id}")
        sys.exit(1)

    # Step 3: Calculate EF
    results = calculate_ef(dimensions["lvedd_mm"], dimensions["lvesd_mm"])

    # Step 4: Output results
    print("=" * 60)
    print("EJECTION FRACTION (SIMPLIFIED) - TEICHHOLZ METHOD")
    print("=" * 60)
    print(f"Patient ID:           {patient_id}")
    print(f"-")
    print(f"LVEDD:                {results['lvedd_mm']:.1f} mm")
    print(f"LVESD:                {results['lvesd_mm']:.1f} mm")
    print(f"-")
    print(f"LVEDV (Teichholz):    {results['lvedv_ml']:.1f} mL")
    print(f"LVESV (Teichholz):    {results['lvesv_ml']:.1f} mL")
    print(f"-")
    print(f"Calculated LVEF:      {results['ef_percent']:.1f}%")
    print(f"HF Phenotype:         {results['hf_phenotype']}")
    print(f"                      ({results['hf_phenotype_full']})")
    print("=" * 60)
    print()
    print("INTERPRETATION:")
    if results['ef_percent'] <= 40:
        print("  - Severely reduced systolic function (EF <= 40%)")
        print("  - Consistent with dilated cardiomyopathy / HFrEF")
        print("  - Guideline-Directed Medical Therapy (GDMT) indicated:")
        print("    ACEi/ARNI + Beta-blocker + MRA + SGLT2i")
    elif results['ef_percent'] <= 49:
        print("  - Mildly reduced systolic function (EF 41-49%)")
        print("  - Consider SGLT2i and individualized GDMT")
    else:
        print("  - Preserved systolic function (EF >= 50%)")
        print("  - Manage diastolic dysfunction and comorbidities")
        print("  - SGLT2i recommended")

    print()
    print("JSON OUTPUT:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ejection Fraction (Simplified) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
