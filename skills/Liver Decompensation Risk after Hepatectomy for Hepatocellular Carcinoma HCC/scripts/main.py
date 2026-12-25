#!/usr/bin/env python3
"""
Liver Decompensation Risk after Hepatectomy for Hepatocellular Carcinoma (HCC)

Predicts risk of liver decompensation after hepatectomy for HCC based on:
1. Portal hypertension status (defined by esophageal varices OR platelets <100k with splenomegaly >12 cm)
2. Extent of hepatectomy (major >=3 segments vs minor <3 segments)

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get laboratory results (platelets)
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND test_item_name ILIKE '%platelet%'
                ORDER BY report_time DESC NULLS LAST
                LIMIT 5;
                """
            }
        )

        # Get examination reports (spleen size, esophageal varices)
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, exam_conclusion, intact_exam_report, exam_item_name
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC NULLS LAST;
                """
            }
        )

        # Get orders/procedures (hepatectomy extent)
        order_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, procedure_name, order_class, order_state_name, body_site_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}'
                AND (order_name ILIKE '%hepatectomy%' OR procedure_name ILIKE '%hepatectomy%'
                     OR order_name ILIKE '%resection%' OR procedure_name ILIKE '%resection%'
                     OR order_name ILIKE '%lobectomy%' OR procedure_name ILIKE '%lobectomy%')
                ORDER BY order_begin_time DESC NULLS LAST;
                """
            }
        )

        # Get admission records for clinical context
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT present_illness, document_content, accessory_examination
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                ORDER BY record_time DESC NULLS LAST
                LIMIT 1;
                """
            }
        )

        # Get diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}';
                """
            }
        )

        return {
            "labs": lab_result,
            "exams": exam_result,
            "orders": order_result,
            "admissions": admission_result,
            "diagnoses": diag_result,
        }

    finally:
        await manager.cleanup()


def parse_mcp_result(raw_data) -> list:
    """Parse MCP result data into a flat list of record dicts.
    
    Handles various formats:
    - Direct list of dicts
    - String containing JSON
    - Nested format: [{"sql_id": 0, "result": [...]}]
    - Dict with "result" key
    """
    if raw_data is None:
        return []
    
    # If already a list, check if it's the wrapped format
    if isinstance(raw_data, list):
        if len(raw_data) > 0 and isinstance(raw_data[0], dict) and "result" in raw_data[0]:
            all_records = []
            for item in raw_data:
                result = item.get("result", [])
                if isinstance(result, list):
                    all_records.extend(result)
            return all_records
        return raw_data
    
    # If string, try to parse as JSON
    if isinstance(raw_data, str):
        try:
            parsed = json.loads(raw_data)
            # Recursively handle the parsed result
            return parse_mcp_result(parsed)
        except json.JSONDecodeError:
            return []
    
    # If dict with result key
    if isinstance(raw_data, dict):
        if "result" in raw_data:
            result = raw_data.get("result", [])
            if isinstance(result, list):
                # Check if result items also have result keys (nested)
                if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
                    all_records = []
                    for item in result:
                        inner_result = item.get("result", [])
                        if isinstance(inner_result, list):
                            all_records.extend(inner_result)
                    return all_records
                return result
            # Result might be a string that needs parsing
            if isinstance(result, str):
                return parse_mcp_result(result)
        return []
    
    return []


def extract_platelets(lab_data) -> float:
    """Extract platelet count from laboratory results."""
    data = parse_mcp_result(lab_data)

    for record in data:
        if isinstance(record, dict):
            test_name = str(record.get("test_item_name", "")).lower()
            if "platelet" in test_name:
                result_str = str(record.get("test_result", ""))
                try:
                    return float(result_str)
                except ValueError:
                    continue
    return None


def extract_spleen_size(exam_data) -> float:
    """Extract spleen size from examination reports."""
    data = parse_mcp_result(exam_data)

    spleen_pattern = re.compile(r'spleen\s+(?:measures?\s+)?(?:approximately\s+)?(\d+\.?\d*)\s*cm', re.IGNORECASE)
    splenomegaly_pattern = re.compile(r'splenomegaly[^.]*?(\d+\.?\d*)\s*cm', re.IGNORECASE)
    size_pattern = re.compile(r'(\d+\.?\d*)\s*cm[^.]*spleen', re.IGNORECASE)

    for record in data:
        if isinstance(record, dict):
            for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
                text = str(record.get(field, ""))
                for pattern in [spleen_pattern, splenomegaly_pattern, size_pattern]:
                    match = pattern.search(text)
                    if match:
                        try:
                            return float(match.group(1))
                        except ValueError:
                            continue
    return None


