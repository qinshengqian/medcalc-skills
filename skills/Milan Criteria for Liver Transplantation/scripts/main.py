#!/usr/bin/env python3
"""
Milan Criteria for Liver Transplantation Calculator

Evaluates whether a patient's hepatocellular carcinoma (HCC) meets the Milan
Criteria for liver transplantation eligibility:
  - Single tumor ≤ 5 cm, OR up to 3 tumors each ≤ 3 cm
  - No macrovascular invasion
  - No extrahepatic spread
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse the result from MCP SQL executor into a list of record dicts."""
    # Handle various result formats from MCP executor
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            return result[0]["result"]
        elif len(result) > 0 and isinstance(result[0], dict):
            return result
        elif len(result) > 0 and isinstance(result[0], str):
            parsed = json.loads(result[0])
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            return parsed
    elif isinstance(result, dict) and "result" in result:
        inner = result["result"]
        if isinstance(inner, str):
            parsed = json.loads(inner)
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
        elif isinstance(inner, list):
            if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                return inner[0]["result"]
            return inner
    elif isinstance(result, str):
        parsed = json.loads(result)
        return parse_sql_result(parsed)
    return []


async def query_diagnostic_records(manager: MCPManager, patient_id: str) -> list:
    """Query diagnostic records for HCC-related diagnoses."""
    sql = """
    SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (diagnosis_name ILIKE '%肝细胞癌%'
           OR diagnosis_name ILIKE '%肝癌%'
           OR diagnosis_name ILIKE '%HCC%'
           OR diagnosis_name ILIKE '%hepatocell%'
           OR diagnosis_name ILIKE '%malignant%liver%')
    ORDER BY diagnosis_time DESC
    LIMIT 10
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return parse_sql_result(result)


async def query_examination_reports(manager: MCPManager, patient_id: str) -> list:
    """Query examination reports for HCC imaging findings."""
    sql = """
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_findings ILIKE '%肝细胞癌%'
           OR exam_findings ILIKE '%肝癌%'
           OR exam_findings ILIKE '%HCC%'
           OR exam_findings ILIKE '%hepatocell%'
           OR exam_conclusion ILIKE '%肝细胞癌%'
           OR exam_conclusion ILIKE '%肝癌%'
           OR exam_conclusion ILIKE '%HCC%'
           OR exam_conclusion ILIKE '%hepatocell%'
           OR exam_findings ILIKE '%lesion%'
           OR exam_conclusion ILIKE '%lesion%'
           OR exam_item_name ILIKE '%MRI%'
           OR exam_item_name ILIKE '%CT%')
    ORDER BY exam_time DESC
    LIMIT 10
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return parse_sql_result(result)


