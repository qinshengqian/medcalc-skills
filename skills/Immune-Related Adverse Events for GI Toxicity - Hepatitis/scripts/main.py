#!/usr/bin/env python3
"""
Immune-Related Adverse Events for GI Toxicity - Hepatitis Grading
Grades immune-related hepatitis severity according to CTCAE v5.0 criteria.
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant clinical data from EHR for hepatitis grading."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for hepatic symptoms and clinical context
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC LIMIT 5
            """
        }
    )

    # Query diagnostic records for hepatic diagnoses
    diagnostic_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC LIMIT 10
            """
        }
    )

    # Query laboratory results specifically for liver function tests
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (
                test_item_name = 'AST'
                OR test_item_name = 'ALT'
                OR test_item_name ILIKE '%SGOT%'
                OR test_item_name ILIKE '%SGPT%'
                OR test_item_name ILIKE '%谷丙%'
                OR test_item_name ILIKE '%谷草%'
                OR test_item_name ILIKE '%胆红素%'
                OR test_item_name ILIKE '%bilirubin%'
                OR test_item_name ILIKE '%转氨酶%'
                OR test_item_name ILIKE '%alkaline phosphatase%'
                OR test_item_name = 'ALP'
                OR test_item_name ILIKE '%GGT%'
                OR test_item_name = 'INR'
            )
            AND is_valid = true
            ORDER BY report_time DESC LIMIT 20
            """
        }
    )

    await manager.cleanup()

    # Parse results
    data = {
        "admission": json.loads(admission_result) if isinstance(admission_result, str) else admission_result,
        "diagnostics": json.loads(diagnostic_result) if isinstance(diagnostic_result, str) else diagnostic_result,
        "labs": json.loads(lab_result) if isinstance(lab_result, str) else lab_result,
    }

    return data


