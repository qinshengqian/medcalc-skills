#!/usr/bin/env python3
"""
Barnes Jewish Hospital Stroke Dysphagia Screen (BJH-SDS)

Assesses ability to swallow without aspiration after stroke.
Validated bedside screening tool with >90% sensitivity for dysphagia and aspiration.
"""

import os
import re
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


def extract_text_from_mcp_result(result) -> str:
    """Convert MCP result to searchable text string, handling various formats."""
    if result is None:
        return ""
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        # Try common MCP response keys
        for key in ["result", "content", "data", "output"]:
            if key in result:
                return extract_text_from_mcp_result(result[key])
        return json.dumps(result)
    if isinstance(result, list):
        parts = []
        for item in result:
            parts.append(extract_text_from_mcp_result(item))
        return " ".join(parts)
    return str(result)


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve relevant clinical data from the EHR database for BJH-SDS."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records for dysphagia, aphasia, dysarthria diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )

    # Query examination reports for clinical findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )

    # Query vital signs for GCS-related data (if documented)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT *
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
            """
        }
    )

    await manager.cleanup()

    # Convert all results to searchable text
    diag_text = extract_text_from_mcp_result(diag_result).lower()
    exam_text = extract_text_from_mcp_result(exam_result).lower()
    vs_text = extract_text_from_mcp_result(vs_result).lower()

    return {
        "diagnoses_text": diag_text,
        "exams_text": exam_text,
        "vitals_text": vs_text,
        "diagnoses_raw": diag_result,
        "exams_raw": exam_result,
        "vitals_raw": vs_result
    }


def parse_clinical_findings(data: dict) -> dict:
    """
    Parse EHR data to extract BJH-SDS screening criteria.
    
    Returns a dict with:
    - gcs_lt_13: whether GCS < 13
    - facial_asymmetry_or_weakness: whether facial asymmetry/weakness present
    - tongue_asymmetry_or_weakness: whether tongue asymmetry/weakness present
    - palatal_asymmetry_or_weakness: whether palatal asymmetry/weakness present
    - aspiration_during_water_test: whether signs of aspiration during water test
    - dysphagia_diagnosed: whether dysphagia is in the diagnosis list
    """
    findings = {
        "gcs_lt_13": None,
        "facial_asymmetry_or_weakness": None,
        "tongue_asymmetry_or_weakness": None,
        "palatal_asymmetry_or_weakness": None,
        "aspiration_during_water_test": None,
        "dysphagia_diagnosed": False
    }

    diag_text = data.get("diagnoses_text", "")
    exam_text = data.get("exams_text", "")
    vs_text = data.get("vitals_text", "")
    combined_text = diag_text + " " + exam_text + " " + vs_text

    # Parse dysphagia diagnosis
    if "dysphagia" in diag_text or "dysphagia" in combined_text:
        findings["dysphagia_diagnosed"] = True

    # Parse facial asymmetry/weakness
    # From diagnoses: hemiparesis, hemiplegia, facial weakness
    # From exams: facial droop, facial weakness, facial asymmetry
    facial_keywords = ["facial droop", "facial weakness", "facial asymmetry",
                       "hemiparesis", "hemiplegia", "facial palsy"]
    for kw in facial_keywords:
        if kw in combined_text:
            findings["facial_asymmetry_or_weakness"] = True
            break

    # Parse tongue asymmetry/weakness
    # From exams: tongue deviation, tongue weakness, tongue asymmetry
    # From diagnoses: dysarthria implies bulbar involvement
    tongue_keywords = ["tongue deviation", "tongue weakness", "tongue asymmetry",
                       "tongue paresis"]
    for kw in tongue_keywords:
        if kw in combined_text:
            findings["tongue_asymmetry_or_weakness"] = True
            break
    # Dysarthria suggests tongue/palatal involvement
    if "dysarthria" in combined_text:
        findings["tongue_asymmetry_or_weakness"] = True
        findings["palatal_asymmetry_or_weakness"] = True

    # Parse palatal asymmetry/weakness
    palatal_keywords = ["palatal weakness", "palatal asymmetry", "palatal deviation",
                        "velar weakness", "uvula deviation"]
    for kw in palatal_keywords:
        if kw in combined_text:
            findings["palatal_asymmetry_or_weakness"] = True
            break

    # Parse GCS
    gcs_patterns = [
        r'gcs[^0-9]*(\d+)',
        r'glasgow[^0-9]*(\d+)',
        r'glascow[^0-9]*(\d+)'
    ]
    for pattern in gcs_patterns:
        gcs_match = re.search(pattern, combined_text)
        if gcs_match:
            gcs_val = int(gcs_match.group(1))
            findings["gcs_lt_13"] = gcs_val < 13
            break

    # If dysphagia is diagnosed but water test not documented, assume test not performed
    if findings["dysphagia_diagnosed"]:
        findings["aspiration_during_water_test"] = False  # Test likely not performed

    return findings


def calculate_bjh_sds(findings: dict) -> dict:
    """
    Apply BJH-SDS algorithm.
    
    Screening Questions (if ANY is YES -> screen FAILED):
    1. GCS < 13?
    2. Facial asymmetry/weakness present?
    3. Tongue asymmetry/weakness present?
    4. Palatal asymmetry/weakness present?
    
    If all screening questions are NO, proceed to 3 oz water test.
    If ANY signs of aspiration during water test -> screen FAILED.
    
    If all NO and no aspiration -> screen PASSED.
    """
    # Check screening questions
    screening_fail_reasons = []

    if findings.get("gcs_lt_13") is True:
        screening_fail_reasons.append("GCS < 13")
    if findings.get("facial_asymmetry_or_weakness") is True:
        screening_fail_reasons.append("Facial asymmetry/weakness present")
    if findings.get("tongue_asymmetry_or_weakness") is True:
        screening_fail_reasons.append("Tongue asymmetry/weakness present")
    if findings.get("palatal_asymmetry_or_weakness") is True:
        screening_fail_reasons.append("Palatal asymmetry/weakness present")

    # If any screening question is YES, screen fails
    if screening_fail_reasons:
        return {
            "screen_result": "FAILED",
            "fail_reasons": screening_fail_reasons,
            "water_test_performed": False,
            "recommendation": (
                "Swallow screen FAILED. Patient is at risk for aspiration. "
                "Keep NPO, initiate aspiration precautions, and refer to speech pathology "
                "for formal evaluation."
            )
        }

    # All screening questions NO - check if water test was performed
    if findings.get("aspiration_during_water_test") is True:
        return {
            "screen_result": "FAILED",
            "fail_reasons": ["Signs of aspiration during 3 oz water test"],
            "water_test_performed": True,
            "recommendation": (
                "Swallow screen FAILED due to aspiration during water test. "
                "Keep NPO, initiate aspiration precautions, and refer to speech pathology "
                "for formal evaluation."
            )
        }

    # If dysphagia diagnosed but no explicit screen documented, fail for safety
    if findings.get("dysphagia_diagnosed"):
        return {
            "screen_result": "FAILED",
            "fail_reasons": ["Dysphagia diagnosed; formal screen not documented as passed"],
            "water_test_performed": False,
            "recommendation": (
                "Swallow screen FAILED. Dysphagia documented without confirmed negative screen. "
                "Keep NPO, initiate aspiration precautions, and refer to speech pathology "
                "for formal evaluation."
            )
        }

    # If water test passed or all criteria negative
    if findings.get("aspiration_during_water_test") is False or findings.get("aspiration_during_water_test") is None:
        return {
            "screen_result": "PASSED",
            "fail_reasons": [],
            "water_test_performed": findings.get("aspiration_during_water_test") is not None,
            "recommendation": (
                "Swallow screen PASSED. Low risk of aspiration. "
                "Patient may be safely started on a regular diet. "
                "If any concerns remain, refer to speech pathology before advancing diet."
            )
        }

    # Default fallback - fail for safety
    return {
        "screen_result": "FAILED",
        "fail_reasons": ["Unable to confirm safe swallow"],
        "water_test_performed": False,
        "recommendation": (
            "Swallow screen FAILED (unable to confirm safe swallow). "
            "Keep NPO, initiate aspiration precautions, and refer to speech pathology "
            "for formal evaluation."
        )
    }


async def main_async(patient_id: str):
    """Main async function to run BJH-SDS for a given patient."""
    print("=" * 65)
    print("Barnes Jewish Hospital Stroke Dysphagia Screen (BJH-SDS)")
    print("=" * 65)
    print(f"Patient ID: {patient_id}")
    print()

    # Step 1: Get patient data from EHR
    print("Retrieving patient data from EHR...")
    data = await get_patient_data(patient_id)

    # Step 2: Parse clinical findings
    print("Parsing clinical findings...")
    findings = parse_clinical_findings(data)

    # Step 3: Display screening criteria assessment
    print()
    print("-" * 65)
    print("SCREENING CRITERIA ASSESSMENT")
    print("-" * 65)

    gcs_status = findings.get("gcs_lt_13")
    gcs_display = "Yes (FAIL)" if gcs_status is True else ("No" if gcs_status is False else "Not documented")
    print(f"  GCS < 13:                          {gcs_display}")

    facial_status = findings.get("facial_asymmetry_or_weakness")
    facial_display = "Yes (FAIL)" if facial_status is True else ("No" if facial_status is False else "Not documented")
    print(f"  Facial asymmetry/weakness:          {facial_display}")

    tongue_status = findings.get("tongue_asymmetry_or_weakness")
    tongue_display = "Yes (FAIL)" if tongue_status is True else ("No" if tongue_status is False else "Not documented")
    print(f"  Tongue asymmetry/weakness:          {tongue_display}")

    palatal_status = findings.get("palatal_asymmetry_or_weakness")
    palatal_display = "Yes (FAIL)" if palatal_status is True else ("No" if palatal_status is False else "Not documented")
    print(f"  Palatal asymmetry/weakness:         {palatal_display}")

    dysphagia_status = findings.get("dysphagia_diagnosed")
    print(f"  Dysphagia diagnosed:                {'Yes' if dysphagia_status else 'No'}")

    aspiration_status = findings.get("aspiration_during_water_test")
    aspiration_display = "Yes (FAIL)" if aspiration_status is True else ("No" if aspiration_status is False else "Not performed")
    print(f"  Aspiration during 3 oz water test:  {aspiration_display}")

    # Step 4: Calculate BJH-SDS result
    print()
    print("-" * 65)
    print("BJH-SDS RESULT")
    print("-" * 65)

    result = calculate_bjh_sds(findings)

    print(f"  Screen Result:   {result['screen_result']}")
    if result['fail_reasons']:
        print(f"  Fail Reasons:    {'; '.join(result['fail_reasons'])}")
    print(f"  Water Test:      {'Performed' if result['water_test_performed'] else 'Not performed (screening criteria failed)'}")
    print()
    print("RECOMMENDATION:")
    print(f"  {result['recommendation']}")
    print("=" * 65)


def main():
    parser = argparse.ArgumentParser(
        description="Barnes Jewish Hospital Stroke Dysphagia Screen (BJH-SDS)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for the assessment"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()