def extract_tumor_info(diagnosis_name: str, exam_findings: str, exam_conclusion: str) -> dict:
    """
    Extract tumor parameters from diagnostic and imaging text using
    context-aware size extraction to avoid misidentifying organ measurements.
    Returns dict with: tumor_count, largest_tumor_size_cm,
    macrovascular_invasion, extrahepatic_spread
    """
    combined_text = f"{diagnosis_name} {exam_findings} {exam_conclusion}"
    combined_lower = combined_text.lower()

    # Non-tumor organ keywords that may have size measurements
    non_tumor_organ_pattern = (
        r'spleen|kidney|renal|aorta|pancreas|adrenal|gallbladder|'
        r'thyroid|uterus|ovary|bladder|prostate|bowel|intestine|colon|stomach'
    )

    # Tumor-associated keywords for context-aware extraction
    tumor_keywords = (
        r'lesion|tumor|nodule|mass|hcc|hepatocell|carcinoma|hyperenhancing|'
        r'enhancing focus|viable tumor|residual|neoplasm|malignancy|'
        r'hepatic lesion|liver lesion|focal'
    )

    sizes = []

    # Context-aware cm extraction: find all cm measurements and check
    # surrounding context for tumor vs organ keywords
    for match in re.finditer(r'(\d+\.?\d*)\s*(?:x\s*\d+\.?\d*\s*)?cm', combined_lower):
        size_val = float(match.group(1))
        # Check a window around the match for context
        start = max(0, match.start() - 100)
        end = min(len(combined_lower), match.end() + 60)
        context = combined_lower[start:end]

        # Skip if context contains non-tumor organ keywords
        if re.search(non_tumor_organ_pattern, context):
            continue
        # Accept if context contains tumor keywords
        if re.search(tumor_keywords, context):
            sizes.append(size_val)

    # Context-aware mm extraction
    for match in re.finditer(r'(\d+\.?\d*)\s*(?:x\s*\d+\.?\d*\s*)?mm', combined_lower):
        size_val = float(match.group(1)) / 10.0
        start = max(0, match.start() - 100)
        end = min(len(combined_lower), match.end() + 60)
        context = combined_lower[start:end]

        # Skip if context contains non-tumor organ keywords
        if re.search(non_tumor_organ_pattern, context):
            continue
        # Accept if context contains tumor keywords
        if re.search(tumor_keywords, context):
            sizes.append(size_val)

    # --- Extract tumor count ---
    tumor_count = None

    # Check for explicit count patterns
    count_patterns = [
        r'solitary',           # 1 tumor
        r'single',             # 1 tumor
        r'(\d+)\s*(?:lesions?|tumors?|nodules?|masses?)',  # N lesions
    ]

    for pattern in count_patterns:
        match = re.search(pattern, combined_lower)
        if match:
            if pattern in [r'solitary', r'single']:
                tumor_count = 1
            else:
                try:
                    tumor_count = int(match.group(1))
                except (IndexError, ValueError):
                    pass
            break

    # If no explicit count found, infer from sizes found
    if tumor_count is None:
        if len(sizes) == 0:
            tumor_count = 0
        else:
            tumor_count = len(sizes)

    # --- Determine largest tumor size ---
    largest_size = max(sizes) if sizes else None

    # --- Macrovascular invasion ---
    macrovascular_invasion = False
    if re.search(r'macrovascular invasion|vascular invasion|portal vein (?:thrombosis|invasion)|hepatic vein invasion|venous invasion', combined_lower):
        # Check for negation
        if not re.search(r'no\s+(?:macrovascular|vascular)\s+invasion|without\s+(?:macrovascular|vascular)\s+invasion|no\s+(?:evidence\s+of\s+)?(?:macrovascular|vascular)\s+invasion', combined_lower):
            macrovascular_invasion = True

    # --- Extrahepatic spread ---
    extrahepatic_spread = False
    eh_keywords = r'extrahepatic|metastas|distant\s+(?:spread|disease)|nodal\s+metastas|lymph\s+node|lymphadenopath'
    if re.search(eh_keywords, combined_lower):
        # Check for negation context
        sentences = re.split(r'[.;]', combined_lower)
        for sent in sentences:
            if re.search(eh_keywords, sent):
                negation_in_sent = re.search(
                    r'(?:no|without|absent|negative|no\s+evidence|denies|free\s+of|unremarkable)',
                    sent
                )
                if not negation_in_sent:
                    extrahepatic_spread = True
                    break

    return {
        "tumor_count": tumor_count,
        "largest_tumor_size_cm": largest_size,
        "macrovascular_invasion": macrovascular_invasion,
        "extrahepatic_spread": extrahepatic_spread,
    }