def extract_hepatic_parameters(data: dict) -> dict:
    """Extract liver-specific clinical parameters from patient data for hepatitis grading."""
    params = {
        "ast_value": None,
        "ast_uln": None,
        "ast_multiple_uln": None,
        "alt_value": None,
        "alt_uln": None,
        "alt_multiple_uln": None,
        "total_bilirubin_value": None,
        "total_bilirubin_uln": None,
        "total_bilirubin_multiple_uln": None,
        "has_jaundice": False,
        "has_ruq_pain": False,
        "has_encephalopathy": False,
        "has_coagulopathy": False,
        "inr_value": None,
        "max_transaminase_multiple_uln": None,
        "transaminase_name": None,
    }

    # Parse lab results for liver function tests
    lab_data = data.get("labs", {})
    lab_records = []
    if isinstance(lab_data, str):
        try:
            lab_data = json.loads(lab_data)
        except (json.JSONDecodeError, TypeError):
            lab_data = None
    if isinstance(lab_data, list):
        # Result from MCP is a list of dicts like [{"sql_id": 0, "result": [...]}]
        for item in lab_data:
            if isinstance(item, dict) and "result" in item:
                lab_records = item["result"]
                break
        if not lab_records and lab_data and isinstance(lab_data[0], dict):
            lab_records = lab_data
    elif isinstance(lab_data, dict) and "result" in lab_data:
        lab_records = lab_data["result"]

    for record in lab_records:
        test_name = record.get("test_item_name", "") or ""
        test_result_str = record.get("test_result", "") or ""
        normal_high = record.get("normal_high", None)

        # Skip non-numeric results
        try:
            test_value = float(test_result_str)
        except (ValueError, TypeError):
            continue

        test_name_lower = test_name.lower()

        # AST / SGOT
        if "ast" in test_name_lower or "sgot" in test_name_lower:
            if params["ast_value"] is None:
                params["ast_value"] = test_value
                uln = normal_high if (normal_high and normal_high > 0) else 40.0  # Default ULN for AST
                params["ast_uln"] = uln
                params["ast_multiple_uln"] = test_value / uln

        # ALT / SGPT
        elif "alt" in test_name_lower or "sgpt" in test_name_lower:
            if params["alt_value"] is None:
                params["alt_value"] = test_value
                uln = normal_high if (normal_high and normal_high > 0) else 40.0  # Default ULN for ALT
                params["alt_uln"] = uln
                params["alt_multiple_uln"] = test_value / uln

        # Total Bilirubin
        elif "total bilirubin" in test_name_lower or ("bilirubin" in test_name_lower and "total" in test_name_lower):
            if params["total_bilirubin_value"] is None:
                params["total_bilirubin_value"] = test_value
                uln = normal_high if (normal_high and normal_high > 0) else 1.2  # Default ULN for total bilirubin
                params["total_bilirubin_uln"] = uln
                params["total_bilirubin_multiple_uln"] = test_value / uln

        # INR
        elif "inr" in test_name_lower:
            if params["inr_value"] is None:
                params["inr_value"] = test_value
                if test_value > 1.5:
                    params["has_coagulopathy"] = True

    # Determine the highest transaminase multiple of ULN
    ast_mult = params["ast_multiple_uln"] or 0
    alt_mult = params["alt_multiple_uln"] or 0

    if ast_mult >= alt_mult:
        params["max_transaminase_multiple_uln"] = ast_mult if ast_mult > 0 else None
        params["transaminase_name"] = "AST"
    else:
        params["max_transaminase_multiple_uln"] = alt_mult if alt_mult > 0 else None
        params["transaminase_name"] = "ALT"

    # Parse admission records for clinical signs of hepatitis
    admission_data = data.get("admission", {})
    admission_records = []
    if isinstance(admission_data, str):
        try:
            admission_data = json.loads(admission_data)
        except (json.JSONDecodeError, TypeError):
            admission_data = None
    if isinstance(admission_data, list):
        for item in admission_data:
            if isinstance(item, dict) and "result" in item:
                admission_records = item["result"]
                break
        if not admission_records and admission_data and isinstance(admission_data[0], dict):
            admission_records = admission_data
    elif isinstance(admission_data, dict) and "result" in admission_data:
        admission_records = admission_data["result"]

    for record in admission_records:
        present_illness = record.get("present_illness", "") or ""
        chief_complaints = record.get("chief_complaints", "") or ""
        physical_exam = record.get("physical_examination", "") or ""
        combined_text = f"{present_illness} {chief_complaints} {physical_exam}".lower()

        # Check for jaundice
        if "jaundice" in combined_text or "icteric" in combined_text or "yellow" in combined_text:
            if "no jaundice" not in combined_text and "without jaundice" not in combined_text:
                params["has_jaundice"] = True

        # Check for right upper quadrant pain
        if "right upper quadrant" in combined_text or "ruq" in combined_text:
            if "no ruq" not in combined_text and "without ruq" not in combined_text:
                params["has_ruq_pain"] = True

        # Check for hepatic encephalopathy specifically
        # Must distinguish from other causes of encephalopathy (e.g., ICANS, septic, metabolic)
        # Only flag as hepatic encephalopathy if:
        # 1. Explicitly stated as "hepatic encephalopathy", OR
        # 2. Encephalopathy/altered mental status with concurrent liver failure context
        #    (requires supporting liver failure indicators in the same clinical text)
        if "hepatic encephalopathy" in combined_text:
            params["has_encephalopathy"] = True
        elif "encephalopathy" in combined_text:
            # Only count as hepatic if liver failure context is explicitly present
            # Look for liver failure indicators mentioned alongside encephalopathy
            liver_failure_indicators = [
                "liver failure", "hepatic failure", "acute liver", "acute hepatic",
                "fulminant hepatic", "fulminant liver",
                "liver dysfunction", "hepatic dysfunction"
            ]
            for indicator in liver_failure_indicators:
                if indicator in combined_text:
                    params["has_encephalopathy"] = True
                    break
        if "confusion" in combined_text or "altered mental status" in combined_text:
            if "liver" in combined_text or "hepatic" in combined_text:
                params["has_encephalopathy"] = True

    return params


