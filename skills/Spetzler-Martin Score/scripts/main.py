#!/usr/bin/env python3
"""
Spetzler-Martin Score Calculator

Calculates the Spetzler-Martin grade for arteriovenous malformations (AVMs)
based on nidus size, eloquence of adjacent brain, and venous drainage pattern.

Data is retrieved from the examination_report table (CTA reports).
"""

import argparse
import asyncio
import json
import re
import os
import sys

from mymcp.manager import MCPManager


async def fetch_avm_reports(patient_id: str) -> dict:
    """Query the database for AVM-related CTA/examination data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: AVM-related examination reports (CTA, angiography, malformation mentions)
    avm_query = f"""
    SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (
        exam_findings ILIKE '%AVM%'
        OR exam_findings ILIKE '%arteriovenous%'
        OR exam_findings ILIKE '%malformation%'
        OR exam_conclusion ILIKE '%AVM%'
        OR exam_conclusion ILIKE '%arteriovenous%'
        OR exam_conclusion ILIKE '%malformation%'
        OR exam_item_name ILIKE '%CTA%'
        OR exam_item_name ILIKE '%angi%'
      )
    ORDER BY exam_time DESC
    """

    # Query 2: All examination reports as broader fallback
    all_exam_query = f"""
    SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY exam_time DESC
    LIMIT 10
    """

    avm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": avm_query}
    )

    all_exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": all_exam_query}
    )

    await manager.cleanup()
    return {
        "avm_reports": avm_result,
        "all_exam_reports": all_exam_result
    }


def _parse_sql_result(result) -> list:
    """Parse SQL result from MCP execution into a list of rows."""
    rows = []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return rows
    else:
        parsed = result

    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict) and "result" in item:
                data = item["result"]
                if isinstance(data, list):
                    rows.extend(data)
                elif isinstance(data, str):
                    try:
                        rows.extend(json.loads(data))
                    except json.JSONDecodeError:
                        pass
    return rows


def parse_nidus_size(text: str) -> float:
    """Extract nidus size in cm from report text."""
    if not text:
        return None
    # Look for patterns like "nidus approximately 4.5 cm" or "nidus ~4.5 cm" or "Nidus ~4.5 cm"
    patterns = [
        r'[Nn]idus\s*(?:approximately|~|approx\.)?\s*(\d+\.?\d*)\s*cm',
        r'[Nn]idus\s+~?\s*(\d+\.?\d*)\s*cm',
        r'[Nn]idus.*?(\d+\.?\d*)\s*cm',
        r'(\d+\.?\d*)\s*cm.*?[Nn]idus',
        r'[Nn]idus.*?(\d+\.?\d*)\s*[×x]',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.DOTALL)
        if match:
            return float(match.group(1))
    return None


def determine_eloquence(text: str) -> bool:
    """Determine if AVM is in an eloquent brain area based on report text."""
    if not text:
        return False
    eloquent_keywords = [
        'sensorimotor', 'motor cortex', 'precentral', 'postcentral',
        'broca', 'wernicke', 'language area', 'speech area',
        'visual cortex', 'occipital lobe',
        'thalamus', 'hypothalamus', 'internal capsule',
        'brainstem', 'cerebellar peduncle', 'deep cerebellar nuclei',
        'eloquent', 'basal ganglia', 'brain stem'
    ]
    text_lower = text.lower()
    for keyword in eloquent_keywords:
        if keyword.lower() in text_lower:
            return True
    return False


def determine_deep_drainage(text: str) -> bool:
    """Determine if AVM has deep venous drainage based on report text."""
    if not text:
        return False
    deep_keywords = [
        'deep venous drainage', 'deep drainage',
        'internal cerebral vein', 'internal cerebral venous',
        'basal vein', 'vein of rosenthal',
        'precentral cerebellar vein', 'galen', 'vein of galen',
        'deep venous system'
    ]
    text_lower = text.lower()
    for keyword in deep_keywords:
        if keyword.lower() in text_lower:
            return True
    # If only superficial drainage is mentioned
    if 'superficial' in text_lower and 'deep' not in text_lower:
        return False
    return False


def calculate_spetzler_martin(nidus_size_cm: float, eloquent: bool, deep_drainage: bool) -> dict:
    """Calculate the Spetzler-Martin score and grade."""
    # Step 1: Nidus size points
    if nidus_size_cm < 3:
        size_points = 1
        size_category = "Small (<3 cm)"
    elif nidus_size_cm <= 6:
        size_points = 2
        size_category = "Medium (3-6 cm)"
    else:
        size_points = 3
        size_category = "Large (>6 cm)"

    # Step 2: Eloquence points
    eloquence_points = 1 if eloquent else 0
    eloquence_desc = "Eloquent" if eloquent else "Non-eloquent"

    # Step 3: Venous drainage points
    drainage_points = 1 if deep_drainage else 0
    drainage_desc = "Deep" if deep_drainage else "Superficial only"

    # Step 4: Total score
    total_score = size_points + eloquence_points + drainage_points

    # Determine grade
    grade_map = {
        1: "Grade I",
        2: "Grade II",
        3: "Grade III",
        4: "Grade IV",
        5: "Grade V",
    }
    grade = grade_map.get(total_score, "Grade VI (Inoperable)")

    return {
        "nidus_size_cm": nidus_size_cm,
        "size_category": size_category,
        "size_points": size_points,
        "eloquent_location": eloquent,
        "eloquence_description": eloquence_desc,
        "eloquence_points": eloquence_points,
        "deep_venous_drainage": deep_drainage,
        "drainage_description": drainage_desc,
        "drainage_points": drainage_points,
        "spetzler_martin_score": total_score,
        "grade": grade
    }


def get_interpretation(grade: str) -> str:
    """Return interpretation for the Spetzler-Martin grade."""
    interpretations = {
        "Grade I": "Low risk, excellent surgical candidate",
        "Grade II": "Low-moderate risk, good surgical candidate",
        "Grade III": "Moderate risk, surgery vs. multimodal treatment",
        "Grade IV": "High risk, multimodal treatment recommended",
        "Grade V": "Very high risk, surgery generally not recommended",
        "Grade VI (Inoperable)": "Inoperable by definition",
    }
    return interpretations.get(grade, "Unknown grade")


async def main_async(patient_id: str):
    """Main async function to compute Spetzler-Martin Score."""
    # Fetch reports from database
    results = await fetch_avm_reports(patient_id)

    # Parse SQL results
    avm_reports = _parse_sql_result(results["avm_reports"])
    all_exam_reports = _parse_sql_result(results["all_exam_reports"])

    # Use AVM-specific reports first, fall back to all exam reports
    reports = avm_reports if avm_reports else all_exam_reports

    if not reports:
        print(json.dumps({
            "patient_id": patient_id,
            "error": "No AVM-related examination reports found for this patient"
        }, indent=2))
        return

    # Combine all report text for parsing
    combined_text = ""
    for report in reports:
        if isinstance(report, dict):
            combined_text += " " + (report.get("exam_findings") or "")
            combined_text += " " + (report.get("exam_conclusion") or "")
            combined_text += " " + (report.get("intact_exam_report") or "")

    combined_text = combined_text.strip()

    if not combined_text:
        print(json.dumps({
            "patient_id": patient_id,
            "error": "Report text is empty for AVM-related reports"
        }, indent=2))
        return

    # Parse AVM characteristics from report
    nidus_size = parse_nidus_size(combined_text)
    eloquent = determine_eloquence(combined_text)
    deep_drainage = determine_deep_drainage(combined_text)

    if nidus_size is None:
        print(json.dumps({
            "patient_id": patient_id,
            "error": "Could not determine nidus size from reports",
            "eloquent": eloquent,
            "deep_drainage": deep_drainage,
            "note": "Nidus size not explicitly documented. Manual measurement required."
        }, indent=2))
        return

    # Calculate Spetzler-Martin Score
    result = calculate_spetzler_martin(nidus_size, eloquent, deep_drainage)
    interpretation = get_interpretation(result["grade"])

    # Output results
    print("=" * 60)
    print("SPETZLER-MARTIN SCORE CALCULATION")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Input Parameters ---")
    print(f"Nidus Size:          {result['nidus_size_cm']} cm -> {result['size_category']} -> {result['size_points']} point(s)")
    print(f"Eloquent Location:   {result['eloquence_description']} -> {result['eloquence_points']} point(s)")
    print(f"Venous Drainage:     {result['drainage_description']} -> {result['drainage_points']} point(s)")
    print()
    print("--- Result ---")
    print(f"Spetzler-Martin Score:  {result['spetzler_martin_score']}")
    print(f"Spetzler-Martin Grade:  {result['grade']}")
    print(f"Interpretation:         {interpretation}")
    print()
    print("--- Detailed Breakdown ---")
    print(f"  Size Points:       {result['size_points']} ({result['size_category']}, {result['nidus_size_cm']} cm)")
    print(f"  Eloquence Points:  {result['eloquence_points']} ({result['eloquence_description']})")
    print(f"  Drainage Points:   {result['drainage_points']} ({result['drainage_description']})")
    print(f"  Total:             {result['size_points']} + {result['eloquence_points']} + {result['drainage_points']} = {result['spetzler_martin_score']}")
    print("=" * 60)

    # Also output as JSON for programmatic use
    output = {
        "patient_id": patient_id,
        **result,
        "interpretation": interpretation
    }
    print()
    print("JSON_OUTPUT:", json.dumps(output, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Spetzler-Martin Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