def evaluate_milan_criteria(tumor_count: int, largest_size: float,
                             macrovascular_invasion: bool,
                             extrahepatic_spread: bool) -> dict:
    """
    Apply Milan Criteria logic:
      - Single tumor ≤ 5 cm, OR up to 3 tumors each ≤ 3 cm
      - No macrovascular invasion
      - No extrahepatic spread
    """
    # Check tumor burden
    tumor_criteria_met = False
    if tumor_count == 1 and largest_size is not None and largest_size <= 5.0:
        tumor_criteria_met = True
    elif 2 <= tumor_count <= 3 and largest_size is not None and largest_size <= 3.0:
        tumor_criteria_met = True
    elif tumor_count == 0:
        tumor_criteria_met = True  # No tumor found - technically meets but N/A

    meets_criteria = (tumor_criteria_met
                      and not macrovascular_invasion
                      and not extrahepatic_spread)

    # Build interpretation
    if meets_criteria:
        if tumor_count == 0:
            interpretation = ("No HCC identified on imaging. Milan Criteria are not applicable, "
                              "but no tumor burden exclusions exist for transplant listing.")
        elif tumor_count == 1:
            interpretation = (
                f"Meets Milan Criteria: Single tumor of {largest_size} cm (≤ 5 cm), "
                f"no macrovascular invasion, no extrahepatic spread. "
                f"Patient is eligible for liver transplantation listing under standard Milan Criteria."
            )
        else:
            interpretation = (
                f"Meets Milan Criteria: {tumor_count} tumors with largest being {largest_size} cm "
                f"(≤ 3 cm for multiple tumors), no macrovascular invasion, no extrahepatic spread. "
                f"Patient is eligible for liver transplantation listing under standard Milan Criteria."
            )
    else:
        reasons = []
        if tumor_count == 1 and largest_size is not None and largest_size > 5.0:
            reasons.append(f"single tumor of {largest_size} cm exceeds 5 cm limit")
        elif tumor_count > 3:
            reasons.append(f"{tumor_count} tumors exceed the maximum of 3")
        elif 2 <= tumor_count <= 3 and largest_size is not None and largest_size > 3.0:
            reasons.append(f"largest tumor of {largest_size} cm exceeds 3 cm limit for multiple tumors")
        if macrovascular_invasion:
            reasons.append("macrovascular invasion present")
        if extrahepatic_spread:
            reasons.append("extrahepatic spread present")

        interpretation = (
            f"Does NOT meet Milan Criteria: {'; '.join(reasons)}. "
            f"Consider downstaging strategies or extended criteria transplant protocols."
        )

    return {
        "meets_milan_criteria": meets_criteria,
        "tumor_count": tumor_count,
        "largest_tumor_size_cm": largest_size,
        "macrovascular_invasion": macrovascular_invasion,
        "extrahepatic_spread": extrahepatic_spread,
        "interpretation": interpretation,
    }


async def main():
    parser = argparse.ArgumentParser(description="Milan Criteria for Liver Transplantation Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query diagnostic records
        diag_records = await query_diagnostic_records(manager, patient_id)

        # Query examination reports
        exam_records = await query_examination_reports(manager, patient_id)

        # Extract text from records
        diagnosis_name = ""
        if diag_records:
            diagnosis_name = diag_records[0].get("diagnosis_name", "")

        exam_findings = ""
        exam_conclusion = ""
        if exam_records:
            exam_findings = " ".join(
                r.get("exam_findings", "") for r in exam_records if r.get("exam_findings")
            )
            exam_conclusion = " ".join(
                r.get("exam_conclusion", "") for r in exam_records if r.get("exam_conclusion")
            )

        # Extract tumor information
        tumor_info = extract_tumor_info(diagnosis_name, exam_findings, exam_conclusion)

        # Evaluate Milan Criteria
        result = evaluate_milan_criteria(
            tumor_count=tumor_info["tumor_count"],
            largest_size=tumor_info["largest_tumor_size_cm"],
            macrovascular_invasion=tumor_info["macrovascular_invasion"],
            extrahepatic_spread=tumor_info["extrahepatic_spread"],
        )

        # Output results
        print("=" * 60)
        print("MILAN CRITERIA FOR LIVER TRANSPLANTATION")
        print("=" * 60)
        print(f"Patient ID:             {patient_id}")
        print(f"Tumor Count:            {result['tumor_count']}")
        print(f"Largest Tumor Size:     {result['largest_tumor_size_cm']} cm" if result['largest_tumor_size_cm'] else "Largest Tumor Size:     N/A")
        print(f"Macrovascular Invasion: {'Yes' if result['macrovascular_invasion'] else 'No'}")
        print(f"Extrahepatic Spread:    {'Yes' if result['extrahepatic_spread'] else 'No'}")
        print("-" * 60)
        print(f"Meets Milan Criteria:   {'YES' if result['meets_milan_criteria'] else 'NO'}")
        print("-" * 60)
        print(f"Interpretation: {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