def grade_hepatitis(params: dict) -> dict:
    """
    Grade immune-related hepatitis according to CTCAE v5.0 criteria.

    CTCAE v5.0 Hepatitis Grading (based on transaminases and bilirubin):
    Grade 1: AST/ALT >ULN to 3× ULN
    Grade 2: AST/ALT >3× to 5× ULN
    Grade 3: AST/ALT >5× to 20× ULN
    Grade 4: AST/ALT >20× ULN
    Grade 5: Death

    Bilirubin overrides (use higher grade if applicable):
    Grade 2: Total bilirubin >1.5× to 3× ULN
    Grade 3: Total bilirubin >3× to 10× ULN
    Grade 4: Total bilirubin >10× ULN
    """
    max_trans_mult = params["max_transaminase_multiple_uln"]
    trans_name = params["transaminase_name"]
    bili_mult = params["total_bilirubin_multiple_uln"]
    has_jaundice = params["has_jaundice"]
    has_ruq_pain = params["has_ruq_pain"]
    has_encephalopathy = params["has_encephalopathy"]
    has_coagulopathy = params["has_coagulopathy"]

    grade = 0
    grade_rationale = []
    management = ""
    notes = []

    # Note if encephalopathy was detected but determined non-hepatic
    if has_encephalopathy and not hepatic_encephalopathy_supported:
        notes.append(
            "Encephalopathy noted in clinical text but determined to be non-hepatic "
            "(e.g., ICANS, sepsis, metabolic) based on lack of severe liver dysfunction "
            "(bilirubin ≤3× ULN, no coagulopathy, transaminases ≤20× ULN). "
            "This does not trigger Grade 4 override for hepatitis."
        )

    # If no transaminase data available
    if max_trans_mult is None:
        return {
            "hepatitis_grade": None,
            "grade_description": "Insufficient data to grade hepatitis - no AST/ALT results found",
            "management_recommendation": "Obtain liver function tests (AST, ALT, total bilirubin) for grading.",
            "grade_rationale": ["No AST/ALT laboratory values available for grading."],
            "clinical_parameters": params,
        }

    # Check for liver failure indicators (override to Grade 4)
    # Hepatic encephalopathy requires supporting evidence of severe liver dysfunction
    # If encephalopathy is flagged but liver labs don't show severe injury,
    # it's likely non-hepatic (e.g., ICANS, septic, metabolic) and should not trigger Grade 4
    hepatic_encephalopathy_supported = False
    if has_encephalopathy:
        # Require at least bilirubin >3× ULN or coagulopathy to support hepatic origin
        bili_supports = (bili_mult is not None and bili_mult > 3.0)
        coag_supports = has_coagulopathy
        trans_supports = (max_trans_mult is not None and max_trans_mult > 20)
        if bili_supports or coag_supports or trans_supports:
            hepatic_encephalopathy_supported = True
        else:
            # Encephalopathy present but labs don't support hepatic origin
            # Likely non-hepatic (ICANS, sepsis, metabolic); do not override grade
            hepatic_encephalopathy_supported = False
    if hepatic_encephalopathy_supported or has_coagulopathy:
        grade = 4
        grade_rationale.append("Life-threatening liver dysfunction present")
        if hepatic_encephalopathy_supported:
            grade_rationale.append("Hepatic encephalopathy present (supported by severe liver dysfunction)")
        if has_coagulopathy:
            grade_rationale.append("Coagulopathy present (INR >1.5)")
        management = (
            "Permanently discontinue immunotherapy. "
            "IV methylprednisolone 2 mg/kg/day. "
            "Add mycophenolate mofetil. "
            "ICU-level care. "
            "Hepatology consult. "
            "Consider liver transplant evaluation."
        )
    else:
        # Grade based on transaminase multiples of ULN
        if max_trans_mult > 20:
            grade = 4
            grade_rationale.append(
                f"{trans_name} {params.get(trans_name.lower() + '_value', 'N/A')} U/L "
                f"= {max_trans_mult:.1f}× ULN (>20× ULN = Grade 4)"
            )
            management = (
                "Permanently discontinue immunotherapy. "
                "IV methylprednisolone 2 mg/kg/day. "
                "Add mycophenolate mofetil. "
                "ICU-level care. "
                "Hepatology consult."
            )
        elif max_trans_mult > 5:
            grade = 3
            grade_rationale.append(
                f"{trans_name} {params.get(trans_name.lower() + '_value', 'N/A')} U/L "
                f"= {max_trans_mult:.1f}× ULN (>5× to 20× ULN = Grade 3)"
            )
            management = (
                "Hold immunotherapy. "
                "IV methylprednisolone 1-2 mg/kg/day. "
                "Hepatology consult. "
                "Consider liver biopsy. "
                "If no improvement in 48-72h, add mycophenolate mofetil. "
                "Resume immunotherapy only when AST/ALT ≤Grade 1 and steroids tapered to ≤10 mg/day prednisone equivalent."
            )
        elif max_trans_mult > 3:
            grade = 2
            grade_rationale.append(
                f"{trans_name} {params.get(trans_name.lower() + '_value', 'N/A')} U/L "
                f"= {max_trans_mult:.1f}× ULN (>3× to 5× ULN = Grade 2)"
            )
            management = (
                "Hold immunotherapy. "
                "Start prednisone 1 mg/kg/day. "
                "Monitor LFTs every 3-7 days. "
                "Resume immunotherapy when AST/ALT ≤Grade 1 and steroids tapered to ≤10 mg/day prednisone equivalent."
            )
        elif max_trans_mult > 1:
            grade = 1
            grade_rationale.append(
                f"{trans_name} {params.get(trans_name.lower() + '_value', 'N/A')} U/L "
                f"= {max_trans_mult:.1f}× ULN (>ULN to 3× ULN = Grade 1)"
            )
            management = (
                "Continue immunotherapy with close monitoring. "
                "Monitor LFTs every 1-2 weeks. "
                "Consider workup for other etiologies (viral, autoimmune, drug-induced)."
            )
        else:
            grade = 0
            grade_rationale.append(
                f"{trans_name} within normal limits ({params.get(trans_name.lower() + '_value', 'N/A')} U/L = {max_trans_mult:.1f}× ULN)"
            )
            management = "No hepatic toxicity. Continue current management."

        # Check bilirubin for potential grade upgrade
        if bili_mult is not None and bili_mult > 1.5:
            bili_value = params["total_bilirubin_value"]
            if bili_mult > 10:
                bili_grade = 4
            elif bili_mult > 3:
                bili_grade = 3
            else:
                bili_grade = 2

            if bili_grade > grade:
                grade_rationale.append(
                    f"Total bilirubin {bili_value} mg/dL = {bili_mult:.1f}× ULN "
                    f"(Grade {bili_grade} by bilirubin criteria) upgrades grade from transaminase-based grade"
                )
                grade = bili_grade

    return {
        "hepatitis_grade": grade,
        "grade_description": get_grade_description(grade),
        "management_recommendation": management,
        "grade_rationale": grade_rationale,
        "notes": notes,
        "clinical_parameters": {
            "ast_value": params["ast_value"],
            "ast_uln": params["ast_uln"],
            "ast_multiple_uln": round(params["ast_multiple_uln"], 2) if params["ast_multiple_uln"] else None,
            "alt_value": params["alt_value"],
            "alt_uln": params["alt_uln"],
            "alt_multiple_uln": round(params["alt_multiple_uln"], 2) if params["alt_multiple_uln"] else None,
            "total_bilirubin_value": params["total_bilirubin_value"],
            "total_bilirubin_uln": params["total_bilirubin_uln"],
            "total_bilirubin_multiple_uln": round(params["total_bilirubin_multiple_uln"], 2) if params["total_bilirubin_multiple_uln"] else None,
            "max_transaminase_multiple_uln": round(params["max_transaminase_multiple_uln"], 2) if params["max_transaminase_multiple_uln"] else None,
            "transaminase_name": params["transaminase_name"],
            "has_jaundice": has_jaundice,
            "has_ruq_pain": has_ruq_pain,
            "has_encephalopathy": has_encephalopathy,
            "has_coagulopathy": has_coagulopathy,
        },
    }