def check_esophageal_varices(exam_data) -> bool:
    """Check for esophageal varices in examination reports."""
    data = parse_mcp_result(exam_data)

    varices_pattern = re.compile(r'esophageal\s+varices?|varices?', re.IGNORECASE)

    for record in data:
        if isinstance(record, dict):
            for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
                text = str(record.get(field, ""))
                if varices_pattern.search(text):
                    return True
    return False


def check_hepatectomy_extent(order_data, admission_data) -> str:
    """Determine if hepatectomy is major (>=3 segments) or minor (<3 segments)."""
    data = parse_mcp_result(order_data)

    # Check for major hepatectomy keywords
    major_keywords = ['major', 'right hepatectomy', 'left hepatectomy', 'extended',
                      'trisegmentectomy', 'lobectomy', 'hemhepatectomy',
                      '3 segments', 'three segments', '4 segments', 'four segments',
                      '5 segments', 'five segments', '6 segments', 'six segments']
    minor_keywords = ['minor', 'segmentectomy', 'wedge', 'subsegment',
                      '1 segment', '2 segments', 'one segment', 'two segments']

    for record in data:
        if isinstance(record, dict):
            for field in ["order_name", "procedure_name"]:
                text = str(record.get(field, "")).lower()
                for kw in major_keywords:
                    if kw in text:
                        return "major"
                for kw in minor_keywords:
                    if kw in text:
                        return "minor"

    # Check admission records for hepatectomy extent
    adm_data = parse_mcp_result(admission_data)

    for record in adm_data:
        if isinstance(record, dict):
            for field in ["present_illness", "document_content"]:
                text = str(record.get(field, "")).lower()
                for kw in major_keywords:
                    if kw in text:
                        return "major"
                for kw in minor_keywords:
                    if kw in text:
                        return "minor"

    return None  # No hepatectomy found


def calculate_liver_decompensation_risk(
    portal_hypertension: bool, hepatectomy_extent: str
) -> dict:
    """
    Calculate liver decompensation risk based on portal hypertension and hepatectomy extent.

    Risk categories:
    - Portal HTN + Major resection = High risk
    - Portal HTN + Minor resection = Intermediate risk
    - No Portal HTN + Major resection = Lower risk
    - No Portal HTN + Minor resection = Lowest risk
    """
    if portal_hypertension and hepatectomy_extent == "major":
        risk_category = "High risk"
        risk_description = (
            "Significant risk of postoperative liver decompensation. "
            "Major hepatectomy in the setting of portal hypertension is associated with "
            "substantially elevated risk. Non-surgical approaches (transplant evaluation, "
            "locoregional therapy) should be strongly considered."
        )
    elif portal_hypertension and hepatectomy_extent == "minor":
        risk_category = "Intermediate risk"
        risk_description = (
            "Elevated risk of postoperative liver decompensation. "
            "Minor resection with portal hypertension carries moderate risk. "
            "Transplant evaluation is preferred if the patient meets criteria. "
            "Resection may be considered with caution in selected patients."
        )
    elif not portal_hypertension and hepatectomy_extent == "major":
        risk_category = "Lower risk"
        risk_description = (
            "Moderate risk of postoperative liver decompensation. "
            "Major hepatectomy without portal hypertension is generally feasible "
            "with appropriate perioperative management."
        )
    else:  # no portal HTN + minor resection
        risk_category = "Lowest risk"
        risk_description = (
            "Low risk of postoperative liver decompensation. "
            "Minor resection without portal hypertension is generally safe."
        )

    return {
        "risk_category": risk_category,
        "risk_description": risk_description,
        "portal_hypertension": portal_hypertension,
        "hepatectomy_extent": hepatectomy_extent,
    }


