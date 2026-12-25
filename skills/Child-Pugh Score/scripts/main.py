#!/usr/bin/env python3
"""
Child-Pugh Score Calculator

Calculates the Child-Pugh (Child-Turcotte-Pugh) score for assessing
the severity of chronic liver disease based on five parameters:
- Total Bilirubin
- Serum Albumin
- INR
- Ascites
- Hepatic Encephalopathy

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse the MCP SQL result format and return a list of row dicts."""
    parsed = json.loads(result) if isinstance(result, str) else result
    if isinstance(parsed, list) and len(parsed) > 0 and "result" in parsed[0]:
        rows = parsed[0]["result"]
        # Handle case where result is a string message (e.g., no results)
        if isinstance(rows, str):
            return []
        return rows if isinstance(rows, list) else []
    elif isinstance(parsed, list):
        return parsed
    return []


async def get_lab_results(manager: MCPManager, patient_id: str) -> dict:
    """Query lab results for bilirubin, albumin, and INR."""
    lab_query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%bilirubin%'
        OR test_item_name ILIKE '%albumin%'
        OR test_item_name ILIKE '%INR%'
        OR test_item_name ILIKE '%prothrombin%'
        OR test_item_name ILIKE '%白蛋白%'
        OR test_item_name ILIKE '%凝血酶原%')
      AND is_valid = true
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    lab_data = {}
    rows = parse_sql_result(result)
    for row in rows:
        item_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result", "")

        if "bilirubin" in item_name and "total" in item_name:
            lab_data["total_bilirubin"] = float(test_result)
        elif "bilirubin" in item_name and "total" not in item_name and "direct" not in item_name and "indirect" not in item_name:
            lab_data["total_bilirubin"] = float(test_result)
        elif "albumin" in item_name:
            lab_data["albumin"] = float(test_result)
        elif "inr" in item_name:
            lab_data["inr"] = float(test_result)

    return lab_data


async def get_clinical_findings(manager: MCPManager, patient_id: str) -> dict:
    """Query examination reports and diagnostic records for ascites and encephalopathy."""
    clinical = {"ascites": "absent", "hepatic_encephalopathy": "absent"}

    # Check examination reports
    exam_query = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_findings ILIKE '%ascites%'
        OR exam_findings ILIKE '%encephalopath%'
        OR exam_conclusion ILIKE '%ascites%'
        OR exam_conclusion ILIKE '%encephalopath%')
      AND is_valid = true
    ORDER BY exam_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    rows = parse_sql_result(result)
    for row in rows:
        findings = (row.get("exam_findings", "") or "").lower()
        conclusion = (row.get("exam_conclusion", "") or "").lower()
        combined = findings + " " + conclusion

        if "ascites" in combined:
            if any(w in combined for w in ["moderate", "severe", "tense", "large"]):
                clinical["ascites"] = "moderate/severe"
            elif any(w in combined for w in ["mild", "slight", "small", "minimal"]):
                clinical["ascites"] = "mild"
            else:
                clinical["ascites"] = "mild"

        if "encephalopath" in combined:
            if any(w in combined for w in ["grade 3", "grade 4", "grade iii", "grade iv", "severe"]):
                clinical["hepatic_encephalopathy"] = "grade 3-4"
            elif any(w in combined for w in ["grade 1", "grade 2", "grade i", "grade ii", "mild"]):
                clinical["hepatic_encephalopathy"] = "grade 1-2"
            else:
                clinical["hepatic_encephalopathy"] = "grade 1-2"

    # Check diagnostic records
    diag_query = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (diagnosis_name ILIKE '%ascites%'
        OR diagnosis_name ILIKE '%encephalopath%')
      AND is_valid = true
    ORDER BY diagnosis_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    rows = parse_sql_result(result)
    for row in rows:
        diag = (row.get("diagnosis_name", "") or "").lower()

        if "ascites" in diag:
            if any(w in diag for w in ["moderate", "severe", "tense", "large"]):
                clinical["ascites"] = "moderate/severe"
            elif clinical["ascites"] == "absent":
                clinical["ascites"] = "mild"

        if "encephalopath" in diag:
            if any(w in diag for w in ["grade 3", "grade 4", "severe"]):
                clinical["hepatic_encephalopathy"] = "grade 3-4"
            elif clinical["hepatic_encephalopathy"] == "absent":
                clinical["hepatic_encephalopathy"] = "grade 1-2"

    return clinical


