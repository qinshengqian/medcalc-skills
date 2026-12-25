#!/usr/bin/env python3
"""
ABC/2 Formula for Intracerebral Hemorrhage Volume Calculator

Calculates ICH volume using the ABC/2 (Kothari) method based on CT scan
measurements extracted from the EHR examination reports.

Formula: Volume (mL) = (A × B × C) / 2
where:
  A = maximum length of hemorrhage (cm) on the CT slice with the largest area
  B = maximum width perpendicular to A (cm) on the same slice
  C = number of CT slices showing hemorrhage × slice thickness (cm)
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_all_reports(patient_id: str) -> dict:
    """Fetch CT reports, diagnostic records, and admission notes for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: CT head examination reports
    ct_query = f"""
    SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion,
           intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%CT%'
           OR exam_item_name ILIKE '%head%'
           OR exam_item_name ILIKE '%brain%'
           OR exam_item_name ILIKE '%cranial%')
    ORDER BY exam_time DESC
    LIMIT 10
    """

    # Query 2: All examination reports (not just CT)
    all_exam_query = f"""
    SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion,
           intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY exam_time DESC
    LIMIT 10
    """

    # Query 3: Diagnostic records for hemorrhage
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    """

    # Query 4: Admission record document content
    adm_query = f"""
    SELECT document_content, modified_diagnosis, supplementary_diagnosis, discharge_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    """

    ct_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ct_query}
    )

    all_exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": all_exam_query}
    )

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": adm_query}
    )

    await manager.cleanup()
    return {
        "ct_reports": ct_result,
        "all_exam_reports": all_exam_result,
        "diagnostic_records": diag_result,
        "admission_records": adm_result
    }


def _word_to_int(word: str) -> int:
    """Convert English number words to integers."""
    word_map = {
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
        'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
        'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14,
        'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18,
        'nineteen': 19, 'twenty': 20
    }
    return word_map.get(word.lower(), None)


def parse_measurements(report_text: str) -> dict:
    """
    Parse A, B, number of slices, and slice thickness from CT report text.

    Looks for patterns like:
      - "measuring approximately 6.0 x 3.5 cm"
      - "measuring approximately 5.0 × 3.0 × 3.0 cm" (3D with single cm)
      - "spans ~5 axial slices at 5 mm thickness"
      - "5 axial slices (5 mm thickness)"
      - "spanning six contiguous 5-mm slices" (word numbers)
    """
    measurements = {
        "A_cm": None,
        "B_cm": None,
        "num_slices": None,
        "slice_thickness_mm": None,
        "C_cm": None,
        "third_dim_cm": None,
        "raw_match": None
    }

    if not report_text:
        return measurements

    # Pattern 1a: 3D measurements like "5.0 × 3.0 × 3.0 cm" (single cm at end)
    # Takes A and B from first two dimensions; C is computed from slices
    # Handles optional ~ before numbers (e.g., "~4.5 × 3.0 × ~3.0 cm")
    size_pattern_3d = r'(?:measuring approximately|approximately|measuring|measures|measured)\s*~?\s*(\d+\.?\d*)\s*[x×]\s*~?\s*(\d+\.?\d*)\s*[x×]\s*~?\s*(\d+\.?\d*)\s*cm'
    size_match = re.search(size_pattern_3d, report_text, re.IGNORECASE)
    if size_match:
        measurements["A_cm"] = float(size_match.group(1))
        measurements["B_cm"] = float(size_match.group(2))
        measurements["third_dim_cm"] = float(size_match.group(3))
        measurements["raw_match"] = size_match.group(0)
        # The third dimension in the 3D format represents the craniocaudal extent,
        # which IS the C value in ABC/2. Use it as a fallback if no slice-based C is computed.

    # Pattern 1b: measurements like "5.6 cm (long axis) x 4.2 cm (short axis)"
    # Each dimension has its own cm unit, possibly with parenthetical notes
    if measurements["A_cm"] is None:
        size_pattern_2d_a = r'(?:measuring approximately|approximately|measuring|measures|measured)\s*~?\s*(\d+\.?\d*)\s*cm.*?[x×]\s*~?\s*(\d+\.?\d*)\s*cm'
        size_match = re.search(size_pattern_2d_a, report_text, re.IGNORECASE)
        if size_match:
            measurements["A_cm"] = float(size_match.group(1))
            measurements["B_cm"] = float(size_match.group(2))
            measurements["raw_match"] = size_match.group(0)

    # Pattern 1c: measurements like "6.0 x 3.5 cm" or "6.0 × 3.5 cm" (2D with single cm)
    if measurements["A_cm"] is None:
        size_pattern_2d_b = r'(?:measuring approximately|approximately|measuring|measures|measured)\s*~?\s*(\d+\.?\d*)\s*[x×]\s*~?\s*(\d+\.?\d*)\s*cm'
        size_match = re.search(size_pattern_2d_b, report_text, re.IGNORECASE)
        if size_match:
            measurements["A_cm"] = float(size_match.group(1))
            measurements["B_cm"] = float(size_match.group(2))
            measurements["raw_match"] = size_match.group(0)

    # Pattern 2: slice count and thickness
    # Matches various formats including word-number counts:
    #   "7 contiguous 5-mm slices"
    #   "six contiguous 5-mm slices"
    #   "7 slices (5 mm each)"
    #   "~5 axial slices at 5 mm thickness"
    #   "5 axial slices (5 mm thickness)"
    slice_patterns = [
        r'(\d+|\w+)\s*contiguous\s*(\d+\.?\d*)\s*mm\s*(?:axial\s+)?slices?',
        r'(\d+|\w+)\s*contiguous\s*(\d+\.?\d*)\s*-\s*mm\s*(?:axial\s+)?slices?',
        r'(\d+|\w+)\s*(?:contiguous\s+)?(?:axial\s+)?slices?\s*\(\s*(\d+\.?\d*)\s*mm\s*(?:each)?\s*\)',
        r'(\d+|\w+)\s*axial\s*slices?\s*(?:at|\()\s*(\d+\.?\d*)\s*mm\s*thickness?\)?',
        r'(\d+|\w+)\s*slices?\s*(?:at|\()\s*(\d+\.?\d*)\s*mm\s*(?:thickness|each)?\)?',
        r'(\d+|\w+)\s*(?:contiguous\s+)?(\d+\.?\d*)\s*-\s*mm\s*(?:axial\s+)?slices?',
        r'across\s+(\d+|\w+)\s*(?:contiguous\s+)?(\d+\.?\d*)\s*-\s*mm\s*(?:axial\s+)?slices?',
    ]
    slice_match = None
    for pat in slice_patterns:
        slice_match = re.search(pat, report_text, re.IGNORECASE)
        if slice_match:
            break
    if slice_match:
        count_str = slice_match.group(1)
        # Try digit first, then word-to-int
        try:
            measurements["num_slices"] = int(count_str)
        except ValueError:
            word_val = _word_to_int(count_str)
            if word_val is not None:
                measurements["num_slices"] = word_val
        measurements["slice_thickness_mm"] = float(slice_match.group(2))
        if measurements["num_slices"] is not None:
            measurements["C_cm"] = measurements["num_slices"] * (measurements["slice_thickness_mm"] / 10.0)

    # Pattern 3: craniocaudal extent (alternative for C)
    # Matches: "craniocaudal extent ~4.0 cm" or "craniocaudal extent of 4.0 cm"
    # Also handles: "craniocaudal extent of approximately 3.0 cm"
    if measurements["C_cm"] is None:
        cc_pattern = r'craniocaudal\s+extent\s+(?:of\s+)?(?:approximately\s+)?~?(\d+\.?\d*)\s*cm'
        cc_match = re.search(cc_pattern, report_text, re.IGNORECASE)
        if cc_match:
            measurements["C_cm"] = float(cc_match.group(1))

    # Fallback: if C_cm is still None but we have a third dimension from a 3D measurement,
    # use it as C (it represents the craniocaudal extent of the hematoma)
    if measurements["C_cm"] is None and measurements.get("third_dim_cm") is not None:
        measurements["C_cm"] = measurements["third_dim_cm"]

    return measurements


def calculate_abc2(a_cm: float, b_cm: float, c_cm: float) -> float:
    """
    Calculate ICH volume using ABC/2 formula.

    Volume (mL) = (A × B × C) / 2

    Since A, B, C are in cm, the product A×B×C gives cm³ = mL.
    """
    return (a_cm * b_cm * c_cm) / 2.0


def classify_volume(volume_ml: float) -> str:
    """Classify ICH volume into clinical categories."""
    if volume_ml < 30:
        return "Small (<30 mL)"
    elif volume_ml <= 60:
        return "Moderate (30-60 mL)"
    else:
        return "Large (>60 mL)"


def check_applicability(report_text: str) -> bool:
    """Check if ABC/2 formula is applicable (i.e., ICH is present on CT).
    
    Handles negation patterns such as 'no intracranial hemorrhage', 
    'without hemorrhage', 'absent hemorrhage', etc.
    Only returns True if a hemorrhage keyword is found WITHOUT a preceding negation.
    """
    if not report_text:
        return False
    ich_keywords = ['intraparenchymal hematoma', 'intracerebral hemorrhage', 'intracranial hemorrhage',
                    'intraparenchymal hemorrhage', 'parenchymal hematoma', 'parenchymal hemorrhage',
                    'ICH', 'hematoma']
    text_lower = report_text.lower()
    
    for kw in ich_keywords:
        kw_lower = kw.lower()
        # Find all occurrences of the keyword
        start = 0
        while True:
            idx = text_lower.find(kw_lower, start)
            if idx == -1:
                break
            # Check for negation in the ~30 characters before the keyword
            prefix = text_lower[max(0, idx - 30):idx]
            negation_patterns = [
                r'\bno\b', r'\bnot\b', r'\bwithout\b', r'\babsent\b',
                r'\bnegat\b', r'\bdenies\b', r'\bdenied\b',
                r'no\s+evidence', r'no\s+acute'
            ]
            has_negation = any(re.search(pat, prefix) for pat in negation_patterns)
            if not has_negation:
                return True
            start = idx + len(kw_lower)
    return False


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


def _extract_hemorrhage_text(report_text: str) -> str:
    """Extract the portion of text around hemorrhage-related keywords for measurement parsing."""
    if not report_text:
        return ""
    ich_keywords = ['intraparenchymal hematoma', 'intracerebral hemorrhage',
                    'intraparenchymal hemorrhage', 'parenchymal hematoma',
                    'parenchymal hemorrhage', 'hematoma']
    text_lower = report_text.lower()
    for kw in ich_keywords:
        idx = text_lower.find(kw.lower())
        if idx != -1:
            # Return a generous window around the keyword for context
            start = max(0, idx - 200)
            end = min(len(report_text), idx + 500)
            return report_text[start:end]
    return report_text


async def main_async(patient_id: str):
    """Main async function to compute ABC/2 ICH volume."""
    # Fetch all available reports
    results = await fetch_all_reports(patient_id)

    # Parse CT reports
    ct_reports = _parse_sql_result(results["ct_reports"])
    all_exam_reports = _parse_sql_result(results["all_exam_reports"])
    diag_records = _parse_sql_result(results["diagnostic_records"])
    adm_records = _parse_sql_result(results["admission_records"])

    # Combine all exam reports (prefer all_exam_reports which is broader)
    all_reports = ct_reports if ct_reports else all_exam_reports

    # Collect all text sources to search for hemorrhage
    all_text_sources = []

    # Check examination reports
    for report in all_reports:
        findings = report.get("exam_findings", "") or ""
        conclusion = report.get("exam_conclusion", "") or ""
        intact = report.get("intact_exam_report", "") or ""
        combined = f"{findings} {conclusion} {intact}"
        if combined.strip():
            all_text_sources.append(("exam_report", combined))

    # Check admission records
    for adm in adm_records:
        doc = adm.get("document_content", "") or ""
        mod_diag = adm.get("modified_diagnosis", "") or ""
        supp_diag = adm.get("supplementary_diagnosis", "") or ""
        disc_diag = adm.get("discharge_diagnosis", "") or ""
        combined = f"{doc} {mod_diag} {supp_diag} {disc_diag}"
        if combined.strip():
            all_text_sources.append(("admission_record", combined))

    # Check diagnostic records
    for diag in diag_records:
        name = diag.get("diagnosis_name", "") or ""
        cls = diag.get("diagnosis_class_name", "") or ""
        combined = f"{cls} {name}"
        if combined.strip():
            all_text_sources.append(("diagnostic_record", combined))

    if not all_text_sources:
        print(json.dumps({
            "patient_id": patient_id,
            "is_applicable": False,
            "error": "No reports found for this patient"
        }, indent=2))
        return

    # Find a text source that mentions intraparenchymal hematoma (without negation)
    target_report = None
    source_type = None
    for src_type, text in all_text_sources:
        if check_applicability(text):
            target_report = text
            source_type = src_type
            break

    if not target_report:
        print(json.dumps({
            "patient_id": patient_id,
            "is_applicable": False,
            "error": "No intraparenchymal hematoma identified on available reports",
            "note": "ABC/2 formula requires confirmed ICH on CT. No hemorrhage found in EHR data."
        }, indent=2))
        return

    # Extract hemorrhage-relevant portion for measurement parsing
    hemorrhage_text = _extract_hemorrhage_text(target_report)

    # Parse measurements from report text
    measurements = parse_measurements(hemorrhage_text)

    a = measurements["A_cm"]
    b = measurements["B_cm"]
    c = measurements["C_cm"]

    if a is None or b is None or c is None:
        print(json.dumps({
            "patient_id": patient_id,
            "is_applicable": True,
            "source": source_type,
            "error": "Could not parse A, B, or C measurements from report text",
            "parsed_measurements": measurements,
            "note": "Hemorrhage identified on imaging but dimensions not documented in report. Manual CT measurement required."
        }, indent=2))
        return

    # Calculate volume
    volume = calculate_abc2(a, b, c)
    category = classify_volume(volume)

    output = {
        "patient_id": patient_id,
        "is_applicable": True,
        "source": source_type,
        "measurements": {
            "A_cm": a,
            "B_cm": b,
            "num_slices": measurements["num_slices"],
            "slice_thickness_mm": measurements["slice_thickness_mm"],
            "C_cm": c
        },
        "formula": f"({a} × {b} × {c}) / 2",
        "hemorrhage_volume_ml": round(volume, 2),
        "volume_category": category,
        "clinical_significance": (
            "Generally better prognosis; medical management usually sufficient" if volume < 30
            else "Intermediate risk; consider surgical evaluation based on location" if volume <= 60
            else "Poor prognosis; surgical evacuation may be considered"
        )
    }

    print(json.dumps(output, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="ABC/2 Formula for Intracerebral Hemorrhage Volume Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