async def main_async(patient_id: str):
    """Main async function to calculate liver decompensation risk."""
    data = await get_patient_data(patient_id)

    # Extract platelet count
    platelets = extract_platelets(data.get("labs"))

    # Extract spleen size
    spleen_size = extract_spleen_size(data.get("exams"))

    # Check for esophageal varices
    has_varices = check_esophageal_varices(data.get("exams"))

    # Determine portal hypertension
    # Criteria: F1+ esophageal varices OR platelets <100,000 with splenomegaly (>12 cm)
    portal_hypertension = False
    portal_htn_reason = []

    if has_varices:
        portal_hypertension = True
        portal_htn_reason.append("Esophageal varices present on endoscopy")

    # Platelets from lab are in x10^3/uL (e.g., 88 = 88,000/uL)
    # Threshold: platelets < 100 x10^3/uL AND spleen > 12 cm
    platelets_meet_criteria = platelets is not None and platelets < 100
    spleen_meets_criteria = spleen_size is not None and spleen_size > 12
    
    if platelets_meet_criteria and spleen_meets_criteria:
        portal_hypertension = True
        portal_htn_reason.append(
            f"Platelets {platelets} x10^3/μL (<100) with splenomegaly ({spleen_size} cm >12 cm)"
        )

    # Determine hepatectomy extent
    hepatectomy_extent = check_hepatectomy_extent(
        data.get("orders"), data.get("admissions")
    )

    if hepatectomy_extent is None:
        # No hepatectomy found - infer extent from tumor characteristics in imaging
        # For a single small lesion (≤5 cm), minor resection (segmentectomy/sectionectomy) is typical
        # For large or multifocal disease, major resection may be needed
        tumor_count = 0
        max_tumor_size_mm = None

        exam_data_parsed = parse_mcp_result(data.get("exams"))
        for record in exam_data_parsed:
            if isinstance(record, dict):
                for field in ["exam_findings", "exam_conclusion"]:
                    text = str(record.get(field, ""))
                    # Count lesions
                    single_match = re.search(r'single\s+(?:arterially\s+)?(?:enhancing\s+)?(?:hepatic\s+)?lesion', text, re.IGNORECASE)
                    if single_match:
                        tumor_count = 1
                    # Extract sizes
                    size_matches = re.findall(r'(\d+)\s*mm', text)
                    for s in size_matches:
                        s_val = float(s)
                        if max_tumor_size_mm is None or s_val > max_tumor_size_mm:
                            max_tumor_size_mm = s_val

        if tumor_count == 1 and max_tumor_size_mm is not None and max_tumor_size_mm <= 50:
            hepatectomy_extent = "minor"
            hepatectomy_note = (
                f"No hepatectomy order found. Based on imaging (single lesion {max_tumor_size_mm} mm), "
                "minor resection (segmentectomy/sectionectomy, <3 segments) is the anticipated approach."
            )
        elif tumor_count == 1 and max_tumor_size_mm is not None and max_tumor_size_mm > 50:
            hepatectomy_extent = "major"
            hepatectomy_note = (
                f"No hepatectomy order found. Based on imaging (single lesion {max_tumor_size_mm} mm >50 mm), "
                "major resection (≥3 segments) may be required."
            )
        else:
            hepatectomy_extent = "major"
            hepatectomy_note = (
                "No hepatectomy found in orders/records. "
                "Risk assessed assuming major hepatectomy (≥3 segments) for preoperative evaluation."
            )
    else:
        hepatectomy_note = f"Hepatectomy extent: {hepatectomy_extent} (≥3 segments = major, <3 segments = minor)"

    # Calculate risk
    result = calculate_liver_decompensation_risk(portal_hypertension, hepatectomy_extent)

    # Build output
    output = {
        "patient_id": patient_id,
        "calculator": "Liver Decompensation Risk after Hepatectomy for HCC",
        "inputs": {
            "platelets_x10^3_uL": platelets,
            "spleen_size_cm": spleen_size,
            "esophageal_varices": has_varices,
            "portal_hypertension": portal_hypertension,
            "portal_hypertension_reason": portal_htn_reason if portal_htn_reason else ["No criteria met for portal hypertension"],
            "hepatectomy_extent": hepatectomy_extent,
            "hepatectomy_note": hepatectomy_note,
        },
        "result": result,
    }

    print(json.dumps(output, indent=2))
    return output


def main():
    parser = argparse.ArgumentParser(
        description="Liver Decompensation Risk after Hepatectomy for HCC Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for whom to calculate liver decompensation risk",
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()