def calculate_child_pugh(total_bilirubin: float, albumin: float, inr: float,
                         ascites: str, hepatic_encephalopathy: str) -> dict:
    """Calculate the Child-Pugh score and classification."""

    # 1. Total Bilirubin (mg/dL)
    if total_bilirubin < 2:
        bilirubin_score = 1
    elif total_bilirubin <= 3:
        bilirubin_score = 2
    else:
        bilirubin_score = 3

    # 2. Serum Albumin (g/dL)
    if albumin > 3.5:
        albumin_score = 1
    elif albumin >= 2.8:
        albumin_score = 2
    else:
        albumin_score = 3

    # 3. INR
    if inr < 1.7:
        inr_score = 1
    elif inr <= 2.2:
        inr_score = 2
    else:
        inr_score = 3

    # 4. Ascites
    ascites_lower = ascites.lower()
    if ascites_lower in ["absent", "none", "no"]:
        ascites_score = 1
    elif ascites_lower in ["mild", "slight", "minimal", "small"]:
        ascites_score = 2
    else:
        ascites_score = 3

    # 5. Hepatic Encephalopathy
    he_lower = hepatic_encephalopathy.lower()
    if he_lower in ["absent", "none", "no"]:
        he_score = 1
    elif any(g in he_lower for g in ["1", "2", "i", "ii", "mild"]):
        he_score = 2
    else:
        he_score = 3

    # Total score
    total_score = bilirubin_score + albumin_score + inr_score + ascites_score + he_score

    # Classification
    if total_score <= 6:
        child_class = "A"
        severity = "well-compensated"
        one_yr_survival = "~100%"
        two_yr_survival = "~85%"
    elif total_score <= 9:
        child_class = "B"
        severity = "significant functional compromise"
        one_yr_survival = "~80%"
        two_yr_survival = "~60%"
    else:
        child_class = "C"
        severity = "decompensated"
        one_yr_survival = "~45%"
        two_yr_survival = "~35%"

    return {
        "components": {
            "total_bilirubin": {"value": total_bilirubin, "unit": "mg/dL", "score": bilirubin_score},
            "albumin": {"value": albumin, "unit": "g/dL", "score": albumin_score},
            "inr": {"value": inr, "unit": "", "score": inr_score},
            "ascites": {"value": ascites, "score": ascites_score},
            "hepatic_encephalopathy": {"value": hepatic_encephalopathy, "score": he_score},
        },
        "total_score": total_score,
        "child_pugh_class": child_class,
        "severity": severity,
        "one_year_survival": one_yr_survival,
        "two_year_survival": two_yr_survival,
    }


async def main():
    parser = argparse.ArgumentParser(description="Child-Pugh Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab results
        lab_data = await get_lab_results(manager, patient_id)

        # Get clinical findings
        clinical_data = await get_clinical_findings(manager, patient_id)

        # Validate required data
        required = ["total_bilirubin", "albumin", "inr"]
        missing = [r for r in required if r not in lab_data]
        if missing:
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            sys.exit(1)

        total_bilirubin = lab_data["total_bilirubin"]
        albumin = lab_data["albumin"]
        inr = lab_data["inr"]
        ascites = clinical_data["ascites"]
        hepatic_encephalopathy = clinical_data["hepatic_encephalopathy"]

        # Calculate Child-Pugh score
        result = calculate_child_pugh(total_bilirubin, albumin, inr, ascites, hepatic_encephalopathy)

        # Print results
        print("=" * 60)
        print("CHILD-PUGH SCORE CALCULATION")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Component Scores:")
        print("-" * 40)
        for comp, data in result["components"].items():
            label = comp.replace("_", " ").title()
            if data.get("unit"):
                print(f"  {label}: {data['value']} {data['unit']} -> {data['score']} point(s)")
            else:
                print(f"  {label}: {data['value']} -> {data['score']} point(s)")
        print("-" * 40)
        print(f"  Total Score: {result['total_score']}")
        print()
        print(f"  Child-Pugh Class: {result['child_pugh_class']} ({result['severity']})")
        print(f"  1-Year Survival: {result['one_year_survival']}")
        print(f"  2-Year Survival: {result['two_year_survival']}")
        print("=" * 60)

        # Clinical implications for chemotherapy dosing
        if result["child_pugh_class"] == "A":
            print("\nChemotherapy Dosing Implication:")
            print("  Class A - Standard dosing of hepatically metabolized drugs")
            print("  (e.g., paclitaxel) is generally acceptable.")
        elif result["child_pugh_class"] == "B":
            print("\nChemotherapy Dosing Implication:")
            print("  Class B - Dose reduction of 25-50% recommended for")
            print("  hepatically metabolized drugs.")
        else:
            print("\nChemotherapy Dosing Implication:")
            print("  Class C - Avoid or reduce doses by >=50% for")
            print("  hepatically metabolized drugs.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