def get_grade_description(grade: int) -> str:
    """Return description for each CTCAE grade."""
    descriptions = {
        0: "Grade 0 - No hepatic toxicity; AST/ALT within normal limits",
        1: "Grade 1 - AST/ALT >ULN to 3× ULN; asymptomatic or mild symptoms; intervention not indicated",
        2: "Grade 2 - AST/ALT >3× to 5× ULN; limiting instrumental ADL; total bilirubin >1.5× to 3× ULN",
        3: "Grade 3 - AST/ALT >5× to 20× ULN; limiting self-care ADL; total bilirubin >3× to 10× ULN; medical intervention indicated",
        4: "Grade 4 - AST/ALT >20× ULN; life-threatening consequences; total bilirubin >10× ULN; hepatic encephalopathy; coagulopathy",
        5: "Grade 5 - Death",
    }
    return descriptions.get(grade, "Unknown grade")


async def main(patient_id: str):
    """Main function to grade immune-related hepatitis for a given patient."""
    print(f"=" * 60)
    print(f"Immune-Related Adverse Events - Hepatitis Grading")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Extract hepatic parameters
    params = extract_hepatic_parameters(data)
    print(f"\nExtracted Hepatic Parameters:")
    if params["ast_value"] is not None:
        print(f"  AST: {params['ast_value']} U/L (ULN: {params['ast_uln']}, {params['ast_multiple_uln']:.2f}× ULN)" if params['ast_multiple_uln'] else f"  AST: {params['ast_value']} U/L")
    else:
        print(f"  AST: Not available")
    if params["alt_value"] is not None:
        print(f"  ALT: {params['alt_value']} U/L (ULN: {params['alt_uln']}, {params['alt_multiple_uln']:.2f}× ULN)" if params['alt_multiple_uln'] else f"  ALT: {params['alt_value']} U/L")
    else:
        print(f"  ALT: Not available")
    if params["total_bilirubin_value"] is not None:
        print(f"  Total Bilirubin: {params['total_bilirubin_value']} mg/dL (ULN: {params['total_bilirubin_uln']}, {params['total_bilirubin_multiple_uln']:.2f}× ULN)" if params['total_bilirubin_multiple_uln'] else f"  Total Bilirubin: {params['total_bilirubin_value']} mg/dL")
    else:
        print(f"  Total Bilirubin: Not available")
    print(f"  Jaundice: {'Yes' if params['has_jaundice'] else 'No'}")
    print(f"  RUQ Pain: {'Yes' if params['has_ruq_pain'] else 'No'}")
    print(f"  Encephalopathy: {'Yes' if params['has_encephalopathy'] else 'No'}")
    print(f"  Coagulopathy: {'Yes' if params['has_coagulopathy'] else 'No'}")

    # Grade hepatitis
    result = grade_hepatitis(params)

    print(f"\n{'=' * 60}")
    print(f"RESULT: Immune-Mediated Hepatitis Grade {result['hepatitis_grade']}")
    print(f"{'=' * 60}")
    print(f"\nGrade Description: {result['grade_description']}")
    print(f"\nGrade Rationale:")
    for reason in result["grade_rationale"]:
        print(f"  - {reason}")
    print(f"\nManagement Recommendation: {result['management_recommendation']}")
    if result.get('notes'):
        print(f"\nClinical Notes:")
        for note in result["notes"]:
            print(f"  - {note}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Grade immune-related hepatitis")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))